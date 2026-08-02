"""Pipeline 配置 API"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from backend.app.models.base import get_db
from backend.app.models.user import User
from backend.app.api.deps import get_current_user
from backend.app.models.pipeline_config import PipelineConfig

router = APIRouter()


@router.get("", summary="列出所有 Pipeline 模板")
async def list_configs(
    paradigm: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """列出模板，可按范式过滤"""
    q = select(PipelineConfig).where(PipelineConfig.org_id == user.org_id)
    if paradigm:
        q = q.where(PipelineConfig.paradigm == paradigm)
    result = await db.execute(q)
    configs = result.scalars().all()
    return [
        {
            "id": c.id,
            "name": c.name,
            "description": c.description,
            "paradigm": c.paradigm,
            "steps": c.steps,
            "is_default": c.is_default,
        }
        for c in configs
    ]


@router.get("/{config_id}", summary="获取模板详情")
async def get_config(
    config_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    result = await db.execute(select(PipelineConfig).where(
        PipelineConfig.id == config_id, PipelineConfig.org_id == user.org_id
    ))
    c = result.scalar_one_or_none()
    if not c:
        raise HTTPException(status_code=404, detail="模板不存在")
    return {
        "id": c.id,
        "name": c.name,
        "description": c.description,
        "paradigm": c.paradigm,
        "steps": c.steps,
        "is_default": c.is_default,
    }


@router.post("", status_code=201, summary="创建自定义 Pipeline 模板")
async def create_config(
    name: str = Query(...),
    paradigm: str | None = Query(None),
    steps: list[dict] = None,
    description: str = "",
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    c = PipelineConfig(
        name=name,
        description=description,
        paradigm=paradigm,
        steps=steps or [],
        org_id=user.org_id,
        is_default=0,
    )
    db.add(c)
    await db.flush()
    return {"id": c.id, "name": c.name, "steps": c.steps}


@router.delete("/{config_id}", status_code=204, summary="删除模板")
async def delete_config(
    config_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    result = await db.execute(select(PipelineConfig).where(
        PipelineConfig.id == config_id, PipelineConfig.org_id == user.org_id
    ))
    c = result.scalar_one_or_none()
    if not c:
        raise HTTPException(status_code=404, detail="模板不存在")
    await db.delete(c)
