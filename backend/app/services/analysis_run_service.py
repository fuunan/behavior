"""统一分析运行协调服务。

API、后台任务和 Agent/MCP 只负责适配输入输出；正式视频解析、自动追踪、
工作流分析及可用结果同步由本模块提供稳定的应用边界。
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import uuid
from pathlib import Path
from typing import Any, Callable

import pandas as pd
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.config import get_settings
from backend.app.models.artifact import Artifact, ArtifactBinding
from backend.app.models.experiment import (
    AnalysisResult as DatabaseAnalysisResult,
    Experiment,
    ExperimentMouse,
    ObservationUnit,
)
from backend.app.models.mouse import Mouse
from backend.app.paradigms import get_paradigm_definition
from backend.app.pipeline.tracker import (
    TRACKER_ALGORITHM_VERSION,
    TrackingCanceled,
    track_one_mouse,
)
from backend.app.services.media_resolution_service import AssignedMediaResolver
from backend.app.services.artifact_registry_service import ArtifactRegistryService
from backend.app.services.workflow_service import WorkflowService
from backend.app.storage.local import LocalFileStore


ProgressCallback = Callable[[float], None]
CancelCheck = Callable[[], bool]


class AnalysisRunCoordinator:
    """跨 REST、后台任务和 Agent/MCP 共用的分析应用服务。"""

    def __init__(
        self,
        db: AsyncSession,
        workflow: WorkflowService | None = None,
    ) -> None:
        self.db = db
        settings = get_settings()
        self.store = LocalFileStore(settings.file_storage_root)
        self.workflow = workflow or WorkflowService(self.store)
        self.media_resolver = AssignedMediaResolver(
            db,
            self.store,
            settings.raw_library_root,
        )
        self._pending_workflow_snapshot: dict[str, object] | None = None
        self._pending_automatic_tracking: list[dict[str, object]] = []
        self._pending_calibration_mask_snapshot: dict[str, object] | None = None

    async def resolve_experiment_mouse(
        self,
        experiment: Experiment,
        mouse_id: int | None,
        subject_label: str,
    ) -> Mouse | None:
        query = (
            select(Mouse)
            .join(ExperimentMouse, ExperimentMouse.mouse_id == Mouse.id)
            .where(ExperimentMouse.experiment_id == experiment.id)
        )
        if mouse_id is not None:
            query = query.where(Mouse.id == mouse_id)
        else:
            query = query.where(Mouse.mouse_id == subject_label)
        return (await self.db.execute(query)).scalar_one_or_none()

    async def persist_available_analysis(
        self,
        experiment: Experiment,
        analysis: dict,
        *,
        require_record: bool = False,
    ) -> bool:
        """把可用工作流版本幂等同步到正式统计结果表。"""
        if analysis.get("review_status") not in {"available", "accepted"}:
            return False
        mouse_id = analysis.get("mouse_id")
        if mouse_id is None:
            return False
        experiment_record = (
            await self.db.execute(
                select(ExperimentMouse).where(
                    ExperimentMouse.experiment_id == experiment.id,
                    ExperimentMouse.mouse_id == int(mouse_id),
                )
            )
        ).scalar_one_or_none()
        if experiment_record is None:
            if require_record:
                label = "Barnes " if experiment.paradigm == "BARNES" else ""
                raise ValueError(
                    f"可用 {label}分析找不到对应的逐鼠实验记录"
                )
            # 旧调参项目可能只有工作流清单，没有正式逐鼠实验记录。
            return False
        existing = list(
            (
                await self.db.execute(
                    select(DatabaseAnalysisResult).where(
                        DatabaseAnalysisResult.experiment_record_id
                        == experiment_record.id
                    )
                )
            ).scalars().all()
        )
        workflow_analysis_id = str(analysis["id"])
        observation_results = list(analysis.get("observation_results") or [])
        created_results: list[DatabaseAnalysisResult] = []
        if observation_results:
            added = False
            for observation in observation_results:
                context = observation.get("context") or {}
                unit_id = context.get("observation_unit_id")
                unit_ids = [int(unit_id)] if unit_id is not None else []
                observation_key = str(context.get("observation_key") or "")
                if any(
                    str(
                        (item.indicators or {}).get("__workflow_analysis_id")
                        or ""
                    )
                    == workflow_analysis_id
                    and str(
                        (item.indicators or {}).get("__observation_key") or ""
                    )
                    == observation_key
                    for item in existing
                ):
                    continue
                prior_revisions = [
                    int(item.analysis_revision or 0)
                    for item in existing
                    if unit_id is not None
                    and int(unit_id)
                    in [
                        int(value)
                        for value in (item.observation_unit_ids or [])
                    ]
                ]
                database_result = DatabaseAnalysisResult(
                    experiment_id=experiment.id,
                    mouse_id=int(mouse_id),
                    experiment_record_id=experiment_record.id,
                    paradigm=experiment.paradigm,
                    observation_unit_ids=unit_ids,
                    analysis_revision=max(prior_revisions, default=0) + 1,
                    indicators={
                        "__workflow_analysis_id": workflow_analysis_id,
                        "__workflow_video_id": observation_key,
                        "__observation_key": observation_key,
                        "__slot_key": context.get("slot_key"),
                        "__session_number": context.get("session_number"),
                        "__trial_number": context.get("trial_number"),
                        **(observation.get("indicators") or {}),
                    },
                )
                self.db.add(database_result)
                created_results.append(database_result)
                added = True
            if not added:
                return False
        else:
            if any(
                str(
                    (item.indicators or {}).get("__workflow_analysis_id") or ""
                )
                == workflow_analysis_id
                for item in existing
            ):
                return False
            revision = max(
                (int(item.analysis_revision or 0) for item in existing),
                default=0,
            ) + 1
            database_result = DatabaseAnalysisResult(
                experiment_id=experiment.id,
                mouse_id=int(mouse_id),
                experiment_record_id=experiment_record.id,
                paradigm=experiment.paradigm,
                observation_unit_ids=analysis.get(
                    "observation_unit_ids"
                )
                or [],
                analysis_revision=revision,
                indicators={
                    "__workflow_analysis_id": workflow_analysis_id,
                    "__workflow_video_id": analysis.get("video_id"),
                    **(analysis.get("indicators") or {}),
                },
            )
            self.db.add(database_result)
            created_results.append(database_result)
        experiment_record.status = "analyzed"
        await self.db.flush()
        try:
            await self._shadow_available_analysis(
                experiment,
                experiment_record,
                analysis,
                created_results,
            )
        except Exception:
            self._restore_pending_workflow(analysis)
            raise
        self._pending_workflow_snapshot = None
        self._pending_automatic_tracking = []
        self._pending_calibration_mask_snapshot = None
        return True

    async def _shadow_available_analysis(
        self,
        experiment: Experiment,
        experiment_record: ExperimentMouse,
        analysis: dict,
        results: list[DatabaseAnalysisResult],
    ) -> None:
        """Snapshot immutable analysis files after their formal rows exist."""
        analysis_id = str(analysis.get("id") or "")
        if (
            not analysis_id
            or not results
            or not (analysis.get("tracking_artifacts") or {})
        ):
            return

        experiment_root = (
            self.store.root / "experiments" / str(experiment.id)
        ).resolve()
        tracking_root = (experiment_root / "tracking" / "review").resolve()

        def managed_source(raw: object, expected_parent: Path) -> Path | None:
            if raw in (None, ""):
                return None
            path = Path(str(raw)).resolve()
            if not path.is_relative_to(experiment_root):
                # A legacy/injected workflow store is an external carrier for
                # this coordinator.  Never read or claim it as managed.
                return None
            if (
                not path.is_file()
                or path.parent != expected_parent
            ):
                raise ValueError("invalid_analysis_artifact_source")
            return path

        tracking_contexts = analysis.get("tracking_contexts") or {}
        sources: list[dict[str, object]] = []
        seen_paths: set[Path] = set()
        tracking_items = sorted(
            (analysis.get("tracking_artifacts") or {}).items()
        )
        for index, (artifact_key, raw_path) in enumerate(tracking_items, start=1):
            path = managed_source(raw_path, tracking_root)
            if path is None or path in seen_paths:
                continue
            seen_paths.add(path)
            context = tracking_contexts.get(str(artifact_key)) or {}
            observation_id = context.get("observation_unit_id")
            observation_ids = (
                {int(observation_id)} if observation_id is not None else set()
            )
            if not observation_ids and len(tracking_items) == 1:
                observation_ids = {
                    int(item) for item in (
                        analysis.get("observation_unit_ids") or []
                    )
                }
            sources.append({
                "path": path,
                "name": f"tracking-{index:03d}.csv",
                "artifact_type": "tracking_csv",
                "schema_name": "behaviorapp.tracking-table",
                "artifact_key": str(artifact_key),
                "observation_ids": observation_ids,
            })

        for index, automatic_source in enumerate(
            self._pending_automatic_tracking, start=1
        ):
            path = managed_source(
                automatic_source.get("path"),
                (experiment_root / "tracking").resolve(),
            )
            if path is None or path in seen_paths:
                continue
            seen_paths.add(path)
            sources.append({
                "path": path,
                "name": f"automatic-tracking-{index:03d}.csv",
                "artifact_type": "automatic_tracking_csv",
                "schema_name": "behaviorapp.tracking-table",
                "artifact_key": automatic_source.get("artifact_key") or "",
                "observation_ids": {
                    int(automatic_source["observation_unit_id"])
                },
            })

        # Auxiliary snapshots are meaningful only when this analysis has a
        # managed tracking source in the same configured store.
        if not sources:
            return

        run_provenance = analysis.get("run_provenance") or {}
        automatic_tracking = run_provenance.get("tracking_execution") in {
            "full_rerun", "cache_reuse",
        }
        raw_mask_path = (
            experiment_root / "tracking" / "calibration_tracking_mask.png"
        )
        mask_path = (
            managed_source(
                raw_mask_path,
                (experiment_root / "tracking").resolve(),
            )
            if automatic_tracking and raw_mask_path.is_file()
            else None
        )
        if mask_path is not None:
            sources.append({
                "path": mask_path,
                "name": "calibration-mask.png",
                "artifact_type": "calibration_mask_snapshot",
                "schema_name": "behaviorapp.calibration-mask",
                "artifact_key": "calibration_mask",
                "observation_ids": {
                    int(item) for result in results
                    for item in (result.observation_unit_ids or [])
                },
            })
        raw_indicator_path = experiment_root / "analyzed" / "indicator.csv"
        indicator_path = (
            managed_source(
                raw_indicator_path,
                (experiment_root / "analyzed").resolve(),
            )
            if raw_indicator_path.is_file()
            else None
        )
        if indicator_path is not None:
            sources.append({
                "path": indicator_path,
                "name": "indicator.csv",
                "artifact_type": "indicator_table",
                "schema_name": "behaviorapp.indicator-table",
                "artifact_key": "indicator",
                "observation_ids": {
                    int(item) for result in results
                    for item in (result.observation_unit_ids or [])
                },
            })
        if not sources:
            return

        all_observation_ids = {
            int(item) for source in sources
            for item in source["observation_ids"]
        }
        observations: dict[int, ObservationUnit] = {}
        if all_observation_ids:
            observation_rows = await self.db.execute(
                select(ObservationUnit).where(
                    ObservationUnit.id.in_(all_observation_ids),
                    ObservationUnit.experiment_record_id == experiment_record.id,
                )
            )
            observations = {
                item.id: item for item in observation_rows.scalars().all()
            }
            if set(observations) != all_observation_ids:
                raise ValueError("invalid_analysis_observation_binding")

        preprocess_ids = {
            int(item.preprocess_output_id)
            for item in observations.values()
            if automatic_tracking and item.preprocess_output_id is not None
        }
        parent_by_preprocess: dict[int, set[int]] = {}
        if preprocess_ids:
            parent_rows = await self.db.execute(
                select(
                    ArtifactBinding.preprocess_output_id,
                    ArtifactBinding.artifact_id,
                )
                .join(Artifact, Artifact.id == ArtifactBinding.artifact_id)
                .where(
                    ArtifactBinding.preprocess_output_id.in_(preprocess_ids),
                    Artifact.status == "ready",
                )
            )
            for preprocess_id, artifact_id in parent_rows.all():
                parent_by_preprocess.setdefault(int(preprocess_id), set()).add(
                    int(artifact_id)
                )

        artifact_prefix = f"analysis/{experiment.id}/{uuid.uuid4().hex}"
        artifact_dir = self.store.ensure_dir(artifact_prefix)
        registry = ArtifactRegistryService(self.db, self.store)
        try:
            for source in sources:
                observation_ids = set(source["observation_ids"])
                matching_results = [
                    result for result in results
                    if not observation_ids
                    or observation_ids.intersection(
                        int(item) for item in (result.observation_unit_ids or [])
                    )
                ] or results
                binding_specs: list[tuple[str, dict[str, int]]] = [
                    ("output_of", {"analysis_result_id": result.id})
                    for result in matching_results
                ]
                binding_specs.extend(
                    ("captures", {"observation_unit_id": observation_id})
                    for observation_id in sorted(observation_ids)
                )
                parent_ids: set[int] = set()
                for observation_id in observation_ids:
                    preprocess_output_id = observations[
                        observation_id
                    ].preprocess_output_id
                    if preprocess_output_id is not None:
                        parent_ids.update(parent_by_preprocess.get(
                            int(preprocess_output_id), set()
                        ))
                relation_type, binding = binding_specs[0]
                pending = await registry.stage_publication(
                    source["path"],
                    f"{artifact_prefix}/{source['name']}",
                    artifact_type=str(source["artifact_type"]),
                    schema_name=str(source["schema_name"]),
                    schema_version="1.0",
                    relation_type=relation_type,
                    binding=binding,
                    lineage=[
                        (item, "derived_from") for item in sorted(parent_ids)
                    ],
                    project_id=experiment.project_id,
                    experiment_id=experiment.id,
                    experiment_record_id=experiment_record.id,
                    algorithm_version=f"behaviorapp/{experiment.paradigm.lower()}",
                    parameters_json={
                        "analysis_parameters": analysis.get("analysis_parameters") or {},
                        "tracking_parameters": analysis.get("tracking_parameters") or {},
                    },
                    provenance_json={
                        "schema": "behaviorapp.analysis-artifact/1.0",
                        "workflow_analysis_id": analysis_id,
                        "analysis_result_ids": [item.id for item in matching_results],
                        "experiment_record_id": experiment_record.id,
                        "artifact_key": source["artifact_key"],
                        "observation_unit_ids": sorted(observation_ids),
                        "run_provenance": analysis.get("run_provenance") or {},
                    },
                )
                for extra_relation, extra_binding in binding_specs[1:]:
                    self.db.add(ArtifactBinding(
                        artifact_id=pending.artifact.id,
                        relation_type=extra_relation,
                        **extra_binding,
                    ))
                await self.db.flush()
            for result in results:
                await self.db.refresh(result)
            experiment.status = self.load_manifest(experiment)["state"]
            await registry.commit()
        except Exception:
            try:
                await registry.rollback()
            finally:
                try:
                    artifact_dir.rmdir()
                except (FileNotFoundError, OSError):
                    pass
            raise

    async def synchronize_manifest_results(
        self,
        experiment: Experiment,
        manifest: dict,
        *,
        require_record: bool = False,
    ) -> int:
        synchronized = 0
        for analysis in manifest.get("analyses") or []:
            if await self.persist_available_analysis(
                experiment,
                analysis,
                require_record=require_record,
            ):
                synchronized += 1
        experiment.status = manifest["state"]
        return synchronized

    def load_manifest(self, experiment: Experiment) -> dict:
        return self.workflow.load_manifest(
            experiment.id,
            experiment.project_id,
            experiment.paradigm,
        )

    async def run_workflow_analysis(
        self,
        experiment: Experiment,
        *,
        subject_label: str,
        mouse_id: int | None,
        tracking_data: Any,
        tracking_csv_path: str | None,
        tracking_csv_paths: dict[str, str] | None,
        video_id: str | None,
        params: dict,
        observation_unit_ids: list[int],
        tracking_parameters: dict,
        offload: bool = False,
    ) -> dict:
        """运行算法并返回清单分析版本；持久化由显式方法完成。"""
        arguments = (
            experiment.id,
            experiment.project_id,
            experiment.paradigm,
            subject_label,
            mouse_id,
        )
        keywords = {
            "tracking_data": tracking_data,
            "tracking_csv_path": tracking_csv_path,
            "tracking_csv_paths": tracking_csv_paths,
            "video_id": video_id,
            "params": params,
            "observation_unit_ids": observation_unit_ids,
            "tracking_parameters": tracking_parameters,
        }
        manifest_path = self.workflow._manifest_path(experiment.id)
        indicator_path = (
            self.store.root / "experiments" / str(experiment.id)
            / "analyzed" / "indicator.csv"
        )
        self._pending_workflow_snapshot = {
            "experiment_id": experiment.id,
            "manifest_existed": manifest_path.is_file(),
            "manifest_bytes": (
                manifest_path.read_bytes() if manifest_path.is_file() else None
            ),
            "indicator_existed": indicator_path.is_file(),
            "indicator_bytes": (
                indicator_path.read_bytes() if indicator_path.is_file() else None
            ),
        }
        if offload:
            result = await asyncio.to_thread(
                self.workflow.analyze,
                *arguments,
                **keywords,
            )
        else:
            result = self.workflow.analyze(*arguments, **keywords)
        if result.get("errors"):
            self._pending_workflow_snapshot = None
            self._pending_automatic_tracking = []
            self._pending_calibration_mask_snapshot = None
        return result

    def _restore_pending_workflow(self, analysis: dict) -> None:
        snapshot = self._pending_workflow_snapshot
        self._pending_workflow_snapshot = None
        if not snapshot:
            return
        experiment_id = int(snapshot["experiment_id"])

        review_root = (
            self.store.root / "experiments" / str(experiment_id)
            / "tracking" / "review"
        ).resolve()
        for raw_path in (analysis.get("tracking_artifacts") or {}).values():
            path = Path(str(raw_path)).resolve()
            if path.parent == review_root and path.is_file():
                path.unlink()
        tracking_root = review_root.parent
        for source in self._pending_automatic_tracking:
            path = Path(str(source.get("path") or "")).resolve()
            if (
                source.get("generated") is True
                and path.parent == tracking_root
                and path.is_file()
            ):
                path.unlink()
        self._pending_automatic_tracking = []

        def restore(path: Path, existed: bool, payload: object) -> None:
            if not existed:
                path.unlink(missing_ok=True)
                return
            if not isinstance(payload, bytes):
                raise ValueError("invalid_workflow_snapshot")
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_name(f".{path.name}.restore.tmp")
            temporary.write_bytes(payload)
            os.replace(temporary, path)

        restore(
            self.workflow._manifest_path(experiment_id),
            bool(snapshot.get("manifest_existed")),
            snapshot.get("manifest_bytes"),
        )
        restore(
            self.store.root / "experiments" / str(experiment_id)
            / "analyzed" / "indicator.csv",
            bool(snapshot.get("indicator_existed")),
            snapshot.get("indicator_bytes"),
        )
        mask_snapshot = self._pending_calibration_mask_snapshot
        self._pending_calibration_mask_snapshot = None
        if mask_snapshot:
            restore(
                Path(str(mask_snapshot["path"])),
                bool(mask_snapshot.get("existed")),
                mask_snapshot.get("bytes"),
            )

    async def automatic_tracking_sources(
        self,
        experiment: Experiment,
        readiness: dict,
        tracking_params: dict,
        *,
        progress_callback: ProgressCallback | None = None,
        cancel_check: CancelCheck | None = None,
        force_rerun: bool = False,
        run_nonce: str | None = None,
    ) -> tuple[str | None, dict[str, str] | None, dict, dict]:
        """从正式分配视频生成可追溯追踪 CSV。"""
        import cv2

        self._pending_automatic_tracking = []
        definition = get_paradigm_definition(experiment.paradigm)
        effective_tracking_params = {
            **(definition.get("tracking_defaults") or {}),
            **tracking_params,
        }
        manifest = self.load_manifest(experiment)
        if experiment.paradigm == "BARNES":
            calibration_entry = next(
                iter((manifest.get("calibrations") or {}).values()),
                {},
            )
            calibration_config = calibration_entry.get(
                "config", calibration_entry
            )
            arena = calibration_config.get("arena") or {}
            if all(key in arena for key in ("cx", "cy")):
                effective_tracking_params.setdefault(
                    "initial_anchor",
                    {
                        "x": float(arena["cx"]),
                        "y": float(arena["cy"]),
                    },
                )
                canvas = (
                    calibration_config.get("_canvas")
                    or calibration_config.get("canvas_size")
                    or {}
                )
                if canvas.get("width") and canvas.get("height"):
                    effective_tracking_params.setdefault(
                        "initial_anchor_canvas",
                        {
                            "width": float(canvas["width"]),
                            "height": float(canvas["height"]),
                        },
                    )
        if experiment.paradigm == "3CT":
            calibration_entry = (
                manifest.get("calibrations") or {}
            ).get("experiment") or {}
            calibration_config = calibration_entry.get(
                "config", calibration_entry
            )
            exclusions = list(
                calibration_config.get("tracking_exclusions") or []
            )
            if not exclusions:
                for zone_key in ("left_zone", "right_zone"):
                    zone = calibration_config.get(zone_key) or {}
                    if all(
                        key in zone for key in ("x1", "y1", "x2", "y2")
                    ):
                        width_px = abs(
                            float(zone["x2"]) - float(zone["x1"])
                        )
                        height_px = abs(
                            float(zone["y2"]) - float(zone["y1"])
                        )
                        exclusions.append(
                            {
                                "shape": "circle",
                                "cx": (
                                    float(zone["x1"]) + float(zone["x2"])
                                )
                                / 2,
                                "cy": (
                                    float(zone["y1"]) + float(zone["y2"])
                                )
                                / 2,
                                "radius": min(width_px, height_px) * 0.30,
                            }
                        )
            if exclusions:
                canvas = calibration_config.get("_canvas") or {}
                effective_tracking_params["identity_exclusions"] = exclusions
                effective_tracking_params["identity_exclusion_canvas"] = {
                    "width": float(canvas.get("width") or 0),
                    "height": float(canvas.get("height") or 0),
                }
                effective_tracking_params["conservative_identity"] = True
        units = {
            int(item["id"]): item
            for item in readiness.get("observation_units") or []
        }
        tracking_dir = self.store.ensure_dir(
            f"experiments/{experiment.id}/tracking"
        )
        mask_snapshot_path = tracking_dir / "calibration_tracking_mask.png"
        self._pending_calibration_mask_snapshot = {
            "path": mask_snapshot_path,
            "existed": mask_snapshot_path.is_file(),
            "bytes": (
                mask_snapshot_path.read_bytes()
                if mask_snapshot_path.is_file() else None
            ),
        }
        parameter_hash = hashlib.sha1(
            json.dumps(
                {
                    "algorithm_version": TRACKER_ALGORITHM_VERSION,
                    "tracking": effective_tracking_params,
                    "calibrations": manifest.get("calibrations") or {},
                },
                sort_keys=True,
            ).encode("utf-8")
        ).hexdigest()[:8]
        paths: dict[str, str] = {}
        durations: list[float] = []
        frame_rates: list[float] = []
        observation_contexts: dict[str, dict] = {}
        tracking_units = [
            (str(slot_key), int(unit_id))
            for slot_key, unit_ids in (
                readiness.get("resolved_assets") or {}
            ).items()
            for unit_id in unit_ids
        ]
        unit_count = max(1, len(tracking_units))
        for unit_index, (slot_key, unit_id) in enumerate(tracking_units):
            if cancel_check and cancel_check():
                raise TrackingCanceled("分析任务已由用户取消")
            unit = units.get(unit_id)
            if unit is None:
                continue
            session_number = unit.get("session_number")
            trial_number = unit.get("trial_number")
            observation_key = (
                f"{slot_key}"
                f"__s{int(session_number or 0):02d}"
                f"__t{int(trial_number or 0):02d}"
                f"__u{int(unit['id'])}"
            )
            resolved = await self.media_resolver.resolve_unit(
                unit,
                manifest=manifest,
                phase=slot_key,
                mouse_id=int(readiness["mouse_id"]),
            )
            video_path = resolved.path
            media_info = resolved.media_info
            duration_sec = float(media_info.get("duration_sec") or 0)
            output_width = int(media_info.get("width") or 0)
            output_height = int(media_info.get("height") or 0)
            unit_fps = float(media_info.get("fps") or 0)
            if unit_fps > 0:
                frame_rates.append(unit_fps)
            virtual_transformation = (
                resolved.transformation if resolved.is_virtual else None
            )
            mask_path = (
                None
                if resolved.is_virtual
                else resolved.transformation.get("mask_path")
            )
            if output_width <= 0 or output_height <= 0:
                capture = cv2.VideoCapture(str(video_path))
                output_width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
                output_height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
                capture.release()
            calibration_mask = self._tracking_mask_from_calibration(
                manifest,
                definition,
                tracking_dir,
                output_width,
                output_height,
            )
            if calibration_mask is not None:
                mask_path = calibration_mask
            output_name = f"{observation_key}_{parameter_hash}"
            if force_rerun:
                output_name = f"{output_name}_{run_nonce or uuid.uuid4().hex[:8]}"
            csv_path = tracking_dir / f"{output_name}.csv"
            cached_tracking = False
            if not force_rerun and csv_path.is_file():
                try:
                    cached_columns = list(
                        pd.read_csv(csv_path, nrows=1).columns
                    )
                except (
                    OSError,
                    pd.errors.ParserError,
                    pd.errors.EmptyDataError,
                ):
                    cached_columns = []
                if not cached_columns:
                    csv_path.unlink()
                else:
                    cached_tracking = True
            tracking_callbacks: dict[str, Any] = {}
            if progress_callback:
                tracking_callbacks["progress_callback"] = (
                    lambda value, index=unit_index: progress_callback(
                        (index + value) / unit_count
                    )
                )
            if cancel_check:
                tracking_callbacks["cancel_check"] = cancel_check
            if cached_tracking:
                ok = True
            else:
                partial_name = f"{output_name}.partial"
                partial_csv_path = tracking_dir / f"{partial_name}.csv"
                partial_csv_path.unlink(missing_ok=True)
                try:
                    _, ok = await asyncio.to_thread(
                        track_one_mouse,
                        str(video_path),
                        str(tracking_dir),
                        str(tracking_dir),
                        mask_path,
                        output_name=partial_name,
                        parameters=effective_tracking_params,
                        transformation=virtual_transformation,
                        **tracking_callbacks,
                    )
                except TrackingCanceled:
                    partial_csv_path.unlink(missing_ok=True)
                    raise
                if ok and partial_csv_path.is_file():
                    partial_csv_path.replace(csv_path)
            if progress_callback:
                progress_callback((unit_index + 1) / unit_count)
            if not ok or not csv_path.is_file():
                raise ValueError(
                    f"{slot_key} 自动追踪失败，请检查视频编码或追踪参数"
                )
            # Non-Barnes paradigms have one formal ObservationUnit per slot.
            # Keep their analysis artifact keys semantic (``phase1`` / ``test``)
            # so analyzers and review clients share the InputSlotContract.
            # Barnes is deliberately different: multiple training observations
            # can occupy one slot, so each one retains its stable observation key.
            artifact_key = observation_key if experiment.paradigm == "BARNES" else slot_key
            paths[artifact_key] = str(csv_path)
            self._pending_automatic_tracking.append({
                "path": csv_path,
                "artifact_key": artifact_key,
                "observation_unit_id": int(unit["id"]),
                "generated": not cached_tracking,
            })
            observation_contexts[artifact_key] = {
                "observation_key": observation_key,
                "observation_unit_id": int(unit["id"]),
                "slot_key": slot_key,
                "session_number": session_number,
                "trial_number": trial_number,
                "source_ref": unit.get("source_ref"),
                "fps": unit_fps or None,
                "duration_sec": duration_sec or None,
            }
            if duration_sec > 0:
                durations.append(duration_sec)
        if not paths:
            raise ValueError("当前小鼠没有可用于自动追踪的已分配视频")
        analysis_params: dict = {}
        # Every paradigm must persist this mapping. It is the versioned link
        # between an analysis artifact, the assigned video and its coordinate
        # space; dynamic review must never recover it from a display/file name.
        analysis_params["observation_contexts"] = observation_contexts
        analysis_params["run_provenance"] = {
            "tracking_execution": "full_rerun" if force_rerun else "cache_reuse",
            "tracking_fingerprint": parameter_hash,
            "tracking_run_id": run_nonce if force_rerun else None,
        }
        if frame_rates:
            analysis_params["fps"] = sum(frame_rates) / len(frame_rates)
        if durations:
            if experiment.paradigm == "3CT":
                analysis_params["phase_min"] = (
                    sum(durations) / len(durations) / 60
                )
                analysis_params["total_min"] = sum(durations) / 60
            else:
                analysis_params["total_min"] = durations[0] / 60
        if len(paths) == 1:
            return (
                next(iter(paths.values())),
                None,
                analysis_params,
                effective_tracking_params,
            )
        return None, paths, analysis_params, effective_tracking_params

    @staticmethod
    def _tracking_mask_from_calibration(
        manifest: dict,
        definition: dict,
        tracking_dir: Path,
        width: int,
        height: int,
    ) -> str | None:
        import cv2
        import numpy as np

        calibrations = manifest.get("calibrations") or {}
        entry = calibrations.get("experiment")
        if entry is None and definition.get("calibration_scope") == "subject":
            entry = next(iter(calibrations.values()), None)
        config = (entry or {}).get("config", entry or {})
        if not config or width <= 0 or height <= 0:
            return None
        canvas = config.get("_canvas") or config.get("canvas_size") or {}
        source_width = float(canvas.get("width") or width)
        source_height = float(canvas.get("height") or height)
        scale_x = width / max(source_width, 1.0)
        scale_y = height / max(source_height, 1.0)
        mask = np.zeros((height, width), dtype=np.uint8)

        def rectangle(raw: dict) -> None:
            cv2.rectangle(
                mask,
                (
                    round(float(raw["x1"]) * scale_x),
                    round(float(raw["y1"]) * scale_y),
                ),
                (
                    round(float(raw["x2"]) * scale_x),
                    round(float(raw["y2"]) * scale_y),
                ),
                255,
                thickness=-1,
            )

        if all(key in config for key in ("left_rect", "right_rect")):
            left = config["left_rect"]
            right = config["right_rect"]
            rectangle(
                {
                    "x1": min(left["x1"], right["x1"]),
                    "y1": min(left["y1"], right["y1"]),
                    "x2": max(left["x2"], right["x2"]),
                    "y2": max(left["y2"], right["y2"]),
                }
            )
        elif isinstance(config.get("arena"), dict) and all(
            key in config["arena"] for key in ("x1", "y1", "x2", "y2")
        ):
            rectangle(config["arena"])
        elif config.get("open_arms") or config.get("close_arms"):
            for arm in [
                *(config.get("open_arms") or []),
                *(config.get("close_arms") or []),
            ]:
                rectangle(arm)
            from backend.app.analysis.epm import derive_epm_center_region

            center = config.get("center_region")
            if not isinstance(center, dict):
                center = derive_epm_center_region(
                    config.get("open_arms"), config.get("close_arms")
                )
            if isinstance(center, dict) and all(
                key in center for key in ("x1", "y1", "x2", "y2")
            ):
                rectangle(center)
            mask = cv2.morphologyEx(
                mask,
                cv2.MORPH_CLOSE,
                np.ones((5, 5), dtype=np.uint8),
            )
        elif isinstance(config.get("arena"), dict) and all(
            key in config["arena"] for key in ("cx", "cy")
        ) and (
            "radius" in config["arena"]
            or all(key in config["arena"] for key in ("rx", "ry"))
        ):
            arena = config["arena"]
            radius = float(arena.get("radius", 0))
            cv2.ellipse(
                mask,
                (
                    round(float(arena["cx"]) * scale_x),
                    round(float(arena["cy"]) * scale_y),
                ),
                (
                    round(float(arena.get("rx", radius)) * scale_x),
                    round(float(arena.get("ry", radius)) * scale_y),
                ),
                0,
                0,
                360,
                255,
                thickness=-1,
            )
        else:
            return None
        exclusions = (
            []
            if definition.get("code") == "3CT"
            else (config.get("tracking_exclusions") or [])
        )
        for exclusion in exclusions:
            if exclusion.get("shape") == "circle":
                cv2.ellipse(
                    mask,
                    (
                        round(float(exclusion["cx"]) * scale_x),
                        round(float(exclusion["cy"]) * scale_y),
                    ),
                    (
                        round(float(exclusion["radius"]) * scale_x),
                        round(float(exclusion["radius"]) * scale_y),
                    ),
                    0,
                    0,
                    360,
                    0,
                    thickness=-1,
                )
        mask_path = tracking_dir / "calibration_tracking_mask.png"
        if not cv2.imwrite(str(mask_path), mask):
            raise ValueError("无法生成装置区域追踪掩膜")
        return str(mask_path)
