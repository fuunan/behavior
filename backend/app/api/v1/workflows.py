"""五种范式共用的实验工作流 API。"""
from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.deps import get_current_user
from backend.app.analysis.tracking_qc import tracking_coordinate_columns
from backend.app.config import get_settings
from backend.app.models.base import get_db
from backend.app.models.experiment import AnalysisResult as DatabaseAnalysisResult
from backend.app.models.artifact import Artifact
from backend.app.models.experiment import Experiment, ExperimentMouse, ObservationUnit
from backend.app.models.mouse import Mouse
from backend.app.models.user import User
from backend.app.pipeline.tracker import (
    track_one_mouse,
)
from backend.app.paradigms import get_paradigm_definition, list_paradigm_definitions
from backend.app.schemas.workflow import (
    WorkflowAnalyzeRequest,
    WorkflowBatchConfigurationRequest,
    WorkflowCalibrationRequest,
    WorkflowImportConfirmRequest,
    WorkflowImportPreviewRequest,
    WorkflowReviewRequest,
    ThreeChamberRecalculateRequest,
    TrajectoryCorrectionRequest,
)
from backend.app.services.workflow_service import WorkflowService
from backend.app.services.analysis_run_service import AnalysisRunCoordinator
from backend.app.services.preprocessing_service import _materialize_video
from backend.app.services.observation_service import ObservationService
from backend.app.services.media_resolution_service import (
    AssignedMediaResolver,
    CalibrationFrameResolver,
)
from backend.app.services.artifact_resolution_service import (
    ArtifactResolutionError,
    validate_artifact_record,
)
from backend.app.storage.local import LocalFileStore
from backend.app.pipeline.gpu_ops import torch_cuda_status

router = APIRouter()


def _service() -> WorkflowService:
    return WorkflowService(LocalFileStore(get_settings().file_storage_root))


def _media_resolver(db: AsyncSession) -> AssignedMediaResolver:
    settings = get_settings()
    return AssignedMediaResolver(
        db,
        LocalFileStore(settings.file_storage_root),
        settings.raw_library_root,
    )


def _analysis_manifest(experiment: Experiment) -> dict:
    return _service().load_manifest(
        experiment.id, experiment.project_id, experiment.paradigm
    )


def _manifest_analysis(manifest: dict, analysis_id: str) -> dict:
    analysis = next(
        (
            item for item in manifest.get("analyses") or []
            if str(item.get("id")) == str(analysis_id)
        ),
        None,
    )
    if analysis is None:
        raise KeyError(analysis_id)
    return analysis


def _analysis_is_available(manifest: dict, analysis: dict) -> bool:
    if analysis.get("review_status") is not None:
        return analysis.get("review_status") in {"available", "accepted"}
    return not any(
        item.get("analysis_id") == analysis.get("id")
        and item.get("status") == "pending"
        for item in manifest.get("review_events") or []
    )


async def _read_tracking_csv(
    db: AsyncSession,
    analysis: dict,
    phase: str,
    legacy_path: str,
) -> pd.DataFrame:
    """Read a tracking table through its analysis Artifact when registered."""
    artifact_key = str(phase)
    result = await db.execute(
        select(Artifact).where(
            Artifact.artifact_type.in_(("tracking_csv", "automatic_tracking_csv"))
        )
    )
    candidates = [
        item for item in result.scalars().all()
        if (item.provenance_json or {}).get("workflow_analysis_id") == analysis.get("id")
        and str((item.provenance_json or {}).get("artifact_key") or "") == artifact_key
    ]
    if candidates:
        # A rerun can publish the same manifest key more than once; the
        # manifest path identifies the legacy projection, while the newest
        # registered artifact is the authoritative revision.
        candidates.sort(key=lambda item: int(item.id or 0), reverse=True)
        resolved = await validate_artifact_record(
            candidates[0],
            LocalFileStore(get_settings().file_storage_root),
            legacy_path=legacy_path,
        )
        return pd.read_csv(resolved.path)
    return pd.read_csv(Path(legacy_path))


async def _analysis_video_source(
    experiment: Experiment,
    analysis: dict,
    phase: str,
    manifest: dict,
    db: AsyncSession,
) -> tuple[Path, dict, dict]:
    """Resolve the exact assigned video consumed by an analysis phase."""
    resolved = await _media_resolver(db).resolve_analysis_phase(
        analysis,
        phase,
        manifest,
    )
    return resolved.path, resolved.transformation, resolved.media_info


