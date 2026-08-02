"""逐鼠实验执行兼容 API；新业务选择应使用 /records。"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.models.base import get_db
from backend.app.models.user import User
from backend.app.api.deps import get_current_user
from backend.app.schemas.experiment import (
    ExperimentCreate,
    ExperimentMiceUpdate,
    MouseExperimentRecordResponse,
    ExperimentResponse,
    ExperimentSubjectResponse,
)
from backend.app.services.experiment_service import ExperimentService

router = APIRouter()


def _record_response(record, experiment, mouse):
    from datetime import datetime, time

    performed_at = record.performed_at
    if performed_at is None and experiment.experiment_date is not None:
        performed_at = datetime.combine(experiment.experiment_date, time.min)
    age_days = (
        (performed_at.date() - mouse.birth_date).days
        if mouse.birth_date is not None and performed_at is not None
        else None
    )
    return MouseExperimentRecordResponse(
        id=record.id,
        experiment_id=experiment.id,
        project_id=experiment.project_id,
        mouse_db_id=mouse.id,
        mouse_id=mouse.mouse_id,
        experiment_name=experiment.name,
        paradigm=experiment.paradigm,
        performed_at=performed_at,
        repeat_number=record.repeat_number or 1,
        age_days=age_days,
        age_weeks=round(age_days / 7, 2) if age_days is not None else None,
        status=record.status or experiment.status,
        notes=record.notes or "",
        params=experiment.params or {},
        extra_data=record.extra_data or {},
        has_video=any(
            item.mouse_id in (None, mouse.id)
            and item.file_type in ("video", "video_virtual")
            for item in (experiment.files or [])
        ),
        has_result=any(
            item.mouse_id == mouse.id
            for item in (experiment.analysis_results or [])
        ),
        batch_mouse_count=len(experiment.experiment_mice or []),
        created_at=record.created_at,
    )


@router.get("", response_model=list[ExperimentResponse], summary="列出内部实验执行容器（兼容）")
async def list_experiments(
    project_id: int = Query(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    svc = ExperimentService(db)
    exps = await svc.list_by_project(user, project_id)
    return [
        ExperimentResponse(
            id=e.id, project_id=e.project_id, name=e.name,
            paradigm=e.paradigm, experiment_date=e.experiment_date,
            status=e.status, params=e.params or {}, created_at=e.created_at,
            mouse_count=len(e.experiment_mice) if e.experiment_mice else 0,
        )
        for e in exps
    ]


@router.post("", response_model=ExperimentResponse, status_code=201, summary="创建内部实验执行容器（兼容）")
async def create_experiment(
    req: ExperimentCreate,
    project_id: int = Query(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    from backend.app.paradigms import get_paradigm_definition

    try:
        get_paradigm_definition(req.paradigm)
    except KeyError as error:
        raise HTTPException(status_code=422, detail=str(error))
    svc = ExperimentService(db)
    try:
        exp = await svc.create(
            user=user,
            project_id=project_id,
            name=req.name,
            paradigm=req.paradigm.upper(),
            experiment_date=req.experiment_date,
            performed_at=req.performed_at,
            params=req.params,
            created_by=user.id,
            mouse_ids=req.mouse_ids,
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    return ExperimentResponse(
        id=exp.id, project_id=exp.project_id, name=exp.name,
        paradigm=exp.paradigm, experiment_date=exp.experiment_date,
        status=exp.status, params=exp.params or {}, created_at=exp.created_at,
        mouse_count=len(req.mouse_ids),
    )


@router.get(
    "/records",
    response_model=list[MouseExperimentRecordResponse],
    summary="列出项目中的逐鼠实验记录",
)
async def list_project_experiment_records(
    project_id: int = Query(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    rows = await ExperimentService(db).list_project_records(user, project_id)
    return [
        _record_response(record, experiment, mouse)
        for record, experiment, mouse in rows
    ]


@router.get("/{experiment_id}", response_model=ExperimentResponse, summary="获取实验详情")
async def get_experiment(
    experiment_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    svc = ExperimentService(db)
    exp = await svc.get(user, experiment_id)
    if not exp:
        raise HTTPException(status_code=404, detail="实验不存在")
    return ExperimentResponse(
        id=exp.id, project_id=exp.project_id, name=exp.name,
        paradigm=exp.paradigm, experiment_date=exp.experiment_date,
        status=exp.status, params=exp.params or {}, created_at=exp.created_at,
        mouse_count=len(exp.experiment_mice) if exp.experiment_mice else 0,
    )


@router.delete("/{experiment_id}", status_code=204, summary="删除实验")
async def delete_experiment(
    experiment_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    svc = ExperimentService(db)
    ok = await svc.delete(user, experiment_id)
    if not ok:
        raise HTTPException(status_code=404, detail="实验不存在")


def _subject_response(mouse) -> ExperimentSubjectResponse:
    return ExperimentSubjectResponse(
        id=mouse.id,
        mouse_id=mouse.mouse_id,
        sex=mouse.sex,
        genotype=mouse.genotype,
        strain_name=mouse.strain_name,
        cage_id=mouse.cage_id,
        status=mouse.status,
    )


@router.get("/{experiment_id}/mice", response_model=list[ExperimentSubjectResponse], summary="列出实验小鼠")
async def list_experiment_mice(
    experiment_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    svc = ExperimentService(db)
    if await svc.get(user, experiment_id) is None:
        raise HTTPException(status_code=404, detail="实验不存在")
    return [_subject_response(mouse) for mouse in await svc.list_mice(user, experiment_id)]


@router.put("/{experiment_id}/mice", response_model=list[ExperimentSubjectResponse], summary="设置实验小鼠")
async def set_experiment_mice(
    experiment_id: int,
    request: ExperimentMiceUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    svc = ExperimentService(db)
    experiment = await svc.get(user, experiment_id)
    if experiment is None:
        raise HTTPException(status_code=404, detail="实验不存在")
    try:
        mice = await svc.set_mice(
            experiment,
            request.mouse_ids,
            performed_at=request.performed_at,
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    return [_subject_response(mouse) for mouse in mice]
