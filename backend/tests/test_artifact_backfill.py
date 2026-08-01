from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from types import SimpleNamespace

import pytest

from backend.app.services.artifact_backfill_service import (
    ArtifactBackfillError,
    apply_historical_artifact_backfill,
)
import backend.app.services.artifact_backfill_service as backfill_service
from backend.app.services.artifact_inventory_service import (
    build_artifact_health_report,
    sha256_file,
)


def _tree(root: Path) -> dict[str, str]:
    return {item.relative_to(root).as_posix(): hashlib.sha256(item.read_bytes()).hexdigest() for item in sorted(root.rglob("*")) if item.is_file()}


def _create_copy(tmp_path: Path) -> tuple[Path, Path, Path]:
    db_dir = tmp_path / "database-copy"
    db_dir.mkdir()
    database = db_dir / "backfill.db"
    root = tmp_path / "artifact-root-copy"
    root.mkdir()
    (root / "history").mkdir()
    for name, content in (("raw.bin", b"raw"), ("output.mp4", b"output"), ("compat.csv", b"compat"), ("figure.png", b"figure")):
        (root / "history" / name).write_bytes(content)
    with sqlite3.connect(database) as connection:
        connection.executescript(
            """
            CREATE TABLE alembic_version (version_num TEXT);
            INSERT INTO alembic_version VALUES ('20260801_0003');
            CREATE TABLE projects (id INTEGER PRIMARY KEY);
            INSERT INTO projects VALUES (3);
            CREATE TABLE experiments (id INTEGER PRIMARY KEY, project_id INTEGER, paradigm TEXT);
            INSERT INTO experiments VALUES (7, 3, 'OF');
            CREATE TABLE raw_recordings (id INTEGER PRIMARY KEY, project_id INTEGER, original_path TEXT, relative_path TEXT, storage_key TEXT, checksum TEXT);
            INSERT INTO raw_recordings VALUES (1, 3, '', '', 'history/raw.bin', '');
            CREATE TABLE preprocess_runs (id INTEGER PRIMARY KEY, recording_id INTEGER);
            INSERT INTO preprocess_runs VALUES (2, 1);
            CREATE TABLE preprocess_outputs (id INTEGER PRIMARY KEY, run_id INTEGER, recording_id INTEGER, file_path TEXT, is_virtual INTEGER, transformation TEXT, checksum TEXT);
            INSERT INTO preprocess_outputs VALUES (4, 2, 1, 'history/output.mp4', 0, '{}', '');
            CREATE TABLE experiment_files (id INTEGER PRIMARY KEY, experiment_id INTEGER, mouse_id INTEGER, file_path TEXT, file_type TEXT);
            INSERT INTO experiment_files VALUES (5, 7, NULL, 'history/compat.csv', 'tracking_csv');
            CREATE TABLE plot_projects (id INTEGER PRIMARY KEY, project_id INTEGER);
            INSERT INTO plot_projects VALUES (9, 3);
            CREATE TABLE figure_artifacts (id INTEGER PRIMARY KEY, plot_project_id INTEGER, file_path TEXT, artifact_type TEXT, checksum TEXT);
            INSERT INTO figure_artifacts VALUES (6, 9, 'history/figure.png', 'figure', '');
            CREATE TABLE observation_units (id INTEGER PRIMARY KEY, experiment_record_id INTEGER, experiment_id INTEGER, mouse_id INTEGER, slot_key TEXT, session_number INTEGER, trial_number INTEGER, role TEXT, preprocess_output_id INTEGER);
            INSERT INTO observation_units VALUES (8, 12, 7, 10, 'input', 1, 1, 'focal', 4);
            CREATE TABLE asset_assignments (id INTEGER PRIMARY KEY, output_id INTEGER, experiment_id INTEGER, mouse_id INTEGER, experiment_record_id INTEGER, observation_unit_id INTEGER, slot_key TEXT, session_number INTEGER, trial_number INTEGER, role TEXT);
            INSERT INTO asset_assignments VALUES (10, 4, 7, 10, 12, 8, 'input', 1, 1, 'focal');
            CREATE TABLE artifacts (
                id INTEGER PRIMARY KEY AUTOINCREMENT, artifact_uid TEXT NOT NULL UNIQUE,
                artifact_type TEXT NOT NULL, status TEXT NOT NULL, schema_name TEXT NOT NULL,
                schema_version TEXT NOT NULL, storage_backend TEXT NOT NULL, storage_key TEXT,
                external_uri TEXT, sha256 TEXT, byte_size INTEGER, mime_type TEXT,
                project_id INTEGER, experiment_id INTEGER, experiment_record_id INTEGER,
                parameters_json TEXT NOT NULL, provenance_json TEXT NOT NULL,
                invalidated_at TEXT,
                UNIQUE(storage_backend, storage_key)
            );
            CREATE TABLE artifact_bindings (
                id INTEGER PRIMARY KEY AUTOINCREMENT, artifact_id INTEGER NOT NULL,
                relation_type TEXT NOT NULL, preprocess_output_id INTEGER,
                observation_unit_id INTEGER, analysis_result_id INTEGER, figure_artifact_id INTEGER
            );
            """
        )
    reports = tmp_path / "reports"
    reports.mkdir()
    health = reports / "health.json"
    build_artifact_health_report(
        database_copy=database,
        expected_database_sha256=sha256_file(database),
        artifact_root_copy=root,
        report_path=health,
    )
    return database, root, health


