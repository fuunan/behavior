"""R4.1 database migration and recovery safety tests."""

from __future__ import annotations

import hashlib
import io
import os
import sqlite3
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import create_engine, inspect

from backend.app.database_migrations import (
    DatabaseMigrationError,
    LEGACY_BASELINE_REVISION,
    PRE_ARTIFACT_REGISTRY_REVISION,
    assert_connection_ready,
    backup_sqlite_database,
    get_alembic_config,
    get_head_revision,
    inspect_database,
    restore_sqlite_database,
    stamp_compatible_database,
    upgrade_database,
)
from backend.app.models import Base


def _sqlite_url(path: Path) -> str:
    return f"sqlite:///{path.as_posix()}"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def test_empty_sqlite_upgrades_to_current_head(tmp_path: Path) -> None:
    database = tmp_path / "new.db"
    url = _sqlite_url(database)

    upgrade_database(url)

    report = inspect_database(url)
    assert report.state == "ready"
    assert report.current_revision == get_head_revision()
    with create_engine(url).connect() as connection:
        assert_connection_ready(connection)
        assert "observation_units" in inspect(connection).get_table_names()


def test_repeated_upgrade_is_idempotent(tmp_path: Path) -> None:
    database = tmp_path / "repeat.db"
    url = _sqlite_url(database)

    upgrade_database(url)
    first_hash = _sha256(database)
    upgrade_database(url)

    assert inspect_database(url).state == "ready"
    assert database.exists()
    assert first_hash == _sha256(database)


def test_sqlite_baseline_can_downgrade_and_reupgrade(tmp_path: Path) -> None:
    database = tmp_path / "round-trip.db"
    url = _sqlite_url(database)
    config = get_alembic_config(url)
    command.upgrade(config, "head")

    command.downgrade(config, "base")
    with create_engine(url).connect() as connection:
        assert set(inspect(connection).get_table_names()) <= {"alembic_version"}

    command.upgrade(config, "head")
    assert inspect_database(url).state == "ready"


def test_schema_head_matches_sqlalchemy_metadata(tmp_path: Path) -> None:
    database = tmp_path / "metadata-check.db"
    config = get_alembic_config(_sqlite_url(database))
    command.upgrade(config, "head")

    command.check(config)


def test_postgresql_offline_upgrade_sql_compiles() -> None:
    output = io.StringIO()
    config = get_alembic_config(
        "postgresql+asyncpg://migration:unused@127.0.0.1/behaviorapp"
    )
    config.output_buffer = output

    command.upgrade(config, "head", sql=True)

    sql = output.getvalue()
    assert "CREATE TABLE organizations" in sql
    assert "CREATE TABLE observation_units" in sql
    assert "CREATE TABLE artifacts" in sql
    assert "20260801_0003" in sql


def test_current_unversioned_schema_requires_explicit_stamp(
    tmp_path: Path,
) -> None:
    database = tmp_path / "historical.db"
    url = _sqlite_url(database)
    engine = create_engine(url)
    Base.metadata.create_all(engine)

    report = inspect_database(url)
    assert report.state == "compatible_unversioned"
    with engine.connect() as connection:
        with pytest.raises(DatabaseMigrationError) as error:
            assert_connection_ready(connection)
    assert error.value.code == "DB_UNVERSIONED"
    engine.dispose()

    stamp_compatible_database(url)

    assert inspect_database(url).state == "ready"


def test_legacy_schema_stamps_to_baseline_then_upgrades(
    tmp_path: Path,
) -> None:
    database = tmp_path / "legacy.db"
    url = _sqlite_url(database)
    command.upgrade(
        get_alembic_config(url), LEGACY_BASELINE_REVISION
    )
    connection = sqlite3.connect(database)
    try:
        connection.execute("DROP TABLE alembic_version")
        connection.commit()
    finally:
        connection.close()

    before = inspect_database(url)
    assert before.state == "compatible_unversioned"
    assert before.compatible_revision == LEGACY_BASELINE_REVISION

    stamped = stamp_compatible_database(url)
    assert stamped.state == "revision_mismatch"
    assert stamped.current_revision == LEGACY_BASELINE_REVISION

    upgrade_database(url)
    after = inspect_database(url)
    assert after.state == "ready"
    assert not after.missing_indexes
    assert not after.missing_unique_constraints
    assert not after.missing_foreign_keys


