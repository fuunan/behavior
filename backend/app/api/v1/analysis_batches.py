"""批量分析持久化队列、计算能力与本地调度接口。"""
import asyncio
from datetime import datetime, timezone
import logging
import threading
from typing import Any

import cv2
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.api.deps import get_current_user
from backend.app.models.base import async_session, get_db
from backend.app.models.experiment import Experiment, ExperimentMouse
from backend.app.models.analysis_batch import AnalysisBatch, AnalysisJob, AnalysisJobAttempt
from backend.app.models.mouse import Mouse
from backend.app.models.user import User
from backend.app.schemas.analysis_batch import (
    AnalysisBatchCreate,
    AnalysisJobCancelRequest,
    AnalysisJobClaimRequest,
    AnalysisJobCompleteRequest,
    AnalysisJobFailRequest,
    AnalysisJobHeartbeatRequest,
    AnalysisJobProgressRequest,
    AnalysisJobUpdate,
)
from backend.app.config import get_settings
from backend.app.services.analysis_run_service import AnalysisRunCoordinator
from backend.app.services.observation_service import ObservationService
from backend.app.pipeline.gpu_ops import torch_cuda_status
from backend.app.pipeline.tracker import TrackingCanceled
from backend.app.services.analysis_job_lifecycle_service import (
    AnalysisJobLeaseError,
    AnalysisJobLifecycleService,
)

_RUNNING_BATCHES: dict[int, threading.Thread] = {}
_CANCEL_EVENTS: dict[int, threading.Event] = {}
_RUNNING_BATCHES_LOCK = threading.Lock()

router = APIRouter()
logger = logging.getLogger(__name__)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _job_payload(job: AnalysisJob) -> dict[str, Any]:
    return {
        "id": job.id,
        "batch_id": job.batch_id,
        "experiment_record_id": job.experiment_record_id,
        "experiment_id": job.experiment_id,
        "mouse_id": job.mouse_id,
        "paradigm": job.paradigm,
        "job_type": job.job_type,
        "input_artifact_ids": job.input_artifact_ids or [],
        "parameters_snapshot": job.parameters_snapshot or {},
        "status": job.status,
        "progress": job.progress,
        "current_stage": job.current_stage,
        "requested_backend": job.requested_backend,
        "actual_backend": job.actual_backend,
        "device_info": job.device_info or {},
        "fallback_reason": job.fallback_reason,
        "analysis_id": job.analysis_id,
        "error_code": job.error_code,
        "error_message": job.error_message,
        "attempt": job.attempt,
        "worker_id": job.worker_id,
        "lease_expires_at": job.lease_expires_at,
        "heartbeat_at": job.heartbeat_at,
        "cancel_requested": job.cancel_requested,
        "max_attempts": job.max_attempts,
        "output_artifact_ids": job.output_artifact_ids or [],
        "checkpoint": job.checkpoint_json or {},
        "started_at": job.started_at,
        "completed_at": job.completed_at,
        "attempts": [
            {
                "id": item.id,
                "attempt_number": item.attempt_number,
                "status": item.status,
                "worker_id": item.worker_id,
                "lease_expires_at": item.lease_expires_at,
                "progress": item.progress,
                "current_stage": item.current_stage,
                "error_code": item.error_code,
                "error_message": item.error_message,
                "started_at": item.started_at,
                "completed_at": item.completed_at,
            }
            for item in getattr(job, "attempts", [])
        ],
    }


def _lease_error(error: AnalysisJobLeaseError) -> HTTPException:
    return HTTPException(status_code=409, detail={"code": error.code, "message": error.message})


def _batch_payload(batch: AnalysisBatch) -> dict[str, Any]:
    return {
        "id": batch.id,
        "project_id": batch.project_id,
        "name": batch.name,
        "status": batch.status,
        "requested_backend": batch.requested_backend,
        "resource_profile": batch.resource_profile,
        "settings_snapshot": batch.settings_snapshot or {},
        "created_at": batch.created_at,
        "started_at": batch.started_at,
        "completed_at": batch.completed_at,
        "jobs": [_job_payload(job) for job in batch.jobs],
    }


