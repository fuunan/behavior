"""Create traceable male/female OF Het-vs-WT E2E plotting artifacts.

This intentionally does not accept pending workflow reviews.  It snapshots the
latest usable workflow analysis and records its review status in provenance.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import select

from backend.app.config import get_settings
from backend.app.models.base import async_session
from backend.app.models.experiment import Experiment, ExperimentMouse
from backend.app.models.mouse import Mouse
from backend.app.models.plotting import ResultDataset
from backend.app.plotting.metric_catalog import metric_info
from backend.app.schemas.plotting import PlotRecipe
from backend.app.services.plotting_service import PlottingService
from backend.app.services.workflow_service import WorkflowService
from backend.app.storage.local import LocalFileStore


PROJECT_ID = 22
PARADIGM = "OF"
METRIC = "total_dist"


async def main() -> None:
    settings = get_settings()
    store = LocalFileStore(settings.file_storage_root)
    workflow = WorkflowService(store)
    async with async_session() as db:
        result = await db.execute(
            select(ExperimentMouse, Experiment, Mouse)
            .join(Experiment, Experiment.id == ExperimentMouse.experiment_id)
            .join(Mouse, Mouse.id == ExperimentMouse.mouse_id)
            .where(
                Experiment.project_id == PROJECT_ID,
                Experiment.paradigm == PARADIGM,
            )
            .order_by(Mouse.mouse_id)
        )
        snapshots: dict[str, list[dict]] = {"M": [], "F": []}
        source_records: dict[str, list[dict]] = {"M": [], "F": []}
        for record, experiment, mouse in result.all():
            manifest = workflow.load_manifest(
                experiment.id, experiment.project_id, experiment.paradigm
            )
            analyses = [
                item for item in manifest.get("analyses", [])
                if item.get("indicators") and not item.get("errors")
            ]
            if not analyses:
                raise RuntimeError(f"{mouse.mouse_id} has no usable OF analysis")
            analysis = analyses[-1]
            sex = str(mouse.sex or "").upper()
            genotype = str(mouse.genotype or "").upper()
            if sex not in snapshots or genotype not in {"HET", "WT"}:
                raise RuntimeError(
                    f"Unsupported group for {mouse.mouse_id}: {sex}/{genotype}"
                )
            source_records[sex].append({
                "experiment_record_id": record.id,
                "experiment_id": experiment.id,
                "mouse_id": mouse.mouse_id,
                "workflow_analysis_id": analysis.get("id"),
                "review_status": analysis.get("review_status") or "pending",
            })
            for key, value in (analysis.get("indicators") or {}).items():
                if str(key).startswith("__") or not isinstance(value, (int, float)):
                    continue
                label, unit = metric_info(PARADIGM, key)
                snapshots[sex].append({
                    "project_id": PROJECT_ID,
                    "experiment_id": experiment.id,
                    "experiment_name": experiment.name,
                    "experiment_record_id": record.id,
                    "analysis_result_id": analysis.get("id"),
                    "mouse_db_id": mouse.id,
                    "mouse_id": mouse.mouse_id,
                    "paradigm": PARADIGM,
                    "repeat_number": record.repeat_number or 1,
                    "metric_key": key,
                    "metric_label": label,
                    "value": float(value),
                    "unit": unit,
                    "sex": sex,
                    "genotype": genotype,
                    "qc_status": "pending_review",
                    "review_status": analysis.get("review_status") or "pending",
                })

        all_subjects = {
            row["mouse_id"] for rows in snapshots.values() for row in rows
            if row["metric_key"] == METRIC
        }
        if len(all_subjects) != 17:
            raise RuntimeError(f"Expected 17 OF subjects, found {len(all_subjects)}")

        plotting = PlottingService(db, store)
        summary = {"project_id": PROJECT_ID, "paradigm": PARADIGM, "metric": METRIC, "outputs": []}
        for sex, sex_label in (("M", "Male"), ("F", "Female")):
            metric_rows = [r for r in snapshots[sex] if r["metric_key"] == METRIC]
            groups = {
                genotype: sorted(
                    r["mouse_id"] for r in metric_rows if r["genotype"] == genotype
                )
                for genotype in ("HET", "WT")
            }
            if not groups["HET"] or not groups["WT"]:
                raise RuntimeError(f"{sex_label} is missing HET or WT subjects")
            dataset = ResultDataset(
                project_id=PROJECT_ID,
                experiment_id=None,
                name=f"OF {sex_label} HET vs WT E2E snapshot",
                paradigm=PARADIGM,
                rows=snapshots[sex],
                source_analysis_ids=[],
                provenance={
                    "schema": "mousetrack.e2e-workflow-snapshot/1.0",
                    "source": "latest_workflow_manifest_analysis",
                    "review_policy": "pending-results-used-for-e2e-without-acceptance",
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "records": source_records[sex],
                    "groups": groups,
                },
                status="ready",
            )
            db.add(dataset)
            await db.flush()
            recipe = PlotRecipe(
                chart_type="bar",
                metric_key=METRIC,
                group_by="genotype",
                title=f"Open Field Total Distance - {sex_label}",
                x_label="Genotype",
                y_label="Total distance (cm)",
                error_type="SEM",
                show_points=True,
                repeat_handling="mouse_mean",
                statistics_method="unpaired_ttest",
                significance_label="both",
                theme="Nature",
                style={
                    "figure_width": 5.4,
                    "figure_height": 5.2,
                    "font_size": 11,
                    "title_size": 13,
                    "marker_size": 7,
                },
            )
            project = await plotting.create_plot_project(
                dataset.id, f"OF {sex_label} HET vs WT", recipe
            )
            _, png_artifacts = await plotting.render(project.id, "png", dpi=600)
            _, svg_artifacts = await plotting.render(project.id, "svg", dpi=600)
            figures = [
                artifact for artifact in [*png_artifacts, *svg_artifacts]
                if artifact.artifact_type == "figure"
            ]
            summary["outputs"].append({
                "sex": sex,
                "dataset_id": dataset.id,
                "plot_project_id": project.id,
                "groups": groups,
                "statistics": project.statistics,
                "figures": [
                    {
                        "artifact_id": item.id,
                        "format": item.format,
                        "path": item.file_path,
                        "checksum": item.checksum,
                    }
                    for item in figures
                ],
            })
        await db.commit()
        print(json.dumps(summary, ensure_ascii=False, indent=2))


async def rerender(project_ids: list[int]) -> None:
    settings = get_settings()
    async with async_session() as db:
        plotting = PlottingService(
            db, LocalFileStore(settings.file_storage_root)
        )
        outputs = []
        for project_id in project_ids:
            project, artifacts = await plotting.render(
                project_id, "png", dpi=600
            )
            figure = next(
                item for item in artifacts if item.artifact_type == "figure"
            )
            outputs.append({
                "plot_project_id": project.id,
                "artifact_id": figure.id,
                "path": figure.file_path,
                "statistics": project.statistics,
            })
        await db.commit()
        print(json.dumps(outputs, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--rerender":
        asyncio.run(rerender([int(item) for item in sys.argv[2:]]))
    else:
        asyncio.run(main())
