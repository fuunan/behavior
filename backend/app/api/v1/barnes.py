"""Barnes 迷宫工作流 API。"""
from __future__ import annotations

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.deps import get_current_user
from backend.app.config import get_settings
from backend.app.models.base import get_db
from backend.app.models.experiment import AnalysisResult as DatabaseAnalysisResult
from backend.app.models.experiment import Experiment, ExperimentMouse
from backend.app.models.mouse import Mouse
from backend.app.models.user import User
from backend.app.schemas.barnes import (
    BarnesAnalyzeRequest,
    BarnesCalibrationRequest,
    BarnesImportConfirmRequest,
    BarnesImportPreviewRequest,
    BarnesReviewResolveRequest,
)
from backend.app.services.barnes_service import BarnesService
from backend.app.services.observation_service import ObservationService
from backend.app.services.workflow_service import WorkflowService
from backend.app.storage.local import LocalFileStore

router = APIRouter()


def _service() -> BarnesService:
    return BarnesService(LocalFileStore(get_settings().file_storage_root))


async def _require_barnes(db: AsyncSession, experiment_id: int) -> Experiment:
    result = await db.execute(select(Experiment).where(Experiment.id == experiment_id))
    experiment = result.scalar_one_or_none()
    if experiment is None:
        raise HTTPException(status_code=404, detail="实验不存在")
    if experiment.paradigm != "BARNES":
        raise HTTPException(status_code=400, detail="该实验不是 Barnes 范式")
    return experiment


async def _persist_available_barnes_analysis(
    db: AsyncSession,
    experiment: Experiment,
    analysis: dict,
) -> bool:
    if analysis.get("review_status") not in {"available", "accepted"}:
        return False
    mouse_id = analysis.get("mouse_id")
    if mouse_id is None:
        return False
    membership = (
        await db.execute(
            select(ExperimentMouse).where(
                ExperimentMouse.experiment_id == experiment.id,
                ExperimentMouse.mouse_id == int(mouse_id),
            )
        )
    ).scalar_one_or_none()
    if membership is None:
        raise ValueError("可用 Barnes 分析找不到对应的逐鼠实验记录")
    existing = list(
        (
            await db.execute(
                select(DatabaseAnalysisResult).where(
                    DatabaseAnalysisResult.experiment_record_id == membership.id
                )
            )
        ).scalars().all()
    )
    workflow_analysis_id = str(analysis["id"])
    if any(
        str((item.indicators or {}).get("__workflow_analysis_id") or "")
        == workflow_analysis_id
        for item in existing
    ):
        return False
    revision = max(
        (int(item.analysis_revision or 0) for item in existing),
        default=0,
    ) + 1
    db.add(DatabaseAnalysisResult(
        experiment_id=experiment.id,
        mouse_id=int(mouse_id),
        experiment_record_id=membership.id,
        paradigm="BARNES",
        observation_unit_ids=analysis.get("observation_unit_ids") or [],
        analysis_revision=revision,
        indicators={
            "__workflow_analysis_id": workflow_analysis_id,
            "__workflow_video_id": analysis.get("video_id"),
            **(analysis.get("indicators") or {}),
        },
    ))
    membership.status = "analyzed"
    await db.flush()
    return True


