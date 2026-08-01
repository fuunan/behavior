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
from backend.app.models.analysis_batch import AnalysisJob
from backend.app.models.user import User
from backend.app.models.ml import MlModelVersion
from backend.app.schemas.barnes import (
    BarnesAnalyzeRequest,
    BarnesCalibrationRequest,
    BarnesImportConfirmRequest,
    BarnesImportPreviewRequest,
    BarnesReviewResolveRequest,
)
from backend.app.schemas.barnes_ml import (
    BarnesMlAnnotationConfirmRequest,
    BarnesMlDatasetCreateRequest,
    BarnesMlEvaluateRequest,
    BarnesMlInferenceRequest,
    BarnesMlPublishRequest,
    BarnesMlSuggestionRequest,
    BarnesMlTrainRequest,
)
from backend.app.services.barnes_service import BarnesService
from backend.app.services.analysis_run_service import AnalysisRunCoordinator
from backend.app.services.observation_service import ObservationService
from backend.app.services.workflow_service import WorkflowService
from backend.app.services.analysis_job_lifecycle_service import AnalysisJobLifecycleService
from backend.app.services.barnes_ml_service import (
    BarnesMlService,
    _job_payload,
    annotation_payload,
    dataset_payload,
    inference_payload,
    model_payload,
)
from backend.app.services.barnes_ml_worker import dispatch_barnes_ml_job
from backend.app.storage.local import LocalFileStore

router = APIRouter()


def _service() -> BarnesService:
    return BarnesService(LocalFileStore(get_settings().file_storage_root))


def _ml_service(db: AsyncSession) -> BarnesMlService:
    return BarnesMlService(
        db,
        LocalFileStore(get_settings().file_storage_root),
    )


