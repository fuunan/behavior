"""科研绘图工作流服务。"""
from __future__ import annotations

from datetime import datetime, timezone
import csv
import hashlib
import json
import statistics
from pathlib import Path
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models.artifact import Artifact, ArtifactBinding
from backend.app.models.experiment import (
    AnalysisResult, Experiment, ExperimentFile, ExperimentMouse,
)
from backend.app.models.mouse import Mouse
from backend.app.models.plotting import FigureArtifact, PlotProject, ResultDataset
from backend.app.plotting import BioPlotAdapter
from backend.app.plotting.metric_catalog import (
    CORE_FIGURE_METRICS, RECOMMENDED_METRIC, metric_info,
    metric_info_english,
)
from backend.app.schemas.plotting import PlotRecipe
from backend.app.services.artifact_registry_service import ArtifactRegistryService
from backend.app.services.result_curation_service import ResultCurationService
from backend.app.storage.local import LocalFileStore


MIME_TYPES = {
    "png": "image/png",
    "svg": "image/svg+xml",
    "pdf": "application/pdf",
    "tiff": "image/tiff",
    "csv": "text/csv",
    "json": "application/json",
}


class PlottingService:
    def __init__(self, db: AsyncSession, store: LocalFileStore):
        self.db = db
        self.store = store
        self.adapter = BioPlotAdapter()

    async def create_dataset(
        self,
        experiment_ids: list[int] | None = None,
        name: str = "",
        *,
        experiment_record_ids: list[int] | None = None,
        target_dataset: ResultDataset | None = None,
    ) -> ResultDataset:
        record_ids = sorted(set(experiment_record_ids or []))
        ids = sorted(set(experiment_ids or []))
        selected_records: list[ExperimentMouse] = []
        if record_ids:
            record_result = await self.db.execute(
                select(ExperimentMouse).where(
                    ExperimentMouse.id.in_(record_ids)
                )
            )
            selected_records = list(record_result.scalars().all())
            if len(selected_records) != len(record_ids):
                found = {item.id for item in selected_records}
                raise ValueError(
                    f"逐鼠实验记录不存在: {sorted(set(record_ids) - found)}"
                )
            ids = sorted({item.experiment_id for item in selected_records})
        experiment_result = await self.db.execute(
            select(Experiment).where(Experiment.id.in_(ids)).order_by(Experiment.id)
        )
        experiments = list(experiment_result.scalars().all())
        if len(experiments) != len(ids):
            found = {item.id for item in experiments}
            raise ValueError(f"实验不存在: {sorted(set(ids) - found)}")
        project_ids = {item.project_id for item in experiments}
        if len(project_ids) != 1:
            raise ValueError("一个结果数据集只能包含同一项目中的实验")

        analysis_query = (
            select(AnalysisResult, Mouse, Experiment, ExperimentMouse)
            .join(Mouse, AnalysisResult.mouse_id == Mouse.id)
            .join(Experiment, AnalysisResult.experiment_id == Experiment.id)
            .join(
                ExperimentMouse,
                (ExperimentMouse.experiment_id == AnalysisResult.experiment_id)
                & (ExperimentMouse.mouse_id == AnalysisResult.mouse_id),
            )
            .order_by(AnalysisResult.experiment_id, Mouse.mouse_id, AnalysisResult.id)
        )
        if record_ids:
            analysis_query = analysis_query.where(
                AnalysisResult.experiment_record_id.in_(record_ids)
            )
        else:
            analysis_query = analysis_query.where(
                AnalysisResult.experiment_id.in_(ids)
            )
        result = await self.db.execute(analysis_query)
        latest_results: dict[tuple, tuple] = {}
        for analysis, mouse, experiment, record in result.all():
            # 同一实验同一小鼠再次分析属于新修订；数据集默认采用最新修订，
            # 但不同阶段/轮次的观测单元必须同时保留。
            workflow_video_id = (analysis.indicators or {}).get(
                "__workflow_video_id"
            )
            revision_key = (
                record.id,
                ("video", str(workflow_video_id))
                if workflow_video_id not in (None, "")
                else ("record", record.id),
            )
            latest_results[revision_key] = (
                analysis, mouse, experiment, record
            )

        file_result = await self.db.execute(
            select(ExperimentFile).where(ExperimentFile.experiment_id.in_(ids))
        )
        artifact_map: dict[tuple[int, int | None], dict[str, list[int]]] = {}
        for artifact in file_result.scalars().all():
            categories = artifact_map.setdefault(
                (artifact.experiment_id, artifact.mouse_id),
                {"tracking": [], "calibration": [], "background": []},
            )
            if artifact.file_type == "tracking_csv":
                categories["tracking"].append(artifact.id)
            elif artifact.file_type == "calibration":
                categories["calibration"].append(artifact.id)
            elif artifact.file_type == "background":
                categories["background"].append(artifact.id)

        rows: list[dict] = []
        source_ids: list[int] = []
        for analysis, mouse, experiment, record in sorted(
            latest_results.values(),
            key=lambda item: (item[2].id, item[1].mouse_id, item[0].id),
        ):
            source_ids.append(analysis.id)
            extra = mouse.extra_data or {}
            qc_status = str(extra.get("qc_status") or "passed")
            exclusion_reason = str(extra.get("exclusion_reason") or "")
            shared_artifacts = artifact_map.get(
                (experiment.id, None),
                {"tracking": [], "calibration": [], "background": []},
            )
            subject_artifacts = artifact_map.get(
                (experiment.id, mouse.id),
                {"tracking": [], "calibration": [], "background": []},
            )
            performed_at = record.performed_at
            age_days = (
                (performed_at.date() - mouse.birth_date).days
                if performed_at is not None and mouse.birth_date is not None
                else None
            )
            for key, value in (analysis.indicators or {}).items():
                if str(key).startswith("__"):
                    continue
                label, unit = metric_info(analysis.paradigm, key)
                rows.append({
                    "project_id": experiment.project_id,
                    "experiment_id": experiment.id,
                    "experiment_name": experiment.name,
                    "analysis_result_id": analysis.id,
                    "analysis_run_id": None,
                    "experiment_record_id": record.id,
                    "observation_unit_ids": analysis.observation_unit_ids or [],
                    "analysis_revision": analysis.analysis_revision or 1,
                    "analysis_created_at": (
                        analysis.created_at.isoformat()
                        if analysis.created_at is not None else None
                    ),
                    "algorithm_version": f"behaviorapp/{analysis.paradigm.lower()}",
                    "analysis_params": experiment.params or {},
                    "mouse_db_id": mouse.id,
                    "mouse_id": mouse.mouse_id,
                    "paradigm": analysis.paradigm,
                    "repeat_number": record.repeat_number or 1,
                    "performed_at": (
                        performed_at.isoformat()
                        if performed_at is not None else None
                    ),
                    "age_days": age_days,
                    "age_weeks": (
                        round(age_days / 7, 2)
                        if age_days is not None else None
                    ),
                    "phase": (analysis.indicators or {}).get(
                        "__slot_key", extra.get("phase")
                    ),
                    "session_number": (analysis.indicators or {}).get(
                        "__session_number"
                    ),
                    "trial": (analysis.indicators or {}).get(
                        "__trial_number", extra.get("trial")
                    ),
                    "metric_key": key,
                    "metric_label": label,
                    "value": value,
                    "unit": unit,
                    "sex": mouse.sex or "",
                    "genotype": mouse.genotype or "",
                    "strain_name": mouse.strain_name or "",
                    "cage_id": mouse.cage_id or "",
                    "qc_status": qc_status,
                    "exclusion_reason": exclusion_reason,
                    "tracking_artifact_ids": [
                        *shared_artifacts["tracking"],
                        *subject_artifacts["tracking"],
                    ],
                    "calibration_artifact_ids": [
                        *shared_artifacts["calibration"],
                        *subject_artifacts["calibration"],
                    ],
                    "background_artifact_ids": [
                        *shared_artifacts["background"],
                        *subject_artifacts["background"],
                    ],
                })

        if not rows:
            raise ValueError("所选逐鼠实验记录没有已持久化的分析结果")
        paradigms = sorted({item.paradigm for item in experiments})
        values = {
            "project_id": experiments[0].project_id,
            "experiment_id": experiments[0].id if len(experiments) == 1 else None,
            "name": name.strip() or (
                f"{selected_records[0].mouse_id} 的实验记录"
                if len(selected_records) == 1
                else (
                    experiments[0].name if len(experiments) == 1
                    else f"{experiments[0].name} 等 {len(experiments)} 个实验"
                )
            ),
            "paradigm": paradigms[0] if len(paradigms) == 1 else "MIXED",
            "rows": rows,
            "source_analysis_ids": source_ids,
            "provenance": {
                "schema": "behaviorapp.result-dataset/1.0",
                "experiment_ids": ids,
                "experiment_record_ids": record_ids,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "source": "analysis_results",
            },
        }
        if target_dataset is None:
            dataset = ResultDataset(**values)
            self.db.add(dataset)
        else:
            dataset = target_dataset
            for key, value in values.items():
                setattr(dataset, key, value)
        await self.db.flush()
        return dataset

    @staticmethod
    def _is_dynamic_dataset(dataset: ResultDataset) -> bool:
        provenance = dataset.provenance or {}
        return (
            provenance.get("selection_owner") == "mouse_experiment_database"
            and bool(provenance.get("mouse_ids"))
        )

    async def _synchronize_dynamic_dataset(
        self, dataset: ResultDataset
    ) -> ResultDataset:
        if not self._is_dynamic_dataset(dataset):
            return dataset
        provenance = dataset.provenance or {}
        return await self.create_curated_dataset(
            dataset.project_id,
            dataset.paradigm,
            [int(item) for item in provenance.get("mouse_ids") or []],
            dataset.name,
            target_dataset=dataset,
        )

    async def get_dataset(self, dataset_id: int) -> ResultDataset:
        result = await self.db.execute(
            select(ResultDataset).where(ResultDataset.id == dataset_id)
        )
        dataset = result.scalar_one_or_none()
        if dataset is None:
            raise KeyError("结果数据集不存在")
        return await self._synchronize_dynamic_dataset(dataset)

    async def create_curated_dataset(
        self,
        project_id: int,
        paradigm: str,
        mouse_ids: list[int],
        name: str = "",
        *,
        target_dataset: ResultDataset | None = None,
    ) -> ResultDataset:
        """Create or refresh a live cohort from mouse-management rules."""
        paradigm = paradigm.upper()
        groups = await ResultCurationService(self.db).resolve_for_statistics(
            project_id,
            paradigm,
            mouse_ids,
            allow_updated_sources=True,
        )
        record_ids = sorted({
            int(record_id)
            for group in groups
            for record_id in group["selection"]["included_record_ids"]
        })
        previous_provenance = (
            dict(target_dataset.provenance or {}) if target_dataset else {}
        )
        dataset = await self.create_dataset(
            name=name or f"{paradigm} · {len(groups)} 只小鼠统计结果",
            experiment_record_ids=record_ids,
            target_dataset=target_dataset,
        )
        group_by_mouse = {int(item["mouse_id"]): item for item in groups}
        source_ids_by_mouse: dict[int, set[int]] = {}
        for row in dataset.rows or []:
            mouse_id = int(row.get("mouse_db_id") or 0)
            analysis_id = row.get("analysis_result_id")
            if mouse_id and analysis_id is not None:
                source_ids_by_mouse.setdefault(mouse_id, set()).add(
                    int(analysis_id)
                )
        curated_rows: list[dict] = []
        for mouse_id, group in group_by_mouse.items():
            selection = group["selection"]
            included = {int(item) for item in selection["included_record_ids"]}
            method = selection["aggregation_method"]
            rows = [
                row for row in (dataset.rows or [])
                if int(row.get("mouse_db_id") or 0) == mouse_id
                and int(row.get("experiment_record_id") or 0) in included
                and isinstance(row.get("value"), (int, float))
                and not isinstance(row.get("value"), bool)
            ]
            if method == "all_sessions":
                for row in rows:
                    curated_rows.append({
                        **row,
                        "curation_method": method,
                        "source_record_ids": sorted(included),
                    })
                continue
            metric_rows: dict[tuple, list[dict]] = {}
            for row in rows:
                key = (row.get("metric_key"), row.get("phase"), row.get("trial"))
                metric_rows.setdefault(key, []).append(row)
            for same_metric in metric_rows.values():
                same_metric.sort(key=lambda item: (
                    item.get("performed_at") or "",
                    item.get("repeat_number") or 0,
                    item.get("experiment_record_id") or 0,
                ))
                values = [float(item["value"]) for item in same_metric]
                if method in {"latest", "specific"}:
                    value = values[-1]
                elif method == "median":
                    value = float(statistics.median(values))
                elif method == "trimmed_mean":
                    value = float(statistics.fmean(sorted(values)[1:-1]))
                else:
                    value = float(statistics.fmean(values))
                source = dict(same_metric[-1])
                source.update({
                    "value": value,
                    "experiment_record_id": None,
                    "repeat_number": None,
                    "performed_at": None,
                    "curation_method": method,
                    "source_record_ids": sorted(included),
                })
                curated_rows.append(source)
        dataset.rows = curated_rows
        dataset.experiment_id = None
        dataset.paradigm = paradigm
        curation = [{
            "mouse_id": item["mouse_id"],
            "method": item["selection"]["aggregation_method"],
            "record_semantics": item["selection"]["record_semantics"],
            "included_record_ids": item["selection"]["included_record_ids"],
            "source_analysis_ids": sorted(
                source_ids_by_mouse.get(int(item["mouse_id"]), set())
            ),
        } for item in groups]
        content_hash = hashlib.sha256(json.dumps(
            {
                "rows": curated_rows,
                "source_analysis_ids": sorted(dataset.source_analysis_ids or []),
                "curation": curation,
            },
            ensure_ascii=False,
            sort_keys=True,
            default=str,
        ).encode("utf-8")).hexdigest()
        previous_hash = previous_provenance.get("content_hash")
        previous_revision = int(previous_provenance.get("sync_revision") or 0)
        now = datetime.now(timezone.utc).isoformat()
        dataset.provenance = {
            **(dataset.provenance or {}),
            "schema": "behaviorapp.live-curated-result-dataset/1.0",
            "selection_owner": "mouse_experiment_database",
            "mouse_ids": list(group_by_mouse),
            "dynamic": True,
            "curation": curation,
            "content_hash": content_hash,
            "sync_revision": (
                previous_revision + 1
                if content_hash != previous_hash else max(previous_revision, 1)
            ),
            "last_changed_at": (
                now if content_hash != previous_hash
                else previous_provenance.get("last_changed_at") or now
            ),
            "last_synced_at": now,
            "created_at": (
                previous_provenance.get("created_at")
                or (dataset.provenance or {}).get("created_at")
                or now
            ),
        }
        await self.db.flush()
        await self.db.refresh(dataset)
        return dataset

    async def list_datasets(
        self, project_id: int | None = None, experiment_id: int | None = None
    ) -> list[ResultDataset]:
        query = select(ResultDataset).order_by(ResultDataset.id.desc())
        if project_id is not None:
            query = query.where(ResultDataset.project_id == project_id)
        if experiment_id is not None:
            query = query.where(ResultDataset.experiment_id == experiment_id)
        result = await self.db.execute(query)
        datasets = list(result.scalars().all())
        for dataset in datasets:
            await self._synchronize_dynamic_dataset(dataset)
        return datasets

    async def delete_dataset(self, dataset_id: int) -> dict:
        """Delete a plotting dataset and its generated outputs.

        Mouse records and AnalysisResult rows are intentionally outside this
        cascade and are never changed by deleting a candidate dataset.
        """
        dataset = await self.get_dataset(dataset_id)
        projects = list((await self.db.execute(
            select(PlotProject).where(PlotProject.dataset_id == dataset_id)
        )).scalars().all())
        project_ids = [item.id for item in projects]
        artifacts = []
        if project_ids:
            artifacts = list((await self.db.execute(
                select(FigureArtifact).where(
                    FigureArtifact.plot_project_id.in_(project_ids)
                )
            )).scalars().all())

        figure_artifact_ids = [item.id for item in artifacts]
        shadow_rows = []
        registry_paths = {}
        if figure_artifact_ids:
            shadow_rows = list((await self.db.execute(
                select(Artifact, ArtifactBinding)
                .join(ArtifactBinding, ArtifactBinding.artifact_id == Artifact.id)
                .where(ArtifactBinding.figure_artifact_id.in_(figure_artifact_ids))
            )).all())
            invalidated_at = datetime.now(timezone.utc).replace(tzinfo=None)
            for artifact, binding in shadow_rows:
                from backend.app.services.artifact_resolution_service import (
                    validate_artifact_record,
                )
                registry_paths[int(binding.figure_artifact_id)] = (
                    await validate_artifact_record(artifact, self.store)
                ).path
                artifact.status = "invalidated"
                artifact.invalidated_at = invalidated_at
                artifact.invalidation_reason = "figure_artifact_deleted_with_dataset"
                # SQLite deployments do not globally enable FK actions on all
                # connections, so make the subject-binding cleanup explicit.
                await self.db.delete(binding)

        storage_root = self.store.root.resolve()
        removed_files = 0
        for artifact in artifacts:
            path = registry_paths.get(int(artifact.id)) or Path(artifact.file_path).resolve()
            if path.is_relative_to(storage_root) and path.is_file():
                path.unlink()
                removed_files += 1
            await self.db.delete(artifact)
        for project in projects:
            await self.db.delete(project)
        await self.db.delete(dataset)
        await self.db.flush()
        return {
            "dataset_id": dataset_id,
            "plot_projects": len(projects),
            "artifact_records": len(artifacts),
            "removed_files": removed_files,
        }

    def dataset_capabilities(self, dataset: ResultDataset) -> dict:
        metrics = self.adapter.numeric_metrics(dataset.rows or [])
        for item in metrics:
            english_label, english_unit = metric_info_english(
                dataset.paradigm, item["key"]
            )
            item["publication_label"] = english_label
            item["publication_unit"] = english_unit
        available = {item["key"] for item in metrics}
        return {
            "metrics": metrics,
            "core_figure_metrics": [
                item for item in CORE_FIGURE_METRICS.get(dataset.paradigm, [])
                if item in available
            ],
            "group_fields": self.adapter.available_group_fields(dataset.rows or []),
            "chart_types": ["bar", "box", "line"],
            "repeat_handling_modes": [
                "mouse_mean", "latest", "all_sessions",
            ],
            "statistics_methods": [
                "auto", "none", "unpaired_ttest", "one_way_anova",
                "mann_whitney", "kruskal_wallis",
            ],
            "themes": ["Nature", "Nature Wong", "Science", "Gray"],
            "export_formats": ["png", "svg", "pdf", "tiff"],
        }

    def recommended_recipe(self, dataset: ResultDataset) -> PlotRecipe:
        capabilities = self.dataset_capabilities(dataset)
        metrics = [item["key"] for item in capabilities["metrics"]]
        preferred = RECOMMENDED_METRIC.get(dataset.paradigm)
        metric_key = preferred if preferred in metrics else metrics[0]
        group_fields = capabilities["group_fields"]
        group_by = next(
            (field for field in ("genotype", "sex", "experiment_name") if field in group_fields),
            "",
        )
        label, unit = metric_info_english(dataset.paradigm, metric_key)
        panel_metrics = [
            item for item in CORE_FIGURE_METRICS.get(dataset.paradigm, [])
            if item in metrics
        ]
        curation = (dataset.provenance or {}).get("curation") or []
        repeat_handling = (
            "all_sessions"
            if any(item.get("method") == "all_sessions" for item in curation)
            else "mouse_mean"
        )
        return PlotRecipe(
            figure_mode="core_panel" if len(panel_metrics) >= 2 else "single",
            panel_metrics=panel_metrics,
            language="en",
            auto_labels=True,
            chart_type="box",
            metric_key=metric_key,
            group_by=group_by,
            title=f"{dataset.paradigm} behavioral outcomes",
            x_label=(group_by.replace("_", " ").title() if group_by else "All subjects"),
            y_label=f"{label} ({unit})" if unit else label,
            show_points=True,
            repeat_handling=repeat_handling,
            statistics_method="auto",
            theme="Nature",
            style={
                "figure_width": 7.2,
                "figure_height": 6.4 if len(panel_metrics) > 2 else 3.5,
                "font_size": 9,
                "title_size": 10,
                "label_size": 9,
                "tick_size": 8,
                "marker_size": 4,
                "individual_alpha": 0.65,
                "line_width": 1.2,
                "y_grid": False,
            },
        )

    async def create_plot_project(
        self, dataset_id: int, name: str = "", recipe: PlotRecipe | None = None
    ) -> PlotProject:
        dataset = await self.get_dataset(dataset_id)
        resolved = recipe or self.recommended_recipe(dataset)
        project = PlotProject(
            project_id=dataset.project_id,
            dataset_id=dataset.id,
            name=name.strip() or f"{dataset.name} 推荐图",
            recipe=resolved.model_dump(),
            status="draft",
        )
        self.db.add(project)
        await self.db.flush()
        return project

    async def get_plot_project(self, project_id: int) -> PlotProject:
        result = await self.db.execute(
            select(PlotProject).where(PlotProject.id == project_id)
        )
        project = result.scalar_one_or_none()
        if project is None:
            raise KeyError("绘图项目不存在")
        return project

    async def list_plot_projects(
        self, project_id: int | None = None, dataset_id: int | None = None
    ) -> list[PlotProject]:
        query = select(PlotProject).order_by(PlotProject.id.desc())
        if project_id is not None:
            query = query.where(PlotProject.project_id == project_id)
        if dataset_id is not None:
            query = query.where(PlotProject.dataset_id == dataset_id)
        result = await self.db.execute(query)
        return list(result.scalars().all())

    async def update_plot_project(
        self,
        project_id: int,
        *,
        name: str | None = None,
        recipe: PlotRecipe | None = None,
    ) -> PlotProject:
        project = await self.get_plot_project(project_id)
        if name is not None:
            project.name = name
        if recipe is not None:
            project.recipe = recipe.model_dump()
        project.status = "draft"
        await self.db.flush()
        await self.db.refresh(project)
        return project

    async def _add_artifact(
        self,
        project: PlotProject,
        work_path: Path,
        final_path: Path,
        storage_key: str,
        registry: ArtifactRegistryService,
        *,
        artifact_type: str,
        image_format: str,
        metadata: dict | None = None,
        provenance: dict,
        lineage: list[tuple[int, str]] | None = None,
    ) -> FigureArtifact:
        artifact = FigureArtifact(
            plot_project_id=project.id,
            artifact_type=artifact_type,
            format=image_format,
            file_path=str(final_path.resolve()),
            mime_type=MIME_TYPES[image_format],
            file_size=0,
            checksum="",
            metadata_json=metadata or {},
        )
        self.db.add(artifact)
        await self.db.flush()
        pending = await registry.stage_publication(
            work_path,
            storage_key,
            artifact_type=f"plot_{artifact_type}",
            schema_name=f"behaviorapp.plot-{artifact_type}",
            schema_version="1.0",
            binding={"figure_artifact_id": artifact.id},
            relation_type="shadow_of",
            lineage=lineage,
            project_id=project.project_id,
            parameters_json={
                "recipe": project.recipe or {},
                "format": image_format,
            },
            provenance_json=provenance,
            move_source=True,
        )
        artifact.file_size = int(pending.artifact.byte_size or 0)
        artifact.checksum = str(pending.artifact.sha256 or "")
        artifact.mime_type = str(pending.artifact.mime_type or MIME_TYPES[image_format])
        await self.db.flush()
        return artifact

    async def _plot_input_lineage(self, dataset: ResultDataset) -> list[tuple[int, str]]:
        source_ids = [int(item) for item in (dataset.source_analysis_ids or [])]
        if not source_ids:
            return []
        result = await self.db.execute(
            select(ArtifactBinding.artifact_id)
            .join(Artifact, Artifact.id == ArtifactBinding.artifact_id)
            .where(
                ArtifactBinding.analysis_result_id.in_(source_ids),
                Artifact.status == "ready",
            )
            .distinct()
        )
        return [(int(item), "derived_from") for item in result.scalars().all()]

    async def latest_artifacts(
        self, plot_project_id: int
    ) -> list[FigureArtifact]:
        await self.get_plot_project(plot_project_id)
        result = await self.db.execute(
            select(FigureArtifact)
            .where(FigureArtifact.plot_project_id == plot_project_id)
            .order_by(FigureArtifact.id.desc())
        )
        latest_by_type: dict[str, FigureArtifact] = {}
        for artifact in result.scalars().all():
            latest_by_type.setdefault(artifact.artifact_type, artifact)
        order = {"figure": 0, "data": 1, "recipe": 2, "statistics": 3}
        return sorted(
            latest_by_type.values(),
            key=lambda item: order.get(item.artifact_type, 99),
        )

    async def render(
        self, project_id: int, image_format: str = "png", dpi: int = 300
    ) -> tuple[PlotProject, list[FigureArtifact]]:
        project = await self.get_plot_project(project_id)
        dataset = await self.get_dataset(project.dataset_id)
        render_id = uuid4().hex
        output_prefix = f"plots/{project.id}/{render_id}"
        output_dir = self.store.ensure_dir(output_prefix)
        figure_path = output_dir / f"figure.{image_format}"
        work_paths = {
            "figure": output_dir / f".figure.work.{image_format}",
            "data": output_dir / ".data.work.csv",
            "recipe": output_dir / ".recipe.work.json",
            "statistics": output_dir / ".statistics.work.json",
        }
        final_paths = {
            "figure": figure_path,
            "data": output_dir / "data.csv",
            "recipe": output_dir / "recipe.json",
            "statistics": output_dir / "statistics.json",
        }
        registry = ArtifactRegistryService(self.db, self.store)
        try:
            render_metadata = self.adapter.render(
                dataset.rows or [],
                project.recipe or {},
                work_paths["figure"],
                image_format=image_format,
                dpi=dpi,
            )
            render_metadata["dataset_provenance"] = dataset.provenance or {}
            render_metadata["dataset_source_analysis_ids"] = dataset.source_analysis_ids or []
            project.statistics = render_metadata["statistics"]
            project.status = "rendered"

            export_metric_keys = (
                set(project.recipe.get("panel_metrics") or [])
                if project.recipe.get("figure_mode") == "core_panel"
                else {project.recipe.get("metric_key")}
            )
            metric_rows = [
                row for row in (dataset.rows or [])
                if row.get("metric_key") in export_metric_keys
            ]
            fieldnames = sorted({key for row in metric_rows for key in row})
            with work_paths["data"].open("w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(metric_rows)

            work_paths["recipe"].write_text(json.dumps({
                "schema": "behaviorapp.plot-recipe/1.0",
                "dataset_id": dataset.id,
                "dataset_provenance": dataset.provenance,
                "recipe": project.recipe,
                "statistics": project.statistics,
            }, ensure_ascii=False, indent=2), encoding="utf-8")
            work_paths["statistics"].write_text(
                json.dumps(project.statistics, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

            lineage = await self._plot_input_lineage(dataset)
            provenance = {
                "schema": "behaviorapp.plot-artifact/1.0",
                "render_id": render_id,
                "plot_project_id": project.id,
                "dataset_id": dataset.id,
                "dataset_source_analysis_ids": dataset.source_analysis_ids or [],
                "dataset_provenance": dataset.provenance or {},
                "recipe": project.recipe or {},
                "statistics": project.statistics or {},
            }
            specs = [
                ("figure", image_format, render_metadata),
                ("data", "csv", None),
                ("recipe", "json", None),
                ("statistics", "json", None),
            ]
            artifacts = []
            for artifact_type, artifact_format, metadata in specs:
                artifacts.append(await self._add_artifact(
                    project,
                    work_paths[artifact_type],
                    final_paths[artifact_type],
                    f"{output_prefix}/{final_paths[artifact_type].name}",
                    registry,
                    artifact_type=artifact_type,
                    image_format=artifact_format,
                    metadata=metadata,
                    provenance={**provenance, "artifact_type": artifact_type},
                    lineage=lineage,
                ))
            await self.db.flush()
            await self.db.refresh(project)
            await registry.commit()
            return project, artifacts
        except Exception:
            try:
                await registry.rollback()
            finally:
                for work_path in work_paths.values():
                    if work_path.parent == output_dir:
                        work_path.unlink(missing_ok=True)
                try:
                    output_dir.rmdir()
                except (FileNotFoundError, OSError):
                    pass
            raise

    async def get_artifact(self, artifact_id: int) -> FigureArtifact:
        result = await self.db.execute(
            select(FigureArtifact).where(FigureArtifact.id == artifact_id)
        )
        artifact = result.scalar_one_or_none()
        if artifact is None:
            raise KeyError("绘图产物不存在")
        return artifact
