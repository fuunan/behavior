"""Barnes 导入、标定、分析和复核的本地项目服务。"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
from typing import Any

import pandas as pd

from backend.app.analysis.barnes import BarnesAnalyzer
from backend.app.analysis.tracking_qc import evaluate_tracking_quality
from backend.app.paradigms import get_paradigm_definition
from backend.app.schemas.barnes import (
    BarnesCalibrationRequest,
    BarnesReviewResolveRequest,
    BarnesVideoRow,
)
from backend.app.storage.local import LocalFileStore


VIDEO_EXTENSIONS = {".avi", ".mp4", ".mov", ".mkv", ".wmv", ".m4v"}
DATE_PATTERN = re.compile(r"(?P<date>20\d{2}[-_]\d{2}[-_]\d{2})")
TRIAL_PATTERN = re.compile(r"(?:trie|trial)[-_]?(?P<trial>\d+)", re.IGNORECASE)
PROBE_PATTERN = re.compile(r"(?:test\s*5d|probe|探(?:索|测))", re.IGNORECASE)


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


class BarnesService:
    manifest_version = 1

    def __init__(self, store: LocalFileStore):
        self.store = store

    def _experiment_dir(self, experiment_id: int) -> Path:
        return self.store.ensure_dir(f"experiments/{experiment_id}")

    def _manifest_path(self, experiment_id: int) -> Path:
        return self._experiment_dir(experiment_id) / "barnes_manifest.json"

    def _empty_manifest(self, experiment_id: int, project_id: int = 0) -> dict[str, Any]:
        return {
            "schema_version": self.manifest_version,
            "experiment_id": experiment_id,
            "project_id": project_id,
            "paradigm": "BARNES",
            "state": "created",
            "videos": [],
            "calibrations": {},
            "analyses": [],
            "review_events": [],
            "audit_log": [],
            "updated_at": _now(),
        }

    def load_manifest(self, experiment_id: int, project_id: int = 0) -> dict[str, Any]:
        path = self._manifest_path(experiment_id)
        if not path.exists():
            return self._empty_manifest(experiment_id, project_id)
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)

    def save_manifest(self, experiment_id: int, manifest: dict[str, Any]) -> dict[str, Any]:
        path = self._manifest_path(experiment_id)
        manifest["updated_at"] = _now()
        temporary = path.with_suffix(".json.tmp")
        with temporary.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(manifest, handle, ensure_ascii=False, indent=2)
        os.replace(temporary, path)
        return manifest

    def enable_nonblocking_results(
        self, experiment_id: int, project_id: int = 0
    ) -> dict[str, Any]:
        """Make legacy Barnes analyses usable without a confirmation gate."""
        manifest = self.load_manifest(experiment_id, project_id)
        changed = False
        latest_by_key: dict[tuple[str, str], dict[str, Any]] = {}
        for analysis in manifest.get("analyses", []):
            if analysis.get("review_status") in {"rejected", "superseded"}:
                continue
            key = (
                str(analysis.get("mouse_label") or ""),
                str(analysis.get("video_id") or ""),
            )
            latest_by_key[key] = analysis
        current_ids = {str(item.get("id")) for item in latest_by_key.values()}
        for analysis in manifest.get("analyses", []):
            if analysis.get("review_status") == "rejected":
                continue
            next_status = (
                "available"
                if str(analysis.get("id")) in current_ids
                else "superseded"
            )
            if analysis.get("review_status") != next_status:
                analysis["review_status"] = next_status
                changed = True
        for event in manifest.get("review_events", []):
            if event.get("status") == "pending":
                event["status"] = (
                    "informational"
                    if event.get("type") == "trajectory_quality"
                    else "flagged"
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
        return manifest

    @staticmethod
    def _expand_paths(paths: list[str]) -> list[Path]:
        videos: list[Path] = []
        for raw_path in paths:
            path = Path(raw_path).expanduser()
            if path.is_dir():
                videos.extend(
                    child for child in path.rglob("*")
                    if child.is_file() and child.suffix.lower() in VIDEO_EXTENSIONS
                )
            elif path.is_file() and path.suffix.lower() in VIDEO_EXTENSIONS:
                videos.append(path)
        return sorted(set(videos), key=lambda item: str(item).lower())

    @staticmethod
    def _video_metadata(path: Path) -> dict[str, Any]:
        try:
            import cv2
            capture = cv2.VideoCapture(str(path))
            if not capture.isOpened():
                return {}
            fps = float(capture.get(cv2.CAP_PROP_FPS) or 0)
            frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
            height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
            capture.release()
            return {
                "fps": fps or None,
                "frame_count": frame_count or None,
                "width": width or None,
                "height": height or None,
                "duration_sec": frame_count / fps if fps > 0 and frame_count > 0 else None,
            }
        except Exception:
            return {}

    def preview_import(self, paths: list[str], inspect_video: bool = True) -> dict[str, Any]:
        videos = self._expand_paths(paths)
        provisional: list[dict[str, Any]] = []
        dates: set[str] = set()

        for path in videos:
            stem = path.stem
            date_match = DATE_PATTERN.search(stem)
            recorded_date = date_match.group("date").replace("_", "-") if date_match else None
            if recorded_date:
                dates.add(recorded_date)
            trial_match = TRIAL_PATTERN.search(stem)
            is_probe = bool(PROBE_PATTERN.search(stem))
            absolute_trial = int(trial_match.group("trial")) if trial_match else None
            parent_mouse = path.parent.name.strip() or "未识别小鼠"
            mouse_in_name = parent_mouse.lower() in stem.lower()
            provisional.append({
                "id": hashlib.sha1(str(path.resolve()).encode("utf-8")).hexdigest()[:12],
                "source_path": str(path.resolve()),
                "file_name": path.name,
                "mouse_label": parent_mouse,
                "recorded_date": recorded_date,
                "phase": "probe" if is_probe else "training",
                "absolute_trial": absolute_trial,
                "recognition_status": (
                    "recognized" if mouse_in_name or is_probe else "needs_confirmation"
                ),
                **(self._video_metadata(path) if inspect_video else {}),
            })

        ordered_dates = {date: index + 1 for index, date in enumerate(sorted(dates))}
        trials_by_day: dict[tuple[str, str], int] = defaultdict(int)
        rows: list[dict[str, Any]] = []
        for item in sorted(
            provisional,
            key=lambda row: (row["recorded_date"] or "9999", row["absolute_trial"] or 9999, row["file_name"]),
        ):
            phase = item.pop("phase")
            absolute_trial = item.pop("absolute_trial")
            recorded_date = item["recorded_date"]
            mouse_label = item["mouse_label"]
            if phase == "probe":
                day_index = ordered_dates.get(recorded_date, max(ordered_dates.values(), default=4) + 1)
                trial_in_day = None
            else:
                day_index = ordered_dates.get(recorded_date, 1)
                key = (mouse_label, recorded_date or "")
                trials_by_day[key] += 1
                trial_in_day = trials_by_day[key]
            rows.append({
                **item,
                "phase": phase,
                "day_index": day_index,
                "trial_index": absolute_trial,
                "trial_in_day": trial_in_day,
            })

        return {
            "rows": rows,
            "summary": {
                "video_count": len(rows),
                "mouse_count": len({row["mouse_label"] for row in rows}),
                "training_count": sum(row["phase"] == "training" for row in rows),
                "probe_count": sum(row["phase"] == "probe" for row in rows),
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
        rows: list[BarnesVideoRow],
        ingestion_strategy: str,
        materialize: bool,
    ) -> dict[str, Any]:
        manifest = self.load_manifest(experiment_id, project_id)
        destination_dir = self._experiment_dir(experiment_id) / "videos"
        stored_rows: list[dict[str, Any]] = []

        for row in rows:
            data = row.model_dump()
            source = Path(row.source_path)
            if not source.is_file():
                raise ValueError(f"视频不存在: {source}")
            data["recognition_status"] = "confirmed"
            if materialize:
                destination = destination_dir / f"{row.id}_{source.name}"
                stored_path, mode = self._materialize(source, destination, ingestion_strategy)
            else:
                stored_path, mode = str(source), "reference"
            data["stored_path"] = stored_path
            data["storage_mode"] = mode
            stored_rows.append(data)

        manifest["project_id"] = project_id
        manifest["videos"] = stored_rows
        manifest["audit_log"].append({
            "at": _now(),
            "action": "import_confirmed",
            "details": {
                "video_count": len(stored_rows),
                "ingestion_strategy": ingestion_strategy,
                "storage_modes": sorted({row["storage_mode"] for row in stored_rows}),
            },
        })
        return self.save_manifest(experiment_id, manifest)

    def set_calibration(
        self,
        experiment_id: int,
        mouse_label: str,
        request: BarnesCalibrationRequest,
    ) -> dict[str, Any]:
        hole_numbers = {hole.number for hole in request.holes}
        if request.target_hole not in hole_numbers:
            raise ValueError(f"目标洞 {request.target_hole} 不在洞位列表中")
        manifest = self.load_manifest(experiment_id)
        calibration = request.model_dump()
        manifest["calibrations"][mouse_label] = calibration
        manifest["audit_log"].append({
            "at": _now(),
            "action": "calibration_updated",
            "details": {"mouse_label": mouse_label, "target_hole": request.target_hole},
        })
        self.save_manifest(experiment_id, manifest)
        return calibration

    def analyze(
        self,
        experiment_id: int,
        mouse_label: str,
        tracking_df: pd.DataFrame,
        video_id: str | None,
        extra_params: dict[str, Any],
        mouse_id: int | None = None,
        observation_unit_ids: list[int] | None = None,
    ) -> dict[str, Any]:
        manifest = self.load_manifest(experiment_id)
        calibration = manifest["calibrations"].get(mouse_label)
        if calibration is None:
            raise ValueError(f"小鼠 {mouse_label} 尚未设置 Barnes 标定")

        params = {
            **calibration,
            "name": mouse_label,
            "roi_config": {
                "holes": calibration["holes"],
                "arena": calibration.get("arena", {}),
                "pixel2cm": calibration.get("pixel2cm", 1.0),
                "target_hole": calibration["target_hole"],
            },
        }
        if video_id:
            params.update(calibration.get("video_overrides", {}).get(video_id, {}))
        params.update(extra_params)
        result = BarnesAnalyzer().analyze(tracking_df, params)
        if result.errors:
            return {"mouse_id": result.mouse_id, "indicators": {}, "errors": result.errors}
        definition = get_paradigm_definition("BARNES")
        qc_defaults = definition.get("tracking_qc_defaults") or {}
        tracking_qc = evaluate_tracking_quality(
            tracking_df,
            fps=params.get("fps"),
            pixel2cm=calibration.get("pixel2cm"),
            min_jump_distance_cm=extra_params.get(
                "min_jump_distance_cm",
                qc_defaults.get("min_jump_distance_cm"),
            ),
            max_speed_cm_s=extra_params.get(
                "max_speed_cm_s",
                qc_defaults.get("max_speed_cm_s"),
            ),
        )

        analysis_id = hashlib.sha1(
            f"{experiment_id}:{mouse_label}:{video_id or 'track'}:{_now()}".encode("utf-8")
        ).hexdigest()[:12]
        tracking_dir = self.store.ensure_dir(
            f"experiments/{experiment_id}/tracking/review"
        )
        tracking_path = tracking_dir / f"{analysis_id}.csv"
        tracking_df.to_csv(tracking_path, index=False)
        analysis = {
            "id": analysis_id,
            "mouse_label": mouse_label,
            "mouse_id": mouse_id,
            "video_id": video_id,
            "observation_unit_ids": observation_unit_ids or [],
            "tracking_artifacts": {"test": str(tracking_path)},
            "tracking_qc": tracking_qc,
            "indicators": result.indicators,
            "errors": [],
            "review_status": "available",
            "created_at": _now(),
        }
        for older in manifest["analyses"]:
            if (
                older["mouse_label"] == mouse_label
                and older.get("video_id") == video_id
                and older.get("review_status") != "rejected"
            ):
                older["review_status"] = "superseded"
                older["superseded_by"] = analysis_id
                for event in manifest.get("review_events", []):
                    if event.get("analysis_id") == older.get("id"):
                        event["status"] = "superseded"
                        event["nonblocking"] = True
        manifest["analyses"].append(analysis)

        manifest["review_events"].append({
            "id": f"trajectory-{analysis_id}",
            "analysis_id": analysis_id,
            "mouse_label": mouse_label,
            "video_id": video_id,
            "type": "trajectory_quality",
            "status": "informational",
            "nonblocking": True,
            "confidence": 1.0,
            "note": "",
        })
        if int(tracking_qc.get("jump_count") or 0) > 0:
            manifest["review_events"].append({
                "id": f"tracking-jump-{analysis_id}",
                "analysis_id": analysis_id,
                "mouse_label": mouse_label,
                "video_id": video_id,
                "type": "tracking_jump",
                "status": "flagged",
                "nonblocking": True,
                "value": tracking_qc,
                "confidence": 0.0,
                "note": "",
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
            manifest["review_events"].append({
                "id": f"tracking-gap-{analysis_id}",
                "analysis_id": analysis_id,
                "mouse_label": mouse_label,
                "video_id": video_id,
                "type": "tracking_gap",
                "status": "flagged",
                "nonblocking": True,
                "value": {
                    "missing_fraction": tracking_qc.get("missing_fraction", 0),
                    "phases": gap_phases,
                },
                "confidence": 0.0,
                "note": "",
            })

        if result.indicators.get("review_required"):
            event_id = f"escape-{analysis_id}"
            escape_event = next(
                event for event in result.indicators.get("events", [])
                if event.get("type") == "escape"
            )
            manifest["review_events"].append({
                "id": event_id,
                "analysis_id": analysis_id,
                "mouse_label": mouse_label,
                "video_id": video_id,
                "type": "escape",
                "status": "flagged",
                "nonblocking": True,
                "auto_time_sec": escape_event["time_sec"],
                "confidence": escape_event["confidence"],
                "corrected_time_sec": None,
                "note": "",
            })
        manifest["audit_log"].append({
            "at": _now(),
            "action": "analysis_completed",
            "details": {"analysis_id": analysis_id, "mouse_label": mouse_label, "video_id": video_id},
        })
        manifest["state"] = "completed"
        self.save_manifest(experiment_id, manifest)
        return analysis

    def resolve_review(
        self,
        experiment_id: int,
        event_id: str,
        request: BarnesReviewResolveRequest,
    ) -> dict[str, Any]:
        manifest = self.load_manifest(experiment_id)
        event = next((item for item in manifest["review_events"] if item["id"] == event_id), None)
        if event is None:
            raise KeyError(event_id)
        analysis = next(
            (item for item in manifest["analyses"] if item["id"] == event["analysis_id"]),
            None,
        )
        if analysis is None:
            raise KeyError(event["analysis_id"])

        if event["type"] == "trajectory_quality":
            analysis["indicators"]["trajectory_qc"] = "accepted"
        elif event["type"] in {"tracking_jump", "tracking_gap"}:
            analysis["tracking_qc"]["review_status"] = "accepted"
        elif request.action == "not_escaped":
            analysis["indicators"]["escaped"] = False
            analysis["indicators"]["censored"] = True
            analysis["indicators"]["escape_latency_sec"] = analysis["indicators"]["max_duration_sec"]
        else:
            corrected = (
                request.corrected_time_sec
                if request.corrected_time_sec is not None
                else event["auto_time_sec"]
            )
            corrected = min(corrected, analysis["indicators"]["max_duration_sec"])
            analysis["indicators"]["escaped"] = True
            analysis["indicators"]["censored"] = False
            analysis["indicators"]["escape_latency_sec"] = corrected
            path = analysis["indicators"].get("path_length_cm", 0.0)
            analysis["indicators"]["average_speed_cm_s"] = path / max(corrected, 1e-6)

        if event["type"] == "escape":
            analysis["indicators"]["review_required"] = False
        event.update({
            "status": "resolved",
            "action": request.action,
            "corrected_time_sec": request.corrected_time_sec,
            "note": request.note,
            "resolved_at": _now(),
        })
        pending = [
            item for item in manifest.get("review_events", [])
            if item.get("analysis_id") == analysis.get("id")
            and item.get("status") == "pending"
        ]
        if not pending:
            analysis["review_status"] = "accepted"
            analysis["reviewed_at"] = _now()
        manifest["audit_log"].append({
            "at": _now(),
            "action": "review_resolved",
            "details": {"event_id": event_id, "action": request.action},
        })
        self.save_manifest(experiment_id, manifest)
        return event
