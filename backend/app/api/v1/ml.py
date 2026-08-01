"""Stable ML control-plane capability and worker endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.deps import get_current_user
from backend.app.models.analysis_batch import AnalysisJob
from backend.app.models.base import get_db
from backend.app.models.ml import MlWorker
from backend.app.models.ml import MlModelVersion
from backend.app.models.user import User
from backend.app.schemas.barnes_ml import BarnesMlWorkerRegisterRequest
from backend.app.services.barnes_ml_service import BarnesMlService, _job_payload, model_payload


router = APIRouter()


@router.get("/capabilities", summary="列出 ML 运行时能力")
async def capabilities(user: User = Depends(get_current_user)):
    return {
        "schema_version": "behaviorapp.ml-capabilities/1.0",
        "paradigms": ["BARNES"],
        "task_types": [
            "barnes.calibration.train",
            "barnes.calibration.evaluate",
            "barnes.calibration.infer",
        ],
        "runtimes": [
            {
                "runtime_id": "builtin-cpu",
                "status": "available",
                "gpu": False,
                "models": ["barnes-calibration-heuristic"],
            }
        ],
        "formal_result_policy": "human_confirmation_required",
        "classic_analysis_isolation": True,
    }


@router.post("/workers/register", summary="登记 ML Worker 能力")
async def register_worker(
    request: BarnesMlWorkerRegisterRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    worker = await BarnesMlService(db).register_worker(
        worker_key=request.worker_key,
        runtime_id=request.runtime_id,
        runtime_version=request.runtime_version,
        task_types=request.task_types,
        capabilities=request.capabilities,
    )
    await db.commit()
    return {
        "id": worker.id,
        "worker_key": worker.worker_key,
        "runtime_id": worker.runtime_id,
        "runtime_version": worker.runtime_version,
        "task_types": worker.task_types or [],
        "capabilities": worker.capabilities_json or {},
        "status": worker.status,
        "last_heartbeat_at": worker.last_heartbeat_at,
    }


@router.get("/workers", summary="列出 ML Worker")
async def list_workers(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    workers = list((await db.execute(
        select(MlWorker).order_by(MlWorker.id)
    )).scalars().all())
    return [
        {
            "id": worker.id,
            "worker_key": worker.worker_key,
            "runtime_id": worker.runtime_id,
            "runtime_version": worker.runtime_version,
            "task_types": worker.task_types or [],
            "capabilities": worker.capabilities_json or {},
            "status": worker.status,
            "last_heartbeat_at": worker.last_heartbeat_at,
        }
        for worker in workers
    ]


@router.get("/jobs/{job_id}", summary="读取 ML 任务")
async def get_ml_job(
    job_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    job = (await db.execute(select(AnalysisJob).where(
        AnalysisJob.id == job_id,
        AnalysisJob.job_type.like("barnes.%"),
    ))).scalar_one_or_none()
    if job is None:
        raise HTTPException(status_code=404, detail="ML 任务不存在")
    return _job_payload(job)


@router.get("/model-versions/{model_version_id}", summary="读取 ML 模型版本")
async def get_model_version(
    model_version_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    model = await db.get(MlModelVersion, model_version_id)
    if model is None or model.paradigm != "BARNES":
        raise HTTPException(status_code=404, detail="ML 模型版本不存在")
    return model_payload(model)
