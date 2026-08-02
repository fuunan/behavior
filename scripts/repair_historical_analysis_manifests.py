"""Repair workflow projections from formal analysis results.

This is intentionally an explicit, auditable repair command.  It only writes
workflow manifests for the experiment ids supplied on the command line after
``--apply`` is provided.  The formal SQLite result rows are read-only inputs.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime
import csv
import json
from pathlib import Path
import sqlite3
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.app.paradigms import get_paradigm_definition  # noqa: E402


def _json(value: Any, default: Any) -> Any:
    if value in (None, ""):
        return deepcopy(default)
    try:
        return json.loads(value) if isinstance(value, str) else value
    except (TypeError, ValueError):
        return deepcopy(default)


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _read(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
        newline="\n",
    )
    temporary.replace(path)


def _rows(connection: sqlite3.Connection, query: str, params: tuple[Any, ...]) -> list[dict[str, Any]]:
    return [dict(row) for row in connection.execute(query, params).fetchall()]


def _make_video(unit: dict[str, Any], experiment: dict[str, Any]) -> dict[str, Any] | None:
    output_path = unit.get("output_path")
    metadata = _json(unit.get("metadata_json"), {})
    if not output_path:
        output_path = metadata.get("stored_path") or metadata.get("source_path")
    if not output_path:
        return None
    media = _json(unit.get("media_info"), {})
    transformation = _json(unit.get("transformation"), {})
    output_id = unit.get("preprocess_output_id")
    if output_id is None:
        return None
    file_name = str(unit.get("output_name") or metadata.get("file_name") or Path(output_path).name)
    output_name = str(unit.get("output_name") or file_name)
    experiment_date = experiment.get("experiment_date")
    trial = unit.get("trial_number")
    session = unit.get("session_number")
    return {
        "id": f"preprocessed-{output_id}",
        "source_path": str(output_path),
        "file_name": file_name,
        "subject_label": unit.get("mouse_label"),
        "mouse_id": unit.get("mouse_id"),
        "phase": unit.get("slot_key"),
        "recorded_date": experiment_date,
        "trial_index": trial,
        "trial_label": str(trial) if trial is not None else None,
        "session_number": session,
        "trial_in_day": trial,
        "recognition_status": "confirmed",
        "fps": media.get("fps"),
        "frame_count": media.get("frame_count"),
        "width": media.get("width"),
        "height": media.get("height"),
        "duration_sec": media.get("duration_sec"),
        "stored_path": str(output_path),
        "storage_mode": "virtual_roi" if unit.get("is_virtual") else "materialized",
        "preprocess_output_id": output_id,
        "output_name": output_name,
        "transformation": transformation,
        "mask_path": transformation.get("mask_path"),
        "role": unit.get("role") or "focal",
        "qc_status": unit.get("qc_status") or "pending",
        "observation_unit_id": unit.get("id"),
    }


def _calibration_entry(manifest: dict[str, Any] | None, scope: str) -> Any:
    return deepcopy((manifest or {}).get("calibrations", {}).get(scope))


def _find_epm_calibration(
    connection: sqlite3.Connection,
    target_experiment_id: int,
    target_params: dict[str, Any],
    storage_root: Path,
) -> tuple[dict[str, Any], int | None]:
    target_dimensions = {
        key: target_params.get(key)
        for key in ("closed_arm_length_cm", "open_arm_length_cm", "apparatus_height_cm")
    }
    for candidate in _rows(
        connection,
        "select id, project_id, paradigm, params from experiments where paradigm='EPM' and id != ? order by id",
        (target_experiment_id,),
    ):
        if candidate.get("project_id") is None:
            continue
        params = _json(candidate.get("params"), {})
        if any(value is not None for value in target_dimensions.values()) and any(
            params.get(key) != value for key, value in target_dimensions.items()
        ):
            continue
        candidate_manifest = _read(
            storage_root / "experiments" / str(candidate["id"]) / "workflow_manifest.json"
        )
        entry = _calibration_entry(candidate_manifest, "experiment")
        config = (entry or {}).get("config", entry or {})
        if config.get("open_arms") and config.get("close_arms"):
            return {"experiment": entry}, int(candidate["id"])

    definition = get_paradigm_definition("EPM")
    return {"experiment": {"config": definition["default_calibration"]}}, None


def _generic_calibrations(
    connection: sqlite3.Connection,
    experiment: dict[str, Any],
    current: dict[str, Any] | None,
    storage_root: Path,
) -> tuple[dict[str, Any], int | None]:
    if (
        current
        and current.get("project_id") == experiment.get("project_id")
        and current.get("paradigm") == experiment.get("paradigm")
        and current.get("calibrations")
    ):
        return deepcopy(current["calibrations"]), None
    if experiment["paradigm"] == "EPM":
        return _find_epm_calibration(
            connection,
            int(experiment["id"]),
            _json(experiment.get("params"), {}),
            storage_root,
        )
    definition = get_paradigm_definition(experiment["paradigm"])
    return {
        "experiment": {"config": definition["default_calibration"]}
    }, None


def _tracking_path(
    storage_root: Path,
    experiment_id: int,
    paradigm: str,
    workflow_id: str,
    indicators: dict[str, Any],
    unit: dict[str, Any] | None,
) -> tuple[str, str] | None:
    review_root = storage_root / "experiments" / str(experiment_id) / "tracking" / "review"
    observation_key = str(
        indicators.get("__observation_key")
        or indicators.get("__workflow_video_id")
        or ""
    )
    if paradigm == "BARNES":
        if not observation_key and unit:
            observation_key = str(unit.get("slot_key") or "observation")
        candidates = [review_root / f"{workflow_id}_{observation_key}.csv"]
        candidates.extend(sorted(review_root.glob(f"{workflow_id}_{observation_key}*.csv")))
        key = observation_key or "observation"
    else:
        slot = str((unit or {}).get("slot_key") or "test")
        candidates = [review_root / f"{workflow_id}_{slot}.csv"]
        candidates.extend(sorted(review_root.glob(f"{workflow_id}_{slot}*.csv")))
        direct = review_root / f"{workflow_id}.csv"
        candidates.append(direct)
        key = slot if not direct.is_file() else "test"
    for candidate in candidates:
        if candidate.is_file():
            return key, str(candidate.resolve())
    return None


def _analysis_qc() -> dict[str, Any]:
    return {
        "status": "restored_from_database",
        "parameters": {},
        "phases": [],
    }


def _build_analyses(
    connection: sqlite3.Connection,
    experiment: dict[str, Any],
    units: dict[int, dict[str, Any]],
    storage_root: Path,
) -> tuple[list[dict[str, Any]], list[int], list[str]]:
    result_rows = _rows(
        connection,
        "select * from analysis_results where experiment_id=? order by analysis_revision, id",
        (experiment["id"],),
    )
    by_workflow: dict[str, list[dict[str, Any]]] = {}
    warnings: list[str] = []
    result_ids: list[int] = []
    for row in result_rows:
        indicators = _json(row.get("indicators"), {})
        workflow_id = str(indicators.get("__workflow_analysis_id") or f"db-{row['id']}")
        by_workflow.setdefault(workflow_id, []).append(row)
        result_ids.append(int(row["id"]))

    mouse_labels = {
        int(item["mouse_id"]): str(item.get("mouse_label") or item["mouse_id"])
        for item in units.values()
        if item.get("mouse_id") is not None
    }
    analyses: list[dict[str, Any]] = []
    for workflow_id, rows in by_workflow.items():
        first = rows[0]
        first_indicators = _json(first.get("indicators"), {})
        mouse_label = mouse_labels.get(
            int(first["mouse_id"]),
            str(first.get("mouse_id")),
        )
        observation_unit_ids: list[int] = []
        tracking_artifacts: dict[str, str] = {}
        tracking_contexts: dict[str, dict[str, Any]] = {}
        observation_results: list[dict[str, Any]] = []
        metrics: dict[str, Any] = {}
        for row in rows:
            row_indicators = _json(row.get("indicators"), {})
            metrics = {
                key: value
                for key, value in row_indicators.items()
                if not key.startswith("__")
            }
            row_unit_ids = _json(row.get("observation_unit_ids"), [])
            for raw_unit_id in row_unit_ids:
                unit_id = int(raw_unit_id)
                if unit_id not in observation_unit_ids:
                    observation_unit_ids.append(unit_id)
            row_units = [
                units[int(raw_unit_id)]
                for raw_unit_id in row_unit_ids
                if int(raw_unit_id) in units
            ] or [None]
            row_paths: list[tuple[str, str, dict[str, Any] | None]] = []
            for row_unit in row_units:
                path_data = _tracking_path(
                    storage_root,
                    int(experiment["id"]),
                    str(experiment["paradigm"]),
                    str(row_indicators.get("__workflow_analysis_id") or workflow_id),
                    row_indicators,
                    row_unit,
                )
                if path_data:
                    artifact_key, path = path_data
                    tracking_artifacts[artifact_key] = path
                    row_paths.append((artifact_key, path, row_unit))
                    if row_unit:
                        tracking_contexts[artifact_key] = {
                            "observation_unit_id": row_unit["id"],
                            "slot_key": row_unit.get("slot_key"),
                            "session_number": row_unit.get("session_number"),
                            "trial_number": row_unit.get("trial_number"),
                            "observation_key": artifact_key,
                        }
            if not row_paths and not str(workflow_id).startswith("db-"):
                warnings.append(
                    f"analysis_results.id={row['id']} workflow_id={workflow_id}: tracking file missing"
                )
            if str(experiment["paradigm"]) == "BARNES":
                row_unit = row_units[0]
                observation_key = str(
                    row_indicators.get("__observation_key")
                    or row_indicators.get("__workflow_video_id")
                    or f"observation_unit_{row_unit['id'] if row_unit else row['id']}"
                )
                context = tracking_contexts.get(observation_key, {
                    "observation_key": observation_key,
                    "observation_unit_id": row_unit["id"] if row_unit else None,
                    "slot_key": row_indicators.get("__slot_key") or (row_unit or {}).get("slot_key"),
                    "session_number": row_indicators.get("__session_number") or (row_unit or {}).get("session_number"),
                    "trial_number": row_indicators.get("__trial_number") or (row_unit or {}).get("trial_number"),
                })
                context["observation_key"] = observation_key
                tracking_contexts[observation_key] = context
                observation_results.append({
                    "context": context,
                    "indicators": metrics,
                })

        latest = max(
            rows,
            key=lambda item: (int(item.get("analysis_revision") or 0), int(item["id"])),
        )
        created_values = [item.get("created_at") for item in rows if item.get("created_at")]
        record: dict[str, Any] = {
            "id": workflow_id,
            "subject_label": mouse_label,
            "mouse_label": mouse_label,
            "mouse_id": int(first["mouse_id"]),
            "video_id": first_indicators.get("__workflow_video_id"),
            "observation_unit_ids": observation_unit_ids,
            "tracking_artifacts": tracking_artifacts,
            "tracking_contexts": tracking_contexts,
            "run_provenance": {
                "restored_from": "analysis_results",
                "analysis_result_ids": [int(item["id"]) for item in rows],
                "workflow_analysis_id": None if workflow_id.startswith("db-") else workflow_id,
            },
            "tracking_parameters": {},
            "analysis_parameters": {},
            "tracking_qc": _analysis_qc(),
            "indicators": metrics,
            "observation_results": observation_results,
            "errors": [],
            "review_status": "available",
            "analysis_revision": int(latest.get("analysis_revision") or 1),
            "result_record_id": int(latest["id"]),
            "created_at": str(min(created_values)) if created_values else None,
            "legacy_database_only": workflow_id.startswith("db-"),
        }
        analyses.append(record)

    # Preserve revision semantics in the repaired projection.  The normal
    # nonblocking API repeats this calculation, but writing it here makes the
    # file self-describing and safe for offline inspection.
    by_subject: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for analysis in analyses:
        key = (
            str(analysis.get("subject_label") or ""),
            str(analysis.get("video_id") or ""),
        )
        by_subject.setdefault(key, []).append(analysis)
    for group in by_subject.values():
        newest = max(
            group,
            key=lambda item: (
                int(item.get("analysis_revision") or 0),
                str(item.get("created_at") or ""),
            ),
        )
        for analysis in group:
            if analysis is newest:
                analysis["review_status"] = "available"
                analysis.pop("superseded_by", None)
            else:
                analysis["review_status"] = "superseded"
                analysis["superseded_by"] = newest.get("id")
    return analyses, result_ids, warnings


def _repair_experiment(
    connection: sqlite3.Connection,
    experiment_id: int,
    storage_root: Path,
    *,
    apply: bool,
) -> dict[str, Any]:
    experiment_rows = _rows(connection, "select * from experiments where id=?", (experiment_id,))
    if not experiment_rows:
        raise ValueError(f"experiment {experiment_id} does not exist")
    experiment = experiment_rows[0]
    units_rows = _rows(
        connection,
        """
        select ou.*, m.mouse_id as mouse_label,
               po.name as output_name, po.file_path as output_path,
               po.is_virtual, po.transformation, po.media_info, po.qc_status
        from observation_units ou
        join mice m on m.id=ou.mouse_id
        left join preprocess_outputs po on po.id=ou.preprocess_output_id
        where ou.experiment_id=? and ou.status='assigned'
        order by ou.id
        """,
        (experiment_id,),
    )
    units = {int(item["id"]): item for item in units_rows}
    videos: list[dict[str, Any]] = []
    seen_video_ids: set[str] = set()
    for unit in units_rows:
        video = _make_video(unit, experiment)
        if not video or video["id"] in seen_video_ids:
            continue
        seen_video_ids.add(video["id"])
        videos.append(video)

    workflow_path = storage_root / "experiments" / str(experiment_id) / "workflow_manifest.json"
    current_workflow = _read(workflow_path)
    calibrations, calibration_source = _generic_calibrations(
        connection,
        experiment,
        current_workflow,
        storage_root,
    )
    analyses, result_ids, warnings = _build_analyses(
        connection,
        experiment,
        units,
        storage_root,
    )
    # These rows predate workflow ids and therefore cannot be safely written
    # back into a manifest as new analyses.  The API exposes them directly
    # from analysis_results instead, while this repair still restores the
    # experiment's correct media/calibration projection.
    if analyses and all(item.get("legacy_database_only") for item in analyses):
        analyses = []
    definition = get_paradigm_definition(str(experiment["paradigm"]))
    recovery_entry = {
        "at": _now(),
        "action": "historical_results_manifest_repaired",
        "details": {
            "source": "analysis_results",
            "analysis_result_ids": result_ids,
            "calibration_source_experiment_id": calibration_source,
        },
    }
    audit_log = [
        item for item in (current_workflow or {}).get("audit_log", [])
        if item.get("action") != "historical_results_manifest_repaired"
    ]
    audit_log.append(recovery_entry)
    workflow_manifest = {
        "schema_version": 1,
        "experiment_id": experiment_id,
        "project_id": int(experiment["project_id"]),
        "paradigm": str(experiment["paradigm"]),
        "definition": definition,
        "state": (
            "review_pending"
            if experiment.get("status") == "review_pending"
            else "completed" if analyses else "created"
        ),
        "videos": videos,
        "calibrations": calibrations,
        "analyses": analyses,
        "review_events": [],
        "audit_log": audit_log,
        "updated_at": _now(),
        "recovery": {
            "mode": "database_result_projection",
            "source": "analysis_results",
            "analysis_result_ids": result_ids,
            "calibration_source_experiment_id": calibration_source,
        },
    }

    barnes_path = storage_root / "experiments" / str(experiment_id) / "barnes_manifest.json"
    barnes_manifest = None
    if str(experiment["paradigm"]) == "BARNES":
        current_barnes = _read(barnes_path) or {}
        barnes_manifest = {
            "schema_version": 1,
            "experiment_id": experiment_id,
            "project_id": int(experiment["project_id"]),
            "paradigm": "BARNES",
            "state": (
                "review_pending"
                if experiment.get("status") == "review_pending"
                else "completed" if analyses else "created"
            ),
            "videos": videos,
            "calibrations": deepcopy(current_barnes.get("calibrations") or {}),
            "analyses": analyses,
            "review_events": [],
            "audit_log": [
                item for item in (current_barnes.get("audit_log") or [])
                if item.get("action") != "historical_results_manifest_repaired"
            ] + [recovery_entry],
            "updated_at": _now(),
            "recovery": workflow_manifest["recovery"],
        }
        # Barnes calibration is keyed by the user-visible mouse label.
        if not barnes_manifest["calibrations"] and videos:
            barnes_manifest["calibrations"] = {
                str(videos[0]["subject_label"]): {
                    "config": definition["default_calibration"]
                }
            }

    result = {
        "experiment_id": experiment_id,
        "paradigm": experiment["paradigm"],
        "project_id": experiment["project_id"],
        "status_before": experiment.get("status"),
        "status_after": (
            "completed"
            if analyses and experiment.get("status") in {"pending", "imported", "calibrated"}
            else experiment.get("status")
        ),
        "videos": len(videos),
        "analyses": len(analyses),
        "result_ids": result_ids,
        "workflow_path": str(workflow_path),
        "barnes_path": str(barnes_path) if barnes_manifest is not None else None,
        "warnings": warnings,
        "applied": apply,
    }
    if apply:
        if analyses and experiment.get("status") in {"pending", "imported", "calibrated"}:
            connection.execute(
                "update experiments set status='completed', updated_at=CURRENT_TIMESTAMP where id=?",
                (experiment_id,),
            )
        _write(workflow_path, workflow_manifest)
        if barnes_manifest is not None:
            _write(barnes_path, barnes_manifest)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--db",
        default=str(ROOT / "data" / "behaviorapp.db"),
        help="SQLite database used as the source of truth",
    )
    parser.add_argument(
        "--storage-root",
        default=str(ROOT / "data" / "files"),
        help="Local file storage root containing experiment manifests",
    )
    parser.add_argument(
        "--experiments",
        default="20,21,22",
        help="Comma-separated experiment ids to repair",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Write repaired manifests; without this flag the command is a dry run",
    )
    args = parser.parse_args()
    experiment_ids = [int(value.strip()) for value in args.experiments.split(",") if value.strip()]
    storage_root = Path(args.storage_root).resolve()
    with sqlite3.connect(args.db) as connection:
        connection.row_factory = sqlite3.Row
        reports = [
            _repair_experiment(
                connection,
                experiment_id,
                storage_root,
                apply=args.apply,
            )
            for experiment_id in experiment_ids
        ]
    print(json.dumps({"apply": args.apply, "reports": reports}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
