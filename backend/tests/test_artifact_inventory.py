from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys

import pytest

from backend.app.services.artifact_inventory_service import (
    ArtifactInventoryError,
    build_artifact_health_report,
    sha256_file,
)


def _tree(root: Path) -> dict[str, str]:
    return {
        item.relative_to(root).as_posix(): hashlib.sha256(item.read_bytes()).hexdigest()
        for item in sorted(root.rglob("*"))
        if item.is_file()
    }


def _create_copy(tmp_path: Path) -> tuple[Path, Path, Path]:
    database_dir = tmp_path / "database-copy"
    database_dir.mkdir()
    database = database_dir / "inventory.db"
    root = tmp_path / "artifact-root-copy"
    root.mkdir()
    (root / "out").mkdir()
    (root / "out" / "video.mp4").write_bytes(b"same-content")
    (root / "out" / "figure.png").write_bytes(b"same-content")
    (root / "orphan.bin").write_bytes(b"orphan")
    experiment_dir = root / "experiments" / "7"
    experiment_dir.mkdir(parents=True)
    (experiment_dir / "workflow_manifest.json").write_text(
        json.dumps({"experiment_id": 7, "project_id": 3, "paradigm": "OF"}), encoding="utf-8"
    )
    barnes_dir = root / "experiments" / "8"
    barnes_dir.mkdir(parents=True)
    (barnes_dir / "barnes_manifest.json").write_text("{bad json", encoding="utf-8")
    with sqlite3.connect(database) as connection:
        connection.executescript(
            """
            CREATE TABLE alembic_version (version_num TEXT);
            INSERT INTO alembic_version VALUES ('test-revision');
            CREATE TABLE experiments (id INTEGER PRIMARY KEY, project_id INTEGER, paradigm TEXT);
            INSERT INTO experiments VALUES (7, 3, 'OF');
            INSERT INTO experiments VALUES (8, 3, 'bArNeS');
            CREATE TABLE raw_recordings (id INTEGER PRIMARY KEY, project_id INTEGER, original_path TEXT, relative_path TEXT, storage_key TEXT, checksum TEXT);
            INSERT INTO raw_recordings VALUES (1, 3, '', '', 'out/video.mp4', '');
            CREATE TABLE preprocess_runs (id INTEGER PRIMARY KEY, recording_id INTEGER);
            INSERT INTO preprocess_runs VALUES (2, 1);
            CREATE TABLE preprocess_outputs (id INTEGER PRIMARY KEY, run_id INTEGER, recording_id INTEGER, file_path TEXT, is_virtual INTEGER, transformation TEXT, checksum TEXT);
            INSERT INTO preprocess_outputs VALUES (4, 2, 1, 'out/video.mp4', 0, '{}', '');
            CREATE TABLE experiment_files (id INTEGER PRIMARY KEY, experiment_id INTEGER, mouse_id INTEGER, file_path TEXT, file_type TEXT);
            INSERT INTO experiment_files VALUES (5, 7, 9, 'out/missing.csv', 'tracking_csv');
            CREATE TABLE figure_artifacts (id INTEGER PRIMARY KEY, plot_project_id INTEGER, file_path TEXT, artifact_type TEXT, checksum TEXT);
            INSERT INTO figure_artifacts VALUES (6, 11, 'out/figure.png', 'figure', '');
            CREATE TABLE observation_units (id INTEGER PRIMARY KEY, experiment_record_id INTEGER, experiment_id INTEGER, mouse_id INTEGER, slot_key TEXT, session_number INTEGER, trial_number INTEGER, role TEXT, preprocess_output_id INTEGER);
            INSERT INTO observation_units VALUES (8, 12, 7, 9, 'main', 1, 2, 'focal', 4);
            CREATE TABLE asset_assignments (id INTEGER PRIMARY KEY, output_id INTEGER, experiment_id INTEGER, mouse_id INTEGER, experiment_record_id INTEGER, observation_unit_id INTEGER, slot_key TEXT, session_number INTEGER, trial_number INTEGER, role TEXT);
            INSERT INTO asset_assignments VALUES (10, 4, 7, 9, 12, 8, 'main', 1, 2, 'focal');
            """
        )
    return database, root, tmp_path / "reports" / "health.json"