async def _set_job_stage(
    db: AsyncSession,
    job: AnalysisJob,
    stage: str,
    progress: int,
) -> None:
    # Keep the persisted lifecycle stage visible to clients while the result
    # is being written. The UI may be remounted during this window, so
    # collapsing it back to ``running`` loses the state needed for rehydration.
    job.status = stage if stage in {"tracking", "analyzing", "persisting"} else "running"
    job.current_stage = stage
    job.progress = max(job.progress, progress)
    await db.commit()


async def _pump_tracking_progress(
    job_id: int,
    progress_state: dict[str, float],
    finished: asyncio.Event,
) -> None:
    while not finished.is_set():
        async with async_session() as progress_db:
            job = await progress_db.get(AnalysisJob, job_id)
            if job is None or job.status == "canceled":
                return
            next_progress = 15 + round(
                max(0.0, min(1.0, progress_state["value"])) * 70
            )
            if next_progress > job.progress:
                job.progress = next_progress
                job.current_stage = "tracking"
                await progress_db.commit()
        try:
            await asyncio.wait_for(finished.wait(), timeout=0.25)
        except asyncio.TimeoutError:
            continue


async def _run_job(
    db: AsyncSession,
    batch: AnalysisBatch,
    job: AnalysisJob,
) -> None:
    coordinator = AnalysisRunCoordinator(db)
    cancel_event = _CANCEL_EVENTS.setdefault(job.id, threading.Event())
    if cancel_event.is_set():
        raise TrackingCanceled("分析任务已由用户取消")
    cuda_available, _ = torch_cuda_status()
    if (
        job.requested_backend == "cuda_opencv"
        and (not cuda_available or not get_settings().gpu_worker_enabled)
    ):
        raise RuntimeError(
            "已要求 cuda_opencv，但当前部署未启用可用 GPU Worker；"
            "请安装 CUDA-enabled 运行时或改用 auto/cpu_opencv"
        )
    record = await db.get(
        ExperimentMouse,
        job.experiment_record_id,
        options=[
            selectinload(ExperimentMouse.experiment),
        ],
    )
    mouse = await db.get(Mouse, job.mouse_id)
    if record is None or record.experiment is None or mouse is None:
        raise ValueError("实验记录、实验或小鼠不存在")
    experiment = record.experiment
    await _set_job_stage(db, job, "preparing", 5)
    observations = ObservationService(db)
    readiness = await observations.readiness(experiment, mouse.id)
    if not readiness["ready"]:
        raise ValueError("实验输入尚未准备完成")
    if cancel_event.is_set():
        raise TrackingCanceled("分析任务已由用户取消")
    await _set_job_stage(db, job, "resolving_inputs", 10)
    requested_backend = (
        "cuda_opencv"
        if job.requested_backend == "cuda_opencv"
        else "cpu_opencv"
    )
    configured_tracking = dict(
        (batch.settings_snapshot or {}).get("tracking_params") or {}
    )
    configured_analysis = dict(
        (batch.settings_snapshot or {}).get("analysis_params") or {}
    )
    force_rerun = bool(
        ((batch.settings_snapshot or {}).get("execution_options") or {})
        .get("force_tracking_rerun")
    )
    progress_state = {"value": 0.0}
    tracking_finished = asyncio.Event()
    progress_task = asyncio.create_task(
        _pump_tracking_progress(job.id, progress_state, tracking_finished)
    )
    await _set_job_stage(db, job, "tracking", 15)
    try:
        tracking_csv_path, tracking_csv_paths, params, tracking_params = (
            await coordinator.automatic_tracking_sources(
                experiment,
                readiness,
                {**configured_tracking, "compute_backend": requested_backend},
                progress_callback=lambda value: progress_state.__setitem__(
                    "value", float(value)
                ),
                cancel_check=cancel_event.is_set,
                force_rerun=force_rerun,
                run_nonce=f"job{job.id}-attempt{job.attempt}" if force_rerun else None,
            )
        )
    finally:
        tracking_finished.set()
        await progress_task
    if cancel_event.is_set():
        raise TrackingCanceled("分析任务已由用户取消")
    await _set_job_stage(db, job, "analyzing", 88)
    experiment.status = "running"
    await db.commit()
    result = await coordinator.run_workflow_analysis(
        experiment,
        subject_label=mouse.mouse_id,
        mouse_id=mouse.id,
        tracking_data=None,
        tracking_csv_path=tracking_csv_path,
        tracking_csv_paths=tracking_csv_paths,
        video_id=None,
        params={**params, **configured_analysis},
        observation_unit_ids=observations.analysis_unit_ids(readiness),
        tracking_parameters=tracking_params,
        offload=True,
    )
    if result.get("errors"):
        raise ValueError(str(result["errors"]))
    await _set_job_stage(db, job, "persisting", 96)
    manifest = coordinator.load_manifest(experiment)
    await coordinator.persist_available_analysis(experiment, result)
    experiment.status = manifest["state"]
    await db.commit()
    job.analysis_id = result.get("id")


