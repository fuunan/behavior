"""Transactional historical Artifact registration for explicit local copies.

R4.3-B deliberately does not use the publication registry: historical files
already live in the supplied copy root and this command must never alter them.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import mimetypes
import os
from pathlib import Path
import sqlite3
import stat
from typing import Any
from urllib.parse import quote
import uuid

from backend.app.config import get_settings
from backend.app.services.artifact_inventory_service import REPORT_SCHEMA, sha256_file


HEAD_REVISION = "20260801_0003"
RESULT_SCHEMA = "behaviorapp.artifact-backfill/1.0"


class ArtifactBackfillError(ValueError):
    """Stable rejection of an unsafe or unverifiable copy-only backfill."""


def _absolute(path: Path | str) -> Path:
    return Path(os.path.abspath(os.fspath(path)))


def _is_reparse(path: Path) -> bool:
    if path.is_symlink() or os.path.islink(path):
        return True
    try:
        attributes = getattr(os.lstat(path), "st_file_attributes", 0)
    except OSError:
        return True
    return bool(attributes & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))


def _has_reparse_component(path: Path) -> bool:
    absolute = _absolute(path)
    current = Path(absolute.anchor)
    for part in absolute.parts[1:]:
        current = current / part
        if os.path.lexists(current) and _is_reparse(current):
            return True
    return False


def _plain_file(path: Path, error: str) -> Path:
    absolute = _absolute(path)
    if _has_reparse_component(absolute) or not absolute.is_file():
        raise ArtifactBackfillError(error)
    return absolute


def _plain_directory(path: Path, error: str) -> Path:
    absolute = _absolute(path)
    if _has_reparse_component(absolute) or not absolute.is_dir():
        raise ArtifactBackfillError(error)
    return absolute


def _within(path: Path, root: Path) -> bool:
    try:
        return os.path.commonpath((os.path.normcase(str(path)), os.path.normcase(str(root)))) == os.path.normcase(str(root))
    except ValueError:
        return False


def _configured_database() -> Path | None:
    value = get_settings().database_url
    if not value.startswith("sqlite:///") or value.endswith(":memory:"):
        return None
    return _absolute(value.removeprefix("sqlite:///"))


def _safe_key(root: Path, value: Any) -> Path:
    if not isinstance(value, str) or not value or "\\" in value or value.startswith("//") or (len(value) >= 2 and value[1] == ":"):
        raise ArtifactBackfillError("report_storage_key_invalid")
    path = Path(value)
    parts = value.split("/")
    if path.is_absolute() or any(part in {"", ".", ".."} for part in parts):
        raise ArtifactBackfillError("report_storage_key_invalid")
    candidate = root.joinpath(*parts)
    if _has_reparse_component(candidate) or not _within(candidate, root):
        raise ArtifactBackfillError("report_storage_escape")
    return candidate


def _read_report(path: Path, expected_sha256: str) -> dict[str, Any]:
    if len(expected_sha256) != 64 or any(char not in "0123456789abcdefABCDEF" for char in expected_sha256):
        raise ArtifactBackfillError("expected_report_sha256_invalid")
    if sha256_file(path).lower() != expected_sha256.lower():
        raise ArtifactBackfillError("health_report_sha256_mismatch")
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ArtifactBackfillError("health_report_invalid") from error
    if not isinstance(report, dict) or report.get("schema") != REPORT_SCHEMA:
        raise ArtifactBackfillError("health_report_schema_invalid")
    if not isinstance(report.get("entries"), list) or not isinstance(report.get("database"), dict):
        raise ArtifactBackfillError("health_report_invalid")
    return report


def _readonly_connection(database: Path) -> sqlite3.Connection:
    uri = f"file:{quote(database.as_posix())}?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA query_only = ON")
    return connection


def _verify_database_baseline(database: Path, report: dict[str, Any]) -> str:
    actual_hash = sha256_file(database)
    report_db = report["database"]
    if report_db.get("sha256_before") != actual_hash or report_db.get("sha256_after") != actual_hash:
        raise ArtifactBackfillError("health_report_database_sha256_mismatch")
    if report_db.get("unchanged") is not True or report_db.get("read_only") is not True or report_db.get("query_only") is not True:
        raise ArtifactBackfillError("health_report_not_readonly")
    with _readonly_connection(database) as connection:
        row = connection.execute("SELECT version_num FROM alembic_version").fetchone()
    revision = str(row[0]) if row else ""
    if revision != HEAD_REVISION or report_db.get("revision") != HEAD_REVISION:
        raise ArtifactBackfillError("database_revision_not_head")
    return actual_hash


def _candidate_entries(report: dict[str, Any], root: Path) -> list[dict[str, Any]]:
    supported = {"raw_recording", "experiment_file", "preprocess_output", "figure_artifact"}
    candidates: list[dict[str, Any]] = []
    for entry in report["entries"]:
        if not isinstance(entry, dict) or entry.get("carrier") not in supported:
            continue
        if entry.get("status") != "present":
            continue
        if entry.get("carrier") == "preprocess_output" and bool((entry.get("details") or {}).get("virtual_output")):
            continue
        if not isinstance(entry.get("record_id"), int) or not isinstance(entry.get("sha256"), str) or len(entry["sha256"]) != 64 or not isinstance(entry.get("size"), int) or entry["size"] < 0:
            raise ArtifactBackfillError("health_report_entry_invalid")
        candidate = _safe_key(root, entry.get("path"))
        if not candidate.is_file() or candidate.stat().st_size != entry["size"] or sha256_file(candidate) != entry["sha256"]:
            raise ArtifactBackfillError("artifact_copy_drift")
        candidates.append(entry)
    return sorted(candidates, key=lambda item: (str(item["carrier"]), int(item["record_id"]), str(item["path"])))


def _one(connection: sqlite3.Connection, sql: str, values: tuple[Any, ...]) -> sqlite3.Row | None:
    return connection.execute(sql, values).fetchone()


def _scope_for(connection: sqlite3.Connection, carrier: str, record_id: int) -> tuple[int | None, int | None, int | None]:
    if carrier == "raw_recording":
        row = _one(connection, "SELECT project_id FROM raw_recordings WHERE id = ?", (record_id,))
        return (row["project_id"], None, None) if row else (None, None, None)
    if carrier == "experiment_file":
        row = _one(connection, "SELECT e.project_id, f.experiment_id FROM experiment_files f JOIN experiments e ON e.id = f.experiment_id WHERE f.id = ?", (record_id,))
        return (row["project_id"], row["experiment_id"], None) if row else (None, None, None)
    if carrier == "preprocess_output":
        row = _one(connection, "SELECT r.project_id, o.recording_id FROM preprocess_outputs o JOIN raw_recordings r ON r.id = o.recording_id WHERE o.id = ? AND o.is_virtual = 0", (record_id,))
        return (row["project_id"], None, None) if row else (None, None, None)
    if carrier == "figure_artifact":
        row = _one(connection, "SELECT p.project_id FROM figure_artifacts f JOIN plot_projects p ON p.id = f.plot_project_id WHERE f.id = ?", (record_id,))
        return (row["project_id"], None, None) if row else (None, None, None)
    return None, None, None


def _source_exists(connection: sqlite3.Connection, carrier: str, record_id: int) -> bool:
    table = {"raw_recording": "raw_recordings", "experiment_file": "experiment_files", "preprocess_output": "preprocess_outputs", "figure_artifact": "figure_artifacts"}[carrier]
    return _one(connection, f"SELECT id FROM {table} WHERE id = ?", (record_id,)) is not None


def _artifact_type(carrier: str) -> str:
    return {
        "raw_recording": "historical_raw_recording",
        "experiment_file": "historical_experiment_file",
        "preprocess_output": "historical_preprocess_output",
        "figure_artifact": "historical_figure_artifact",
    }[carrier]


def _binding_column(carrier: str) -> str | None:
    return {"preprocess_output": "preprocess_output_id", "figure_artifact": "figure_artifact_id"}.get(carrier)


def _provenance_matches(raw: Any, carrier: str, record_id: int) -> bool:
    try:
        payload = json.loads(raw) if isinstance(raw, str) else raw
    except (TypeError, json.JSONDecodeError):
        return False
    source = payload.get("historical_source") if isinstance(payload, dict) else None
    return isinstance(source, dict) and source.get("carrier") == carrier and source.get("record_id") == record_id


def _binding_matches_or_conflicts(
    connection: sqlite3.Connection,
    artifact_id: int,
    carrier: str,
    record_id: int,
) -> tuple[bool, bool]:
    """Return (exact_existing_binding, any_incompatible_binding)."""
    rows = connection.execute(
        "SELECT relation_type, preprocess_output_id, observation_unit_id, analysis_result_id, figure_artifact_id FROM artifact_bindings WHERE artifact_id = ?",
        (artifact_id,),
    ).fetchall()
    column = _binding_column(carrier)
    if column is None:
        return False, bool(rows)
    exact = False
    for row in rows:
        subjects = {
            "preprocess_output_id": row["preprocess_output_id"],
            "observation_unit_id": row["observation_unit_id"],
            "analysis_result_id": row["analysis_result_id"],
            "figure_artifact_id": row["figure_artifact_id"],
        }
        if row["relation_type"] == "shadow_of" and subjects[column] == record_id and all(value is None for name, value in subjects.items() if name != column):
            exact = True
        else:
            return exact, True
    return exact, False


def _register_entry(connection: sqlite3.Connection, entry: dict[str, Any], report_sha256: str) -> tuple[str, int, bool]:
    carrier, record_id, key = entry["carrier"], entry["record_id"], entry["path"]
    if not _source_exists(connection, carrier, record_id):
        raise ArtifactBackfillError("source_record_missing")
    project_id, experiment_id, experiment_record_id = _scope_for(connection, carrier, record_id)
    if project_id is None:
        raise ArtifactBackfillError("source_scope_unprovable")
    existing = _one(connection, "SELECT id, sha256, byte_size, status, invalidated_at, provenance_json FROM artifacts WHERE storage_backend = 'local' AND storage_key = ?", (key,))
    if existing is None:
        uid = str(uuid.uuid5(uuid.NAMESPACE_URL, f"behaviorapp:r4.3:{carrier}:{record_id}:{entry['sha256']}"))
        provenance = json.dumps({
            "historical_source": {"carrier": carrier, "record_id": record_id},
            "health_report_sha256": report_sha256,
            "registered_at": datetime.now(timezone.utc).isoformat(),
        }, sort_keys=True)
        connection.execute(
            "INSERT INTO artifacts (artifact_uid, artifact_type, status, schema_name, schema_version, storage_backend, storage_key, sha256, byte_size, mime_type, project_id, experiment_id, experiment_record_id, parameters_json, provenance_json) VALUES (?, ?, 'ready', 'behaviorapp.historical-artifact', '1.0', 'local', ?, ?, ?, ?, ?, ?, ?, '{}', ?)",
            (uid, _artifact_type(carrier), key, entry["sha256"], entry["size"], mimetypes.guess_type(key)[0] or "application/octet-stream", project_id, experiment_id, experiment_record_id, provenance),
        )
        artifact_id = int(connection.execute("SELECT last_insert_rowid()").fetchone()[0])
        action = "created"
    else:
        exact_binding, binding_conflict = _binding_matches_or_conflicts(connection, int(existing["id"]), carrier, record_id)
        reusable_provenance = _provenance_matches(existing["provenance_json"], carrier, record_id)
        reusable_r42_binding = _binding_column(carrier) is not None and exact_binding
        if (
            existing["sha256"] != entry["sha256"]
            or existing["byte_size"] != entry["size"]
            or existing["status"] != "ready"
            or existing["invalidated_at"] is not None
            or binding_conflict
            or not (reusable_provenance or reusable_r42_binding)
        ):
            raise ArtifactBackfillError("artifact_storage_key_conflict")
        artifact_id, action = int(existing["id"]), "reused"
    binding_created = False
    column = _binding_column(carrier)
    if column is not None:
        row = _one(connection, f"SELECT id FROM artifact_bindings WHERE artifact_id = ? AND relation_type = 'shadow_of' AND {column} = ?", (artifact_id, record_id))
        if row is None:
            connection.execute(f"INSERT INTO artifact_bindings (artifact_id, relation_type, {column}) VALUES (?, 'shadow_of', ?)", (artifact_id, record_id))
            binding_created = True
    return action, artifact_id, binding_created


def apply_historical_artifact_backfill(
    *,
    database_copy: Path | str,
    artifact_root_copy: Path | str,
    health_report: Path | str,
    expected_report_sha256: str,
    result_path: Path | str,
    apply_to_copy: bool = False,
) -> dict[str, Any]:
    """Apply one verified report to one explicit database copy transactionally."""
    if apply_to_copy is not True:
        raise ArtifactBackfillError("apply_to_copy_required")
    database = _plain_file(Path(database_copy), "database_copy_invalid")
    root = _plain_directory(Path(artifact_root_copy), "artifact_root_copy_invalid")
    report_path = _plain_file(Path(health_report), "health_report_invalid")
    result = _absolute(result_path)
    if result.exists() or os.path.lexists(result):
        raise ArtifactBackfillError("result_path_exists")
    if not result.parent.is_dir() or _has_reparse_component(result.parent):
        raise ArtifactBackfillError("result_parent_invalid")
    if _within(report_path, database.parent) or _within(report_path, root) or _within(result, database.parent) or _within(result, root):
        raise ArtifactBackfillError("output_path_not_isolated")
    if database == _configured_database():
        raise ArtifactBackfillError("database_copy_is_configured_database")
    if root == _absolute(get_settings().file_storage_root):
        raise ArtifactBackfillError("artifact_root_copy_is_configured_root")
    report = _read_report(report_path, expected_report_sha256)
    before_hash = _verify_database_baseline(database, report)
    candidates = _candidate_entries(report, root)
    connection = sqlite3.connect(database)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("BEGIN IMMEDIATE")
        applied: list[dict[str, Any]] = []
        for entry in candidates:
            action, artifact_id, binding_created = _register_entry(connection, entry, expected_report_sha256.lower())
            applied.append({"carrier": entry["carrier"], "record_id": entry["record_id"], "artifact_id": artifact_id, "action": action, "binding_created": binding_created})
        result_payload = {
            "schema": RESULT_SCHEMA,
            "health_report_sha256": expected_report_sha256.lower(),
            "database_sha256_before": before_hash,
            "applied": applied,
            "summary": {"created": sum(item["action"] == "created" for item in applied), "reused": sum(item["action"] == "reused" for item in applied), "bindings_created": sum(item["binding_created"] for item in applied), "skipped": len(report["entries"]) - len(candidates)},
        }
        # Create the sole output before commit so an output failure rolls the
        # SQLite transaction back instead of leaving an unreported registration.
        with result.open("x", encoding="utf-8", newline="\n") as handle:
            json.dump(result_payload, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")
        connection.commit()
    except Exception:
        connection.rollback()
        if result.exists():
            result.unlink()
        raise
    finally:
        connection.close()
    return result_payload