def test_inventory_reports_carriers_without_mutating_copies(tmp_path: Path) -> None:
    database, root, report_path = _create_copy(tmp_path)
    report_path.parent.mkdir()
    database_before = sha256_file(database)
    root_before = _tree(root)

    report = build_artifact_health_report(
        database_copy=database,
        expected_database_sha256=database_before,
        artifact_root_copy=root,
        report_path=report_path,
    )

    assert report["schema"] == "behaviorapp.artifact-health/1.0"
    assert report["database"]["unchanged"] is True
    assert sha256_file(database) == database_before
    assert _tree(root) == root_before
    statuses = {(item["carrier"], item["record_id"]): item["status"] for item in report["entries"]}
    assert statuses[("raw_recording", 1)] == "present"
    assert statuses[("preprocess_output", 4)] == "present"
    assert statuses[("experiment_file", 5)] == "missing"
    assert statuses[("figure_artifact", 6)] == "present"
    assert statuses[("barnes_manifest", 8)] == "manifest_parse_error"
    assert ("barnes_manifest", 7) not in statuses
    assert report["duplicate_groups"]
    assert report["orphans"] == [{"path": "orphan.bin", "size": 6, "sha256": hashlib.sha256(b"orphan").hexdigest()}]
    assert json.loads(report_path.read_text(encoding="utf-8"))["entries"] == report["entries"]


def test_inventory_rejects_bad_hash_and_report_inside_copy(tmp_path: Path) -> None:
    database, root, report_path = _create_copy(tmp_path)
    report_path.parent.mkdir()
    with pytest.raises(ArtifactInventoryError, match="database_sha256_mismatch"):
        build_artifact_health_report(
            database_copy=database,
            expected_database_sha256="0" * 64,
            artifact_root_copy=root,
            report_path=report_path,
        )
    with pytest.raises(ArtifactInventoryError, match="report_path_not_isolated"):
        build_artifact_health_report(
            database_copy=database,
            expected_database_sha256=sha256_file(database),
            artifact_root_copy=root,
            report_path=root / "report.json",
        )


def test_inventory_marks_nonlegacy_absolute_path_without_reading_it(tmp_path: Path) -> None:
    database, root, report_path = _create_copy(tmp_path)
    report_path.parent.mkdir()
    with sqlite3.connect(database) as connection:
        connection.execute("UPDATE figure_artifacts SET file_path = ? WHERE id = 6", (str(tmp_path / "outside" / "secret.png"),))
    report = build_artifact_health_report(
        database_copy=database,
        expected_database_sha256=sha256_file(database),
        artifact_root_copy=root,
        report_path=report_path,
    )
    figure = next(item for item in report["entries"] if item["carrier"] == "figure_artifact")
    assert figure["status"] == "outside_artifact_root"


def test_inventory_maps_only_explicit_legacy_prefix_to_copy(tmp_path: Path) -> None:
    database, root, report_path = _create_copy(tmp_path)
    report_path.parent.mkdir()
    legacy_prefix = tmp_path / "legacy-original-root"
    with sqlite3.connect(database) as connection:
        connection.execute(
            "UPDATE figure_artifacts SET file_path = ? WHERE id = 6",
            (str(legacy_prefix / "out" / "figure.png"),),
        )
    report = build_artifact_health_report(
        database_copy=database,
        expected_database_sha256=sha256_file(database),
        artifact_root_copy=root,
        report_path=report_path,
        legacy_root_prefix=legacy_prefix,
    )
    figure = next(item for item in report["entries"] if item["carrier"] == "figure_artifact")
    assert figure["path_resolution"] == "legacy_prefix"
    assert figure["path"] == "out/figure.png"
    assert figure["status"] == "present"


def test_cli_requires_explicit_copies_and_writes_only_report(tmp_path: Path) -> None:
    database, root, report_path = _create_copy(tmp_path)
    report_path.parent.mkdir()
    command = [
        sys.executable, "scripts/artifact_inventory.py",
        "--database-copy", str(database),
        "--expected-database-sha256", sha256_file(database),
        "--artifact-root-copy", str(root),
        "--report-path", str(report_path),
    ]
    result = subprocess.run(command, cwd=Path(__file__).resolve().parents[2], text=True, capture_output=True, check=False)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["ok"] is True
    assert report_path.is_file()