def _tracking_mask_from_calibration(
    manifest: dict,
    definition: dict,
    tracking_dir: Path,
    width: int,
    height: int,
) -> str | None:
    """把已确认的装置区域转为追踪掩膜，排除箱壁和装置外反光。"""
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
        x1 = round(float(raw["x1"]) * scale_x)
        y1 = round(float(raw["y1"]) * scale_y)
        x2 = round(float(raw["x2"]) * scale_x)
        y2 = round(float(raw["y2"]) * scale_y)
        cv2.rectangle(mask, (x1, y1), (x2, y2), 255, thickness=-1)

    if all(key in config for key in ("left_rect", "right_rect")):
        left = config["left_rect"]
        right = config["right_rect"]
        rectangle({
            "x1": min(left["x1"], right["x1"]),
            "y1": min(left["y1"], right["y1"]),
            "x2": max(left["x2"], right["x2"]),
            "y2": max(left["y2"], right["y2"]),
        })
    elif isinstance(config.get("arena"), dict) and all(
        key in config["arena"] for key in ("x1", "y1", "x2", "y2")
    ):
        rectangle(config["arena"])
    elif config.get("open_arms") or config.get("close_arms"):
        for arm in [*(config.get("open_arms") or []), *(config.get("close_arms") or [])]:
            rectangle(arm)
        # Four arm rectangles normally stop at the junction boundary, so the
        # physical centre must be restored explicitly in the tracking mask.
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
        radius_x = float(arena.get("rx", radius))
        radius_y = float(arena.get("ry", radius))
        cv2.ellipse(
            mask,
            (
                round(float(arena["cx"]) * scale_x),
                round(float(arena["cy"]) * scale_y),
            ),
            (
                round(radius_x * scale_x),
                round(radius_y * scale_y),
            ),
            0,
            0,
            360,
            255,
            thickness=-1,
        )
    else:
        return None

    # In three-chamber tests a focal mouse can climb onto a stimulus cage.
    # Cage footprints are semantic regions, not pixel masks: retain their
    # pixels for continuity and classify cage-top time downstream.
    exclusions = (
        [] if definition.get("code") == "3CT"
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


async def _experiment(db: AsyncSession, experiment_id: int) -> Experiment:
    result = await db.execute(select(Experiment).where(Experiment.id == experiment_id))
    experiment = result.scalar_one_or_none()
    if experiment is None:
        raise HTTPException(status_code=404, detail="实验不存在")
    return experiment


def _three_chamber_layout_social_side(
    experiment: Experiment,
    readiness: dict | None,
) -> str | None:
    """Resolve the experimental side from acquisition layout metadata.

    The three apparatus crops have fixed local orientations in the current
    acquisition layout. ``out`` keeps that local side and ``in`` mirrors it.
    This is experimental metadata and therefore takes precedence over an
    animal's observed preference index.
    """
    if experiment.paradigm != "3CT" or not readiness:
        return None
    placement = str((experiment.params or {}).get("placement") or "").lower()
    if placement not in {"in", "out"}:
        return None
    phase2 = next(
        (
            item for item in (readiness.get("observation_units") or [])
            if str(item.get("slot_key")) == "phase2"
        ),
        None,
    )
    transformation = ((phase2 or {}).get("metadata") or {}).get("transformation") or {}
    try:
        spatial_index = int(transformation.get("spatial_index"))
    except (TypeError, ValueError):
        return None
    out_side = {1: "right", 2: "left", 3: "left"}.get(spatial_index)
    if out_side is None:
        return None
    if placement == "out":
        return out_side
    return "left" if out_side == "right" else "right"


@router.get("/paradigms", summary="列出全部范式能力")
async def paradigms(user: User = Depends(get_current_user)):
    return list_paradigm_definitions()


@router.get("/experiments/{experiment_id}", summary="获取统一工作流状态")
async def get_workflow(
    experiment_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    experiment = await _experiment(db, experiment_id)
    try:
        service = _service()
        manifest = service.enable_nonblocking_results(
            experiment.id, experiment.project_id, experiment.paradigm
        )
        for analysis in manifest.get("analyses", []):
            await AnalysisRunCoordinator(db).persist_available_analysis(
                experiment, analysis
            )
        experiment.status = manifest["state"]
        await db.commit()
        template = service.load_calibration_template(
            experiment.project_id, experiment.paradigm
        )
        manifest["calibration_template"] = (
            template or manifest["definition"]["default_calibration"]
        )
        manifest["calibration_template_source"] = (
            "project" if template else "system"
        )
        return manifest
    except (KeyError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error))


async def _calibration_frame_content(
    experiment: Experiment,
    db: AsyncSession,
) -> bytes:
    manifest = _analysis_manifest(experiment)
    resolver = _media_resolver(db)
    return await CalibrationFrameResolver(
        db,
        resolver,
    ).frame_content(experiment, manifest)


@router.get(
    "/experiments/{experiment_id}/calibration-frame",
    summary="读取装置标定背景帧",
)
async def calibration_frame(
    experiment_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    experiment = await _experiment(db, experiment_id)
    try:
        content = await _calibration_frame_content(experiment, db)
        return Response(
            content=content,
            media_type="image/jpeg",
            headers={"Cache-Control": "private, max-age=60"},
        )
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error))


