"""分析后科研绘图工作流 API。"""
from pathlib import Path
from io import StringIO
import csv

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.deps import get_current_user
from backend.app.config import get_settings
from backend.app.models.base import get_db
from backend.app.models.plotting import FigureArtifact, PlotProject, ResultDataset
from backend.app.models.user import User
from backend.app.schemas.plotting import (
    PlotProjectCreate,
    PlotProjectUpdate,
    PlotRenderRequest,
    ResultDatasetCreate,
    ResultExportRequest,
)
from backend.app.schemas.result_curation import CuratedDatasetCreate, CuratedExportRequest
from backend.app.services.plotting_service import PlottingService
from backend.app.services.artifact_resolution_service import (
    ArtifactResolutionError,
    resolve_artifact,
)
from backend.app.storage.local import LocalFileStore

router = APIRouter()


def _export_csv(rows: list[dict], fmt: str, include_excluded: bool) -> bytes:
    if not include_excluded:
        rows = [
            row for row in rows
            if str(row.get("qc_status", "passed")).lower()
            not in {"excluded", "failed"}
        ]
    if fmt == "wide_csv":
        base_keys = [
            "project_id", "experiment_id", "experiment_name",
            "experiment_record_id", "mouse_db_id", "mouse_id", "paradigm",
            "repeat_number", "performed_at", "age_days", "age_weeks",
            "phase", "trial", "sex", "genotype", "strain_name", "cage_id",
            "qc_status", "exclusion_reason",
        ]
        metric_keys = sorted({
            str(row["metric_key"]) for row in rows if row.get("metric_key")
        })
        grouped: dict[tuple, dict] = {}
        for row in rows:
            identity = tuple(row.get(key) for key in base_keys)
            target = grouped.setdefault(
                identity, {key: row.get(key) for key in base_keys}
            )
            target[str(row["metric_key"])] = row.get("value")
        rows = list(grouped.values())
        fieldnames = base_keys + metric_keys
    else:
        fieldnames = sorted({key for row in rows for key in row.keys()})
    buffer = StringIO()
    writer = csv.DictWriter(buffer, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8-sig")


def _service(db: AsyncSession) -> PlottingService:
    return PlottingService(
        db, LocalFileStore(get_settings().file_storage_root)
    )


def _dataset_payload(dataset: ResultDataset, *, include_rows: bool = True) -> dict:
    payload = {
        "id": dataset.id,
        "project_id": dataset.project_id,
        "experiment_id": dataset.experiment_id,
        "name": dataset.name,
        "paradigm": dataset.paradigm,
        "kind": dataset.kind,
        "schema_version": dataset.schema_version,
        "row_count": len(dataset.rows or []),
        "source_analysis_ids": dataset.source_analysis_ids or [],
        "provenance": dataset.provenance or {},
        "status": dataset.status,
        "created_at": dataset.created_at,
        "updated_at": dataset.updated_at,
    }
    if include_rows:
        payload["rows"] = dataset.rows or []
    return payload


def _plot_payload(project: PlotProject) -> dict:
    return {
        "id": project.id,
        "project_id": project.project_id,
        "dataset_id": project.dataset_id,
        "name": project.name,
        "recipe_version": project.recipe_version,
        "recipe": project.recipe or {},
        "statistics": project.statistics or {},
        "status": project.status,
        "created_at": project.created_at,
        "updated_at": project.updated_at,
    }


def _artifact_payload(artifact: FigureArtifact) -> dict:
    return {
        "id": artifact.id,
        "plot_project_id": artifact.plot_project_id,
        "artifact_type": artifact.artifact_type,
        "format": artifact.format,
        "mime_type": artifact.mime_type,
        "file_size": artifact.file_size,
        "checksum": artifact.checksum,
        "metadata": artifact.metadata_json or {},
        "content_url": f"/api/v1/plotting/artifacts/{artifact.id}/content",
        "created_at": artifact.created_at,
    }


@router.post("/datasets", summary="从分析结果创建旧版固定数据集")
async def create_dataset(
    request: ResultDatasetCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        dataset = await _service(db).create_dataset(
            request.experiment_ids,
            request.name,
            experiment_record_ids=request.experiment_record_ids,
        )
        return _dataset_payload(dataset)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.post(
    "/curated-datasets",
    summary="按实验类型和小鼠创建动态统计就绪数据集",
)
async def create_curated_dataset(
    request: CuratedDatasetCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        dataset = await _service(db).create_curated_dataset(
            request.project_id,
            request.paradigm,
            request.mouse_ids,
            request.name,
        )
        return _dataset_payload(dataset)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error))


@router.post(
    "/curated-exports",
    summary="导出按小鼠实验数据库规则整理后的结果",
)
async def export_curated_results(
    request: CuratedExportRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        dataset = await _service(db).create_curated_dataset(
            request.project_id, request.paradigm, request.mouse_ids, request.name
        )
        await db.commit()
        payload = _export_csv(
            dataset.rows or [], request.format, request.include_excluded
        )
        filename = f"behaviorapp-curated-{dataset.id}-{request.format}.csv"
        return StreamingResponse(
            iter([payload]),
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "X-BehaviorApp-Dataset-Id": str(dataset.id),
            },
        )
    except ValueError as error:
        await db.rollback()
        raise HTTPException(status_code=422, detail=str(error))


@router.post("/exports", summary="导出已选小鼠实验结果表格")
async def export_results(
    request: ResultExportRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        dataset = await _service(db).create_dataset(
            request.experiment_ids,
            request.name or "result-export",
            experiment_record_ids=request.experiment_record_ids,
        )
        await db.commit()
        payload = _export_csv(
            dataset.rows or [], request.format, request.include_excluded
        )
        filename = f"behaviorapp-results-{dataset.id}-{request.format}.csv"
        return StreamingResponse(
            iter([payload]),
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "X-BehaviorApp-Dataset-Id": str(dataset.id),
            },
        )
    except ValueError as error:
        await db.rollback()
        raise HTTPException(status_code=400, detail=str(error))


@router.get("/datasets", summary="列出结果数据集")
async def list_datasets(
    project_id: int | None = Query(default=None),
    experiment_id: int | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    datasets = await _service(db).list_datasets(project_id, experiment_id)
    return [_dataset_payload(item, include_rows=False) for item in datasets]


@router.get("/datasets/{dataset_id}", summary="读取结果数据集")
async def get_dataset(
    dataset_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    service = _service(db)
    try:
        dataset = await service.get_dataset(dataset_id)
        payload = _dataset_payload(dataset)
        payload["capabilities"] = service.dataset_capabilities(dataset)
        return payload
    except KeyError as error:
        raise HTTPException(status_code=404, detail=str(error))


@router.delete("/datasets/{dataset_id}", summary="删除候选绘图数据集及其生成产物")
async def delete_dataset(
    dataset_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        result = await _service(db).delete_dataset(dataset_id)
        await db.commit()
        return result
    except KeyError as error:
        raise HTTPException(status_code=404, detail=str(error))


@router.get("/datasets/{dataset_id}/recommended-recipe", summary="获取范式推荐绘图配方")
async def recommended_recipe(
    dataset_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    service = _service(db)
    try:
        dataset = await service.get_dataset(dataset_id)
        return service.recommended_recipe(dataset).model_dump()
    except KeyError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except IndexError:
        raise HTTPException(status_code=400, detail="数据集没有可绘制数值指标")


@router.post("/projects", summary="创建绘图项目")
async def create_plot_project(
    request: PlotProjectCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        project = await _service(db).create_plot_project(
            request.dataset_id, request.name, request.recipe
        )
        return _plot_payload(project)
    except KeyError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except (IndexError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.get("/projects", summary="列出绘图项目")
async def list_plot_projects(
    project_id: int | None = Query(default=None),
    dataset_id: int | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    projects = await _service(db).list_plot_projects(project_id, dataset_id)
    return [_plot_payload(item) for item in projects]


@router.get("/projects/{plot_project_id}", summary="读取绘图项目")
async def get_plot_project(
    plot_project_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        return _plot_payload(
            await _service(db).get_plot_project(plot_project_id)
        )
    except KeyError as error:
        raise HTTPException(status_code=404, detail=str(error))


@router.patch("/projects/{plot_project_id}", summary="更新绘图配方")
async def update_plot_project(
    plot_project_id: int,
    request: PlotProjectUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        project = await _service(db).update_plot_project(
            plot_project_id, name=request.name, recipe=request.recipe
        )
        return _plot_payload(project)
    except KeyError as error:
        raise HTTPException(status_code=404, detail=str(error))


@router.post("/projects/{plot_project_id}/render", summary="无界面渲染并导出完整产物")
async def render_plot_project(
    plot_project_id: int,
    request: PlotRenderRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        project, artifacts = await _service(db).render(
            plot_project_id, request.format, request.dpi
        )
        return {
            "project": _plot_payload(project),
            "artifacts": [_artifact_payload(item) for item in artifacts],
        }
    except KeyError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.get(
    "/projects/{plot_project_id}/artifacts",
    summary="读取绘图项目最近一次渲染产物",
)
async def list_latest_plot_artifacts(
    plot_project_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        artifacts = await _service(db).latest_artifacts(plot_project_id)
        return [_artifact_payload(item) for item in artifacts]
    except KeyError as error:
        raise HTTPException(status_code=404, detail=str(error))


@router.get("/artifacts/{artifact_id}/content", summary="Download or preview plot artifact")
async def artifact_content(
    artifact_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        artifact = await _service(db).get_artifact(artifact_id)
    except KeyError as error:
        raise HTTPException(status_code=404, detail=str(error))
    try:
        resolved = await resolve_artifact(
            db,
            LocalFileStore(get_settings().file_storage_root),
            subject_kind="figure_artifact",
            subject_id=int(artifact.id),
            artifact_types=(
                f"plot_{artifact.artifact_type}",
                "historical_figure_artifact",
            ),
            legacy_path=artifact.file_path,
        )
    except ArtifactResolutionError as error:
        raise HTTPException(
            status_code=410,
            detail={"code": error.code, "message": error.message},
        ) from error
    path = resolved.path
    return FileResponse(
        path,
        media_type=artifact.mime_type,
        filename=path.name,
    )
