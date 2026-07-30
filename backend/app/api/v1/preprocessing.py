"""独立视频预处理工作台及项目分配 API。"""
from datetime import datetime, timezone
from fastapi import (
    APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.deps import get_current_user
from backend.app.config import get_settings
from backend.app.models.base import get_db
from backend.app.models.preprocessing import (
    AssetAssignment, PreprocessOutput, PreprocessRecipe, PreprocessRun,
    RawAcquisition, RawRecording,
)
from backend.app.models.user import User
from backend.app.services.project_service import ProjectService
from backend.app.schemas.preprocessing import (
    AssetAssignmentCreate, AssignmentDraftConfirmRequest,
    PreprocessBatchExecuteRequest,
    PreprocessExecuteRequest, PreprocessRecipeCreate, RecordingRegisterRequest,
    PreviewManifestRequest, SegmentValidationRequest,
    RawAcquisitionCreate, RawAcquisitionUpdate, RawRecordingUpdate,
)
from backend.app.services.preprocessing_service import (
    PreprocessingService, PreviewGenerationError,
)
from backend.app.storage.local import LocalFileStore

router = APIRouter()
_BATCH_PROGRESS: dict[str, dict] = {}


def _progress_payload(job_id: str) -> dict | None:
    item = _BATCH_PROGRESS.get(job_id)
    return dict(item) if item is not None else None


def _service(db: AsyncSession) -> PreprocessingService:
    settings = get_settings()
    return PreprocessingService(
        db,
        LocalFileStore(settings.file_storage_root),
        settings.raw_library_root,
    )


def _recording_payload(item: RawRecording) -> dict:
    return {
        "id": item.id,
        "project_id": item.project_id,
        "original_path": item.original_path,
        "filename": item.filename,
        "relative_path": item.relative_path or item.filename,
        "source_kind": item.source_kind,
        "upload_batch_id": item.upload_batch_id,
        "acquisition_id": item.acquisition_id,
        "storage_key": item.storage_key,
        "display_name": item.display_name or item.filename,
        "captured_at": item.captured_at,
        "notes": item.notes or "",
        "tags": item.tags or [],
        "file_size": item.file_size,
        "checksum": item.checksum,
        "media_info": item.media_info or {},
        "status": item.status,
        "created_at": item.created_at,
    }


def _acquisition_payload(item: RawAcquisition) -> dict:
    return {
        "id": item.id,
        "project_id": item.project_id,
        "name": item.name,
        "paradigm": item.paradigm,
        "acquired_at": item.acquired_at,
        "status": item.status,
        "notes": item.notes or "",
        "assignment_rules": item.assignment_rules or [],
        "created_by": item.created_by,
        "created_at": item.created_at,
        "updated_at": item.updated_at,
    }


def _recipe_payload(item: PreprocessRecipe) -> dict:
    return {
        "id": item.id,
        "project_id": item.project_id,
        "name": item.name,
        "operations": item.operations or [],
        "materialize": item.materialize,
        "schema_version": item.schema_version,
        "created_at": item.created_at,
    }


def _run_payload(item: PreprocessRun) -> dict:
    return {
        "id": item.id,
        "recording_id": item.recording_id,
        "recipe_id": item.recipe_id,
        "status": item.status,
        "error_message": item.error_message,
        "provenance": item.provenance or {},
        "created_at": item.created_at,
    }


def _output_payload(item: PreprocessOutput) -> dict:
    return {
        "id": item.id,
        "run_id": item.run_id,
        "recording_id": item.recording_id,
        "name": item.name,
        "file_path": item.file_path,
        "is_virtual": item.is_virtual,
        "transformation": item.transformation or {},
        "mask_path": (item.transformation or {}).get("mask_path"),
        "media_info": item.media_info or {},
        "checksum": item.checksum,
        "qc_status": item.qc_status,
        "created_at": item.created_at,
    }


def _assignment_payload(item: AssetAssignment) -> dict:
    return {
        "id": item.id,
        "output_id": item.output_id,
        "experiment_id": item.experiment_id,
        "mouse_id": item.mouse_id,
        "experiment_record_id": item.experiment_record_id,
        "observation_unit_id": item.observation_unit_id,
        "slot_key": item.slot_key,
        "session_number": item.session_number,
        "trial_number": item.trial_number,
        "assignment_note": item.assignment_note,
        "role": item.role,
        "phase": item.phase,
        "trial": item.trial,
        "status": item.status,
        "created_at": item.created_at,
    }


@router.post("/recordings/register", summary="登记并检查原始录像")
async def register_recordings(
    request: RecordingRegisterRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        items = await _service(db).register_recordings(
            request.project_id, request.paths
        )
        return [_recording_payload(item) for item in items]
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.post("/recordings/upload-folder", summary="从系统文件夹弹窗上传嵌套视频")
async def upload_recording_folder(
    project_id: int | None = Form(default=None),
    relative_paths: list[str] = Form(...),
    files: list[UploadFile] = File(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        target_project_id = project_id
        if target_project_id is None:
            staging = await ProjectService(
                db
            ).get_or_create_preprocessing_staging(user)
            target_project_id = staging.id
        items = await _service(db).upload_recordings(
            target_project_id, files, relative_paths
        )
        return [_recording_payload(item) for item in items]
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.get("/recordings", summary="列出项目原始录像")
async def list_recordings(
    project_id: int | None = Query(default=None),
    include_deleted: bool = Query(default=False),
    q: str = Query(default=""),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    items = await _service(db).list_recordings(
        project_id, include_deleted=include_deleted, query_text=q
    )
    return [_recording_payload(item) for item in items]


@router.get("/recordings/library-info", summary="读取项目 Raw 素材区状态")
async def raw_library_info(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    service = _service(db)
    active = await service.list_recordings()
    return {
        "root": str(service.raw_library_root),
        "recording_count": len(active),
        "storage_mode": "project_relative",
        "originals_read_only": True,
    }


@router.post("/recordings/sync-library", summary="登记项目 raw/originals 中的现有视频")
async def sync_raw_library(
    project_id: int | None = Query(default=None),
    acquisition_id: int | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        target_project_id = project_id
        if target_project_id is None:
            staging = await ProjectService(
                db
            ).get_or_create_preprocessing_staging(user)
            target_project_id = staging.id
        items = await _service(db).sync_library(
            target_project_id, acquisition_id=acquisition_id
        )
        return [_recording_payload(item) for item in items]
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.patch("/recordings/{recording_id}", summary="修改 Raw 素材档案信息")
async def update_raw_recording(
    recording_id: int,
    request: RawRecordingUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        item = await _service(db).update_recording(
            recording_id, request.model_dump(exclude_unset=True)
        )
        return _recording_payload(item)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error))


@router.delete("/recordings/{recording_id}", summary="安全删除未被引用的 Raw 素材")
async def delete_raw_recording(
    recording_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        item = await _service(db).delete_recording(recording_id)
        return _recording_payload(item)
    except ValueError as error:
        message = str(error)
        raise HTTPException(
            status_code=409 if "不能删除" in message else 404,
            detail=message,
        )


@router.get("/recordings/{recording_id}/lineage", summary="读取原片到小鼠实验的完整去向")
async def raw_recording_lineage(
    recording_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        return await _service(db).recording_lineage(recording_id)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error))


@router.post("/acquisitions", summary="创建 Raw 采集记录与自动分配规则")
async def create_raw_acquisition(
    request: RawAcquisitionCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        item = await _service(db).create_acquisition(
            **request.model_dump(),
            created_by=user.id,
        )
        return _acquisition_payload(item)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.get("/acquisitions", summary="列出 Raw 采集记录")
async def list_raw_acquisitions(
    project_id: int | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    items = await _service(db).list_acquisitions(project_id)
    return [_acquisition_payload(item) for item in items]


@router.patch("/acquisitions/{acquisition_id}", summary="修改 Raw 采集记录")
async def update_raw_acquisition(
    acquisition_id: int,
    request: RawAcquisitionUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        item = await _service(db).update_acquisition(
            acquisition_id,
            request.model_dump(exclude_unset=True),
        )
        return _acquisition_payload(item)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.get(
    "/acquisitions/{acquisition_id}/assignment-drafts",
    summary="按已确认采集信息生成自动分配草稿",
)
async def raw_acquisition_assignment_drafts(
    acquisition_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        return await _service(db).acquisition_drafts(acquisition_id)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error))


@router.post(
    "/acquisitions/{acquisition_id}/assignment-drafts/confirm",
    summary="批量确认采集记录生成的分配草稿",
)
async def confirm_raw_acquisition_assignment_drafts(
    acquisition_id: int,
    request: AssignmentDraftConfirmRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        items = await _service(db).confirm_acquisition_drafts(
            acquisition_id,
            request.output_ids,
            assigned_by=user.id,
        )
        return [_assignment_payload(item) for item in items]
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.get(
    "/recordings/{recording_id}/preview-frame",
    summary="读取原始录像首帧用于裁剪和掩膜绘制",
)
async def preview_recording_frame(
    recording_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        content = await _service(db).preview_frame(recording_id)
        return Response(
            content=content,
            media_type="image/jpeg",
            headers={"Cache-Control": "private, max-age=60"},
        )
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error))


@router.get(
    "/recordings/{recording_id}/preview-manifest",
    summary="读取原始录像时间轴预览数据",
)
async def preview_manifest(
    recording_id: int,
    sample_interval_sec: float = Query(1.0, ge=0.25, le=10.0),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        return await _service(db).preview_manifest(
            recording_id, sample_interval_sec
        )
    except PreviewGenerationError as error:
        raise HTTPException(
            status_code=error.status_code,
            detail={
                "code": error.code,
                "message": error.message,
                "retryable": error.retryable,
            },
        )
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error))


@router.post(
    "/recordings/{recording_id}/cut-candidates",
    summary="计算原始录像候选切点",
)
async def cut_candidates(
    recording_id: int,
    request: PreviewManifestRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        return await _service(db).preview_manifest(
            recording_id, request.sample_interval_sec
        )
    except PreviewGenerationError as error:
        raise HTTPException(
            status_code=error.status_code,
            detail={
                "code": error.code,
                "message": error.message,
                "retryable": error.retryable,
            },
        )
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error))


@router.get(
    "/recordings/{recording_id}/frame",
    summary="读取原始录像指定时间帧",
)
async def recording_frame(
    recording_id: int,
    time_sec: float = Query(0.0, ge=0.0),
    max_width: int = Query(960, ge=240, le=1920),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        content = await _service(db).preview_frame_at(
            recording_id, time_sec, max_width
        )
        return Response(
            content=content,
            media_type="image/jpeg",
            headers={"Cache-Control": "private, max-age=30"},
        )
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error))


@router.post(
    "/recipes/validate-segments",
    summary="校验预处理技术时间段",
)
async def validate_segments(
    request: SegmentValidationRequest,
    user: User = Depends(get_current_user),
):
    duration = float(request.duration_sec)
    normalized = []
    errors = []
    for index, segment in enumerate(request.segments, start=1):
        try:
            start = float(segment.get("start_sec"))
            end = float(segment.get("end_sec"))
        except (TypeError, ValueError):
            errors.append({"index": index, "message": "开始和结束时间必须是数字"})
            continue
        if start < 0 or end <= start or end > duration:
            errors.append({
                "index": index,
                "message": f"时间段必须位于 0–{duration:.3f} 秒内且结束时间大于开始时间",
            })
            continue
        normalized.append({
            "label": str(segment.get("label") or f"T{index:02d}"),
            "start_sec": round(start, 3),
            "end_sec": round(end, 3),
        })
    ordered = sorted(normalized, key=lambda item: item["start_sec"])
    for previous, current in zip(ordered, ordered[1:]):
        if current["start_sec"] < previous["end_sec"]:
            errors.append({
                "index": normalized.index(current) + 1,
                "message": f"{previous['label']} 与 {current['label']} 存在重叠",
            })
    return {
        "valid": not errors,
        "segments": ordered,
        "errors": errors,
        "estimated_segment_count": len(ordered),
    }


@router.post("/recipes", summary="创建可复用预处理配方")
async def create_recipe(
    request: PreprocessRecipeCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        target_project_id = request.project_id
        if target_project_id is None:
            staging = await ProjectService(
                db
            ).get_or_create_preprocessing_staging(user)
            target_project_id = staging.id
        item = await _service(db).create_recipe(
            target_project_id,
            request.name,
            request.operations,
            request.materialize,
        )
        return _recipe_payload(item)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.get("/recipes", summary="列出预处理配方")
async def list_recipes(
    project_id: int | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    items = await _service(db).list_recipes(project_id)
    return [_recipe_payload(item) for item in items]


@router.post("/runs", summary="执行视频预处理")
async def execute_preprocessing(
    request: PreprocessExecuteRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        run, outputs = await _service(db).execute(
            request.recording_id, request.recipe_id
        )
        return {
            "run": _run_payload(run),
            "outputs": [_output_payload(item) for item in outputs],
        }
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.post("/runs/batch", summary="对多份录像执行同一预处理配方")
async def execute_preprocessing_batch(
    request: PreprocessBatchExecuteRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    runs = []
    outputs = []
    job_id = request.job_id
    if job_id:
        if len(_BATCH_PROGRESS) >= 100:
            oldest = next(iter(_BATCH_PROGRESS))
            _BATCH_PROGRESS.pop(oldest, None)
        _BATCH_PROGRESS[job_id] = {
            "job_id": job_id,
            "status": "running",
            "percent": 0,
            "completed_recordings": 0,
            "total_recordings": len(request.recording_ids),
            "current_recording_id": None,
            "current_relative_path": "",
            "error": "",
            "started_at": datetime.now(timezone.utc).isoformat(),
        }
    try:
        total = len(request.recording_ids)
        for index, recording_id in enumerate(request.recording_ids):
            recording = await db.get(RawRecording, recording_id)
            if job_id:
                progress = _BATCH_PROGRESS[job_id]
                progress["current_recording_id"] = recording_id
                progress["current_relative_path"] = (
                    (recording.relative_path or recording.filename)
                    if recording is not None else str(recording_id)
                )

            def report_recording(
                ratio: float,
                recording_index: int = index,
            ) -> None:
                if job_id and job_id in _BATCH_PROGRESS:
                    _BATCH_PROGRESS[job_id]["percent"] = round(
                        (recording_index + ratio) / total * 100, 1
                    )

            run, items = await _service(db).execute(
                recording_id,
                request.recipe_id,
                progress_callback=report_recording if job_id else None,
            )
            runs.append(_run_payload(run))
            outputs.extend(_output_payload(item) for item in items)
            if job_id:
                _BATCH_PROGRESS[job_id]["completed_recordings"] = index + 1
        if job_id:
            _BATCH_PROGRESS[job_id].update({
                "status": "completed",
                "percent": 100.0,
                "current_recording_id": None,
                "current_relative_path": "",
                "completed_at": datetime.now(timezone.utc).isoformat(),
            })
        return {"job_id": job_id, "runs": runs, "outputs": outputs}
    except ValueError as error:
        if job_id and job_id in _BATCH_PROGRESS:
            _BATCH_PROGRESS[job_id].update({
                "status": "failed",
                "error": str(error),
                "completed_at": datetime.now(timezone.utc).isoformat(),
            })
        raise HTTPException(status_code=400, detail=str(error))
    except Exception as error:
        if job_id and job_id in _BATCH_PROGRESS:
            _BATCH_PROGRESS[job_id].update({
                "status": "failed",
                "error": str(error),
                "completed_at": datetime.now(timezone.utc).isoformat(),
            })
        raise


@router.get("/runs/batch-progress/{job_id}", summary="读取批量预处理真实进度")
async def get_batch_progress(
    job_id: str,
    user: User = Depends(get_current_user),
):
    progress = _progress_payload(job_id)
    if progress is None:
        raise HTTPException(status_code=404, detail="预处理任务不存在")
    return progress


@router.get("/outputs", summary="列出标准视频产物")
async def list_outputs(
    project_id: int | None = Query(default=None),
    recording_id: int | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    items = await _service(db).list_outputs(project_id, recording_id)
    return [_output_payload(item) for item in items]


@router.get("/outputs/{output_id}/preview-frame", summary="读取标准子单元预览帧")
async def preview_output_frame(
    output_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        content = await _service(db).preview_output_frame(output_id)
        return Response(
            content=content,
            media_type="image/jpeg",
            headers={"Cache-Control": "private, max-age=60"},
        )
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error))


@router.post("/assignments", summary="将预处理产物分配给实验小鼠")
async def create_assignment(
    request: AssetAssignmentCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        item = await _service(db).assign(request, assigned_by=user.id)
        return _assignment_payload(item)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    except IntegrityError:
        raise HTTPException(status_code=409, detail="该产物已经按相同角色分配")


@router.get("/assignments", summary="列出产物分配记录")
async def list_assignments(
    experiment_id: int | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    items = await _service(db).list_assignments(experiment_id)
    return [_assignment_payload(item) for item in items]


@router.delete("/assignments/{assignment_id}", status_code=204, summary="撤销人工分配")
async def delete_assignment(
    assignment_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not await _service(db).delete_assignment(assignment_id):
        raise HTTPException(status_code=404, detail="分配记录不存在")