def test_pre_artifact_schema_stamps_to_0002_then_upgrades(
    tmp_path: Path,
) -> None:
    database = tmp_path / "pre-artifact.db"
    url = _sqlite_url(database)
    command.upgrade(
        get_alembic_config(url), PRE_ARTIFACT_REGISTRY_REVISION
    )
    connection = sqlite3.connect(database)
    try:
        connection.execute("DROP TABLE alembic_version")
        connection.commit()
    finally:
        connection.close()

    before = inspect_database(url)
    assert before.state == "compatible_unversioned"
    assert before.compatible_revision == PRE_ARTIFACT_REGISTRY_REVISION

    stamped = stamp_compatible_database(url)
    assert stamped.state == "revision_mismatch"
    assert stamped.current_revision == PRE_ARTIFACT_REGISTRY_REVISION

    upgrade_database(url)
    after = inspect_database(url)
    assert after.state == "ready"
    with create_engine(url).connect() as migrated:
        assert "artifacts" in inspect(migrated).get_table_names()


def test_unknown_schema_is_rejected_without_stamp(tmp_path: Path) -> None:
    database = tmp_path / "unknown.db"
    connection = sqlite3.connect(database)
    connection.execute("CREATE TABLE unexpected (id INTEGER PRIMARY KEY)")
    connection.commit()
    connection.close()
    before = _sha256(database)

    with pytest.raises(DatabaseMigrationError) as error:
        stamp_compatible_database(_sqlite_url(database))

    assert error.value.code == "DB_SCHEMA_UNSUPPORTED"
    assert _sha256(database) == before
    with sqlite3.connect(database) as check:
        assert "alembic_version" not in {
            row[0]
            for row in check.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }


def test_failed_legacy_upgrade_keeps_original_database_unchanged(
    tmp_path: Path,
) -> None:
    database = tmp_path / "invalid-legacy.db"
    url = _sqlite_url(database)
    command.upgrade(
        get_alembic_config(url), LEGACY_BASELINE_REVISION
    )
    connection = sqlite3.connect(database)
    try:
        connection.execute(
            "INSERT INTO mice(project_id, mouse_id) VALUES (1, 'duplicate')"
        )
        connection.execute(
            "INSERT INTO mice(project_id, mouse_id) VALUES (1, 'duplicate')"
        )
        connection.commit()
    finally:
        connection.close()
    before = _sha256(database)

    with pytest.raises(DatabaseMigrationError) as error:
        upgrade_database(url)

    assert error.value.code == "DB_UPGRADE_FAILED"
    assert _sha256(database) == before
    with sqlite3.connect(database) as connection:
        revision = connection.execute(
            "SELECT version_num FROM alembic_version"
        ).fetchone()[0]
    assert revision == LEGACY_BASELINE_REVISION


def test_revision_check_does_not_modify_unversioned_database(
    tmp_path: Path,
) -> None:
    database = tmp_path / "readonly-check.db"
    url = _sqlite_url(database)
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    before = _sha256(database)

    with engine.connect() as connection:
        with pytest.raises(DatabaseMigrationError):
            assert_connection_ready(connection)

    assert _sha256(database) == before


def test_sqlite_backup_and_restore_are_consistent(tmp_path: Path) -> None:
    source = tmp_path / "source.db"
    backup = tmp_path / "backup.db"
    restored = tmp_path / "restored.db"
    with sqlite3.connect(source) as connection:
        connection.execute("CREATE TABLE samples (id INTEGER PRIMARY KEY, value TEXT)")
        connection.execute("INSERT INTO samples(value) VALUES ('before-backup')")

    backup_report = backup_sqlite_database(source, backup)
    assert backup_report.integrity_check == "ok"
    assert backup_report.sha256 == _sha256(backup)

    with sqlite3.connect(source) as connection:
        connection.execute("INSERT INTO samples(value) VALUES ('after-backup')")

    restore_report = restore_sqlite_database(backup, restored)
    assert restore_report.integrity_check == "ok"
    with sqlite3.connect(restored) as connection:
        values = [
            row[0]
            for row in connection.execute("SELECT value FROM samples ORDER BY id")
        ]
    assert values == ["before-backup"]


@pytest.mark.skipif(
    not os.getenv("BEHAVIORAPP_TEST_POSTGRES_URL"),
    reason="BEHAVIORAPP_TEST_POSTGRES_URL is not configured",
)
def test_empty_postgresql_upgrades_to_current_head() -> None:
    url = os.environ["BEHAVIORAPP_TEST_POSTGRES_URL"]
    upgrade_database(url)
    upgrade_database(url)
    command.check(get_alembic_config(url))
    assert inspect_database(url).state == "ready"
