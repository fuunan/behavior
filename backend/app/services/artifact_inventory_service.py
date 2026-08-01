"""Read-only health reporting for explicitly supplied historical copies.

This module deliberately uses ``sqlite3`` rather than the application's ORM:
the report is an operator tool and must not open a write-capable session or
cause model/import side effects.  It never creates artifacts or directories.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import stat
from typing import Any, Iterable
from urllib.parse import quote

from backend.app.config import get_settings


REPORT_SCHEMA = "behaviorapp.artifact-health/1.0"


class ArtifactInventoryError(ValueError):
    """A stable rejection for an unsafe or malformed inventory request."""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _is_reparse(path: Path) -> bool:
    if path.is_symlink() or os.path.islink(path):
        return True
    try:
        attributes = getattr(os.lstat(path), "st_file_attributes", 0)
    except OSError:
        return True
    return bool(attributes & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))


def _absolute(path: Path | str) -> Path:
    return Path(os.path.abspath(os.fspath(path)))


def _has_reparse_component(path: Path) -> bool:
    """Check every existing component without resolving/following links."""
    absolute = _absolute(path)
    current = Path(absolute.anchor)
    for part in absolute.parts[1:]:
        current = current / part
        if os.path.lexists(current) and _is_reparse(current):
            return True
    return False


def _require_plain_file(path: Path, code: str) -> Path:
    absolute = _absolute(path)
    if _has_reparse_component(absolute) or not absolute.is_file():
        raise ArtifactInventoryError(code)
    return absolute


def _require_plain_directory(path: Path, code: str) -> Path:
    absolute = _absolute(path)
    if _has_reparse_component(absolute) or not absolute.is_dir():
        raise ArtifactInventoryError(code)
    return absolute


def _path_is_within(path: Path, root: Path) -> bool:
    try:
        return os.path.commonpath((os.path.normcase(str(path)), os.path.normcase(str(root)))) == os.path.normcase(str(root))
    except ValueError:
        return False


def _configured_sqlite_path() -> Path | None:
    value = get_settings().database_url
    if not value.startswith("sqlite:///") or value.endswith(":memory:"):
        return None
    return _absolute(value.removeprefix("sqlite:///"))


def _validate_request(
    database_copy: Path | str,
    expected_database_sha256: str,
    artifact_root_copy: Path | str,
    report_path: Path | str,
    legacy_root_prefix: Path | str | None,
) -> tuple[Path, Path, Path, Path | None]:
    database = _require_plain_file(Path(database_copy), "database_copy_invalid")
    root = _require_plain_directory(Path(artifact_root_copy), "artifact_root_copy_invalid")
    report = _absolute(report_path)
    if report.exists() or os.path.lexists(report):
        raise ArtifactInventoryError("report_path_exists")
    if not report.parent.is_dir() or _has_reparse_component(report.parent):
        raise ArtifactInventoryError("report_parent_invalid")
    if _path_is_within(report, database.parent) or _path_is_within(report, root):
        raise ArtifactInventoryError("report_path_not_isolated")
    configured_db = _configured_sqlite_path()
    configured_root = _absolute(get_settings().file_storage_root)
    if configured_db is not None and database == configured_db:
        raise ArtifactInventoryError("database_copy_is_configured_database")
    if root == configured_root:
        raise ArtifactInventoryError("artifact_root_copy_is_configured_root")
    if len(expected_database_sha256) != 64 or any(ch not in "0123456789abcdefABCDEF" for ch in expected_database_sha256):
        raise ArtifactInventoryError("expected_database_sha256_invalid")
    if sha256_file(database).lower() != expected_database_sha256.lower():
        raise ArtifactInventoryError("database_sha256_mismatch")
    legacy = None
    if legacy_root_prefix is not None:
        legacy_input = Path(legacy_root_prefix)
        # This prefix is a string-only mapping boundary.  Do not stat or read it.
        if not legacy_input.is_absolute():
            raise ArtifactInventoryError("legacy_root_prefix_invalid")
        legacy = _absolute(legacy_input)
    return database, root, report, legacy


def _readonly_connection(database: Path) -> sqlite3.Connection:
    uri = f"file:{quote(database.as_posix())}?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA query_only = ON")
    return connection


def _table_columns(connection: sqlite3.Connection, table: str) -> set[str]:
    tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if table not in tables:
        return set()
    return {str(row[1]) for row in connection.execute(f'PRAGMA table_info("{table}")')}


def _rows(connection: sqlite3.Connection, table: str, wanted: Iterable[str]) -> list[dict[str, Any]]:
    available = _table_columns(connection, table)
    fields = [field for field in wanted if field in available]
    if not fields:
        return []
    quoted = ", ".join(f'"{field}"' for field in fields)
    order = '"id"' if "id" in available else quoted.split(", ")[0]
    return [dict(row) for row in connection.execute(f'SELECT {quoted} FROM "{table}" ORDER BY {order}')]


def _safe_relative_path(value: str) -> tuple[str, tuple[str, ...] | None]:
    if not value or "\\" in value or value.startswith("//") or (len(value) >= 2 and value[1] == ":"):
        return "storage_escape", None
    candidate = Path(value)
    parts = tuple(value.split("/"))
    if candidate.is_absolute() or any(part in {"", ".", ".."} for part in parts):
        return "storage_escape", None
    return "ok", parts


def _map_candidate(
    raw_value: Any,
    root: Path,
    legacy_prefix: Path | None,
) -> tuple[str, Path | None, str]:
    if not isinstance(raw_value, str) or not raw_value.strip():
        return "unsupported", None, "none"
    value = raw_value.strip()
    path = Path(value)
    if path.is_absolute() or (len(value) >= 2 and value[1] == ":"):
        absolute = _absolute(path)
        if legacy_prefix is None or not _path_is_within(absolute, legacy_prefix):
            return "outside_artifact_root", None, "absolute"
        relative = os.path.relpath(absolute, legacy_prefix).replace("\\", "/")
        status, parts = _safe_relative_path(relative)
        return (status, root.joinpath(*parts) if parts else None, "legacy_prefix")
    status, parts = _safe_relative_path(value)
    return (status, root.joinpath(*parts) if parts else None, "relative")


def _inspect_path(candidate: Path) -> tuple[str, int | None, str | None]:
    if _has_reparse_component(candidate):
        return "storage_escape", None, None
    if not candidate.exists():
        return "missing", None, None
    if not candidate.is_file():
        return "unsupported", None, None
    try:
        return "present", candidate.stat().st_size, sha256_file(candidate)
    except OSError:
        return "unsupported", None, None


def _entry(
    carrier: str,
    record_id: int | None,
    path_value: Any,
    root: Path,
    legacy_prefix: Path | None,
    *,
    relation_evidence: list[dict[str, Any]] | None = None,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    status, candidate, resolution = _map_candidate(path_value, root, legacy_prefix)
    size: int | None = None
    digest: str | None = None
    relative_path: str | None = None
    if candidate is not None:
        relative_path = candidate.relative_to(root).as_posix()
        if status == "ok":
            status, size, digest = _inspect_path(candidate)
    return {
        "carrier": carrier,
        "record_id": record_id,
        "path": relative_path,
        "path_resolution": resolution,
        "status": status,
        "size": size,
        "sha256": digest,
        "relation_evidence": relation_evidence or [],
        "details": details or {},
    }


def _walk_regular_files(root: Path) -> list[Path]:
    files: list[Path] = []
    pending = [root]
    while pending:
        directory = pending.pop()
        if _has_reparse_component(directory):
            continue
        try:
            children = sorted(os.scandir(directory), key=lambda item: item.name.casefold())
        except OSError:
            continue
        for child in children:
            child_path = Path(child.path)
            if _is_reparse(child_path):
                continue
            try:
                if child.is_dir(follow_symlinks=False):
                    pending.append(child_path)
                elif child.is_file(follow_symlinks=False):
                    files.append(child_path)
            except OSError:
                continue
    return sorted(files, key=lambda item: item.relative_to(root).as_posix())


def _manifest_details(
    entry: dict[str, Any],
    candidate: Path | None,
    experiments: dict[int, dict[str, Any]],
) -> None:
    if candidate is None or entry["status"] != "present":
        return
    try:
        payload = json.loads(candidate.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        entry["status"] = "manifest_parse_error"
        return
    if not isinstance(payload, dict):
        entry["status"] = "manifest_parse_error"
        return
    manifest_id = payload.get("experiment_id")
    manifest_project = payload.get("project_id")
    manifest_paradigm = payload.get("paradigm")
    expected = experiments.get(manifest_id) if isinstance(manifest_id, int) else None
    checks = {
        "experiment_id": "present" if expected is not None else "missing",
        "project_id": "not_checked",
        "paradigm": "not_checked",
    }
    if expected is not None:
        if "project_id" in expected:
            checks["project_id"] = "match" if manifest_project == expected["project_id"] else "mismatch"
        if "paradigm" in expected:
            checks["paradigm"] = "match" if manifest_paradigm == expected["paradigm"] else "mismatch"
    entry["details"]["manifest_identity"] = checks
    entry["relation_evidence"] = [{
        "kind": "manifest_explicit_experiment_id",
        "experiment_id": manifest_id if isinstance(manifest_id, int) else None,
        "verified": expected is not None,
    }]


def build_artifact_health_report(
    *,
    database_copy: Path | str,
    expected_database_sha256: str,
    artifact_root_copy: Path | str,
    report_path: Path | str,
    legacy_root_prefix: Path | str | None = None,
) -> dict[str, Any]:
    """Inspect explicit copies and write exactly one JSON report on success."""
    database, root, report_path_value, legacy_prefix = _validate_request(
        database_copy, expected_database_sha256, artifact_root_copy, report_path, legacy_root_prefix
    )
    before_hash = sha256_file(database)
    with _readonly_connection(database) as connection:
        raw_recordings = _rows(connection, "raw_recordings", ("id", "project_id", "original_path", "relative_path", "storage_key", "checksum"))
        outputs = _rows(connection, "preprocess_outputs", ("id", "run_id", "recording_id", "file_path", "is_virtual", "transformation", "checksum"))
        experiment_files = _rows(connection, "experiment_files", ("id", "experiment_id", "mouse_id", "file_path", "file_type"))
        figures = _rows(connection, "figure_artifacts", ("id", "plot_project_id", "file_path", "artifact_type", "checksum"))
        experiments_rows = _rows(connection, "experiments", ("id", "project_id", "paradigm"))
        runs = {row.get("id"): row for row in _rows(connection, "preprocess_runs", ("id", "recording_id"))}
        observations = _rows(connection, "observation_units", ("id", "experiment_record_id", "experiment_id", "mouse_id", "slot_key", "session_number", "trial_number", "role", "preprocess_output_id"))
        assignments = _rows(connection, "asset_assignments", ("id", "output_id", "experiment_id", "mouse_id", "experiment_record_id", "observation_unit_id", "slot_key", "session_number", "trial_number", "role"))
        revisions = _rows(connection, "alembic_version", ("version_num",))
    experiments = {int(row["id"]): row for row in experiments_rows if row.get("id") is not None}
    raw_by_id = {row.get("id"): row for row in raw_recordings}
    observations_by_output: dict[Any, list[dict[str, Any]]] = defaultdict(list)
    for observation in observations:
        if observation.get("preprocess_output_id") is not None:
            observations_by_output[observation["preprocess_output_id"]].append(observation)

    entries: list[dict[str, Any]] = []
    referenced_paths: set[str] = set()
    for row in raw_recordings:
        path_value = row.get("storage_key") or row.get("relative_path") or row.get("original_path")
        evidence = [{"kind": "raw_recording_project", "project_id": row.get("project_id"), "binding_eligible": False}]
        entry = _entry("raw_recording", row.get("id"), path_value, root, legacy_prefix, relation_evidence=evidence)
        entries.append(entry)
        if entry["path"]:
            referenced_paths.add(entry["path"])
    for row in outputs:
        if row.get("is_virtual"):
            entry = _entry("preprocess_output", row.get("id"), row.get("file_path"), root, legacy_prefix, details={"virtual_output": True})
            entry["status"] = "unsupported"
        else:
            run = runs.get(row.get("run_id"), {})
            source = raw_by_id.get(run.get("recording_id") or row.get("recording_id"))
            evidence = [{
                "kind": "observation_unit",
                "observation_unit_id": item.get("id"),
                "experiment_record_id": item.get("experiment_record_id"),
                "experiment_id": item.get("experiment_id"),
                "mouse_id": item.get("mouse_id"),
                "slot_key": item.get("slot_key"),
                "session_number": item.get("session_number"),
                "trial_number": item.get("trial_number"),
                "role": item.get("role"),
            } for item in observations_by_output.get(row.get("id"), [])]
            if source is not None:
                evidence.insert(0, {"kind": "preprocess_source_recording", "raw_recording_id": source.get("id")})
            entry = _entry("preprocess_output", row.get("id"), row.get("file_path"), root, legacy_prefix, relation_evidence=evidence)
        entries.append(entry)
        if entry["path"]:
            referenced_paths.add(entry["path"])
    for row in experiment_files:
        evidence = [{"kind": "experiment_file_compatibility", "experiment_id": row.get("experiment_id"), "mouse_id": row.get("mouse_id"), "binding_eligible": False}]
        entry = _entry("experiment_file", row.get("id"), row.get("file_path"), root, legacy_prefix, relation_evidence=evidence, details={"file_type": row.get("file_type")})
        entries.append(entry)
        if entry["path"]:
            referenced_paths.add(entry["path"])
    for row in figures:
        evidence = [{"kind": "figure_plot_project", "plot_project_id": row.get("plot_project_id"), "binding_eligible": False}]
        entry = _entry("figure_artifact", row.get("id"), row.get("file_path"), root, legacy_prefix, relation_evidence=evidence, details={"artifact_type": row.get("artifact_type")})
        entries.append(entry)
        if entry["path"]:
            referenced_paths.add(entry["path"])

    expected_manifests: set[str] = set()
    for experiment_id, experiment in experiments.items():
        manifests = [("workflow_manifest.json", "workflow_manifest")]
        if str(experiment.get("paradigm") or "").upper() == "BARNES":
            manifests.append(("barnes_manifest.json", "barnes_manifest"))
        for name, carrier in manifests:
            relative = f"experiments/{experiment_id}/{name}"
            expected_manifests.add(relative)
            entry = _entry(carrier, experiment_id, relative, root, legacy_prefix)
            candidate = root.joinpath(*relative.split("/")) if entry["status"] in {"present", "missing"} else None
            _manifest_details(entry, candidate, experiments)
            entries.append(entry)
            referenced_paths.add(relative)
    root_files = _walk_regular_files(root)
    for file_path in root_files:
        relative = file_path.relative_to(root).as_posix()
        if relative in expected_manifests:
            continue
        if relative.endswith("/workflow_manifest.json") or relative.endswith("/barnes_manifest.json"):
            carrier = "workflow_manifest" if relative.endswith("workflow_manifest.json") else "barnes_manifest"
            entry = _entry(carrier, None, relative, root, legacy_prefix, details={"unexpected_location": True})
            _manifest_details(entry, file_path, experiments)
            entries.append(entry)
            referenced_paths.add(relative)

    assignment_by_observation: dict[Any, list[dict[str, Any]]] = defaultdict(list)
    for assignment in assignments:
        if assignment.get("observation_unit_id") is not None:
            assignment_by_observation[assignment["observation_unit_id"]].append(assignment)
    observation_ids = {item.get("id") for item in observations}
    reconciliation: list[dict[str, Any]] = []
    for observation in observations:
        if observation.get("preprocess_output_id") is not None and not assignment_by_observation.get(observation.get("id")):
            reconciliation.append({"kind": "observation_unit", "id": observation.get("id"), "status": "missing_asset_assignment"})
    for assignment in assignments:
        observation_id = assignment.get("observation_unit_id")
        if observation_id is None:
            status = "missing_observation_unit"
        elif observation_id not in observation_ids:
            status = "observation_unit_missing"
        else:
            observation = next(item for item in observations if item.get("id") == observation_id)
            status = "output_mismatch" if observation.get("preprocess_output_id") != assignment.get("output_id") else "matched"
        reconciliation.append({"kind": "asset_assignment", "id": assignment.get("id"), "observation_unit_id": observation_id, "status": status})

    entries.sort(key=lambda item: (str(item["carrier"]), item["record_id"] is None, item["record_id"] or -1, item["path"] or ""))
    hashes: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in entries:
        if item.get("sha256"):
            hashes[item["sha256"]].append({"carrier": item["carrier"], "record_id": item["record_id"], "path": item["path"]})
    duplicates = [{"sha256": digest, "entries": sorted(items, key=lambda item: (item["carrier"], item["record_id"] or -1, item["path"] or ""))} for digest, items in sorted(hashes.items()) if len(items) > 1]
    orphans = [{"path": path.relative_to(root).as_posix(), "size": path.stat().st_size, "sha256": sha256_file(path)} for path in root_files if path.relative_to(root).as_posix() not in referenced_paths]
    after_hash = sha256_file(database)
    if after_hash != before_hash:
        raise ArtifactInventoryError("database_changed_during_inventory")
    report: dict[str, Any] = {
        "schema": REPORT_SCHEMA,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "inputs": {"database_copy": database.name, "artifact_root_copy": root.name, "legacy_mapping_enabled": legacy_prefix is not None},
        "database": {"revision": revisions[0].get("version_num") if revisions else None, "sha256_before": before_hash, "sha256_after": after_hash, "read_only": True, "query_only": True, "unchanged": True},
        "entries": entries,
        "duplicate_groups": duplicates,
        "orphans": sorted(orphans, key=lambda item: item["path"]),
        "reconciliation": sorted(reconciliation, key=lambda item: (item["kind"], item["id"] or -1)),
        "summary": {"entry_count": len(entries), "present": sum(item["status"] == "present" for item in entries), "non_present": sum(item["status"] != "present" for item in entries), "orphan_count": len(orphans), "duplicate_group_count": len(duplicates)},
    }
    # The report path was pre-validated not to exist.  This is the only write.
    with report_path_value.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2, sort_keys=True)
        handle.write("\n")
    return report
