"""小鼠 API 路由"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.models.base import get_db
from backend.app.models.user import User
from backend.app.api.deps import get_current_user
from backend.app.schemas.mouse import (
    MouseCreate, MouseUpdate, MouseResponse,
    LifeEventCreate, LifeEventResponse,
    BatchUpdateRequest, BatchLifeEventRequest, MouseImportRequest,
)
from backend.app.schemas.experiment import (
    MouseExperimentRecordCreate,
    MouseExperimentRecordResponse,
    MouseExperimentRecordUpdate,
)
from backend.app.services.experiment_service import ExperimentService
from backend.app.services.mouse_service import MouseService
from backend.app.schemas.result_curation import ResultCurationUpdate
from backend.app.services.result_curation_service import ResultCurationService

router = APIRouter()


@router.get(
    "/{mouse_id}/experiment-database",
    summary="按实验类型读取小鼠实验数据库与重复一致性",
)
async def get_mouse_experiment_database(
    mouse_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        return await ResultCurationService(db).list_database(mouse_id)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error))


@router.put(
    "/{mouse_id}/experiment-database/{paradigm}/selection",
    summary="保存完整实验记录进入统计的规则",
)
async def save_mouse_result_selection(
    mouse_id: int,
    paradigm: str,
    request: ResultCurationUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        return await ResultCurationService(db).save_selection(
            mouse_id, paradigm, request
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error))


def _experiment_record_response(record, experiment, mouse):
    performed_at = record.performed_at
    if performed_at is None and experiment.experiment_date is not None:
        from datetime import datetime, time

        performed_at = datetime.combine(experiment.experiment_date, time.min)
    age_days = None
    if mouse.birth_date is not None and performed_at is not None:
        age_days = (performed_at.date() - mouse.birth_date).days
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


@router.get("", response_model=list[MouseResponse], summary="列出小鼠", description="按项目ID查询，可选按基因型/性别/状态筛选")
async def list_mice(
    project_id: int = Query(...),
    genotype: str | None = None,
    sex: str | None = None,
    status: str | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    svc = MouseService(db)
    mice = await svc.list_mice(user, project_id, genotype, sex, status)
    return [
        MouseResponse(
            id=m.id, project_id=m.project_id, mouse_id=m.mouse_id,
            ear_tag=m.ear_tag, strain_name=m.strain_name, sex=m.sex,
            genotype=m.genotype, birth_date=m.birth_date, cage_id=m.cage_id,
            wean_date=m.wean_date, sire_id=m.sire_id, dam_id=m.dam_id,
            status=m.status, created_at=m.created_at,
            extra_data=m.extra_data or {},
            life_events=[LifeEventResponse.model_validate(e) for e in (m.life_events or [])],
        )
        for m in mice
    ]


@router.post("", response_model=MouseResponse, status_code=201, summary="添加小鼠")
async def create_mouse(
    req: MouseCreate,
    project_id: int = Query(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    svc = MouseService(db)
    try:
        mouse = await svc.create_mouse(user, project_id, **req.model_dump())
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error))
    return MouseResponse(
        id=mouse.id, project_id=mouse.project_id, mouse_id=mouse.mouse_id,
        ear_tag=mouse.ear_tag, strain_name=mouse.strain_name, sex=mouse.sex,
        genotype=mouse.genotype, birth_date=mouse.birth_date, cage_id=mouse.cage_id,
        wean_date=mouse.wean_date, sire_id=mouse.sire_id, dam_id=mouse.dam_id,
        status=mouse.status, created_at=mouse.created_at, life_events=[],
        extra_data=mouse.extra_data or {},
    )


@router.patch("/{mouse_id}", response_model=MouseResponse, summary="更新小鼠信息")
async def update_mouse(
    mouse_id: int, req: MouseUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    svc = MouseService(db)
    mouse = await svc.update_mouse(user, mouse_id, **req.model_dump(exclude_unset=True))
    if not mouse:
        raise HTTPException(status_code=404, detail="小鼠不存在")
    return MouseResponse(
        id=mouse.id, project_id=mouse.project_id, mouse_id=mouse.mouse_id,
        ear_tag=mouse.ear_tag, strain_name=mouse.strain_name, sex=mouse.sex,
        genotype=mouse.genotype, birth_date=mouse.birth_date, cage_id=mouse.cage_id,
        wean_date=mouse.wean_date, sire_id=mouse.sire_id, dam_id=mouse.dam_id,
        status=mouse.status, created_at=mouse.created_at,
        extra_data=mouse.extra_data or {},
        life_events=[LifeEventResponse.model_validate(e) for e in (mouse.life_events or [])],
    )


@router.post("/batch", status_code=200, summary="批量更新", description="批量修改多只小鼠的字段")
async def batch_update(
    req: BatchUpdateRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    svc = MouseService(db)
    count = await svc.batch_update(user, req.mouse_ids, req.updates.model_dump(exclude_none=True))
    return {"ok": True, "count": count}


@router.post("/batch/life-events", summary="批量添加生命周期事件")
async def batch_add_life_event(
    req: BatchLifeEventRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    svc = MouseService(db)
    count = await svc.batch_add_life_event(
        user, req.mouse_ids, req.event_date, req.event_type, req.detail
    )
    return {"ok": True, "count": count}


@router.get(
    "/{mouse_id}/experiments",
    response_model=list[MouseExperimentRecordResponse],
    summary="读取小鼠的全部实验档案",
)
async def list_mouse_experiments(
    mouse_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    mouse = await MouseService(db).get_mouse(user, mouse_id)
    if mouse is None:
        raise HTTPException(status_code=404, detail="小鼠不存在")
    rows = await ExperimentService(db).list_mouse_records(user, mouse_id)
    return [
        _experiment_record_response(record, experiment, item_mouse)
        for record, experiment, item_mouse in rows
    ]


@router.post(
    "/{mouse_id}/experiments",
    response_model=MouseExperimentRecordResponse,
    status_code=201,
    summary="在小鼠档案中创建实验记录",
)
async def create_mouse_experiment(
    mouse_id: int,
    request: MouseExperimentRecordCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    from backend.app.paradigms import get_paradigm_definition

    mouse = await MouseService(db).get_mouse(user, mouse_id)
    if mouse is None:
        raise HTTPException(status_code=404, detail="小鼠不存在")
    try:
        get_paradigm_definition(request.paradigm)
        service = ExperimentService(db)
        record = await service.create_mouse_record(
            mouse,
            user=user,
            **request.model_dump(),
            created_by=user.id,
        )
        row = await service.get_mouse_record(user, mouse_id, record.id)
        return _experiment_record_response(*row)
    except (KeyError, ValueError) as error:
        raise HTTPException(status_code=422, detail=str(error))


@router.patch(
    "/{mouse_id}/experiments/{record_id}",
    response_model=MouseExperimentRecordResponse,
    summary="修改逐鼠实验记录",
)
async def update_mouse_experiment(
    mouse_id: int,
    record_id: int,
    request: MouseExperimentRecordUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    service = ExperimentService(db)
    try:
        if request.paradigm is not None:
            from backend.app.paradigms import get_paradigm_definition

            get_paradigm_definition(request.paradigm)
        record = await service.update_mouse_record(
            user, mouse_id, record_id, **request.model_dump(exclude_unset=True)
        )
    except (KeyError, ValueError) as error:
        raise HTTPException(status_code=422, detail=str(error))
    if record is None:
        raise HTTPException(status_code=404, detail="实验记录不存在")
    row = await service.get_mouse_record(user, mouse_id, record.id)
    return _experiment_record_response(*row)


@router.delete(
    "/{mouse_id}/experiments/{record_id}",
    status_code=204,
    summary="删除逐鼠实验记录及该鼠的派生结果",
)
async def delete_mouse_experiment(
    mouse_id: int,
    record_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not await ExperimentService(db).delete_mouse_record(user, mouse_id, record_id):
        raise HTTPException(status_code=404, detail="实验记录不存在")


@router.post("/{mouse_id}/life-events", response_model=LifeEventResponse, summary="添加生命周期事件")
async def add_life_event(
    mouse_id: int, req: LifeEventCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    svc = MouseService(db)
    mouse = await svc.get_mouse(user, mouse_id)
    if not mouse:
        raise HTTPException(status_code=404, detail="小鼠不存在")
    event = await svc.add_life_event(user, mouse_id, req.event_date, req.event_type, req.detail)
    return LifeEventResponse.model_validate(event)


@router.post("/import", summary="批量导入小鼠")
async def import_mice(
    req: MouseImportRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    svc = MouseService(db)
    created = []
    errors = []
    for index, row in enumerate(req.rows, start=1):
        try:
            mouse = await svc.create_mouse(user, req.project_id, **row.model_dump())
            created.append(mouse.id)
        except ValueError as error:
            errors.append({"row": index, "message": str(error)})
    return {"ok": not errors, "created_ids": created, "errors": errors}


@router.get("/export", summary="导出项目小鼠")
async def export_mice(
    project_id: int = Query(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    svc = MouseService(db)
    mice = await svc.list_mice(user, project_id)
    return {
        "columns": [
            "mouse_id", "ear_tag", "strain_name", "sex", "genotype",
            "birth_date", "wean_date", "cage_id", "status",
        ],
        "rows": [
            {
                "mouse_id": mouse.mouse_id,
                "ear_tag": mouse.ear_tag,
                "strain_name": mouse.strain_name,
                "sex": mouse.sex,
                "genotype": mouse.genotype,
                "birth_date": mouse.birth_date,
                "wean_date": mouse.wean_date,
                "cage_id": mouse.cage_id,
                "status": mouse.status,
            }
            for mouse in mice
        ],
    }


@router.delete("/{mouse_id}", status_code=204, summary="删除未关联实验的小鼠")
async def delete_mouse(
    mouse_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    svc = MouseService(db)
    try:
        deleted = await svc.delete_mouse(user, mouse_id)
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error))
    if not deleted:
        raise HTTPException(status_code=404, detail="小鼠不存在")