def _apply(database: Path, root: Path, health: Path, result: Path, *, flag: bool = True) -> dict:
    return apply_historical_artifact_backfill(
        database_copy=database,
        artifact_root_copy=root,
        health_report=health,
        expected_report_sha256=sha256_file(health),
        result_path=result,
        apply_to_copy=flag,
    )


def test_backfill_registers_verified_carriers_without_root_mutation(tmp_path: Path) -> None:
    database, root, health = _create_copy(tmp_path)
    root_before = _tree(root)
    result = _apply(database, root, health, health.parent / "result.json")
    assert result["summary"] == {"created": 4, "reused": 0, "bindings_created": 2, "skipped": 1}
    assert _tree(root) == root_before
    with sqlite3.connect(database) as connection:
        artifacts = connection.execute("SELECT storage_key, status, schema_name FROM artifacts ORDER BY storage_key").fetchall()
        bindings = connection.execute("SELECT relation_type, preprocess_output_id, figure_artifact_id FROM artifact_bindings ORDER BY id").fetchall()
    assert [row[0] for row in artifacts] == ["history/compat.csv", "history/figure.png", "history/output.mp4", "history/raw.bin"]
    assert all(row[1:] == ("ready", "behaviorapp.historical-artifact") for row in artifacts)
    assert sorted(bindings, key=str) == [("shadow_of", 4, None), ("shadow_of", None, 6)]


def test_backfill_is_idempotent_with_refreshed_health_report(tmp_path: Path) -> None:
    database, root, health = _create_copy(tmp_path)
    _apply(database, root, health, health.parent / "first.json")
    refreshed = health.parent / "refreshed-health.json"
    build_artifact_health_report(
        database_copy=database,
        expected_database_sha256=sha256_file(database),
        artifact_root_copy=root,
        report_path=refreshed,
    )
    result = _apply(database, root, refreshed, health.parent / "second.json")
    assert result["summary"]["created"] == 0
    assert result["summary"]["reused"] == 4
    assert result["summary"]["bindings_created"] == 0


def test_backfill_reuses_ready_r42_shadow_binding_without_adding_one(tmp_path: Path) -> None:
    database, root, health = _create_copy(tmp_path)
    output = root / "history" / "output.mp4"
    with sqlite3.connect(database) as connection:
        connection.execute(
            "INSERT INTO artifacts (artifact_uid, artifact_type, status, schema_name, schema_version, storage_backend, storage_key, sha256, byte_size, mime_type, project_id, parameters_json, provenance_json, invalidated_at) VALUES ('r42-output', 'preprocessed_video', 'ready', 'r4.2', '1.0', 'local', 'history/output.mp4', ?, ?, 'video/mp4', 3, '{}', '{\"producer\": \"r4.2\"}', NULL)",
            (sha256_file(output), output.stat().st_size),
        )
        artifact_id = connection.execute("SELECT id FROM artifacts WHERE artifact_uid = 'r42-output'").fetchone()[0]
        connection.execute("INSERT INTO artifact_bindings (artifact_id, relation_type, preprocess_output_id) VALUES (?, 'shadow_of', 4)", (artifact_id,))
    refreshed = health.parent / "r42-health.json"
    build_artifact_health_report(
        database_copy=database, expected_database_sha256=sha256_file(database),
        artifact_root_copy=root, report_path=refreshed,
    )
    result = _apply(database, root, refreshed, health.parent / "result.json")
    assert result["summary"] == {"created": 3, "reused": 1, "bindings_created": 1, "skipped": 1}
    with sqlite3.connect(database) as connection:
        assert connection.execute("SELECT count(*) FROM artifact_bindings WHERE artifact_id = ?", (artifact_id,)).fetchone()[0] == 1


