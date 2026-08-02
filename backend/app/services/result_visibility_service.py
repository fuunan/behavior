"""Build the durable result view from the database and workflow metadata.

The workflow manifest is a projection used for tracking review and media
provenance.  Older projects can contain a stale or replaced projection while
the formal ``analysis_results`` rows are still intact.  Result endpoints must
therefore merge both sources instead of treating an empty manifest as an
empty experiment.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.config import get_settings
from backend.app.models.experiment import (
    AnalysisResult as DatabaseAnalysisResult,
    Experiment,
)
from backend.app.models.mouse import Mouse


def _workflow_id(result: DatabaseAnalysisResult) -> str:
    return str((result.indicators or {}).get("__workflow_analysis_id") or "")


def _created_at(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.astimezone().isoformat(timespec="seconds")
    return str(value)


def _latest_result(results: list[DatabaseAnalysisResult]) -> DatabaseAnalysisResult:
    return max(
        results,
        key=lambda item: (
            int(item.analysis_revision or 0),
            int(item.id or 0),
        ),
    )


def _tracking_artifacts(
    experiment: Experiment,
    workflow_id: str,
    indicators: dict[str, Any],
) -> dict[str, str]:
    """Recover obvious legacy tracking paths without inventing provenance."""
    if not workflow_id:
        return {}
    review_dir = (
        Path(get_settings().file_storage_root)
        / "experiments"
        / str(experiment.id)
        / "tracking"
        / "review"
    )
    if not review_dir.is_dir():
        return {}

    observation_key = str(indicators.get("__observation_key") or "")
    if experiment.paradigm == "BARNES":
        candidates = []
        if observation_key:
            candidates.extend(review_dir.glob(f"{workflow_id}_{observation_key}.csv"))
        candidates.extend(review_dir.glob(f"{workflow_id}*.csv"))
        return {
            observation_key or "observation": str(path)
            for path in candidates[:1]
            if path.is_file()
        }

    direct = review_dir / f"{workflow_id}.csv"
    if direct.is_file():
        return {"test": str(direct)}
    artifacts: dict[str, str] = {}
    prefix = f"{workflow_id}_"
    for path in sorted(review_dir.glob(f"{workflow_id}_*.csv")):
        key = path.stem[len(prefix):]
        if key:
            artifacts[key] = str(path)
    return artifacts


def _generic_fallback(
    experiment: Experiment,
    result: DatabaseAnalysisResult,
    mouse_label: str,
) -> dict[str, Any]:
    indicators = dict(result.indicators or {})
    workflow_id = _workflow_id(result)
    payload: dict[str, Any] = {
        "id": f"db-{result.id}",
        "subject_label": mouse_label,
        "mouse_id": result.mouse_id,
        "video_id": indicators.get("__workflow_video_id"),
        "observation_unit_ids": list(result.observation_unit_ids or []),
        "tracking_artifacts": _tracking_artifacts(
            experiment,
            workflow_id,
            indicators,
        ),
        "tracking_contexts": {},
        "run_provenance": {
            "restored_from": "analysis_results",
            "workflow_analysis_id": workflow_id or None,
        },
        "tracking_parameters": {},
        "analysis_parameters": {},
        "tracking_qc": {
            "status": "restored_from_database",
            "parameters": {},
            "phases": [],
        },
        "indicators": indicators,
        "observation_results": [],
        "errors": [],
        "review_status": "available",
        "created_at": _created_at(result.created_at),
        "analysis_revision": int(result.analysis_revision or 1),
        "result_record_id": result.id,
        "legacy_database_only": not bool(workflow_id),
    }
    if workflow_id:
        payload["workflow_analysis_id"] = workflow_id
    return payload


def _barnes_fallback(
    experiment: Experiment,
    results: list[DatabaseAnalysisResult],
    mouse_label: str,
) -> dict[str, Any]:
    first = _latest_result(results)
    first_indicators = dict(first.indicators or {})
    tracking_artifacts: dict[str, str] = {}
    tracking_contexts: dict[str, dict[str, Any]] = {}
    observation_results: list[dict[str, Any]] = []
    unit_ids: list[int] = []
    for result in sorted(results, key=lambda item: int(item.id or 0)):
        indicators = dict(result.indicators or {})
        observation_key = str(
            indicators.get("__observation_key")
            or indicators.get("__workflow_video_id")
            or f"observation_unit_{(result.observation_unit_ids or [result.id])[0]}"
        )
        unit_id = (
            int(result.observation_unit_ids[0])
            if result.observation_unit_ids
            else None
        )
        if unit_id is not None and unit_id not in unit_ids:
            unit_ids.append(unit_id)
        context = {
            "observation_key": observation_key,
            "observation_unit_id": unit_id,
            "slot_key": indicators.get("__slot_key"),
            "session_number": indicators.get("__session_number"),
            "trial_number": indicators.get("__trial_number"),
        }
        tracking_contexts[observation_key] = context
        tracking_artifacts.update(
            _tracking_artifacts(experiment, _workflow_id(result), indicators)
        )
        observation_results.append({
            "context": context,
            "indicators": {
                key: value
                for key, value in indicators.items()
                if not key.startswith("__")
            },
        })

    return {
        "id": _workflow_id(first) or f"db-{first.id}",
        "subject_label": mouse_label,
        "mouse_label": mouse_label,
        "mouse_id": first.mouse_id,
        "video_id": first_indicators.get("__workflow_video_id"),
        "observation_unit_ids": unit_ids,
        "tracking_artifacts": tracking_artifacts,
        "tracking_contexts": tracking_contexts,
        "run_provenance": {
            "restored_from": "analysis_results",
            "workflow_analysis_id": _workflow_id(first) or None,
            "analysis_result_ids": [int(item.id) for item in results],
        },
        "tracking_parameters": {},
        "analysis_parameters": {},
        "tracking_qc": {
            "status": "restored_from_database",
            "parameters": {},
            "phases": [],
        },
        "indicators": {
            key: value
            for key, value in first_indicators.items()
            if not key.startswith("__")
        },
        "observation_results": observation_results,
        "errors": [],
        "review_status": "available",
        "created_at": _created_at(min(
            (item.created_at for item in results if item.created_at is not None),
            default=first.created_at,
        )),
        "analysis_revision": int(first.analysis_revision or 1),
        "result_record_id": first.id,
        "legacy_database_only": False,
    }


async def visible_analysis_payloads(
    db: AsyncSession,
    experiment: Experiment,
    manifest: dict[str, Any],
    *,
    grouped: bool | None = None,
) -> list[dict[str, Any]]:
    """Merge manifest analyses with every formal result not represented there."""
    persisted = list((await db.execute(
        select(DatabaseAnalysisResult)
        .where(DatabaseAnalysisResult.experiment_id == experiment.id)
        .order_by(DatabaseAnalysisResult.analysis_revision, DatabaseAnalysisResult.id)
    )).scalars().all())
    if grouped is None:
        grouped = experiment.paradigm == "BARNES"

    mouse_ids = {int(item.mouse_id) for item in persisted if item.mouse_id is not None}
    mice = {}
    if mouse_ids:
        mice = {
            int(item.id): str(item.mouse_id)
            for item in (await db.execute(
                select(Mouse).where(Mouse.id.in_(mouse_ids))
            )).scalars().all()
        }
    latest_revision_by_mouse: dict[int, int] = {}
    by_workflow_id: dict[str, list[DatabaseAnalysisResult]] = defaultdict(list)
    for item in persisted:
        latest_revision_by_mouse[item.mouse_id] = max(
            latest_revision_by_mouse.get(item.mouse_id, 0),
            int(item.analysis_revision or 0),
        )
        workflow_id = _workflow_id(item)
        if workflow_id:
            by_workflow_id[workflow_id].append(item)

    represented_ids: set[int] = set()
    payloads: list[dict[str, Any]] = []
    for analysis in manifest.get("analyses") or []:
        payload = dict(analysis)
        matches = by_workflow_id.get(str(analysis.get("id") or ""), [])
        if not matches and analysis.get("legacy_database_only"):
            continue
        if matches:
            represented_ids.update(int(item.id) for item in matches)
            latest = _latest_result(matches)
            payload.setdefault("mouse_id", latest.mouse_id)
            payload.setdefault(
                "subject_label",
                mice.get(int(latest.mouse_id), str(latest.mouse_id)),
            )
            if experiment.paradigm == "BARNES":
                payload.setdefault("mouse_label", payload.get("subject_label"))
            payload["analysis_revision"] = int(latest.analysis_revision or 1)
            payload["result_record_id"] = latest.id
            payload["is_latest_revision"] = (
                int(latest.analysis_revision or 0)
                == latest_revision_by_mouse.get(latest.mouse_id, 0)
            )
        payloads.append(payload)

    missing = [item for item in persisted if int(item.id) not in represented_ids]
    if grouped:
        missing_groups: dict[str, list[DatabaseAnalysisResult]] = defaultdict(list)
        for item in missing:
            missing_groups[_workflow_id(item) or f"db-{item.id}"].append(item)
        for items in sorted(
            missing_groups.values(),
            key=lambda values: (
                int(values[0].analysis_revision or 0),
                int(values[0].id or 0),
            ),
        ):
            label = mice.get(int(items[0].mouse_id), str(items[0].mouse_id))
            payload = _barnes_fallback(experiment, items, label)
            payload["is_latest_revision"] = (
                int(payload["analysis_revision"])
                == latest_revision_by_mouse.get(items[0].mouse_id, 0)
            )
            payloads.append(payload)
    else:
        for item in missing:
            payload = _generic_fallback(
                experiment,
                item,
                mice.get(int(item.mouse_id), str(item.mouse_id)),
            )
            payload["is_latest_revision"] = (
                int(item.analysis_revision or 0)
                == latest_revision_by_mouse.get(item.mouse_id, 0)
            )
            payloads.append(payload)

    return payloads


def result_state(
    experiment: Experiment,
    manifest: dict[str, Any],
    analyses: list[dict[str, Any]],
) -> str:
    """Use durable result presence when a stale projection reports an early state."""
    state = str(manifest.get("state") or "")
    if analyses and state in {"", "created", "imported", "calibrated"}:
        if experiment.status == "review_pending":
            return "review_pending"
        return "completed"
    return state or str(experiment.status or "created")