async def _run_batch(batch_id: int) -> None:
    async with async_session() as db:
        batch = (await db.execute(
            select(AnalysisBatch).options(selectinload(AnalysisBatch.jobs)).where(
                AnalysisBatch.id == batch_id
            )
        )).scalar_one_or_none()
        if batch is None or batch.status == "canceled":
            return
        batch.status = "running"
        batch.started_at = batch.started_at or _now()
        await db.commit()
        lifecycle = AnalysisJobLifecycleService(db)
        for job in batch.jobs:
            if job.status not in {"queued", "failed"}:
                continue
            job, attempt, lease_token = await lifecycle.claim(
                job.id,
                worker_id=f"local-scheduler:{batch_id}",
            )
            attempt_id = attempt.id
            await db.commit()
            try:
                await _run_job(db, batch, job)
                job = await lifecycle.complete(
                    job.id,
                    attempt_id,
                    lease_token,
                )
                gpu_used = job.requested_backend == "cuda_opencv"
                job.actual_backend = "cuda_cupy" if gpu_used else "cpu_opencv"
                _, device_info = torch_cuda_status()
                job.device_info = {
                    "mode": "local-scheduler",
                    **(device_info if gpu_used else {}),
                }
            except TrackingCanceled:
                job_id = job.id
                await db.rollback()
                job = await db.get(AnalysisJob, job_id)
                try:
                    job = await lifecycle.cancel(
                        job_id,
                        attempt_id,
                        lease_token,
                    )
                except AnalysisJobLeaseError:
                    job = await db.get(AnalysisJob, job_id)
                job.status = "canceled"
                job.current_stage = "canceled"
                job.error_code = "USER_CANCELED"
                job.error_message = "分析任务已由用户取消"
            except Exception as error:
                job_id = job.id
                await db.rollback()
                job = await db.get(AnalysisJob, job_id)
                try:
                    job = await lifecycle.fail(
                        job_id,
                        attempt_id,
                        lease_token,
                        error_code="ANALYSIS_FAILED",
                        error_message=str(error),
                        retry=False,
                    )
                except AnalysisJobLeaseError:
                    job = await db.get(AnalysisJob, job_id)
                if job is not None:
                    job.progress = 100
                    job.actual_backend = "cpu_opencv"
                    job.device_info = {"mode": "local-scheduler"}
            await db.commit()
            _CANCEL_EVENTS.pop(job.id, None)
        batch = (await db.execute(
            select(AnalysisBatch).options(selectinload(AnalysisBatch.jobs)).where(
                AnalysisBatch.id == batch_id
            )
        )).scalar_one_or_none()
        if batch is not None:
            statuses = {item.status for item in batch.jobs}
            terminal = {"completed", "accepted", "rejected", "review_pending", "failed", "canceled"}
            if statuses and statuses <= {"canceled"}:
                batch.status = "canceled"
            elif statuses and statuses <= terminal:
                batch.status = "completed"
            elif "queued" in statuses:
                batch.status = "queued"
            else:
                batch.status = "running"
            batch.completed_at = _now() if batch.status in {"completed", "canceled"} else None
            await db.commit()
            if batch.status == "queued":
                _dispatch_batch(batch_id)


