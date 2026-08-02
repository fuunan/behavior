"""流水线 API 路由"""
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.models.base import get_db
from backend.app.models.user import User
from backend.app.models.experiment import Experiment
from backend.app.models.project import Project
from backend.app.api.deps import get_current_user
from backend.app.schemas.pipeline import (
    SplitRequest, TrackRequest, AnalyzeRequest,
    AggregateRequest, ExportRequest,
)
from backend.app.services.pipeline_service import PipelineService
from backend.app.storage.local import LocalFileStore
from backend.app.config import get_settings

router = APIRouter()


def _make_svc(db: AsyncSession) -> PipelineService:
    """创建带配置路径的 PipelineService"""
    return PipelineService(db, LocalFileStore(get_settings().file_storage_root))


async def _owned_experiment(db: AsyncSession, user: User, experiment_id: int):
    result = await db.execute(
        select(Experiment)
        .join(Project, Project.id == Experiment.project_id)
        .where(Experiment.id == experiment_id, Project.org_id == user.org_id)
    )
    return result.scalar_one_or_none()


async def _owned_experiments(db: AsyncSession, user: User, experiment_ids: list[int]):
    if not experiment_ids:
        return []
    result = await db.execute(
        select(Experiment.id)
        .join(Project, Project.id == Experiment.project_id)
        .where(Experiment.id.in_(experiment_ids), Project.org_id == user.org_id)
    )
    return list(result.scalars())


@router.post("/split", summary="分割视频", description="将原始四象限视频分割为单只小鼠视频")
async def split(
    req: SplitRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not await _owned_experiment(db, user, req.experiment_id):
        raise HTTPException(status_code=404, detail="experiment_not_found")
    svc = _make_svc(db)
    try:
        results = await svc.split(req.experiment_id, req.raw_video_paths, req.project_id)
        return {"ok": True, "results": results}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/track", summary="追踪小鼠", description="背景差分算法追踪小鼠位置")
async def track(
    req: TrackRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not await _owned_experiment(db, user, req.experiment_id):
        raise HTTPException(status_code=404, detail="experiment_not_found")
    svc = _make_svc(db)
    try:
        results = await svc.track(req.experiment_id, req.mouse_ids)
        return {"ok": True, "results": results}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/analyze", summary="分析数据", description="根据实验范式计算行为学指标")
async def analyze(
    req: AnalyzeRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    exp = await _owned_experiment(db, user, req.experiment_id)
    if not exp:
        raise HTTPException(status_code=404, detail="实验不存在")

    svc = _make_svc(db)
    try:
        results = await svc.analyze(req.experiment_id, exp.paradigm, req.params)
        return {"ok": True, "results": results}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/aggregate", summary="聚合结果", description="跨实验批次聚合分析结果")
async def aggregate(
    req: AggregateRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    owned_ids = await _owned_experiments(db, user, req.experiment_ids)
    if set(owned_ids) != set(req.experiment_ids):
        raise HTTPException(status_code=404, detail="experiment_not_found")
    svc = _make_svc(db)
    try:
        combined = await svc.aggregate(req.experiment_ids, req.filters)
        if combined is None:
            return {"ok": True, "data": [], "message": "无数据"}
        return {"ok": True, "data": combined.fillna("").to_dict(orient="records")}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/export", summary="导出结果", description="导出为 CSV/Wide/Tidy 格式")
async def export(
    req: ExportRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    owned_ids = await _owned_experiments(db, user, req.experiment_ids)
    if set(owned_ids) != set(req.experiment_ids):
        raise HTTPException(status_code=404, detail="experiment_not_found")
    svc = _make_svc(db)
    try:
        path = await svc.export(
            req.experiment_ids, req.format, req.output_path, req.mouse_ids
        )
        return {"ok": True, "output_path": path}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except FileExistsError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/export/download", summary="下载真实分析结果 CSV")
async def download_export(
    req: ExportRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    owned_ids = await _owned_experiments(db, user, req.experiment_ids)
    if set(owned_ids) != set(req.experiment_ids):
        raise HTTPException(status_code=404, detail="experiment_not_found")
    svc = _make_svc(db)
    try:
        path = await svc.export(req.experiment_ids, req.format, "", req.mouse_ids)
        return FileResponse(
            path,
            media_type="text/csv; charset=utf-8",
            filename=f"mousetrack-results-{req.format}.csv",
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.post("/run", summary="一键运行 Pipeline")
async def run_pipeline(
    experiment_id: int = Query(...),
    raw_video_paths: list[str] = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """根据实验的 PipelineConfig 一键运行"""
    from backend.app.models.pipeline_config import PipelineConfig
    from backend.app.services.pipeline_runner import PipelineRunner
    from backend.app.storage.local import LocalFileStore
    from backend.app.config import get_settings
    exp = await _owned_experiment(db, user, experiment_id)
    if not exp:
        raise HTTPException(status_code=404, detail="实验不存在")

    # 查找默认 pipeline 配置
    config_result = await db.execute(
        select(PipelineConfig).where(
            PipelineConfig.paradigm == exp.paradigm,
            PipelineConfig.is_default == 1,
            PipelineConfig.org_id == user.org_id,
        )
    )
    config = config_result.scalar_one_or_none()

    # 回退：查任何匹配范式的配置
    if not config:
        config_result = await db.execute(
            select(PipelineConfig).where(
                PipelineConfig.paradigm == exp.paradigm,
                PipelineConfig.org_id == user.org_id,
            )
        )
        config = config_result.scalar_one_or_none()

    if not config:
        raise HTTPException(status_code=400, detail=f"未找到范式 {exp.paradigm} 的 Pipeline 配置，请先在 /pipeline-configs 中创建")

    store = LocalFileStore(get_settings().file_storage_root)
    runner = PipelineRunner(
        steps=config.steps, db=db, store=store,
        experiment_id=experiment_id, project_id=exp.project_id,
    )
    runner.ctx.set("raw_videos", raw_video_paths or [])

    results = await runner.run_all()
    return {
        "ok": True,
        "results": [
            {"order": r.order, "type": r.step_type, "tool": r.tool_name,
             "status": r.status, "duration_sec": r.duration_sec, "error": r.error}
            for r in results
        ],
        "is_paused": runner.is_paused,
        "context": runner.get_context(),
    }
