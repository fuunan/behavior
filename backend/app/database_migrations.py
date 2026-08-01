"""Versioned database migration, audit, backup, and recovery helpers.

R4 deliberately keeps schema mutation outside application startup.  These
helpers are used by an explicit operator command and by the read-only startup
revision gate.
"""

from __future__ import annotations

import asyncio
import hashlib
import os
import sqlite3
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import Connection, make_url
from sqlalchemy.ext.asyncio import create_async_engine

from backend.app.models import Base


PROJECT_ROOT = Path(__file__).resolve().parents[2]
ALEMBIC_CONFIG_PATH = PROJECT_ROOT / "alembic.ini"
LEGACY_BASELINE_REVISION = "20260730_0001"
PRE_ARTIFACT_REGISTRY_REVISION = "20260730_0002"

# Unversioned compatibility detection must remain pinned to the schemas that
# existed before R4.2.  Comparing an historical database directly with the
# evolving Base.metadata would make every later additive migration look like
# an unknown/unsafe legacy schema.  Update this explicit transition manifest
# whenever a later revision adds tables that are absent at the frozen baseline.
POST_R4_1_TABLES = {
    "artifact_bindings",
    "artifact_lineage",
    "artifacts",
}
# 0004 adds the persistent analysis-job lease table.  Historical 0001/0002
# databases are still safe to stamp at their known revision and upgrade
# explicitly; the extra table/columns must not turn that supported path into
# an unknown-schema failure.
ANALYSIS_JOB_ATTEMPT_TABLES = {"analysis_job_attempts"}
ANALYSIS_JOB_LIFECYCLE_COLUMNS = {
    "analysis_jobs.worker_id",
    "analysis_jobs.lease_token_hash",
    "analysis_jobs.lease_expires_at",
    "analysis_jobs.heartbeat_at",
    "analysis_jobs.cancel_requested",
    "analysis_jobs.max_attempts",
    "analysis_jobs.output_artifact_ids",
    "analysis_jobs.checkpoint_json",
    "analysis_jobs.started_at",
    "analysis_jobs.completed_at",
}
ANALYSIS_JOB_LIFECYCLE_INDEXES = {
    "analysis_jobs.ix_analysis_jobs_lease_expires_at",
}
ANALYSIS_JOB_ML_COLUMNS = {
    "analysis_jobs.job_type",
    "analysis_jobs.input_artifact_ids",
    "analysis_jobs.parameters_snapshot",
}
ANALYSIS_JOB_ML_INDEXES = {
    "analysis_jobs.ix_analysis_jobs_job_type",
}
BARNES_ML_TABLES = {
    "ml_datasets",
    "ml_dataset_samples",
    "ml_annotations",
    "ml_model_versions",
    "ml_inference_runs",
    "ml_workers",
}

LEGACY_MISSING_INDEXES = {
    "analysis_results.ix_analysis_results_experiment_record_id",
    "asset_assignments.ix_asset_assignments_experiment_record_id",
    "asset_assignments.ix_asset_assignments_observation_unit_id",
    "raw_recordings.ix_raw_recordings_acquisition_id",
    "raw_recordings.ix_raw_recordings_captured_at",
    "raw_recordings.ix_raw_recordings_upload_batch_id",
}
LEGACY_MISSING_UNIQUES = {
    "experiment_mice(experiment_id,mouse_id)",
    "mice(project_id,mouse_id)",
}
LEGACY_MISSING_FOREIGN_KEYS = {
    "analysis_results(experiment_record_id)->experiment_mice(id)",
    "asset_assignments(assigned_by)->users(id)",
    "asset_assignments(experiment_record_id)->experiment_mice(id)",
    "asset_assignments(observation_unit_id)->observation_units(id)",
    "raw_recordings(acquisition_id)->raw_acquisitions(id)",
}