def _run_local_batch(batch_id: int) -> None:
    """Run the local worker on its own event loop, outside the API loop."""
    try:
        asyncio.run(_run_batch(batch_id))
    except Exception:
        logger.exception("local analysis worker failed: batch=%s", batch_id)
    finally:
        with _RUNNING_BATCHES_LOCK:
            _RUNNING_BATCHES.pop(batch_id, None)


def _start_batch(batch_id: int) -> None:
    with _RUNNING_BATCHES_LOCK:
        worker = _RUNNING_BATCHES.get(batch_id)
        if worker is not None and worker.is_alive():
            return
        worker = threading.Thread(
            target=_run_local_batch,
            args=(batch_id,),
            name=f"behaviorapp-analysis-{batch_id}",
            daemon=True,
        )
        _RUNNING_BATCHES[batch_id] = worker
        worker.start()


def _dispatch_batch(batch_id: int) -> None:
    if get_settings().standalone_mode:
        _start_batch(batch_id)
        return
    try:
        from backend.app.worker.tasks import run_analysis_batch

        run_analysis_batch.delay(int(batch_id))
    except Exception as error:
        raise RuntimeError(
            "classic worker dispatch is unavailable; install the dispatcher extra "
            "and verify Redis connectivity"
        ) from error


@router.get("/capabilities", summary="检测本机 CPU/GPU 计算能力")
async def capabilities(user: User = Depends(get_current_user)):
    opencv_cuda_count = 0
    cuda_error = None
    try:
        opencv_cuda_count = int(cv2.cuda.getCudaEnabledDeviceCount())
    except Exception as error:
        cuda_error = str(error)
    torch_available, torch_info = torch_cuda_status()
    gpu_enabled = get_settings().gpu_worker_enabled and torch_available
    return {
        "schema_version": "behaviorapp.compute-capabilities/1.0",
        "opencv_version": cv2.__version__,
        "cuda_available": gpu_enabled,
        "cuda_device_count": int(torch_info.get("device_count") or 0),
        "opencv_cuda_device_count": opencv_cuda_count,
        "torch_cuda": torch_info,
        "cuda_error": cuda_error,
        "supported_backends": ["auto", "cpu_opencv"] + (["cuda_opencv"] if gpu_enabled else []),
        "recommended_backend": "cuda_opencv" if gpu_enabled else "cpu_opencv",
        "configured_backend": get_settings().compute_backend,
        "gpu_worker_enabled": get_settings().gpu_worker_enabled,
        "gpu_execution": "enabled" if gpu_enabled else "capability_only",
    }


