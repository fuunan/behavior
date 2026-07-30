"""五范式共用的本地实验工作流服务。"""
from __future__ import annotations

from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
from typing import Any
import uuid

import pandas as pd

from backend.app.analysis import ANALYZER_REGISTRY
from backend.app.analysis.base import AnalysisResult
from backend.app.analysis.tracking_qc import evaluate_tracking_quality
from backend.app.paradigms import get_paradigm_definition
from backend.app.schemas.workflow import WorkflowImportRow
from backend.app.services.barnes_service import VIDEO_EXTENSIONS
from backend.app.storage.local import LocalFileStore


DATE_PATTERN = re.compile(r"(?P<date>20\d{2}[-_]\d{2}[-_]\d{2})")
TRIAL_PATTERN = re.compile(r"(?:trie|trial|t)[-_]?(?P<trial>\d+)", re.IGNORECASE)


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _json_safe(value: Any) -> Any:
    """把算法库返回的 NumPy/Pandas 标量收敛为稳定 JSON 类型。"""
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if hasattr(value, "item"):
        try:
            return value.item()
        except (TypeError, ValueError):
            pass
    if pd.isna(value):
        return None
    return value


class WorkflowService:
    """持久化共同状态，并通过分析器注册表分派范式算法。"""

    manifest_version = 1

    def __init__(self, store: LocalFileStore):
        self.store = store

    def _experiment_dir(self, experiment_id: int) -> Path:
        return self.store.ensure_dir(f"experiments/{experiment_id}")

    def _manifest_path(self, experiment_id: int) -> Path:
        return self._experiment_dir(experiment_id) / "workflow_manifest.json"

    def _calibration_template_path(
        self, project_id: int, paradigm: str
    ) -> Path:
        directory = self.store.ensure_dir(
            f"projects/{project_id}/calibration_templates"
        )
        return directory / f"{paradigm.upper()}.json"

    def load_calibration_template(
        self, project_id: int, paradigm: str
    ) -> dict[str, Any] | None:
        path = self._calibration_template_path(project_id, paradigm)
        if not path.exists():
            return None
        with path.open("r", encoding="utf-8") as handle:
            payload = json.load(handle)
        return payload.get("config") if isinstance(payload, dict) else None

    def save_calibration_template(
        self, project_id: int, paradigm: str, config: dict[str, Any]
    ) -> None:
        path = self._calibration_template_path(project_id, paradigm)
        temporary = path.with_suffix(".json.tmp")
        with temporary.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(
                {
                    "schema": "behaviorapp.calibration-template/1.0",
                    "project_id": project_id,
                    "paradigm": paradigm.upper(),
                    "config": config,
                    "updated_at": _now(),
                },
                handle,
                ensure_ascii=False,
                indent=2,
            )
        os.replace(temporary, path)

    def _empty_manifest(
        self,
        experiment_id: int,
        project_id: int,
        paradigm: str,
    ) -> dict[str, Any]:
        definition = get_paradigm_definition(paradigm)
        return {
            "schema_version": self.manifest_version,
            "experiment_id": experiment_id,
            "project_id": project_id,
            "paradigm": paradigm,
            "state": "created",
            "definition": definition,
            "videos": [],
            "calibrations": {},
            "analyses": [],
            "review_events": [],
            "audit_log": [],
            "updated_at": _now(),
        }

    def load_manifest(
        self,
        experiment_id: int,
        project_id: int,
        paradigm: str,
    ) -> dict[str, Any]:
        path = self._manifest_path(experiment_id)
        if not path.exists():
            return self._empty_manifest(experiment_id, project_id, paradigm)
        with path.open("r", encoding="utf-8") as handle:
            manifest = json.load(handle)
        if (
            manifest.get("project_id") != project_id
            or manifest.get("paradigm") != paradigm
        ):
            # 数据库重建或实验删除后 SQLite 可能复用主键；磁盘上的旧清单
            # 不应污染新的实验记录。下一次保存会用新实验身份覆盖该清单。
            return self._empty_manifest(experiment_id, project_id, paradigm)
        manifest["definition"] = get_paradigm_definition(paradigm)
        return manifest

    def save_manifest(self, experiment_id: int, manifest: dict[str, Any]) -> dict[str, Any]:
        manifest["updated_at"] = _now()
        path = self._manifest_path(experiment_id)
        temporary = path.with_suffix(".json.tmp")
        with temporary.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(manifest, handle, ensure_ascii=False, indent=2)
        os.replace(temporary, path)
        return manifest

    def _write_indicator_table(
        self,
        experiment_id: int,
        manifest: dict[str, Any],
    ) -> None:
        """把每只受试者当前可用的最新版本写入下游指标表。"""
        analyzed_dir = self.store.ensure_dir(
            f"experiments/{experiment_id}/analyzed"
        )
        rows = [
            {"subject_label": item["subject_label"], **item["indicators"]}
            for item in manifest.get("analyses", [])
            if item.get("review_status") in {"available", "accepted"}
        ]
        pd.DataFrame(rows).to_csv(
            analyzed_dir / "indicator.csv",
            index=False,
        )

    def enable_nonblocking_results(
        self,
        experiment_id: int,
        project_id: int,
        paradigm: str,
    ) -> dict[str, Any]:
        """Upgrade legacy review-gated manifests to the trajectory-preview flow.

        A completed analysis is immediately usable.  Quality events remain in
        the manifest as informational flags, while the latest usable revision
        for each subject supersedes older revisions.
        """
        manifest = self.load_manifest(experiment_id, project_id, paradigm)
        changed = False
        latest_by_subject: dict[str, dict[str, Any]] = {}
        for analysis in manifest.get("analyses", []):
            if analysis.get("review_status") in {"rejected", "superseded"}:
                continue
            latest_by_subject[str(analysis.get("subject_label") or "")] = analysis

        current_ids = {str(item.get("id")) for item in latest_by_subject.values()}
        for analysis in manifest.get("analyses", []):
            analysis_id = str(analysis.get("id"))
            if analysis.get("review_status") == "rejected":
                continue
            next_status = "available" if analysis_id in current_ids else "superseded"
            if analysis.get("review_status") != next_status:
                analysis["review_status"] = next_status
                if next_status == "superseded":
                    current = latest_by_subject.get(
                        str(analysis.get("subject_label") or "")
                    )
                    if current is not None:
                        analysis["superseded_by"] = current.get("id")
                changed = True

        for event in manifest.get("review_events", []):
            if event.get("status") != "pending":
                continue
            event["status"] = (
                "flagged"
                if event.get("type") != "trajectory_quality"
                else "informational"
            )
            event["nonblocking"] = True
            changed = True

        if manifest.get("analyses") and manifest.get("state") != "completed":
            manifest["state"] = "completed"
            changed = True
        if changed:
            manifest["audit_log"].append({
                "at": _now(),
                "action": "nonblocking_trajectory_preview_enabled",
                "details": {"current_analysis_ids": sorted(current_ids)},
            })
            self.save_manifest(experiment_id, manifest)
            self._write_indicator_table(experiment_id, manifest)
        return manifest

    @staticmethod
    def _expand_paths(paths: list[str]) -> list[Path]:
        files: list[Path] = []
        for raw in paths:
            path = Path(raw).expanduser()
            if path.is_dir():
                files.extend(
                    child for child in path.rglob("*")
                    if child.is_file() and child.suffix.lower() in VIDEO_EXTENSIONS
                )
            elif path.is_file() and path.suffix.lower() in VIDEO_EXTENSIONS:
                files.append(path)
        return sorted(set(files), key=lambda item: str(item).lower())

    @staticmethod
    def _video_metadata(path: Path) -> dict[str, Any]:
        try:
            import cv2

            capture = cv2.VideoCapture(str(path))
            if not capture.isOpened():
                return {}
            fps = float(capture.get(cv2.CAP_PROP_FPS) or 0)
            frames = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            metadata = {
                "fps": fps or None,
                "frame_count": frames or None,
                "width": int(capture.get(cv2.CAP_PROP_FRAME_WIDTH) or 0) or None,
                "height": int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0) or None,
                "duration_sec": frames / fps if frames > 0 and fps > 0 else None,
            }
            capture.release()
            return metadata
        except Exception:
            return {}

    def preview_import(
        self,
        paths: list[str],
        paradigm: str,
        inspect_video: bool = True,
    ) -> dict[str, Any]:
        definition = get_paradigm_definition(paradigm)
        rows = []
        for path in self._expand_paths(paths):
            row = {
                "id": hashlib.sha1(str(path.resolve()).encode("utf-8")).hexdigest()[:12],
                "source_path": str(path.resolve()),
                "file_name": path.name,
                "subject_label": path.stem,
                "phase": definition["phases"][0],
                "recorded_date": None,
                "trial_index": None,
                "recognition_status": "needs_confirmation",
            }
            if inspect_video:
                row.update(self._video_metadata(path))
            rows.append(row)
        return {
            "rows": rows,
            "summary": {
                "video_count": len(rows),
                "subject_count": len({row["subject_label"] for row in rows}),
                "needs_confirmation": sum(
                    row["recognition_status"] == "needs_confirmation" for row in rows
                ),
            },
        }

    @staticmethod
    def _same_volume(source: Path, destination_dir: Path) -> bool:
        if os.name == "nt":
            return source.drive.lower() == destination_dir.drive.lower()
        try:
            return source.stat().st_dev == destination_dir.stat().st_dev
        except OSError:
            return False

    def _materialize(self, source: Path, destination: Path, strategy: str) -> tuple[str, str]:
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            return str(destination), "existing"
        if strategy == "reference":
            return str(source), "reference"
        use_hardlink = strategy == "hardlink" or (
            strategy == "auto" and self._same_volume(source, destination.parent)
        )
        if use_hardlink:
            try:
                os.link(source, destination)
                return str(destination), "hardlink"
            except OSError:
                if strategy == "hardlink":
                    raise
        shutil.copy2(source, destination)
        return str(destination), "copy"

    def confirm_import(
        self,
        experiment_id: int,
        project_id: int,
        paradigm: str,
        rows: list[WorkflowImportRow],
        strategy: str,
        materialize: bool,
    ) -> dict[str, Any]:
        manifest = self.load_manifest(experiment_id, project_id, paradigm)
        destination_dir = self._experiment_dir(experiment_id) / "videos"
        stored = []
        for row in rows:
            source = Path(row.source_path)
            if not source.is_file():
                raise ValueError(f"视频不存在: {source}")
            data = row.model_dump()
            if materialize:
                destination = destination_dir / f"{row.id}_{source.name}"
                stored_path, mode = self._materialize(source, destination, strategy)
            else:
                stored_path, mode = str(source), "reference"
            data.update({
                "recognition_status": "confirmed",
                "stored_path": stored_path,
                "storage_mode": mode,
            })
            stored.append(data)
        manifest["videos"] = stored
        manifest["state"] = "imported"
        manifest["audit_log"].append({
            "at": _now(),
            "action": "import_confirmed",
            "details": {"video_count": len(stored), "strategy": strategy},
        })
        return self.save_manifest(experiment_id, manifest)

    def register_preprocessed_asset(
        self,
        experiment_id: int,
        project_id: int,
        paradigm: str,
        *,
        output_id: int,
        source_path: str,
        stored_path: str,
        file_name: str,
        subject_label: str,
        mouse_id: int | None,
        phase: str,
        trial: str,
        role: str,
        is_virtual: bool,
        transformation: dict[str, Any],
        media_info: dict[str, Any],
        qc_status: str,
    ) -> dict[str, Any]:
        """把项目级预处理产物接入统一实验清单，避免用户重复导入。"""
        manifest = self.load_manifest(experiment_id, project_id, paradigm)
        video_id = f"preprocessed-{output_id}"
        row = {
            "id": video_id,
            "source_path": source_path,
            "file_name": file_name,
            "subject_label": subject_label,
            "mouse_id": mouse_id,
            "phase": phase or get_paradigm_definition(paradigm)["phases"][0],
            "recorded_date": None,
            "trial_index": int(trial) if str(trial).isdigit() else None,
            "trial_label": trial or None,
            "recognition_status": "confirmed",
            "fps": media_info.get("fps"),
            "frame_count": media_info.get("frame_count"),
            "width": media_info.get("width"),
            "height": media_info.get("height"),
            "duration_sec": media_info.get("duration_sec"),
            "stored_path": stored_path,
            "storage_mode": "virtual_roi" if is_virtual else "preprocessed",
            "preprocess_output_id": output_id,
            "transformation": transformation,
            "mask_path": transformation.get("mask_path"),
            "role": role,
            "qc_status": qc_status,
        }
        manifest["videos"] = [
            item for item in manifest["videos"] if item.get("id") != video_id
        ]
        manifest["videos"].append(row)
        manifest["state"] = "imported"
        manifest["audit_log"].append({
            "at": _now(),
            "action": "preprocessed_asset_assigned",
            "details": {
                "output_id": output_id,
                "mouse_id": mouse_id,
                "role": role,
                "is_virtual": is_virtual,
            },
        })
        return self.save_manifest(experiment_id, manifest)

    def unregister_preprocessed_asset(
        self,
        experiment_id: int,
        project_id: int,
        paradigm: str,
        output_id: int,
        mouse_id: int | None,
    ) -> dict[str, Any]:
        manifest = self.load_manifest(experiment_id, project_id, paradigm)
        video_id = f"preprocessed-{output_id}"
        manifest["videos"] = [
            item for item in manifest["videos"]
            if not (
                item.get("id") == video_id
                and item.get("mouse_id") == mouse_id
            )
        ]
        manifest["audit_log"].append({
            "at": _now(),
            "action": "preprocessed_asset_unassigned",
            "details": {"output_id": output_id, "mouse_id": mouse_id},
        })
        return self.save_manifest(experiment_id, manifest)

    def set_calibration(
        self,
        experiment_id: int,
        project_id: int,
        paradigm: str,
        scope: str,
        config: dict[str, Any],
        video_overrides: dict[str, dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        definition = get_paradigm_definition(paradigm)
        missing = [key for key in definition["required_calibration"] if key not in config]
        if missing:
            raise ValueError(f"标定缺少必填项: {', '.join(missing)}")
        if definition["calibration_scope"] == "subject" and scope == "experiment":
            raise ValueError(f"{paradigm} 需要逐受试者标定")
        manifest = self.load_manifest(experiment_id, project_id, paradigm)
        manifest["calibrations"][scope] = {
            "config": config,
            "video_overrides": video_overrides or {},
            "updated_at": _now(),
        }
        manifest["state"] = "calibrated"
        manifest["audit_log"].append({
            "at": _now(),
            "action": "calibration_saved",
            "details": {"scope": scope},
        })
        return self.save_manifest(experiment_id, manifest)

    @staticmethod
    def _tracking_frame(
        tracking_data: list[dict[str, Any]] | dict[str, list[dict[str, Any]]] | None,
        tracking_csv_path: str | None,
        tracking_csv_paths: dict[str, str] | None,
    ) -> pd.DataFrame | dict[str, pd.DataFrame]:
        if isinstance(tracking_data, list):
            return pd.DataFrame(tracking_data)
        if isinstance(tracking_data, dict):
            return {phase: pd.DataFrame(rows) for phase, rows in tracking_data.items()}
        if tracking_csv_paths:
            return {phase: pd.read_csv(path) for phase, path in tracking_csv_paths.items()}
        if tracking_csv_path:
            return pd.read_csv(tracking_csv_path)
        raise ValueError("缺少追踪数据")

    def analyze(
        self,
        experiment_id: int,
        project_id: int,
        paradigm: str,
        subject_label: str,
        mouse_id: int | None = None,
        *,
        tracking_data: list[dict[str, Any]] | dict[str, list[dict[str, Any]]] | None,
        tracking_csv_path: str | None,
        tracking_csv_paths: dict[str, str] | None,
        video_id: str | None,
        params: dict[str, Any],
        observation_unit_ids: list[int] | None = None,
        tracking_parameters: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        manifest = self.load_manifest(experiment_id, project_id, paradigm)
        definition = get_paradigm_definition(paradigm)
        scope = subject_label if definition["calibration_scope"] == "subject" else "experiment"
        calibration = manifest["calibrations"].get(scope)
        if calibration is None:
            raise ValueError(f"尚未保存标定: {scope}")
        config = dict(calibration["config"])
        if video_id and video_id in calibration.get("video_overrides", {}):
            config.update(calibration["video_overrides"][video_id])

        analyzer_params = {
            **definition["default_params"],
            **params,
            "name": subject_label,
            "roi_config": config,
            **config,
        }
        tracking = self._tracking_frame(tracking_data, tracking_csv_path, tracking_csv_paths)
        analyzer = ANALYZER_REGISTRY[paradigm]()
        observation_results: list[dict[str, Any]] = []
        if paradigm == "BARNES" and isinstance(tracking, dict):
            observation_contexts = params.get("observation_contexts") or {}
            analysis_errors: list[str] = []
            for observation_key, frame in tracking.items():
                context = {
                    "observation_key": str(observation_key),
                    **(observation_contexts.get(str(observation_key)) or {}),
                }
                observation_params = dict(analyzer_params)
                if context.get("fps"):
                    observation_params["fps"] = context["fps"]
                observation_result = analyzer.analyze(frame, observation_params)
                if observation_result.errors:
                    analysis_errors.extend(
                        f"{observation_key}: {error}"
                        for error in observation_result.errors
                    )
                    continue
                observation_results.append({
                    "context": _json_safe(context),
                    "indicators": _json_safe(observation_result.indicators),
                })
            result = AnalysisResult(
                mouse_id=subject_label,
                indicators={
                    **(
                        observation_results[0]["indicators"]
                        if observation_results else {}
                    ),
                    "observation_count": len(observation_results),
                },
                errors=analysis_errors,
            )
        else:
            result = analyzer.analyze(tracking, analyzer_params)
        if result.errors:
            return {
                "subject_label": subject_label,
                "indicators": result.indicators,
                "errors": result.errors,
            }

        qc_defaults = definition.get("tracking_qc_defaults") or {}
        effective_tracking_parameters = {
            **(definition.get("tracking_defaults") or {}),
            **(tracking_parameters or {}),
        }
        fps = float(params.get("fps") or 0)
        if fps <= 0:
            if isinstance(tracking, dict):
                phase_frames = next(iter(tracking.values()), pd.DataFrame())
                phase_minutes = float(
                    params.get("phase_min")
                    or float(params.get("total_min") or 0) / max(len(tracking), 1)
                )
                fps = (
                    max(len(phase_frames) - 1, 1) / (phase_minutes * 60)
                    if phase_minutes > 0
                    else 30.0
                )
            else:
                total_minutes = float(params.get("total_min") or 0)
                fps = (
                    max(len(tracking) - 1, 1) / (total_minutes * 60)
                    if total_minutes > 0
                    else 30.0
                )
        tracking_qc = evaluate_tracking_quality(
            tracking,
            fps=fps,
            pixel2cm=config.get("pixel2cm"),
            min_jump_distance_cm=effective_tracking_parameters.get(
                "min_jump_distance_cm",
                qc_defaults.get("min_jump_distance_cm"),
            ),
            max_speed_cm_s=effective_tracking_parameters.get(
                "max_speed_cm_s",
                qc_defaults.get("max_speed_cm_s"),
            ),
        )

        analysis_id = uuid.uuid4().hex[:16]
        safe_indicators = _json_safe(result.indicators)
        tracking_dir = self.store.ensure_dir(
            f"experiments/{experiment_id}/tracking/review"
        )
        tracking_artifacts: dict[str, str] = {}
        if isinstance(tracking, dict):
            for phase, frame in tracking.items():
                path = tracking_dir / f"{analysis_id}_{phase}.csv"
                frame.to_csv(path, index=False)
                tracking_artifacts[str(phase)] = str(path)
        else:
            path = tracking_dir / f"{analysis_id}.csv"
            tracking.to_csv(path, index=False)
            tracking_artifacts["test"] = str(path)
        for older in manifest.get("analyses", []):
            if (
                older.get("subject_label") == subject_label
                and older.get("review_status") != "rejected"
            ):
                older["review_status"] = "superseded"
                older["superseded_by"] = analysis_id
                for event in manifest.get("review_events", []):
                    if (
                        event.get("analysis_id") == older.get("id")
                        and event.get("status") in {"pending", "flagged", "informational"}
                    ):
                        event["status"] = "superseded"
                        event["nonblocking"] = True

        record = {
            "id": analysis_id,
            "subject_label": subject_label,
            "mouse_id": mouse_id,
            "video_id": video_id,
            "observation_unit_ids": observation_unit_ids or [],
            "tracking_artifacts": tracking_artifacts,
            "tracking_contexts": _json_safe(
                params.get("observation_contexts") or {}
            ),
            "run_provenance": _json_safe(params.get("run_provenance") or {}),
            "tracking_parameters": _json_safe(effective_tracking_parameters),
            "analysis_parameters": _json_safe(params),
            "tracking_qc": _json_safe(tracking_qc),
            "indicators": safe_indicators,
            "observation_results": observation_results,
            "errors": [],
            "review_status": "available",
            "created_at": _now(),
        }
        manifest["analyses"].append(record)

        new_reviews = [{
            "id": f"{analysis_id}:trajectory_qc",
            "analysis_id": analysis_id,
            "subject_label": subject_label,
            "type": "trajectory_quality",
            "field": "trajectory",
            "value": {"status": "preview_available"},
            "status": "informational",
            "nonblocking": True,
            "created_at": _now(),
        }]
        if int(tracking_qc.get("jump_count") or 0) > 0:
            new_reviews.append({
                "id": f"{analysis_id}:tracking_jump",
                "analysis_id": analysis_id,
                "subject_label": subject_label,
                "type": "tracking_jump",
                "field": "tracking_jump",
                "value": _json_safe(tracking_qc),
                "status": "flagged",
                "nonblocking": True,
                "created_at": _now(),
            })
        gap_phases = [
            phase for phase in tracking_qc.get("phases", [])
            if (
                float(phase.get("missing_fraction") or 0) > 0.05
                or int(phase.get("max_gap_frames") or 0)
                > round(float(tracking_qc.get("parameters", {}).get("fps") or 30))
            )
        ]
        if gap_phases:
            new_reviews.append({
                "id": f"{analysis_id}:tracking_gap",
                "analysis_id": analysis_id,
                "subject_label": subject_label,
                "type": "tracking_gap",
                "field": "tracking_gap",
                "value": {
                    "missing_fraction": tracking_qc.get("missing_fraction", 0),
                    "phases": _json_safe(gap_phases),
                },
                "status": "flagged",
                "nonblocking": True,
                "created_at": _now(),
            })
        for metric, value in safe_indicators.items():
            if metric.startswith("qc_") and value is True:
                new_reviews.append({
                    "id": f"{analysis_id}:{metric}",
                    "analysis_id": analysis_id,
                    "subject_label": subject_label,
                    "type": "quality_control",
                    "field": metric,
                    "value": value,
                    "status": "flagged",
                    "nonblocking": True,
                    "created_at": _now(),
                })
        for index, event in enumerate(safe_indicators.get("events", [])):
            if isinstance(event, dict) and event.get("review_required"):
                new_reviews.append({
                    "id": f"{analysis_id}:event:{index}",
                    "analysis_id": analysis_id,
                    "subject_label": subject_label,
                    "type": event.get("type", "behavior_event"),
                    "field": "events",
                    "value": event,
                    "status": "flagged",
                    "nonblocking": True,
                    "created_at": _now(),
                })
        manifest["review_events"].extend(new_reviews)
        manifest["state"] = "completed"
        manifest["audit_log"].append({
            "at": _now(),
            "action": "analysis_completed",
            "details": {"analysis_id": analysis_id, "subject_label": subject_label},
        })
        self.save_manifest(experiment_id, manifest)

        self._write_indicator_table(experiment_id, manifest)
        return record

    def resolve_review(
        self,
        experiment_id: int,
        project_id: int,
        paradigm: str,
        event_id: str,
        action: str,
        corrected_value: Any = None,
        note: str = "",
    ) -> dict[str, Any]:
        manifest = self.load_manifest(experiment_id, project_id, paradigm)
        event = next(
            (item for item in manifest["review_events"] if item["id"] == event_id),
            None,
        )
        if event is None:
            raise KeyError(event_id)
        analysis = next(
            (
                item for item in manifest.get("analyses", [])
                if item.get("id") == event.get("analysis_id")
            ),
            None,
        )
        if analysis is None:
            raise KeyError(str(event.get("analysis_id")))
        event.update({
            "status": "resolved",
            "resolution": {
                "action": action,
                "corrected_value": _json_safe(corrected_value),
                "note": note,
                "resolved_at": _now(),
            },
        })
        analysis_id = analysis["id"]
        if action == "reject":
            analysis["review_status"] = "rejected"
            analysis["reviewed_at"] = _now()
            for related in manifest.get("review_events", []):
                if (
                    related.get("analysis_id") == analysis_id
                    and related.get("status") == "pending"
                ):
                    related.update({
                        "status": "resolved",
                        "resolution": {
                            "action": "reject",
                            "note": note,
                            "resolved_at": _now(),
                        },
                    })
        current_pending = [
            item for item in manifest.get("review_events", [])
            if item.get("analysis_id") == analysis_id
            and item.get("status") == "pending"
        ]
        if not current_pending and analysis.get("review_status") != "rejected":
            analysis["review_status"] = "accepted"
            analysis["reviewed_at"] = _now()
            for older in manifest.get("analyses", []):
                if (
                    older.get("id") != analysis_id
                    and older.get("subject_label") == analysis.get("subject_label")
                    and older.get("review_status") != "rejected"
                ):
                    older["review_status"] = "superseded"
                    older["superseded_by"] = analysis_id
                    for related in manifest.get("review_events", []):
                        if (
                            related.get("analysis_id") == older.get("id")
                            and related.get("status") == "pending"
                        ):
                            related.update({
                                "status": "resolved",
                                "resolution": {
                                    "action": "superseded",
                                    "note": f"由分析版本 {analysis_id} 取代",
                                    "resolved_at": _now(),
                                },
                            })
        pending = [
            item for item in manifest["review_events"]
            if item.get("status") == "pending"
        ]
        manifest["state"] = "review_pending" if pending else "completed"
        manifest["audit_log"].append({
            "at": _now(),
            "action": "review_resolved",
            "details": {"event_id": event_id, "resolution": action},
        })
        self.save_manifest(experiment_id, manifest)
        self._write_indicator_table(experiment_id, manifest)
        return {"event": event, "state": manifest["state"]}