@router.get(
    "/experiments/{experiment_id}/analyses/{analysis_id}/review-data",
    summary="读取动态轨迹复核数据",
)
async def trajectory_review_data(
    experiment_id: int,
    analysis_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    import numpy as np
    import pandas as pd

    experiment = await _experiment(db, experiment_id)
    manifest = _analysis_manifest(experiment)
    try:
        analysis = _manifest_analysis(manifest, analysis_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="分析结果不存在")
    sources = analysis.get("tracking_artifacts") or {}
    if not sources:
        raise HTTPException(status_code=404, detail="该分析没有可复核的轨迹数据")

    qc = analysis.get("tracking_qc") or {}
    default_fps = max(
        float((qc.get("parameters") or {}).get("fps") or 30.0),
        0.001,
    )
    quality_phases = {
        str(item.get("phase")): item for item in qc.get("phases") or []
    }
    indicator_events = [
        item for item in (analysis.get("indicators") or {}).get("events", [])
        if isinstance(item, dict) and item.get("type") == "arm_entry"
    ]
    definition = get_paradigm_definition(experiment.paradigm)
    slot_labels = {
        str(slot["key"]): str(slot["label"])
        for slot in definition.get("input_contract", {}).get("slots", [])
    }
    calibrations = manifest.get("calibrations") or {}
    calibration_entry = (
        calibrations.get(analysis.get("subject_label"))
        or calibrations.get("experiment")
        or next(iter(calibrations.values()), {})
    )
    calibration_config = calibration_entry.get("config", calibration_entry)
    review_canvas = (
        calibration_config.get("_canvas")
        or calibration_config.get("canvas_size")
        or {}
    )
    fallback_width = int(review_canvas.get("width") or 0)
    fallback_height = int(review_canvas.get("height") or 0)
    tracking_contexts = analysis.get("tracking_contexts") or {}
    phases = []
    for phase_name, source in sorted(sources.items()):
        try:
            frame = await _read_tracking_csv(db, analysis, phase_name, str(source))
        except (OSError, ValueError) as error:
            raise HTTPException(status_code=404, detail=str(error))
        coordinate_columns = tracking_coordinate_columns(frame)
        if coordinate_columns is None:
            continue
        x_column, y_column = coordinate_columns
        frame_column = next(
            (
                column for column in frame.columns
                if str(column).strip().lower() in {"frame", "frame_index"}
            ),
            None,
        )
        detected_column = next(
            (
                column for column in frame.columns
                if str(column).strip().lower() == "detected"
            ),
            None,
        )
        identity_column = next(
            (
                column for column in frame.columns
                if str(column).strip().lower() == "identitystate"
            ),
            None,
        )
        x_values = pd.to_numeric(frame[x_column], errors="coerce").to_numpy()
        y_values = pd.to_numeric(frame[y_column], errors="coerce").to_numpy()
        frame_values = (
            pd.to_numeric(frame[frame_column], errors="coerce").to_numpy()
            if frame_column is not None
            else np.arange(len(frame), dtype=float)
        )
        detected = (
            pd.to_numeric(frame[detected_column], errors="coerce")
            .fillna(0)
            .to_numpy(dtype=float)
            > 0.5
            if detected_column is not None
            else np.ones(len(frame), dtype=bool)
        )
        identity_states = (
            frame[identity_column].fillna("missing").astype(str).to_numpy()
            if identity_column is not None
            else np.where(detected, "normal", "missing")
        )
        valid = (
            np.isfinite(x_values)
            & np.isfinite(y_values)
            & np.isfinite(frame_values)
            & detected
        )
        points = [
            [
                float(frame_values[index])
                if np.isfinite(frame_values[index]) else float(index),
                round(float(x_values[index]), 3) if valid[index] else None,
                round(float(y_values[index]), 3) if valid[index] else None,
                bool(valid[index]),
                str(identity_states[index]),
            ]
            for index in range(len(frame))
        ]
        gaps = []
        missing = ~valid
        padded = np.r_[False, missing, False].astype(np.int8)
        transitions = np.diff(padded)
        for start, end in zip(
            np.flatnonzero(transitions == 1),
            np.flatnonzero(transitions == -1),
        ):
            start_frame = float(
                frame_values[start] if np.isfinite(frame_values[start]) else start
            )
            end_index = min(int(end), len(frame_values) - 1)
            end_frame = float(
                frame_values[end_index]
                if np.isfinite(frame_values[end_index]) else end_index
            )
            gaps.append({
                "from_frame": start_frame,
                "to_frame": end_frame,
                "frame_count": int(end - start),
            })
        media = {}
        video_available = True
        try:
            _, _, media = await _analysis_video_source(
                experiment, analysis, str(phase_name), manifest, db
            )
        except ValueError:
            video_available = False
        context = tracking_contexts.get(str(phase_name)) or {}
        slot_key = str(context.get("slot_key") or phase_name)
        if slot_key not in slot_labels:
            # Analyses created before R2-A used an internal observation key
            # such as ``phase1__s00__t00__u249`` as the artifact key.  Keep
            # that implementation detail out of the review UI while the
            # media resolver maps it back to the same assigned unit.
            slot_key = next(
                (
                    key for key in slot_labels
                    if str(phase_name).startswith(f"{key}__")
                ),
                slot_key,
            )
        max_frame = max(
            (
                float(value) for value in frame_values
                if np.isfinite(value)
            ),
            default=0.0,
        )
        fps = max(float(media.get("fps") or default_fps), 0.001)
        phases.append({
            "key": str(phase_name),
            "label": slot_labels.get(slot_key, slot_key),
            "fps": fps,
            "duration_sec": float(
                media.get("duration_sec") or max_frame / fps
            ),
            # When a historical source video cannot be resolved, the
            # calibration background and canvas still define the coordinate
            # space. Never infer the canvas from the largest tracked point.
            "width": int(media.get("width") or fallback_width or 0),
            "height": int(media.get("height") or fallback_height or 0),
            "points": points,
            "jumps": quality_phases.get(str(phase_name), {}).get("jumps", []),
            "gaps": gaps,
            "entries": [
                item for item in indicator_events
                if str(item.get("phase") or phase_name) == str(phase_name)
            ],
            "video_available": video_available,
        })
    return {
        "schema_version": "behaviorapp.dynamic-track-review/1.0",
        "analysis_id": analysis["id"],
        "subject_label": (
            analysis.get("subject_label") or analysis.get("mouse_label") or ""
        ),
        "review_status": analysis.get("review_status") or (
            "available" if _analysis_is_available(manifest, analysis) else "unavailable"
        ),
        "phases": phases,
    }


@router.post(
    "/experiments/{experiment_id}/analyses/{analysis_id}/trajectory-corrections",
    summary="保存人工轨迹校正并生成新的分析版本",
)
async def apply_trajectory_correction(
    experiment_id: int,
    analysis_id: str,
    request: TrajectoryCorrectionRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Apply a non-destructive correction layer to an existing trajectory.

    The source CSV is never edited.  The corrected phase is stored as a new
    artifact and passed through the normal analyzer, QC and result-versioning
    path so plots and agent consumers immediately see a consistent revision.
    """
    import cv2
    import numpy as np
    import pandas as pd

    experiment = await _experiment(db, experiment_id)
    if experiment.paradigm == "BARNES":
        raise HTTPException(
            status_code=409,
            detail="Barnes 多轮轨迹校正将在训练轮次编辑器中单独提供",
        )
    service = _service()
    manifest = service.load_manifest(
        experiment.id, experiment.project_id, experiment.paradigm
    )
    try:
        source_analysis = _manifest_analysis(manifest, analysis_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="分析结果不存在")
    sources = {
        str(phase): str(path)
        for phase, path in (source_analysis.get("tracking_artifacts") or {}).items()
    }
    source_path = Path(sources.get(request.phase, ""))
    if not source_path.is_file():
        raise HTTPException(status_code=404, detail="所选阶段没有可校正的轨迹")

    try:
        corrected = await _read_tracking_csv(
            db, source_analysis, request.phase, str(source_path)
        )
    except (OSError, ValueError) as error:
        raise HTTPException(status_code=404, detail=str(error))
    frame_column = next(
        (
            column for column in corrected.columns
            if str(column).strip().lower() in {"frame", "frame_index"}
        ),
        None,
    )
    if frame_column is None:
        corrected.insert(0, "Frame", np.arange(len(corrected), dtype=int))
        frame_column = "Frame"
    frame_numbers = pd.to_numeric(
        corrected[frame_column], errors="coerce"
    ).fillna(-1).round().astype(int)
    selected = (
        (frame_numbers >= request.start_frame)
        & (frame_numbers <= request.end_frame)
    )
    if not bool(selected.any()):
        raise HTTPException(status_code=422, detail="选中区间没有轨迹帧")

    correction_id = uuid.uuid4().hex[:16]
    correction_dir = service.store.ensure_dir(
        f"experiments/{experiment.id}/tracking/corrections"
    )
    local_artifact = None
    source_time_clamped = False
    if request.operation == "invalidate_range":
        coordinate_columns = [
            column for column in corrected.columns
            if str(column).strip().lower() in {
                "x", "y", "body_x", "body_y", "nose_x", "nose_y",
                "tailbase_x", "tailbase_y",
            }
        ]
        corrected.loc[selected, coordinate_columns] = np.nan
        detected_column = next(
            (
                column for column in corrected.columns
                if str(column).strip().lower() == "detected"
            ),
            None,
        )
        if detected_column is None:
            corrected["Detected"] = 1
            detected_column = "Detected"
        corrected.loc[selected, detected_column] = 0
        if "IdentityState" in corrected.columns:
            corrected.loc[selected, "IdentityState"] = "manual_invalid"
    else:
        anchor_frame = int(request.anchor_frame or 0)
        video_path, transformation, media = await _analysis_video_source(
            experiment, source_analysis, request.phase, manifest, db
        )
        fps = max(float(media.get("fps") or 0), 0.001)
        if fps <= 0.001:
            fps = max(
                float(
                    ((source_analysis.get("tracking_qc") or {}).get("parameters") or {})
                    .get("fps") or 30.0
                ),
                0.001,
            )
        base_start_sec = float((transformation or {}).get("start_sec") or 0)
        requested_start_sec = base_start_sec + anchor_frame / fps
        requested_end_sec = base_start_sec + (request.end_frame + 1) / fps
        source_duration = float(media.get("duration_sec") or 0)
        if source_duration <= 0:
            capture = cv2.VideoCapture(str(video_path))
            source_fps = float(capture.get(cv2.CAP_PROP_FPS) or 0)
            source_frames = float(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            capture.release()
            if source_fps > 0 and source_frames > 0:
                source_duration = source_frames / source_fps
        local_start_sec = requested_start_sec
        local_end_sec = requested_end_sec
        if source_duration > 0:
            frame_margin = 1 / fps
            source_end_sec = base_start_sec + source_duration
            local_start_sec = min(
                local_start_sec,
                max(base_start_sec, source_end_sec - frame_margin),
            )
            local_end_sec = min(local_end_sec, source_end_sec)
            if local_end_sec <= local_start_sec:
                local_end_sec = min(
                    source_end_sec,
                    local_start_sec + frame_margin,
                )
            source_time_clamped = (
                local_start_sec != requested_start_sec
                or local_end_sec != requested_end_sec
            )
        local_transformation = {
            **(transformation or {}),
            "start_sec": local_start_sec,
            "end_sec": local_end_sec,
        }
        width = int(media.get("width") or 0)
        height = int(media.get("height") or 0)
        if width <= 0 or height <= 0:
            capture = cv2.VideoCapture(str(video_path))
            width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
            height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
            capture.release()
            crop = local_transformation.get("crop") or {}
            width = int(crop.get("width") or width)
            height = int(crop.get("height") or height)
        definition = get_paradigm_definition(experiment.paradigm)
        mask_path = _tracking_mask_from_calibration(
            manifest, definition, correction_dir, width, height
        )
        local_parameters = {
            **(source_analysis.get("tracking_parameters") or {}),
            "initial_anchor": {
                "x": float(request.anchor_x),
                "y": float(request.anchor_y),
            },
        }
        local_name = f"{correction_id}_{request.phase}_local"
        _, ok = await asyncio.to_thread(
            track_one_mouse,
            str(video_path),
            str(correction_dir),
            str(correction_dir),
            mask_path,
            output_name=local_name,
            parameters=local_parameters,
            transformation=local_transformation,
        )
        local_artifact = correction_dir / f"{local_name}.csv"
        if not ok or not local_artifact.is_file():
            raise HTTPException(status_code=422, detail="局部重追踪没有生成轨迹")
        local = pd.read_csv(local_artifact)
        local_frame_column = next(
            (
                column for column in local.columns
                if str(column).strip().lower() in {"frame", "frame_index"}
            ),
            None,
        )
        local_frames = (
            pd.to_numeric(local[local_frame_column], errors="coerce")
            .fillna(-1).round().astype(int)
            if local_frame_column is not None
            else pd.Series(np.arange(len(local), dtype=int))
        ) + anchor_frame
        target_positions = {
            int(frame): int(position)
            for position, frame in enumerate(frame_numbers)
        }
        common_columns = [
            column for column in local.columns
            if column in corrected.columns and column != frame_column
        ]
        for local_position, global_frame in enumerate(local_frames):
            if global_frame > request.end_frame:
                break
            target_position = target_positions.get(int(global_frame))
            if target_position is None:
                continue
            corrected.loc[target_position, common_columns] = (
                local.loc[local_position, common_columns].to_numpy()
            )

        anchor_positions = corrected.index[frame_numbers == anchor_frame]
        if len(anchor_positions):
            anchor_position = anchor_positions[0]
            x_column, y_column = tracking_coordinate_columns(corrected) or ("X", "Y")
            corrected.loc[anchor_position, x_column] = float(request.anchor_x)
            corrected.loc[anchor_position, y_column] = float(request.anchor_y)
            for prefix in ("Body",):
                if f"{prefix}_X" in corrected.columns:
                    corrected.loc[anchor_position, f"{prefix}_X"] = float(request.anchor_x)
                if f"{prefix}_Y" in corrected.columns:
                    corrected.loc[anchor_position, f"{prefix}_Y"] = float(request.anchor_y)
            if "Detected" in corrected.columns:
                corrected.loc[anchor_position, "Detected"] = 1
            if "IdentityState" in corrected.columns:
                corrected.loc[anchor_position, "IdentityState"] = "manual_anchor"

    corrected_path = correction_dir / f"{correction_id}_{request.phase}.csv"
    corrected.to_csv(corrected_path, index=False)
    corrected_sources = {**sources, request.phase: str(corrected_path)}
    result = service.analyze(
        experiment.id,
        experiment.project_id,
        experiment.paradigm,
        str(source_analysis.get("subject_label") or ""),
        source_analysis.get("mouse_id"),
        tracking_data=None,
        tracking_csv_path=None,
        tracking_csv_paths=corrected_sources,
        video_id=source_analysis.get("video_id"),
        params=dict(source_analysis.get("analysis_parameters") or {}),
        observation_unit_ids=list(source_analysis.get("observation_unit_ids") or []),
        tracking_parameters=dict(source_analysis.get("tracking_parameters") or {}),
    )
    if result.get("errors"):
        raise HTTPException(status_code=422, detail=result["errors"])

    provenance = {
        "schema_version": "mousetrack.trajectory-correction/1.0",
        "correction_id": correction_id,
        "parent_analysis_id": analysis_id,
        "operation": request.operation,
        "phase": request.phase,
        "start_frame": request.start_frame,
        "end_frame": request.end_frame,
        "anchor": (
            {
                "frame": request.anchor_frame,
                "x": request.anchor_x,
                "y": request.anchor_y,
            }
            if request.operation == "retrack_from_anchor" else None
        ),
        "corrected_artifact": str(corrected_path),
        "local_tracking_artifact": str(local_artifact) if local_artifact else None,
        "source_time_clamped": source_time_clamped,
        "note": request.note,
        "created_by": getattr(user, "id", None),
        "created_at": datetime.now(timezone.utc).astimezone().isoformat(),
    }
    updated_manifest = service.load_manifest(
        experiment.id, experiment.project_id, experiment.paradigm
    )
    corrected_analysis = _manifest_analysis(updated_manifest, str(result["id"]))
    corrected_analysis["parent_analysis_id"] = analysis_id
    corrected_analysis["correction_provenance"] = provenance
    updated_manifest["audit_log"].append({
        "at": provenance["created_at"],
        "action": "trajectory_correction_applied",
        "details": provenance,
    })
    service.save_manifest(experiment.id, updated_manifest)
    await AnalysisRunCoordinator(db).persist_available_analysis(
        experiment, corrected_analysis
    )
    experiment.status = updated_manifest["state"]
    await db.commit()
    return corrected_analysis


@router.get(
    "/experiments/{experiment_id}/analyses/{analysis_id}/review-frame",
    summary="读取动态轨迹复核视频帧",
)
async def trajectory_review_frame(
    experiment_id: int,
    analysis_id: str,
    phase: str = Query("test"),
    at_sec: float = Query(0.0, ge=0.0),
    max_width: int = Query(960, ge=240, le=1920),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    import cv2
    import numpy as np

    experiment = await _experiment(db, experiment_id)
    manifest = _analysis_manifest(experiment)
    try:
        analysis = _manifest_analysis(manifest, analysis_id)
        path, transformation, media = await _analysis_video_source(
            experiment, analysis, phase, manifest, db
        )
    except KeyError:
        raise HTTPException(status_code=404, detail="分析结果不存在")
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error))
    if not path.is_file():
        raise HTTPException(status_code=404, detail="复核视频文件不存在")

    def render() -> bytes:
        capture = cv2.VideoCapture(str(path))
        if not capture.isOpened():
            raise ValueError("无法读取复核视频")
        try:
            start_sec = float(transformation.get("start_sec") or 0)
            end_sec = transformation.get("end_sec")
            source_time = start_sec + at_sec
            if end_sec is not None:
                source_time = min(source_time, max(start_sec, float(end_sec) - 0.001))
            # External tracking data can be longer than the assigned preview
            # video (for example a short acquisition fixture or a truncated
            # recording). Keep the review non-blocking by showing the final
            # readable frame instead of seeking past EOF and returning 404.
            source_fps = float(
                media.get("fps")
                or capture.get(cv2.CAP_PROP_FPS)
                or 0
            )
            source_duration = float(media.get("duration_sec") or 0)
            if source_duration <= 0 and source_fps > 0:
                source_duration = (
                    float(capture.get(cv2.CAP_PROP_FRAME_COUNT)) / source_fps
                )
            if source_duration > 0:
                frame_margin = 1 / source_fps if source_fps > 0 else 0.001
                source_end_sec = start_sec + source_duration
                source_time = min(
                    source_time,
                    max(start_sec, source_end_sec - frame_margin),
                )
            capture.set(cv2.CAP_PROP_POS_MSEC, source_time * 1000)
            ok, image = capture.read()
        finally:
            capture.release()
        if not ok or image is None:
            raise ValueError("无法读取指定时间的视频帧")

        crop = transformation.get("crop")
        if isinstance(crop, dict):
            x = max(0, min(int(crop.get("x") or 0), image.shape[1] - 1))
            y = max(0, min(int(crop.get("y") or 0), image.shape[0] - 1))
            width = max(
                1,
                min(int(crop.get("width") or image.shape[1]), image.shape[1] - x),
            )
            height = max(
                1,
                min(int(crop.get("height") or image.shape[0]), image.shape[0] - y),
            )
            image = image[y:y + height, x:x + width]
        rotate = int(transformation.get("rotate") or 0)
        if rotate == 90:
            image = cv2.rotate(image, cv2.ROTATE_90_CLOCKWISE)
        elif rotate == 180:
            image = cv2.rotate(image, cv2.ROTATE_180)
        elif rotate == 270:
            image = cv2.rotate(image, cv2.ROTATE_90_COUNTERCLOCKWISE)
        mask_path = Path(str(transformation.get("mask_path") or ""))
        if mask_path.is_file():
            mask = cv2.imdecode(
                np.fromfile(str(mask_path), dtype=np.uint8),
                cv2.IMREAD_GRAYSCALE,
            )
            if mask is not None:
                if mask.shape != image.shape[:2]:
                    mask = cv2.resize(
                        mask,
                        (image.shape[1], image.shape[0]),
                        interpolation=cv2.INTER_NEAREST,
                    )
                image = cv2.bitwise_and(image, image, mask=mask)
        if image.shape[1] > max_width:
            scale = max_width / image.shape[1]
            image = cv2.resize(
                image,
                (max_width, max(1, round(image.shape[0] * scale))),
                interpolation=cv2.INTER_AREA,
            )
        ok, encoded = cv2.imencode(
            ".jpg", image, [int(cv2.IMWRITE_JPEG_QUALITY), 82]
        )
        if not ok:
            raise ValueError("无法编码复核视频帧")
        return encoded.tobytes()

    try:
        content = await asyncio.to_thread(render)
        return Response(
            content=content,
            media_type="image/jpeg",
            headers={
                "Cache-Control": "private, max-age=30",
                "X-BehaviorApp-Analysis-ID": str(analysis_id),
                "X-BehaviorApp-Phase": str(phase),
            },
        )
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error))


@router.get(
    "/experiments/{experiment_id}/analyses/{analysis_id}/trajectory-preview",
    summary="读取分析版本的静态轨迹图",
)
async def trajectory_preview(
    experiment_id: int,
    analysis_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    import cv2
    import numpy as np
    import pandas as pd

    experiment = await _experiment(db, experiment_id)
    manifest = _analysis_manifest(experiment)
    analysis = next(
        (item for item in manifest.get("analyses") or [] if item.get("id") == analysis_id),
        None,
    )
    if analysis is None:
        raise HTTPException(status_code=404, detail="分析结果不存在")
    calibrations = manifest.get("calibrations") or {}
    if experiment.paradigm == "BARNES":
        calibration_entry = (
            calibrations.get(
                analysis.get("subject_label") or analysis.get("mouse_label")
            )
            or next(iter(calibrations.values()), {})
        )
        calibration = calibration_entry.get("config", calibration_entry)
    else:
        calibration_entry = (
            calibrations.get(analysis.get("subject_label"))
            or calibrations.get("experiment")
            or {}
        )
        calibration = calibration_entry.get("config", calibration_entry)
    sources = analysis.get("tracking_artifacts") or {}
    if not sources:
        raise HTTPException(status_code=404, detail="该分析没有可复核的轨迹数据")
    try:
        background = cv2.imdecode(
            np.frombuffer(
                await _calibration_frame_content(experiment, db),
                dtype=np.uint8,
            ),
            cv2.IMREAD_COLOR,
        )
        if background is None:
            raise ValueError("无法解码视频背景帧")
        canvas = calibration.get("_canvas") or calibration.get("canvas_size") or {}
        source_width = float(canvas.get("width") or background.shape[1])
        source_height = float(canvas.get("height") or background.shape[0])
        colors = [(0, 230, 255), (255, 120, 40), (100, 255, 100), (255, 80, 180)]
        quality_phases = {
            str(item.get("phase")): item
            for item in (analysis.get("tracking_qc") or {}).get("phases", [])
        }
        for index, (phase_name, source) in enumerate(sorted(sources.items())):
            frame = await _read_tracking_csv(
                db, analysis, str(phase_name), str(source)
            )
            coordinate_columns = tracking_coordinate_columns(frame)
            if coordinate_columns is None:
                continue
            x_column, y_column = coordinate_columns
            points = np.column_stack([
                pd.to_numeric(frame[x_column], errors="coerce").to_numpy()
                * background.shape[1] / source_width,
                pd.to_numeric(frame[y_column], errors="coerce").to_numpy()
                * background.shape[0] / source_height,
            ])
            frame_column = next(
                (
                    column for column in frame.columns
                    if str(column).strip().lower() in {"frame", "frame_index"}
                ),
                None,
            )
            frame_values = (
                pd.to_numeric(frame[frame_column], errors="coerce").to_numpy()
                if frame_column is not None
                else np.arange(len(frame), dtype=float)
            )
            finite = np.isfinite(points).all(axis=1) & np.isfinite(frame_values)
            detected_column = next(
                (
                    column for column in frame.columns
                    if str(column).strip().lower() == "detected"
                ),
                None,
            )
            if detected_column is not None:
                finite &= (
                    pd.to_numeric(
                        frame[detected_column], errors="coerce"
                    ).fillna(0).to_numpy(dtype=float)
                    > 0.5
                )
            points = points[finite]
            frame_values = frame_values[finite]
            if not len(points):
                continue
            points[:, 0] = np.clip(points[:, 0], 0, background.shape[1] - 1)
            points[:, 1] = np.clip(points[:, 1], 0, background.shape[0] - 1)
            pixels = points.astype(np.int32).reshape((-1, 1, 2))
            color = colors[index % len(colors)]
            jump_pairs = {
                (float(item["from_frame"]), float(item["to_frame"]))
                for item in quality_phases.get(str(phase_name), {}).get("jumps", [])
            }
            normal_thickness = max(2, round(background.shape[1] / 500))
            for point_index in range(1, len(pixels)):
                if (
                    float(frame_values[point_index])
                    - float(frame_values[point_index - 1])
                    > 1.001
                ):
                    continue
                is_jump = (
                    float(frame_values[point_index - 1]),
                    float(frame_values[point_index]),
                ) in jump_pairs
                cv2.line(
                    background,
                    tuple(pixels[point_index - 1, 0]),
                    tuple(pixels[point_index, 0]),
                    (40, 40, 255) if is_jump else color,
                    normal_thickness + (2 if is_jump else 0),
                    cv2.LINE_AA,
                )
            cv2.circle(background, tuple(pixels[0, 0]), 7, (80, 255, 80), -1)
            cv2.circle(background, tuple(pixels[-1, 0]), 7, (80, 80, 255), -1)
        ok, encoded = cv2.imencode(".jpg", background)
        if not ok:
            raise ValueError("无法生成轨迹复核图")
        return Response(
            content=encoded.tobytes(),
            media_type="image/jpeg",
            headers={
                "Cache-Control": "no-store",
                "X-BehaviorApp-Analysis-ID": str(analysis_id),
                "X-BehaviorApp-Artifact-Type": "route_png",
            },
        )
    except (OSError, ValueError) as error:
        raise HTTPException(status_code=404, detail=str(error))


@router.get(
    "/experiments/{experiment_id}/analyses/{analysis_id}/heatmap",
    summary="读取分析热度图",
)
async def analysis_heatmap(
    experiment_id: int,
    analysis_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    import cv2
    import numpy as np
    import pandas as pd

    experiment = await _experiment(db, experiment_id)
    manifest = _analysis_manifest(experiment)
    try:
        analysis = _manifest_analysis(manifest, analysis_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="分析结果不存在")
    if analysis.get("review_status") == "rejected":
        raise HTTPException(
            status_code=409,
            detail="被拒绝的分析版本不能生成热度图",
        )
    sources = analysis.get("tracking_artifacts") or {}
    if not sources:
        raise HTTPException(status_code=404, detail="该分析没有轨迹数据")
    try:
        background = cv2.imdecode(
            np.frombuffer(
                await _calibration_frame_content(experiment, db),
                dtype=np.uint8,
            ),
            cv2.IMREAD_COLOR,
        )
        if background is None:
            raise ValueError("无法解码视频背景帧")
        calibrations = manifest.get("calibrations") or {}
        if experiment.paradigm == "BARNES":
            calibration_entry = (
                calibrations.get(
                    analysis.get("subject_label") or analysis.get("mouse_label")
                )
                or next(iter(calibrations.values()), {})
            )
            calibration = calibration_entry.get("config", calibration_entry)
        else:
            entry = (
                calibrations.get(analysis.get("subject_label"))
                or calibrations.get("experiment")
                or {}
            )
            calibration = entry.get("config", entry)
        canvas = calibration.get("_canvas") or calibration.get("canvas_size") or {}
        source_width = float(canvas.get("width") or background.shape[1])
        source_height = float(canvas.get("height") or background.shape[0])
        occupancy = np.zeros(background.shape[:2], dtype=np.float32)
        for phase_name, source in sources.items():
            frame = await _read_tracking_csv(
                db, analysis, str(phase_name), str(source)
            )
            coordinate_columns = tracking_coordinate_columns(frame)
            if coordinate_columns is None:
                continue
            x_column, y_column = coordinate_columns
            x_values = (
                pd.to_numeric(frame[x_column], errors="coerce").to_numpy(dtype=float)
                * background.shape[1] / max(source_width, 1.0)
            )
            y_values = (
                pd.to_numeric(frame[y_column], errors="coerce").to_numpy(dtype=float)
                * background.shape[0] / max(source_height, 1.0)
            )
            valid = np.isfinite(x_values) & np.isfinite(y_values)
            detected_column = next(
                (
                    column for column in frame.columns
                    if str(column).strip().lower() == "detected"
                ),
                None,
            )
            if detected_column is not None:
                valid &= (
                    pd.to_numeric(frame[detected_column], errors="coerce")
                    .fillna(0)
                    .to_numpy(dtype=float)
                    > 0.5
                )
            xs = np.clip(
                np.rint(x_values[valid]).astype(np.int32),
                0,
                background.shape[1] - 1,
            )
            ys = np.clip(
                np.rint(y_values[valid]).astype(np.int32),
                0,
                background.shape[0] - 1,
            )
            np.add.at(occupancy, (ys, xs), 1.0)
        if not np.any(occupancy):
            raise ValueError("轨迹中没有可用于生成热度图的有效点")
        blur_size = max(9, round(min(background.shape[:2]) / 30))
        if blur_size % 2 == 0:
            blur_size += 1
        density = cv2.GaussianBlur(
            occupancy,
            (blur_size, blur_size),
            sigmaX=0,
            sigmaY=0,
        )
        normalized = cv2.normalize(
            density, None, 0, 255, cv2.NORM_MINMAX
        ).astype(np.uint8)
        colors = cv2.applyColorMap(normalized, cv2.COLORMAP_TURBO)
        alpha = (normalized.astype(np.float32) / 255.0 * 0.72)[..., None]
        image = (
            background.astype(np.float32) * (1.0 - alpha)
            + colors.astype(np.float32) * alpha
        ).astype(np.uint8)
        ok, encoded = cv2.imencode(".png", image)
        if not ok:
            raise ValueError("无法生成热度图")
        return Response(
            content=encoded.tobytes(),
            media_type="image/png",
            headers={
                "Cache-Control": "private, max-age=300",
                "X-BehaviorApp-Analysis-ID": str(analysis_id),
                "X-BehaviorApp-Artifact-Type": "heatmap_png",
            },
        )
    except (OSError, ValueError) as error:
        raise HTTPException(status_code=404, detail=str(error))


@router.post("/experiments/{experiment_id}/import/preview", summary="预览视频导入")
async def preview_import(
    experiment_id: int,
    request: WorkflowImportPreviewRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    experiment = await _experiment(db, experiment_id)
    return _service().preview_import(
        request.paths, experiment.paradigm, request.inspect_video
    )


@router.post("/experiments/{experiment_id}/import/confirm", summary="确认视频导入")
async def confirm_import(
    experiment_id: int,
    request: WorkflowImportConfirmRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    experiment = await _experiment(db, experiment_id)
    try:
        assigned = {
            item.mouse_id for item in experiment.experiment_mice
        }
        invalid = sorted({
            row.mouse_id for row in request.rows
            if row.mouse_id is not None and row.mouse_id not in assigned
        })
        if invalid:
            raise ValueError(f"视频绑定了未加入实验的小鼠: {invalid}")
        manifest = _service().confirm_import(
            experiment.id,
            experiment.project_id,
            experiment.paradigm,
            request.rows,
            request.ingestion_strategy,
            request.materialize,
        )
        await ObservationService(db).replace_workflow_imports(
            experiment, request.rows
        )
        experiment.status = manifest["state"]
        await db.commit()
        return manifest
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.put("/experiments/{experiment_id}/calibrations/{scope}", summary="保存范式标定")
async def set_calibration(
    experiment_id: int,
    scope: str,
    request: WorkflowCalibrationRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    experiment = await _experiment(db, experiment_id)
    try:
        manifest = _service().set_calibration(
            experiment.id,
            experiment.project_id,
            experiment.paradigm,
            scope,
            request.config,
            request.video_overrides,
        )
        if request.save_as_default:
            _service().save_calibration_template(
                experiment.project_id,
                experiment.paradigm,
                request.config,
            )
        experiment.status = manifest["state"]
        await db.commit()
        return manifest
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.post("/batch-configuration/apply", summary="将代表记录的标定和分析方案应用到同批记录")
async def apply_batch_configuration(
    request: WorkflowBatchConfigurationRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    source = await _experiment(db, request.source_experiment_id)
    records = list((await db.execute(
        select(ExperimentMouse, Experiment)
        .join(Experiment, Experiment.id == ExperimentMouse.experiment_id)
        .where(ExperimentMouse.id.in_(request.target_record_ids))
    )).all())
    found_ids = {record.id for record, _ in records}
    missing = sorted(set(request.target_record_ids) - found_ids)
    if missing:
        raise HTTPException(status_code=404, detail=f"逐鼠实验记录不存在: {missing}")
    invalid = [
        record.id for record, experiment in records
        if experiment.project_id != source.project_id
        or experiment.paradigm != source.paradigm
    ]
    if invalid:
        raise HTTPException(status_code=400, detail=f"批量配置只能应用到同项目同范式记录: {invalid}")

    calibration_config = None
    if request.apply_calibration:
        if source.paradigm == "BARNES":
            raise HTTPException(
                status_code=400,
                detail="Barnes 每只小鼠的目标逃生洞不同，不能整套复制标定；请逐鼠确认目标洞。",
            )
        source_manifest = _service().load_manifest(
            source.id, source.project_id, source.paradigm
        )
        calibration = (source_manifest.get("calibrations") or {}).get("experiment")
        calibration_config = (calibration or {}).get("config")
        if not calibration_config:
            raise HTTPException(status_code=409, detail="代表记录尚未完成装置标定")

    applied_at = datetime.now(timezone.utc).isoformat()
    target_experiments = {experiment.id: experiment for _, experiment in records}
    for experiment in target_experiments.values():
        if calibration_config is not None:
            _service().set_calibration(
                experiment.id,
                experiment.project_id,
                experiment.paradigm,
                "experiment",
                calibration_config,
                {},
            )
        experiment.params = {
            **(experiment.params or {}),
            "batch_analysis_plan": {
                "source_experiment_id": source.id,
                "tracking_params": request.tracking_params,
                "analysis_params": request.analysis_params,
                "applied_at": applied_at,
            },
        }
    await db.commit()
    return {
        "source_experiment_id": source.id,
        "target_record_count": len(records),
        "target_experiment_count": len(target_experiments),
        "calibration_applied": calibration_config is not None,
        "analysis_plan_applied": True,
        "applied_at": applied_at,
    }


@router.post("/experiments/{experiment_id}/analyze", summary="运行统一轨迹分析")
async def analyze(
    experiment_id: int,
    request: WorkflowAnalyzeRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    experiment = await _experiment(db, experiment_id)
    try:
        coordinator = AnalysisRunCoordinator(db)
        mouse = await coordinator.resolve_experiment_mouse(
            experiment, request.mouse_id, request.subject_label
        )
        if experiment.experiment_mice and mouse is None:
            raise ValueError("分析受试者未绑定到该实验的小鼠")
        readiness = None
        tracking_csv_path = request.tracking_csv_path
        tracking_csv_paths = request.tracking_csv_paths
        analysis_params = dict(request.params)
        effective_tracking_params = dict(request.tracking_params)
        use_automatic_tracking = (
            request.tracking_mode == "assigned_video"
            or (
                request.tracking_mode is None
                and request.tracking_data is None
                and not tracking_csv_path
                and not tracking_csv_paths
            )
        )
        if mouse is not None:
            observations = ObservationService(db)
            if not use_automatic_tracking:
                await observations.ensure_tracking_inputs(
                    experiment,
                    mouse,
                    tracking_data=request.tracking_data,
                    tracking_csv_path=tracking_csv_path,
                    tracking_csv_paths=tracking_csv_paths,
                )
            readiness = await observations.readiness(experiment, mouse.id)
            if not readiness["ready"]:
                raise HTTPException(
                    status_code=409,
                    detail={
                        "message": "实验输入尚未就绪",
                        **readiness,
                    },
                )
            layout_social_side = _three_chamber_layout_social_side(
                experiment, readiness
            )
            if layout_social_side is not None:
                service = _service()
                side_manifest = service.load_manifest(
                    experiment.id, experiment.project_id, experiment.paradigm
                )
                calibration = (
                    side_manifest.get("calibrations") or {}
                ).get("experiment")
                if calibration and calibration.get("config"):
                    current_config = calibration["config"]
                    if current_config.get("social_side") != layout_social_side:
                        service.set_calibration(
                            experiment.id,
                            experiment.project_id,
                            experiment.paradigm,
                            "experiment",
                            {
                                **current_config,
                                "social_side": layout_social_side,
                                "social_side_source": "acquisition_layout",
                            },
                            calibration.get("video_overrides") or {},
                        )
                analysis_params["social_side_layout"] = layout_social_side
                analysis_params["social_side_source"] = "acquisition_layout"
            if use_automatic_tracking:
                configured_backend = get_settings().compute_backend
                cuda_ready, _ = torch_cuda_status()
                if configured_backend == "cuda_opencv" and not cuda_ready:
                    raise ValueError(
                        "已配置 cuda_opencv，但当前 PyTorch CUDA 运行时不可用"
                    )
                if (
                    not effective_tracking_params.get("compute_backend")
                    and get_settings().gpu_worker_enabled
                    and cuda_ready
                    and configured_backend in {"auto", "cuda_opencv"}
                ):
                    effective_tracking_params["compute_backend"] = "cuda_opencv"
                (
                    tracking_csv_path,
                    tracking_csv_paths,
                    derived_params,
                    effective_tracking_params,
                ) = await coordinator.automatic_tracking_sources(
                    experiment,
                    readiness,
                    request.tracking_params,
                )
                analysis_params = {**derived_params, **analysis_params}
            analysis_unit_ids = observations.analysis_unit_ids(
                readiness, video_id=request.video_id
            )
        else:
            analysis_unit_ids = []
        experiment.status = "running"
        await db.commit()
        result = await coordinator.run_workflow_analysis(
            experiment,
            subject_label=request.subject_label,
            mouse_id=mouse.id if mouse else None,
            tracking_data=request.tracking_data,
            tracking_csv_path=tracking_csv_path,
            tracking_csv_paths=tracking_csv_paths,
            video_id=request.video_id,
            params=analysis_params,
            observation_unit_ids=analysis_unit_ids,
            tracking_parameters=effective_tracking_params,
        )
        if result.get("errors"):
            raise HTTPException(status_code=422, detail=result["errors"])
        manifest = coordinator.load_manifest(experiment)
        await coordinator.persist_available_analysis(experiment, result)
        experiment.status = manifest["state"]
        await db.commit()
        return result
    except HTTPException:
        await db.rollback()
        raise
    except (KeyError, OSError, ValueError) as error:
        experiment.status = "failed"
        await db.commit()
        raise HTTPException(status_code=400, detail=str(error))


@router.post(
    "/experiments/{experiment_id}/analyses/{analysis_id}/recalculate-three-chamber",
    summary="复用既有轨迹重新计算三箱左右侧指标",
)
async def recalculate_three_chamber(
    experiment_id: int,
    analysis_id: str,
    request: ThreeChamberRecalculateRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    experiment = await _experiment(db, experiment_id)
    if experiment.paradigm != "3CT":
        raise HTTPException(status_code=409, detail="该操作只适用于三箱社交实验")
    service = _service()
    manifest = service.load_manifest(
        experiment.id, experiment.project_id, experiment.paradigm
    )
    try:
        source = _manifest_analysis(manifest, analysis_id)
        tracking_paths = {
            str(phase): str(path)
            for phase, path in (source.get("tracking_artifacts") or {}).items()
            if path
        }
        if not tracking_paths:
            raise ValueError("该结果没有可复用的三阶段轨迹，请执行完整追踪分析")

        calibration = (manifest.get("calibrations") or {}).get("experiment")
        if not calibration or not calibration.get("config"):
            raise ValueError("当前实验尚未保存装置区域标定")
        next_config = {
            **calibration["config"],
            "social_side": request.social_side,
            "social_side_source": "result_recalculation",
        }
        service.set_calibration(
            experiment.id,
            experiment.project_id,
            experiment.paradigm,
            "experiment",
            next_config,
            calibration.get("video_overrides") or {},
        )
        result = service.analyze(
            experiment.id,
            experiment.project_id,
            experiment.paradigm,
            str(source.get("subject_label") or "unknown"),
            int(source["mouse_id"]) if source.get("mouse_id") is not None else None,
            tracking_data=None,
            tracking_csv_path=None,
            tracking_csv_paths=tracking_paths,
            video_id=source.get("video_id"),
            params={
                **(source.get("analysis_parameters") or {}),
                "social_side": request.social_side,
                "recalculated_from_analysis_id": analysis_id,
            },
            observation_unit_ids=source.get("observation_unit_ids") or [],
            tracking_parameters=source.get("tracking_parameters") or {},
        )
        if result.get("errors"):
            raise ValueError("；".join(str(item) for item in result["errors"]))
        result.setdefault("indicators", {})["social_side_used"] = request.social_side
        result["recalculated_from_analysis_id"] = analysis_id

        # The service has already persisted the manifest. Add the provenance
        # fields to the just-created record before mirroring it to the database.
        next_manifest = service.load_manifest(
            experiment.id, experiment.project_id, experiment.paradigm
        )
        stored = _manifest_analysis(next_manifest, str(result["id"]))
        stored["indicators"]["social_side_used"] = request.social_side
        stored["recalculated_from_analysis_id"] = analysis_id
        service.save_manifest(experiment.id, next_manifest)

        await AnalysisRunCoordinator(db).persist_available_analysis(
            experiment, stored
        )
        experiment.status = next_manifest["state"]
        await db.commit()
        return stored
    except (KeyError, OSError, ValueError) as error:
        await db.rollback()
        raise HTTPException(status_code=400, detail=str(error))


@router.get(
    "/experiments/{experiment_id}/mice/{mouse_id}/readiness",
    summary="检查逐鼠实验记录输入槽位是否完整",
)
async def experiment_readiness(
    experiment_id: int,
    mouse_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    experiment = await _experiment(db, experiment_id)
    try:
        return await ObservationService(db).readiness(experiment, mouse_id)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error))


@router.get("/experiments/{experiment_id}/results", summary="获取统一分析结果")
async def results(
    experiment_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    experiment = await _experiment(db, experiment_id)
    service = _service()
    manifest = service.enable_nonblocking_results(
        experiment.id, experiment.project_id, experiment.paradigm
    )
    for analysis in manifest.get("analyses", []):
        await AnalysisRunCoordinator(db).persist_available_analysis(
            experiment, analysis
        )
    persisted = list((await db.execute(
        select(DatabaseAnalysisResult)
        .where(DatabaseAnalysisResult.experiment_id == experiment.id)
        .order_by(DatabaseAnalysisResult.analysis_revision, DatabaseAnalysisResult.id)
    )).scalars().all())
    persisted_by_workflow_id = {
        str((item.indicators or {}).get("__workflow_analysis_id") or ""): item
        for item in persisted
    }
    latest_revision_by_mouse: dict[int, int] = {}
    for item in persisted:
        latest_revision_by_mouse[item.mouse_id] = max(
            latest_revision_by_mouse.get(item.mouse_id, 0),
            int(item.analysis_revision or 0),
        )
    analyses_payload = []
    for analysis in manifest.get("analyses", []):
        payload = dict(analysis)
        database_result = persisted_by_workflow_id.get(str(analysis.get("id") or ""))
        if database_result is not None:
            revision = int(database_result.analysis_revision or 1)
            payload["analysis_revision"] = revision
            payload["result_record_id"] = database_result.id
            payload["is_latest_revision"] = revision == latest_revision_by_mouse.get(
                database_result.mouse_id, revision
            )
        analyses_payload.append(payload)
    experiment.status = manifest["state"]
    await db.commit()
    return {
        "state": manifest["state"],
        "analyses": analyses_payload,
        "review_events": manifest["review_events"],
        "audit_log": manifest["audit_log"],
    }


@router.post("/experiments/{experiment_id}/reviews/{event_id}", summary="处理统一复核事件")
async def resolve_review(
    experiment_id: int,
    event_id: str,
    request: WorkflowReviewRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    experiment = await _experiment(db, experiment_id)
    try:
        result = _service().resolve_review(
            experiment.id,
            experiment.project_id,
            experiment.paradigm,
            event_id,
            request.action,
            request.corrected_value,
            request.note,
        )
        manifest = _service().load_manifest(
            experiment.id, experiment.project_id, experiment.paradigm
        )
        event = result["event"]
        analysis = next(
            (
                item for item in manifest.get("analyses", [])
                if item.get("id") == event.get("analysis_id")
            ),
            None,
        )
        if analysis is not None:
            await AnalysisRunCoordinator(db).persist_available_analysis(
                experiment, analysis
            )
        experiment.status = result["state"]
        await db.commit()
        return result
    except KeyError:
        raise HTTPException(status_code=404, detail="复核事件不存在")