def test_backfill_rejects_invalidated_or_wrong_subject_existing_artifact(tmp_path: Path) -> None:
    database, root, health = _create_copy(tmp_path)
    raw = root / "history" / "raw.bin"
    with sqlite3.connect(database) as connection:
        connection.execute(
            "INSERT INTO artifacts (artifact_uid, artifact_type, status, schema_name, schema_version, storage_backend, storage_key, sha256, byte_size, mime_type, project_id, parameters_json, provenance_json, invalidated_at) VALUES ('invalid', 'historical_raw_recording', 'ready', 'x', '1', 'local', 'history/raw.bin', ?, ?, 'application/octet-stream', 3, '{}', '{\"historical_source\": {\"carrier\": \"raw_recording\", \"record_id\": 1}}', '2026-01-01')",
            (sha256_file(raw), raw.stat().st_size),
        )
    refreshed = health.parent / "invalid-health.json"
    build_artifact_health_report(database_copy=database, expected_database_sha256=sha256_file(database), artifact_root_copy=root, report_path=refreshed)
    with pytest.raises(ArtifactBackfillError, match="artifact_storage_key_conflict"):
        _apply(database, root, refreshed, health.parent / "invalid-result.json")

    wrong_base = tmp_path / "wrong-subject"
    wrong_base.mkdir()
    database, root, health = _create_copy(wrong_base)
    output = root / "history" / "output.mp4"
    with sqlite3.connect(database) as connection:
        connection.execute(
            "INSERT INTO artifacts (artifact_uid, artifact_type, status, schema_name, schema_version, storage_backend, storage_key, sha256, byte_size, mime_type, project_id, parameters_json, provenance_json, invalidated_at) VALUES ('wrong-subject', 'preprocessed_video', 'ready', 'r4.2', '1', 'local', 'history/output.mp4', ?, ?, 'video/mp4', 3, '{}', '{\"producer\": \"r4.2\"}', NULL)",
            (sha256_file(output), output.stat().st_size),
        )
        artifact_id = connection.execute("SELECT id FROM artifacts WHERE artifact_uid = 'wrong-subject'").fetchone()[0]
        connection.execute("INSERT INTO artifact_bindings (artifact_id, relation_type, preprocess_output_id) VALUES (?, 'shadow_of', 404)", (artifact_id,))
    refreshed = health.parent / "wrong-health.json"
    build_artifact_health_report(database_copy=database, expected_database_sha256=sha256_file(database), artifact_root_copy=root, report_path=refreshed)
    with pytest.raises(ArtifactBackfillError, match="artifact_storage_key_conflict"):
        _apply(database, root, refreshed, health.parent / "wrong-result.json")


def test_backfill_rolls_back_conflict_and_detects_copy_drift(tmp_path: Path) -> None:
    database, root, health = _create_copy(tmp_path)
    with sqlite3.connect(database) as connection:
        connection.execute(
            "INSERT INTO artifacts (artifact_uid, artifact_type, status, schema_name, schema_version, storage_backend, storage_key, sha256, byte_size, mime_type, project_id, parameters_json, provenance_json) VALUES ('conflict', 'x', 'ready', 'x', '1', 'local', 'history/raw.bin', ?, 3, 'application/octet-stream', 3, '{}', '{}')",
            ("f" * 64,),
        )
    refreshed = health.parent / "conflict-health.json"
    build_artifact_health_report(
        database_copy=database,
        expected_database_sha256=sha256_file(database),
        artifact_root_copy=root,
        report_path=refreshed,
    )
    with pytest.raises(ArtifactBackfillError, match="artifact_storage_key_conflict"):
        _apply(database, root, refreshed, health.parent / "conflict.json")
    with sqlite3.connect(database) as connection:
        assert connection.execute("SELECT count(*) FROM artifacts").fetchone()[0] == 1

    drift_base = tmp_path / "drift"
    drift_base.mkdir()
    database, root, health = _create_copy(drift_base)
    (root / "history" / "output.mp4").write_bytes(b"changed")
    with pytest.raises(ArtifactBackfillError, match="artifact_copy_drift"):
        _apply(database, root, health, health.parent / "drift.json")
    with sqlite3.connect(database) as connection:
        assert connection.execute("SELECT count(*) FROM artifacts").fetchone()[0] == 0


def test_cli_requires_apply_flag(tmp_path: Path) -> None:
    database, root, health = _create_copy(tmp_path)
    command = [
        sys.executable, "scripts/artifact_backfill.py", "--database-copy", str(database),
        "--artifact-root-copy", str(root), "--health-report", str(health),
        "--expected-report-sha256", sha256_file(health), "--result-path", str(health.parent / "result.json"),
    ]
    result = subprocess.run(command, cwd=Path(__file__).resolve().parents[2], text=True, capture_output=True, check=False)
    assert result.returncode == 2
    assert json.loads(result.stderr)["error"] == "apply_to_copy_required"


def test_backfill_rejects_configured_database_target(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    database, root, health = _create_copy(tmp_path)
    monkeypatch.setattr(
        backfill_service,
        "get_settings",
        lambda: SimpleNamespace(
            database_url=f"sqlite:///{database.as_posix()}",
            file_storage_root=str(tmp_path / "different-configured-root"),
        ),
    )
    with pytest.raises(ArtifactBackfillError, match="database_copy_is_configured_database"):
        _apply(database, root, health, health.parent / "result.json")