@router.get("/active-job", summary="读取实验记录当前仍在运行的分析任务")
async def active_job(
    experiment_record_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    job = (await db.execute(
        select(AnalysisJob).where(
            AnalysisJob.experiment_record_id == experiment_record_id,
            AnalysisJob.status.in_(
                ["queued", "running", "tracking", "analyzing", "persisting"]
            ),
        ).order_by(AnalysisJob.id.desc())
    )).scalars().first()
    return {"job": _job_payload(job) if job is not None else None}


@router.post("", status_code=201, summary="创建持久化批量分析计划")
async def create_batch(
    request: AnalysisBatchCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    records = list((await db.execute(
        select(ExperimentMouse).options(
            selectinload(ExperimentMouse.experiment),
        ).where(
            ExperimentMouse.id.in_(request.record_ids)
        )
    )).scalars().all())
    if len(records) != len(set(request.record_ids)):
        raise HTTPException(status_code=422, detail="部分实验记录不存在")
    project_ids = {record.experiment.project_id for record in records if record.experiment is not None}
    if project_ids and project_ids != {request.project_id}:
        raise HTTPException(status_code=422, detail="实验记录不属于所选项目")
    active_record_ids = set((await db.execute(
        select(AnalysisJob.experiment_record_id).where(
            AnalysisJob.experiment_record_id.in_(request.record_ids),
            AnalysisJob.status.in_(
                ["queued", "running", "tracking", "analyzing", "persisting"]
            ),
        )
    )).scalars().all())
    if active_record_ids:
        raise HTTPException(
            status_code=409,
            detail={
                "message": "部分实验记录已有后台分析任务",
                "experiment_record_ids": sorted(active_record_ids),
            },
        )
    batch = AnalysisBatch(
        project_id=request.project_id,
        name=request.name,
        status="queued",
        requested_backend=request.requested_backend,
        resource_profile=request.resource_profile,
        settings_snapshot=request.settings_snapshot,
    )
    db.add(batch)
    await db.flush()
    db.add_all(AnalysisJob(
            batch_id=batch.id,
            experiment_record_id=record.id,
            experiment_id=record.experiment_id,
            mouse_id=record.mouse_id,
            paradigm=record.experiment.paradigm if record.experiment is not None else "",
            requested_backend=request.requested_backend,
        ) for record in records)
    await db.flush()
    batch = (await db.execute(
        select(AnalysisBatch).options(selectinload(AnalysisBatch.jobs)).where(
            AnalysisBatch.id == batch.id
        )
    )).scalar_one()
    return _batch_payload(batch)


@router.get("/{batch_id}", summary="读取批量分析计划及任务")
async def get_batch(
    batch_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    batch = await db.get(AnalysisBatch, batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail="批量分析计划不存在")
    return _batch_payload(batch)


@router.post("/{batch_id}/start", summary="启动本地批量分析调度")
async def start_batch(
    batch_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    batch = await db.get(AnalysisBatch, batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail="批量分析计划不存在")
    if batch.status == "canceled":
        raise HTTPException(status_code=409, detail="批量分析计划已取消")
    batch.status = "queued"
    await db.commit()
    try:
        _dispatch_batch(batch_id)
    except RuntimeError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    return _batch_payload(batch)


@router.patch("/{batch_id}/jobs/{job_id}", summary="更新批量任务状态")
async def update_job(
    batch_id: int,
    job_id: int,
    request: AnalysisJobUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    job = await db.get(AnalysisJob, job_id)
    if job is not None and job.lease_token_hash is not None:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "LEASED_JOB_REQUIRES_WORKER_PROTOCOL",
                "message": "leased jobs must be updated through the worker lifecycle API",
            },
        )
    if job is None or job.batch_id != batch_id:
        raise HTTPException(status_code=404, detail="批量任务不存在")
    job.status = request.status
    job.progress = request.progress
    job.current_stage = request.current_stage
    job.actual_backend = request.actual_backend
    job.device_info = request.device_info
    job.fallback_reason = request.fallback_reason
    job.analysis_id = request.analysis_id
    job.error_code = request.error_code
    job.error_message = request.error_message
    if request.status in {"running", "tracking", "analyzing", "persisting"}:
        job.attempt = max(1, job.attempt)
    batch = await db.get(AnalysisBatch, batch_id)
    if batch is not None:
        statuses = {item.status for item in batch.jobs}
        if statuses and statuses <= {"completed", "accepted", "rejected", "review_pending", "failed", "canceled"}:
            batch.status = "completed"
            batch.completed_at = _now()
        elif request.status in {"running", "tracking", "analyzing", "persisting"}:
            batch.status = "running"
            batch.started_at = batch.started_at or _now()
    await db.flush()
    return _job_payload(job)


@router.post("/{batch_id}/cancel", summary="取消未完成的批量分析计划")
async def cancel_batch(
    batch_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    batch = await db.get(AnalysisBatch, batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail="批量分析计划不存在")
    lifecycle = AnalysisJobLifecycleService(db)
    for job in batch.jobs:
        if (
            job.status in {"queued", "running", "tracking"}
            and job.current_stage not in {"analyzing", "persisting"}
        ):
            await lifecycle.request_cancel(job.id)
            _CANCEL_EVENTS.setdefault(job.id, threading.Event()).set()
    active_jobs = [
        job for job in batch.jobs
        if job.status in {"queued", "running", "tracking", "analyzing", "persisting"}
    ]
    batch.status = "running" if active_jobs else "canceled"
    batch.completed_at = None if active_jobs else _now()
    await db.flush()
    return _batch_payload(batch)


@router.post("/{batch_id}/retry-failed", summary="重新排队失败的批量任务")
async def retry_failed(
    batch_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    batch = (await db.execute(
        select(AnalysisBatch).options(selectinload(AnalysisBatch.jobs)).where(
            AnalysisBatch.id == batch_id
        )
    )).scalar_one_or_none()
    if batch is None:
        raise HTTPException(status_code=404, detail="批量分析计划不存在")
    failed = [job for job in batch.jobs if job.status == "failed"]
    if not failed:
        raise HTTPException(status_code=409, detail="当前没有可重试的失败任务")
    for job in failed:
        job.status = "queued"
        job.progress = 0
        job.current_stage = "queued"
        job.cancel_requested = False
        job.worker_id = None
        job.lease_token_hash = None
        job.lease_expires_at = None
        job.error_code = None
        job.error_message = None
    batch.status = "queued"
    batch.completed_at = None
    await db.commit()
    try:
        _dispatch_batch(batch.id)
    except RuntimeError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    return _batch_payload(batch)


@router.post("/jobs/{job_id}/claim", summary="Worker 领取一个分析任务租约")
async def claim_job(
    job_id: int,
    request: AnalysisJobClaimRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        job, attempt, token = await AnalysisJobLifecycleService(db).claim(
            job_id,
            worker_id=request.worker_id,
            lease_seconds=request.lease_seconds,
        )
        return {
            "job": _job_payload(job),
            "attempt_id": attempt.id,
            "attempt_number": attempt.attempt_number,
            "lease_token": token,
            "lease_expires_at": attempt.lease_expires_at,
        }
    except AnalysisJobLeaseError as error:
        raise _lease_error(error) from error


@router.post("/jobs/{job_id}/heartbeat", summary="Worker 续租分析任务")
async def heartbeat_job(
    job_id: int,
    request: AnalysisJobHeartbeatRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        attempt = await AnalysisJobLifecycleService(db).heartbeat(
            job_id,
            request.attempt_id,
            request.lease_token,
            lease_seconds=request.lease_seconds,
        )
        return {
            "attempt_id": attempt.id,
            "lease_expires_at": attempt.lease_expires_at,
            "heartbeat_at": attempt.heartbeat_at,
        }
    except AnalysisJobLeaseError as error:
        raise _lease_error(error) from error


@router.post("/jobs/{job_id}/progress", summary="Worker 上报分析任务进度")
async def progress_job(
    job_id: int,
    request: AnalysisJobProgressRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        attempt = await AnalysisJobLifecycleService(db).progress(
            job_id,
            request.attempt_id,
            request.lease_token,
            progress=request.progress,
            current_stage=request.current_stage,
            checkpoint=request.checkpoint,
        )
        return {"attempt_id": attempt.id, "progress": attempt.progress, "current_stage": attempt.current_stage}
    except AnalysisJobLeaseError as error:
        raise _lease_error(error) from error


@router.post("/jobs/{job_id}/complete", summary="Worker 完成分析任务")
async def complete_job(
    job_id: int,
    request: AnalysisJobCompleteRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        job = await AnalysisJobLifecycleService(db).complete(
            job_id,
            request.attempt_id,
            request.lease_token,
            output_artifact_ids=request.output_artifact_ids,
        )
        return _job_payload(job)
    except AnalysisJobLeaseError as error:
        raise _lease_error(error) from error


@router.post("/jobs/{job_id}/fail", summary="Worker 报告分析任务失败")
async def fail_job(
    job_id: int,
    request: AnalysisJobFailRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        job = await AnalysisJobLifecycleService(db).fail(
            job_id,
            request.attempt_id,
            request.lease_token,
            error_code=request.error_code,
            error_message=request.error_message,
            retry=request.retry,
        )
        return _job_payload(job)
    except AnalysisJobLeaseError as error:
        raise _lease_error(error) from error


@router.post("/jobs/{job_id}/cancel", summary="Worker 完成取消分析任务")
async def cancel_job(
    job_id: int,
    request: AnalysisJobCancelRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        job = await AnalysisJobLifecycleService(db).cancel(
            job_id,
            request.attempt_id,
            request.lease_token,
        )
        return _job_payload(job)
    except AnalysisJobLeaseError as error:
        raise _lease_error(error) from error


@router.post("/jobs/{job_id}/cancel-request", summary="请求取消分析任务")
async def cancel_job_request(
    job_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        job = await AnalysisJobLifecycleService(db).request_cancel(job_id)
        return _job_payload(job)
    except AnalysisJobLeaseError as error:
        raise _lease_error(error) from error


@router.post("/recover-expired", summary="回收过期分析任务租约")
async def recover_expired_jobs(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    jobs = await AnalysisJobLifecycleService(db).recover_expired()
    return {"recovered": [_job_payload(job) for job in jobs]}


async def recover_batches() -> None:
    """恢复运行任务，并升级旧版等待复核的成功任务。"""
    async with async_session() as db:
        expired_jobs = await AnalysisJobLifecycleService(db).recover_expired()
        if expired_jobs:
            await db.commit()
        legacy_batches = list((await db.execute(
            select(AnalysisBatch).options(selectinload(AnalysisBatch.jobs)).where(
                AnalysisBatch.status.in_(["review_pending", "completed"])
            )
        )).scalars().all())
        for batch in legacy_batches:
            for job in batch.jobs:
                if job.status not in {"review_pending", "accepted"}:
                    continue
                experiment = await db.get(Experiment, job.experiment_id)
                if experiment is None:
                    continue
                if experiment.paradigm == "BARNES":
                    from backend.app.services.barnes_service import BarnesService
                    from backend.app.storage.local import LocalFileStore

                    service = BarnesService(
                        LocalFileStore(get_settings().file_storage_root)
                    )
                    manifest = service.enable_nonblocking_results(
                        experiment.id, experiment.project_id
                    )
                else:
                    coordinator = AnalysisRunCoordinator(db)
                    service = coordinator.workflow
                    manifest = service.enable_nonblocking_results(
                        experiment.id, experiment.project_id, experiment.paradigm
                    )
                analysis = next((
                    item for item in manifest.get("analyses", [])
                    if str(item.get("id")) == str(job.analysis_id)
                ), None)
                if analysis is None:
                    analysis = next((
                        item for item in reversed(manifest.get("analyses", []))
                        if int(item.get("mouse_id") or 0) == int(job.mouse_id)
                        and item.get("review_status") in {"available", "accepted"}
                    ), None)
                if analysis is not None:
                    await AnalysisRunCoordinator(
                        db
                    ).persist_available_analysis(
                        experiment,
                        analysis,
                        require_record=experiment.paradigm == "BARNES",
                    )
                job.status = "completed"
                job.current_stage = "completed"
                job.progress = 100
                experiment.status = "completed"
            batch.status = "completed"
            batch.completed_at = batch.completed_at or _now()
        if legacy_batches:
            await db.commit()

        batches = list((await db.execute(
            select(AnalysisBatch).options(selectinload(AnalysisBatch.jobs)).where(
                AnalysisBatch.status.in_(["queued", "running"])
            )
        )).scalars().all())
        for batch in batches:
            for job in batch.jobs:
                if job.status in {"running", "tracking", "analyzing", "persisting"}:
                    job.status = "queued"
                    job.current_stage = "queued"
                    job.progress = 0
                    job.error_code = "RECOVERED_AFTER_RESTART"
                    job.error_message = "应用重启后已从安全检查点重新排队"
            batch.status = "queued"
            await db.commit()
            try:
                _dispatch_batch(batch.id)
            except RuntimeError as error:
                logger.error("failed to dispatch recovered batch %s: %s", batch.id, error)
