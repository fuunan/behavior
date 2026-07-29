"""项目 API 路由"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.models.base import get_db
from backend.app.models.user import User
from backend.app.api.deps import get_current_user
from backend.app.schemas.project import ProjectCreate, ProjectUpdate, ProjectResponse
from backend.app.services.project_service import ProjectService

router = APIRouter()


@router.get("", response_model=list[ProjectResponse], summary="列出项目", description="获取当前组织下的所有项目")
async def list_projects(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    svc = ProjectService(db)
    projects = await svc.list_projects(user)
    return [
        ProjectResponse(
            **{k: v for k, v in p.__dict__.items() if not k.startswith("_")},
            mouse_count=len(p.mice) if p.mice else 0,
            experiment_count=sum(
                len(experiment.experiment_mice or [])
                for experiment in (p.experiments or [])
            ),
        )
        for p in projects
    ]


@router.post("", response_model=ProjectResponse, status_code=201, summary="创建项目")
async def create_project(
    req: ProjectCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    svc = ProjectService(db)
    project = await svc.create_project(user, req.name, req.description)
    return ProjectResponse(
        id=project.id, org_id=project.org_id, name=project.name,
        description=project.description, created_at=project.created_at,
        mouse_count=0, experiment_count=0,
    )


@router.patch("/{project_id}", response_model=ProjectResponse, summary="更新项目")
async def update_project(
    project_id: int,
    req: ProjectUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    svc = ProjectService(db)
    project = await svc.update_project(
        project_id,
        user,
        name=req.name,
        description=req.description,
    )
    if project is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    return ProjectResponse(
        id=project.id,
        org_id=project.org_id,
        name=project.name,
        description=project.description,
        created_at=project.created_at,
    )


@router.delete("/{project_id}", status_code=204, summary="删除项目")
async def delete_project(
    project_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    svc = ProjectService(db)
    ok = await svc.delete_project(project_id, user)
    if not ok:
        raise HTTPException(status_code=404, detail="项目不存在")