async def _require_barnes(db: AsyncSession, experiment_id: int) -> Experiment:
    result = await db.execute(select(Experiment).where(Experiment.id == experiment_id))
    experiment = result.scalar_one_or_none()
    if experiment is None:
        raise HTTPException(status_code=404, detail="实验不存在")
    if experiment.paradigm != "BARNES":
        raise HTTPException(status_code=400, detail="该实验不是 Barnes 范式")
    return experiment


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
        await AnalysisRunCoordinator(db).persist_available_analysis(
            experiment,
            analysis,
            require_record=True,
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
        await AnalysisRunCoordinator(db).persist_available_analysis(
            experiment,
            result,
            require_record=True,
        )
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
            await AnalysisRunCoordinator(db).persist_available_analysis(
                experiment,
                analysis,
                require_record=True,
            )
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
        await AnalysisRunCoordinator(db).persist_available_analysis(
            experiment,
            analysis,
            require_record=True,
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
    experiment.status = manifest.get("state", "completed")
    await db.commit()
    return {
        "analyses": analyses_payload,
        "review_events": manifest["review_events"],
        "audit_log": manifest["audit_log"],
    }


# ---------------------------------------------------------------------------
# Barnes ML auxiliary calibration vertical slice
# ---------------------------------------------------------------------------


@router.get("/experiments/{experiment_id}/ml/contract", summary="读取 Barnes ML 标定输入契约")
async def get_ml_contract(
    experiment_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await _require_barnes(db, experiment_id)
    return _ml_service(db).contract()


@router.post(
    "/experiments/{experiment_id}/ml/datasets",
    status_code=201,
    summary="从显式 ObservationUnit 创建 Barnes ML 数据集",
)
async def create_ml_dataset(
    experiment_id: int,
    request: BarnesMlDatasetCreateRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        dataset = await _ml_service(db).create_dataset(
            experiment_id,
            name=request.name,
            observation_unit_ids=request.observation_unit_ids,
            dataset_key=request.dataset_key,
            annotation_kind=request.annotation_kind,
            metadata=request.metadata,
            created_by=user.id if user else None,
        )
        await db.commit()
        return dataset_payload(dataset)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.get(
    "/experiments/{experiment_id}/ml/datasets/{dataset_id}",
    summary="读取 Barnes ML 数据集及标注",
)
async def get_ml_dataset(
    experiment_id: int,
    dataset_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        dataset = await _ml_service(db).get_dataset(experiment_id, dataset_id)
        return dataset_payload(dataset)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@router.post(
    "/experiments/{experiment_id}/ml/datasets/{dataset_id}/suggestions",
    summary="生成 Barnes 标定模型建议",
)
async def suggest_ml_annotations(
    experiment_id: int,
    dataset_id: int,
    request: BarnesMlSuggestionRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        dataset = await _ml_service(db).suggest_annotations(
            experiment_id, dataset_id, algorithm=request.algorithm
        )
        await db.commit()
        return dataset_payload(dataset)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post(
    "/experiments/{experiment_id}/ml/datasets/{dataset_id}/freeze",
    summary="冻结 Barnes ML 数据集版本",
)
async def freeze_ml_dataset(
    experiment_id: int,
    dataset_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        dataset = await _ml_service(db).freeze_dataset(experiment_id, dataset_id)
        await db.commit()
        return dataset_payload(dataset)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post(
    "/experiments/{experiment_id}/ml/annotations/{annotation_id}/confirm",
    summary="人工确认 Barnes ML 标定建议并写入正式标定",
)
async def confirm_ml_annotation(
    experiment_id: int,
    annotation_id: int,
    request: BarnesMlAnnotationConfirmRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        annotation = await _ml_service(db).confirm_annotation(
            experiment_id,
            annotation_id,
            calibration_payload=request.calibration.model_dump(),
            note=request.note,
            confirmed_by=user.id if user else None,
        )
        return annotation_payload(annotation)
    except ValueError as error:
        await db.rollback()
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post(
    "/experiments/{experiment_id}/ml/models/train",
    status_code=202,
    summary="创建 Barnes 标定模型训练任务",
)
async def train_ml_model(
    experiment_id: int,
    request: BarnesMlTrainRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        service = _ml_service(db)
        model, job = await service.create_training_job(
            experiment_id,
            dataset_id=request.dataset_id,
            model_key=request.model_key,
            version_label=request.version_label,
            model_type=request.model_type,
            created_by=user.id if user else None,
        )
        await db.commit()
        try:
            dispatch_barnes_ml_job(job.id)
        except RuntimeError as error:
            raise HTTPException(status_code=503, detail=str(error)) from error
        return {"model": model_payload(model), "job": _job_payload(job)}
    except HTTPException:
        raise
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post(
    "/experiments/{experiment_id}/ml/models/{model_version_id}/evaluate",
    status_code=202,
    summary="创建 Barnes 模型评估任务",
)
async def evaluate_ml_model(
    experiment_id: int,
    model_version_id: int,
    request: BarnesMlEvaluateRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if request.model_version_id != model_version_id:
        raise HTTPException(status_code=422, detail="路径中的模型版本与请求体不一致")
    try:
        service = _ml_service(db)
        model, job = await service.create_evaluation_job(
            experiment_id,
            model_version_id=model_version_id,
            created_by=user.id if user else None,
        )
        await db.commit()
        try:
            dispatch_barnes_ml_job(job.id)
        except RuntimeError as error:
            raise HTTPException(status_code=503, detail=str(error)) from error
        return {"model": model_payload(model), "job": _job_payload(job)}
    except HTTPException:
        raise
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.get(
    "/experiments/{experiment_id}/ml/models/{model_version_id}",
    summary="读取 Barnes ML 模型版本",
)
async def get_ml_model(
    experiment_id: int,
    model_version_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        model = await _ml_service(db)._get_model(experiment_id, model_version_id)
        return model_payload(model)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@router.post(
    "/experiments/{experiment_id}/ml/models/{model_version_id}/publish",
    summary="发布通过评估的 Barnes 模型版本",
)
async def publish_ml_model(
    experiment_id: int,
    model_version_id: int,
    request: BarnesMlPublishRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if request.model_version_id != model_version_id:
        raise HTTPException(status_code=422, detail="路径中的模型版本与请求体不一致")
    try:
        model = await _ml_service(db).publish_model(
            experiment_id,
            model_version_id=model_version_id,
            published_by=user.id if user else None,
            approval_note=request.approval_note,
        )
        await db.commit()
        return model_payload(model)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post(
    "/experiments/{experiment_id}/ml/inference",
    status_code=202,
    summary="使用已发布 Barnes 模型创建推理任务",
)
async def create_ml_inference(
    experiment_id: int,
    request: BarnesMlInferenceRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        service = _ml_service(db)
        run, job = await service.create_inference_job(
            experiment_id,
            model_version_id=request.model_version_id,
            observation_unit_id=request.observation_unit_id,
            created_by=user.id if user else None,
        )
        await db.commit()
        try:
            dispatch_barnes_ml_job(job.id)
        except RuntimeError as error:
            raise HTTPException(status_code=503, detail=str(error)) from error
        return {"inference": inference_payload(run), "job": _job_payload(job)}
    except HTTPException:
        raise
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.get(
    "/experiments/{experiment_id}/ml/inference/{inference_id}",
    summary="读取 Barnes ML 推理结果",
)
async def get_ml_inference(
    experiment_id: int,
    inference_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        run = await _ml_service(db).get_inference(experiment_id, inference_id)
        return inference_payload(run)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@router.get(
    "/experiments/{experiment_id}/ml/jobs/{job_id}",
    summary="读取 Barnes ML 任务状态",
)
async def get_ml_job(
    experiment_id: int,
    job_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    job = (await db.execute(select(AnalysisJob).where(
        AnalysisJob.id == job_id,
        AnalysisJob.experiment_id == experiment_id,
        AnalysisJob.job_type.like("barnes.%"),
    ))).scalar_one_or_none()
    if job is None:
        raise HTTPException(status_code=404, detail="Barnes ML 任务不存在")
    return _job_payload(job)


@router.post(
    "/experiments/{experiment_id}/ml/jobs/{job_id}/cancel",
    summary="取消 Barnes ML 任务",
)
async def cancel_ml_job(
    experiment_id: int,
    job_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    job = (await db.execute(select(AnalysisJob).where(
        AnalysisJob.id == job_id,
        AnalysisJob.experiment_id == experiment_id,
        AnalysisJob.job_type.like("barnes.%"),
    ))).scalar_one_or_none()
    if job is None:
        raise HTTPException(status_code=404, detail="Barnes ML 任务不存在")
    await AnalysisJobLifecycleService(db).request_cancel(job.id)
    await db.commit()
    return _job_payload(job)