@router.get("/experiments/{experiment_id}", summary="获取 Barnes 工作流状态")
async def get_workflow(
    experiment_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    experiment = await _require_barnes(db, experiment_id)
    service = _service()
    manifest = service.enable_nonblocking_results(
        experiment_id, experiment.project_id
    )
    for analysis in manifest.get("analyses", []):
        await _persist_available_barnes_analysis(db, experiment, analysis)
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
    experiment.status = manifest.get("state", "completed")
    await db.commit()
    template = WorkflowService(
        LocalFileStore(get_settings().file_storage_root)
    ).load_calibration_template(experiment.project_id, experiment.paradigm)
    manifest["calibration_template"] = template
    manifest["analyses"] = analyses_payload
    return manifest


@router.post("/experiments/{experiment_id}/import/preview", summary="预览 Barnes 视频导入")
async def preview_import(
    experiment_id: int,
    request: BarnesImportPreviewRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await _require_barnes(db, experiment_id)
    return _service().preview_import(request.paths, request.inspect_video)


@router.post("/experiments/{experiment_id}/import/confirm", summary="确认 Barnes 视频导入")
async def confirm_import(
    experiment_id: int,
    request: BarnesImportConfirmRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    experiment = await _require_barnes(db, experiment_id)
    if experiment.project_id != request.project_id:
        raise HTTPException(status_code=400, detail="project_id 与实验不匹配")
    try:
        assigned = {item.mouse_id for item in experiment.experiment_mice}
        invalid = sorted({
            row.mouse_id for row in request.rows
            if row.mouse_id is not None and row.mouse_id not in assigned
        })
        if invalid:
            raise ValueError(f"视频绑定了未加入实验的小鼠: {invalid}")
        manifest = _service().confirm_import(
            experiment_id,
            request.project_id,
            request.rows,
            request.ingestion_strategy,
            request.materialize,
        )
        await ObservationService(db).replace_workflow_imports(
            experiment,
            request.rows,
            manifest.get("videos") or [],
        )
        return manifest
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.put("/experiments/{experiment_id}/calibrations/{mouse_label}", summary="保存逐鼠 Barnes 标定")
async def set_calibration(
    experiment_id: int,
    mouse_label: str,
    request: BarnesCalibrationRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    experiment = await _require_barnes(db, experiment_id)
    try:
        barnes_service = _service()
        manifest = barnes_service.set_calibration(
            experiment_id, mouse_label, request
        )
        workflow_config = {
            "arena": request.arena,
            "holes": [hole.model_dump() for hole in request.holes],
            "target_hole": request.target_hole,
            "pixel2cm": request.pixel2cm,
            "max_duration_sec": request.max_duration_sec,
            "start_rule": request.start_rule,
            "end_rule": request.end_rule,
            "_canvas": request.canvas_size,
            "scale_line": request.scale_line,
        }
        WorkflowService(barnes_service.store).set_calibration(
            experiment.id,
            experiment.project_id,
            experiment.paradigm,
            mouse_label,
            workflow_config,
            request.video_overrides,
        )
        if request.save_as_default:
            WorkflowService(barnes_service.store).save_calibration_template(
                experiment.project_id,
                experiment.paradigm,
                workflow_config,
            )
        return manifest
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.post("/experiments/{experiment_id}/analyze", summary="运行 Barnes 轨迹分析")
async def analyze(
    experiment_id: int,
    request: BarnesAnalyzeRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    experiment = await _require_barnes(db, experiment_id)
    try:
        mouse = None
        if request.mouse_id is not None or experiment.experiment_mice:
            query = (
                select(Mouse)
                .join(ExperimentMouse, ExperimentMouse.mouse_id == Mouse.id)
                .where(ExperimentMouse.experiment_id == experiment.id)
            )
            if request.mouse_id is not None:
                query = query.where(Mouse.id == request.mouse_id)
            else:
                query = query.where(Mouse.mouse_id == request.mouse_label)
            mouse = (await db.execute(query)).scalar_one_or_none()
            if experiment.experiment_mice and mouse is None:
                raise ValueError("分析受试者未绑定到该实验的小鼠")
        if request.tracking_data is not None:
            tracking = pd.DataFrame(request.tracking_data)
        else:
            tracking = pd.read_csv(request.tracking_csv_path)
        readiness = None
        if mouse is not None:
            observations = ObservationService(db)
            await observations.ensure_tracking_inputs(
                experiment,
                mouse,
                tracking_data=request.tracking_data,
                tracking_csv_path=request.tracking_csv_path,
            )
            readiness = await observations.readiness(experiment, mouse.id)
            if not readiness["ready"]:
                raise HTTPException(
                    status_code=409,
                    detail={"message": "实验输入尚未就绪", **readiness},
                )
            analysis_unit_ids = observations.analysis_unit_ids(
                readiness, video_id=request.video_id
            )
        else:
            analysis_unit_ids = []
        result = _service().analyze(
            experiment_id,
            request.mouse_label,
            tracking,
            request.video_id,
            request.params,
            mouse.id if mouse else None,
            analysis_unit_ids,
        )
        if result.get("errors"):
            raise HTTPException(status_code=422, detail=result["errors"])
        await _persist_available_barnes_analysis(db, experiment, result)
        experiment.status = "completed"
        if mouse is not None:
            membership = await db.execute(
                select(ExperimentMouse).where(
                    ExperimentMouse.experiment_id == experiment.id,
                    ExperimentMouse.mouse_id == mouse.id,
                )
            )
            experiment_record = membership.scalar_one()
            experiment_record.status = "analyzed"
        await db.commit()
        return result
    except HTTPException:
        raise
    except (OSError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.post("/experiments/{experiment_id}/reviews/{event_id}", summary="修订 Barnes 行为事件")
async def resolve_review(
    experiment_id: int,
    event_id: str,
    request: BarnesReviewResolveRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    experiment = await _require_barnes(db, experiment_id)
    try:
        event = _service().resolve_review(experiment_id, event_id, request)
        manifest = _service().load_manifest(experiment_id, experiment.project_id)
        analysis = next(
            (
                item for item in manifest.get("analyses", [])
                if item.get("id") == event.get("analysis_id")
            ),
            None,
        )
        if analysis is not None:
            await _persist_available_barnes_analysis(db, experiment, analysis)
        experiment.status = "completed"
        await db.commit()
        return event
    except KeyError:
        raise HTTPException(status_code=404, detail="复核事件不存在")
    except ValueError as error:
        await db.rollback()
        raise HTTPException(status_code=400, detail=str(error))


@router.get("/experiments/{experiment_id}/results", summary="获取 Barnes 结果")
async def get_results(
    experiment_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    experiment = await _require_barnes(db, experiment_id)
    service = _service()
    manifest = service.enable_nonblocking_results(
        experiment_id, experiment.project_id
    )
    for analysis in manifest.get("analyses", []):
        await _persist_available_barnes_analysis(db, experiment, analysis)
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
    experiment.status = manifest.get("state", "completed")
    await db.commit()
    return {
        "analyses": analyses_payload,
        "review_events": manifest["review_events"],
        "audit_log": manifest["audit_log"],
    }