class DatabaseMigrationError(RuntimeError):
    """Stable migration failure exposed to startup and operator commands."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class DatabaseStatus:
    state: str
    current_revision: str | None
    head_revision: str | None
    missing_tables: tuple[str, ...] = ()
    missing_columns: tuple[str, ...] = ()
    missing_indexes: tuple[str, ...] = ()
    missing_unique_constraints: tuple[str, ...] = ()
    missing_foreign_keys: tuple[str, ...] = ()
    compatible_revision: str | None = None


@dataclass(frozen=True)
class SQLiteCopyReport:
    source: Path
    destination: Path
    bytes: int
    sha256: str
    integrity_check: str


def _async_database_url(database_url: str) -> str:
    if database_url.startswith("sqlite+aiosqlite://"):
        return database_url
    if database_url.startswith("sqlite://"):
        return database_url.replace("sqlite://", "sqlite+aiosqlite://", 1)
    if database_url.startswith("postgresql+asyncpg://"):
        return database_url
    if database_url.startswith("postgresql://"):
        return database_url.replace(
            "postgresql://", "postgresql+asyncpg://", 1
        )
    return database_url


def get_alembic_config(database_url: str | None = None) -> Config:
    config = Config(str(ALEMBIC_CONFIG_PATH))
    config.set_main_option(
        "script_location", str(PROJECT_ROOT / "backend" / "migrations")
    )
    if database_url is not None:
        config.set_main_option(
            "sqlalchemy.url", _async_database_url(database_url).replace("%", "%%")
        )
    return config


def get_head_revision() -> str | None:
    return ScriptDirectory.from_config(get_alembic_config()).get_current_head()


def _status_from_connection(connection: Connection) -> DatabaseStatus:
    inspector = inspect(connection)
    tables = set(inspector.get_table_names())
    expected_tables = set(Base.metadata.tables)
    user_tables = tables - {"alembic_version"}
    head = get_head_revision()
    current = MigrationContext.configure(connection).get_current_revision()

    missing_tables = tuple(sorted(expected_tables - tables))
    missing_columns: list[str] = []
    missing_indexes: set[str] = set()
    missing_unique_constraints: set[str] = set()
    missing_foreign_keys: set[str] = set()
    for table_name in sorted(expected_tables & tables):
        table = Base.metadata.tables[table_name]
        actual_columns = {
            column["name"] for column in inspector.get_columns(table_name)
        }
        expected_columns = set(table.columns.keys())
        missing_columns.extend(
            f"{table_name}.{column}"
            for column in sorted(expected_columns - actual_columns)
        )

        expected_index_names = {
            index.name for index in table.indexes if index.name is not None
        }
        actual_index_names = {
            index["name"]
            for index in inspector.get_indexes(table_name)
            if index["name"] is not None
        }
        missing_indexes.update(
            f"{table_name}.{name}"
            for name in expected_index_names - actual_index_names
        )

        expected_uniques = {
            f"{table_name}({','.join(constraint.columns.keys())})"
            for constraint in table.constraints
            if constraint.__class__.__name__ == "UniqueConstraint"
        }
        actual_uniques = {
            f"{table_name}({','.join(constraint['column_names'])})"
            for constraint in inspector.get_unique_constraints(table_name)
        }
        missing_unique_constraints.update(expected_uniques - actual_uniques)

        expected_foreign_keys = {
            f"{table_name}({','.join(element.parent.name for element in constraint.elements)})"
            f"->{constraint.referred_table.name}"
            f"({','.join(element.column.name for element in constraint.elements)})"
            for constraint in table.foreign_key_constraints
        }
        actual_foreign_keys = {
            f"{table_name}({','.join(constraint['constrained_columns'])})"
            f"->{constraint['referred_table']}"
            f"({','.join(constraint['referred_columns'])})"
            for constraint in inspector.get_foreign_keys(table_name)
        }
        missing_foreign_keys.update(
            expected_foreign_keys - actual_foreign_keys
        )

    missing_table_set = set(missing_tables)
    # The ML vertical slice is an additive revision.  Strip that known set
    # before recognizing the older R4 transition shapes, but require the
    # complete set so a partially deleted ML schema is still rejected.
    base_missing_table_set = missing_table_set - BARNES_ML_TABLES
    ml_tables_complete_gap = (
        missing_table_set == BARNES_ML_TABLES
        or missing_table_set == base_missing_table_set | BARNES_ML_TABLES
    )
    is_pre_artifact_schema = base_missing_table_set == POST_R4_1_TABLES
    is_pre_attempt_schema = base_missing_table_set == ANALYSIS_JOB_ATTEMPT_TABLES
    is_pre_artifact_attempt_schema = base_missing_table_set == (
        POST_R4_1_TABLES | ANALYSIS_JOB_ATTEMPT_TABLES
    )
    known_base_schema = any(base_missing_table_set == candidate for candidate in (
        set(), POST_R4_1_TABLES, ANALYSIS_JOB_ATTEMPT_TABLES,
        POST_R4_1_TABLES | ANALYSIS_JOB_ATTEMPT_TABLES,
    ))
    known_table_transition = known_base_schema and (
        missing_table_set == base_missing_table_set
        or ml_tables_complete_gap
    )
    known_lifecycle_gap = (
        known_table_transition
        and set(missing_columns) <= (
            ANALYSIS_JOB_LIFECYCLE_COLUMNS | ANALYSIS_JOB_ML_COLUMNS
        )
    )
    if not user_tables:
        state = "empty"
        compatible_revision = None
    elif (
        (missing_columns and not known_lifecycle_gap)
        or (
            missing_table_set and not known_table_transition
        )
    ):
        state = "unsupported"
        compatible_revision = None
    elif not missing_table_set and not (
        missing_indexes
        or missing_unique_constraints
        or missing_foreign_keys
    ):
        compatible_revision = head
        if current is None:
            state = "compatible_unversioned"
        elif current == head:
            state = "ready"
        else:
            state = "revision_mismatch"
    elif (
        is_pre_artifact_schema
        or is_pre_attempt_schema
        or is_pre_artifact_attempt_schema
        or (base_missing_table_set == set() and ml_tables_complete_gap)
    ):
        legacy_missing_indexes = (
            missing_indexes
            - ANALYSIS_JOB_LIFECYCLE_INDEXES
            - ANALYSIS_JOB_ML_INDEXES
        )
        if not (
            legacy_missing_indexes
            or missing_unique_constraints
            or missing_foreign_keys
        ):
            compatible_revision = PRE_ARTIFACT_REGISTRY_REVISION
        elif (
            legacy_missing_indexes <= LEGACY_MISSING_INDEXES
            and missing_unique_constraints <= LEGACY_MISSING_UNIQUES
            and missing_foreign_keys <= LEGACY_MISSING_FOREIGN_KEYS
        ):
            compatible_revision = LEGACY_BASELINE_REVISION
        else:
            compatible_revision = None

        if current is None and base_missing_table_set == set() and ml_tables_complete_gap:
            compatible_revision = "20260801_0004"
            state = "compatible_unversioned"
        elif current is None:
            state = (
                "compatible_unversioned"
                if compatible_revision is not None
                else "unsupported"
            )
        elif current == head:
            state = "unsupported"
        else:
            state = "revision_mismatch"
    elif not missing_table_set and not missing_columns:
        state = "unsupported"
        compatible_revision = None
    else:
        state = "unsupported"
        compatible_revision = None

    return DatabaseStatus(
        state=state,
        current_revision=current,
        head_revision=head,
        missing_tables=missing_tables,
        missing_columns=tuple(missing_columns),
        missing_indexes=tuple(sorted(missing_indexes)),
        missing_unique_constraints=tuple(
            sorted(missing_unique_constraints)
        ),
        missing_foreign_keys=tuple(sorted(missing_foreign_keys)),
        compatible_revision=compatible_revision,
    )


async def _inspect_database_async(database_url: str) -> DatabaseStatus:
    engine = create_async_engine(_async_database_url(database_url))
    try:
        async with engine.connect() as connection:
            return await connection.run_sync(_status_from_connection)
    finally:
        await engine.dispose()


def inspect_database(database_url: str) -> DatabaseStatus:
    url = make_url(database_url)
    if url.drivername.startswith("sqlite"):
        sync_url = url.set(drivername="sqlite")
        engine = create_engine(sync_url)
        try:
            with engine.connect() as connection:
                return _status_from_connection(connection)
        finally:
            engine.dispose()

    try:
        previous_loop = asyncio.get_event_loop()
    except RuntimeError:
        previous_loop = None
    try:
        return asyncio.run(_inspect_database_async(database_url))
    finally:
        if previous_loop is not None and not previous_loop.is_closed():
            asyncio.set_event_loop(previous_loop)


def _sqlite_path(database_url: str) -> Path | None:
    url = make_url(database_url)
    if not url.drivername.startswith("sqlite") or not url.database:
        return None
    if url.database == ":memory:":
        return None
    return Path(url.database).resolve()


def _run_sqlite_staged(
    database_url: str,
    operation: Callable[[Config], None],
) -> DatabaseStatus:
    database_path = _sqlite_path(database_url)
    if database_path is None:
        raise DatabaseMigrationError(
            "DB_STAGING_UNAVAILABLE",
            "SQLite staged migration requires a file-backed database.",
        )
    database_path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{database_path.name}.migration-",
        suffix=".db",
        dir=database_path.parent,
    )
    os.close(descriptor)
    temporary_path = Path(temporary_name)
    temporary_path.unlink()
    temporary_url = f"sqlite+aiosqlite:///{temporary_path.as_posix()}"
    try:
        if database_path.exists() and database_path.stat().st_size:
            _copy_sqlite(database_path, temporary_path)
        operation(get_alembic_config(temporary_url))
        report = inspect_database(temporary_url)
        os.replace(temporary_path, database_path)
        return report
    finally:
        if temporary_path.exists():
            temporary_path.unlink()


def _error_for_status(report: DatabaseStatus) -> DatabaseMigrationError:
    if report.state == "empty":
        return DatabaseMigrationError(
            "DB_NOT_INITIALIZED",
            "Database is empty. Run the explicit database upgrade command.",
        )
    if report.state == "compatible_unversioned":
        return DatabaseMigrationError(
            "DB_UNVERSIONED",
            "Database schema is compatible but has no migration revision. "
            "Audit a backup, then run the explicit compatible stamp command.",
        )
    if report.state == "unsupported":
        details = ", ".join(
            [
                *report.missing_tables,
                *report.missing_columns,
                *report.missing_indexes,
                *report.missing_unique_constraints,
                *report.missing_foreign_keys,
            ]
        )
        return DatabaseMigrationError(
            "DB_SCHEMA_UNSUPPORTED",
            f"Database schema is not a recognized BehaviorApp baseline: {details}",
        )
    return DatabaseMigrationError(
        "DB_REVISION_MISMATCH",
        "Database revision does not match the application migration head "
        f"(current={report.current_revision!r}, head={report.head_revision!r}).",
    )


def assert_connection_ready(connection: Connection) -> None:
    report = _status_from_connection(connection)
    if report.state != "ready":
        raise _error_for_status(report)


def upgrade_database(database_url: str) -> DatabaseStatus:
    before = inspect_database(database_url)
    if before.state == "ready":
        return before
    if before.state in {"compatible_unversioned", "unsupported"}:
        raise _error_for_status(before)
    try:
        if _sqlite_path(database_url) is not None:
            after = _run_sqlite_staged(
                database_url,
                lambda config: command.upgrade(config, "head"),
            )
        else:
            command.upgrade(get_alembic_config(database_url), "head")
            after = inspect_database(database_url)
    except Exception as error:
        raise DatabaseMigrationError(
            "DB_UPGRADE_FAILED", f"Database upgrade failed: {error}"
        ) from error
    if after.state != "ready":
        raise _error_for_status(after)
    return after


def stamp_compatible_database(database_url: str) -> DatabaseStatus:
    before = inspect_database(database_url)
    if before.state == "ready":
        return before
    if before.state != "compatible_unversioned":
        raise _error_for_status(before)
    if before.compatible_revision is None:
        raise DatabaseMigrationError(
            "DB_SCHEMA_UNSUPPORTED",
            "Compatible database revision could not be determined.",
        )
    try:
        if _sqlite_path(database_url) is not None:
            after = _run_sqlite_staged(
                database_url,
                lambda config: command.stamp(
                    config, before.compatible_revision
                ),
            )
        else:
            command.stamp(
                get_alembic_config(database_url), before.compatible_revision
            )
            after = inspect_database(database_url)
    except Exception as error:
        raise DatabaseMigrationError(
            "DB_STAMP_FAILED", f"Database stamp failed: {error}"
        ) from error
    if after.state not in {"ready", "revision_mismatch"}:
        raise _error_for_status(after)
    return after


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _readonly_sqlite(path: Path) -> sqlite3.Connection:
    uri = f"{path.resolve().as_uri()}?mode=ro"
    return sqlite3.connect(uri, uri=True)


def _validate_sqlite(path: Path) -> str:
    with _readonly_sqlite(path) as connection:
        result = connection.execute("PRAGMA integrity_check").fetchone()
    integrity = str(result[0]) if result else "no result"
    if integrity != "ok":
        raise DatabaseMigrationError(
            "DB_INTEGRITY_FAILED",
            f"SQLite integrity check failed for {path}: {integrity}",
        )
    return integrity


def _copy_sqlite(source: Path, destination: Path) -> SQLiteCopyReport:
    source = source.resolve()
    destination = destination.resolve()
    if not source.is_file():
        raise DatabaseMigrationError(
            "DB_SOURCE_MISSING", f"SQLite source does not exist: {source}"
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        with _readonly_sqlite(source) as source_connection:
            with sqlite3.connect(destination) as destination_connection:
                source_connection.backup(destination_connection)
    except Exception:
        if destination.exists():
            destination.unlink()
        raise
    integrity = _validate_sqlite(destination)
    return SQLiteCopyReport(
        source=source,
        destination=destination,
        bytes=destination.stat().st_size,
        sha256=_sha256(destination),
        integrity_check=integrity,
    )


def backup_sqlite_database(
    source: Path | str, destination: Path | str
) -> SQLiteCopyReport:
    source_path = Path(source)
    destination_path = Path(destination)
    if destination_path.exists():
        raise DatabaseMigrationError(
            "DB_DESTINATION_EXISTS",
            f"Backup destination already exists: {destination_path.resolve()}",
        )
    _validate_sqlite(source_path)
    return _copy_sqlite(source_path, destination_path)


def restore_sqlite_database(
    backup: Path | str,
    destination: Path | str,
    *,
    overwrite: bool = False,
) -> SQLiteCopyReport:
    backup_path = Path(backup).resolve()
    destination_path = Path(destination).resolve()
    _validate_sqlite(backup_path)
    if destination_path.exists() and not overwrite:
        raise DatabaseMigrationError(
            "DB_DESTINATION_EXISTS",
            f"Restore destination already exists: {destination_path}",
        )

    destination_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_fd, temporary_name = tempfile.mkstemp(
        prefix=f".{destination_path.name}.restore-",
        suffix=".db",
        dir=destination_path.parent,
    )
    os.close(temporary_fd)
    temporary_path = Path(temporary_name)
    temporary_path.unlink()
    try:
        temporary_report = _copy_sqlite(backup_path, temporary_path)
        os.replace(temporary_path, destination_path)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()

    return SQLiteCopyReport(
        source=backup_path,
        destination=destination_path,
        bytes=destination_path.stat().st_size,
        sha256=temporary_report.sha256,
        integrity_check=temporary_report.integrity_check,
    )
