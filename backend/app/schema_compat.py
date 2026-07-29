"""Small forward-only schema upgrades for the standalone SQLite application.

The desktop application historically used ``metadata.create_all`` without
running Alembic.  ``create_all`` does not add columns to an existing database,
so these additive upgrades keep existing local projects usable.
"""
from sqlalchemy import inspect, text


def upgrade_existing_schema(connection) -> None:
    inspector = inspect(connection)
    if "experiment_mice" not in inspector.get_table_names():
        return

    columns = {
        item["name"] for item in inspector.get_columns("experiment_mice")
    }
    dialect = connection.dialect.name
    datetime_type = "TIMESTAMP" if dialect == "postgresql" else "DATETIME"
    additions = {
        "performed_at": datetime_type,
        "repeat_number": "INTEGER",
        "notes": "TEXT",
        "extra_data": "JSON",
    }
    for name, sql_type in additions.items():
        if name not in columns:
            connection.execute(text(
                f"ALTER TABLE experiment_mice ADD COLUMN {name} {sql_type}"
            ))

    connection.execute(text(
        "UPDATE experiment_mice "
        "SET notes = '' WHERE notes IS NULL"
    ))
    connection.execute(text(
        "UPDATE experiment_mice "
        "SET extra_data = '{}' WHERE extra_data IS NULL"
    ))
    connection.execute(text(
        "UPDATE experiment_mice "
        "SET performed_at = ("
        "  SELECT experiments.experiment_date "
        "  FROM experiments "
        "  WHERE experiments.id = experiment_mice.experiment_id"
        ") "
        "WHERE performed_at IS NULL"
    ))

    # Existing records receive deterministic per-mouse/per-paradigm sequence
    # numbers.  New records are numbered by ExperimentService.
    connection.execute(text(
        "WITH ranked AS ("
        "  SELECT em.id AS record_id, "
        "         ROW_NUMBER() OVER ("
        "           PARTITION BY em.mouse_id, e.paradigm "
        "           ORDER BY COALESCE(em.performed_at, e.experiment_date, em.created_at), em.id"
        "         ) AS sequence_number "
        "  FROM experiment_mice em "
        "  JOIN experiments e ON e.id = em.experiment_id"
        ") "
        "UPDATE experiment_mice "
        "SET repeat_number = ("
        "  SELECT ranked.sequence_number FROM ranked "
        "  WHERE ranked.record_id = experiment_mice.id"
        ") "
        "WHERE repeat_number IS NULL"
    ))
    connection.execute(text(
        "CREATE INDEX IF NOT EXISTS ix_experiment_mice_performed_at "
        "ON experiment_mice (performed_at)"
    ))

    inspector = inspect(connection)
    if "raw_recordings" in inspector.get_table_names():
        recording_columns = {
            item["name"] for item in inspector.get_columns("raw_recordings")
        }
        recording_additions = {
            "relative_path": "TEXT",
            "source_kind": "VARCHAR(30)",
            "upload_batch_id": "VARCHAR(40)",
            "acquisition_id": "INTEGER",
            "storage_key": "TEXT",
            "display_name": "VARCHAR(300)",
            "captured_at": datetime_type,
            "notes": "TEXT",
            "tags": "JSON",
        }
        for name, sql_type in recording_additions.items():
            if name not in recording_columns:
                connection.execute(text(
                    f"ALTER TABLE raw_recordings ADD COLUMN {name} {sql_type}"
                ))
        connection.execute(text(
            "UPDATE raw_recordings SET relative_path = filename "
            "WHERE relative_path IS NULL OR relative_path = ''"
        ))
        connection.execute(text(
            "UPDATE raw_recordings SET source_kind = 'linked' "
            "WHERE source_kind IS NULL OR source_kind = ''"
        ))
        connection.execute(text(
            "UPDATE raw_recordings SET storage_key = '' "
            "WHERE storage_key IS NULL"
        ))
        connection.execute(text(
            "UPDATE raw_recordings SET display_name = filename "
            "WHERE display_name IS NULL OR display_name = ''"
        ))
        connection.execute(text(
            "UPDATE raw_recordings SET notes = '' WHERE notes IS NULL"
        ))
        connection.execute(text(
            "UPDATE raw_recordings SET tags = '[]' WHERE tags IS NULL"
        ))
        connection.execute(text(
            "CREATE INDEX IF NOT EXISTS ix_raw_recordings_storage_key "
            "ON raw_recordings (storage_key)"
        ))

    if "asset_assignments" in inspector.get_table_names():
        assignment_columns = {
            item["name"] for item in inspector.get_columns("asset_assignments")
        }
        assignment_additions = {
            "experiment_record_id": "INTEGER",
            "observation_unit_id": "INTEGER",
            "slot_key": "VARCHAR(50)",
            "session_number": "INTEGER",
            "trial_number": "INTEGER",
            "assigned_by": "INTEGER",
            "assignment_note": "TEXT",
        }
        for name, sql_type in assignment_additions.items():
            if name not in assignment_columns:
                connection.execute(text(
                    f"ALTER TABLE asset_assignments ADD COLUMN {name} {sql_type}"
                ))
        connection.execute(text(
            "UPDATE asset_assignments SET slot_key = phase "
            "WHERE slot_key IS NULL OR slot_key = ''"
        ))
        connection.execute(text(
            "UPDATE asset_assignments SET assignment_note = '' "
            "WHERE assignment_note IS NULL"
        ))

    if "observation_units" in inspector.get_table_names():
        observation_columns = {
            item["name"] for item in inspector.get_columns("observation_units")
        }
        if "assigned_by" not in observation_columns:
            connection.execute(text(
                "ALTER TABLE observation_units ADD COLUMN assigned_by INTEGER"
            ))

    if "analysis_results" in inspector.get_table_names():
        result_columns = {
            item["name"] for item in inspector.get_columns("analysis_results")
        }
        result_additions = {
            "experiment_record_id": "INTEGER",
            "observation_unit_ids": "JSON",
            "analysis_revision": "INTEGER",
        }
        for name, sql_type in result_additions.items():
            if name not in result_columns:
                connection.execute(text(
                    f"ALTER TABLE analysis_results ADD COLUMN {name} {sql_type}"
                ))
        connection.execute(text(
            "UPDATE analysis_results SET observation_unit_ids = '[]' "
            "WHERE observation_unit_ids IS NULL"
        ))
        connection.execute(text(
            "UPDATE analysis_results SET analysis_revision = 1 "
            "WHERE analysis_revision IS NULL"
        ))
