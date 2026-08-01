"""R4.2-C shadow registration for immutable plotting outputs."""
from pathlib import Path
import json
import sqlite3
import uuid

import pytest

from backend.tests.test_api.test_plotting_workflow import (
    _create_completed_of_experiment,
)


def _database():
    from backend.tests.conftest import TEST_DATABASE

    return sqlite3.connect(TEST_DATABASE)


def _create_plot(client, auth_headers):
    project, experiment = _create_completed_of_experiment(client, auth_headers)
    dataset_response = client.post(
        "/api/v1/plotting/datasets",
        headers=auth_headers,
        json={"experiment_ids": [experiment["id"]], "name": "artifact-shadow"},
    )
    assert dataset_response.status_code == 200, dataset_response.text
    dataset = dataset_response.json()
    plot_response = client.post(
        "/api/v1/plotting/projects",
        headers=auth_headers,
        json={"dataset_id": dataset["id"], "name": "artifact-shadow"},
    )
    assert plot_response.status_code == 200, plot_response.text
    return project, dataset, plot_response.json()


def _counts() -> tuple[int, int, int]:
    with _database() as connection:
        return tuple(connection.execute(
            f"SELECT COUNT(*) FROM {table}"
        ).fetchone()[0] for table in (
            "figure_artifacts", "artifacts", "artifact_bindings"
        ))


def test_plot_render_shadows_all_four_files_with_binding_and_lineage(
    client, auth_headers
):
    project, dataset, plot = _create_plot(client, auth_headers)
    parent_uid = str(uuid.uuid4())
    source_analysis_id = int(dataset["source_analysis_ids"][0])
    with _database() as connection:
        cursor = connection.execute(
            "INSERT INTO artifacts (artifact_uid, artifact_type, status, "
            "schema_name, schema_version, storage_backend, external_uri, "
            "project_id, parameters_json, provenance_json) "
            "VALUES (?, 'analysis_parent', 'ready', 'test', '1.0', "
            "'external', 'https://example.invalid/source', ?, '{}', '{}')",
            (parent_uid, project["id"]),
        )
        parent_id = cursor.lastrowid
        connection.execute(
            "INSERT INTO artifact_bindings "
            "(artifact_id, relation_type, analysis_result_id) "
            "VALUES (?, 'output_of', ?)",
            (parent_id, source_analysis_id),
        )
        connection.commit()

    rendered = client.post(
        f"/api/v1/plotting/projects/{plot['id']}/render",
        headers=auth_headers,
        json={"format": "png", "dpi": 100},
    )
    assert rendered.status_code == 200, rendered.text
    payload = rendered.json()
    legacy = {item["artifact_type"]: item for item in payload["artifacts"]}
    assert set(legacy) == {"figure", "data", "recipe", "statistics"}

    legacy_ids = [item["id"] for item in legacy.values()]
    placeholders = ",".join("?" for _ in legacy_ids)
    with _database() as connection:
        rows = connection.execute(
            "SELECT a.id, a.artifact_type, a.storage_key, a.sha256, "
            "a.byte_size, a.project_id, a.provenance_json, "
            "b.figure_artifact_id, b.relation_type, f.file_path "
            "FROM artifacts a JOIN artifact_bindings b ON b.artifact_id=a.id "
            "JOIN figure_artifacts f ON f.id=b.figure_artifact_id "
            f"WHERE b.figure_artifact_id IN ({placeholders})",
            legacy_ids,
        ).fetchall()
        child_ids = [row[0] for row in rows]
        edges = connection.execute(
            "SELECT parent_artifact_id, child_artifact_id, relation_type "
            "FROM artifact_lineage WHERE parent_artifact_id=?",
            (parent_id,),
        ).fetchall()

    assert {row[1] for row in rows} == {
        "plot_figure", "plot_data", "plot_recipe", "plot_statistics"
    }
    assert all(row[2].startswith(f"plots/{plot['id']}/") for row in rows)
    assert all(len(row[3]) == 64 and row[4] > 0 for row in rows)
    assert all(row[5] == project["id"] and row[8] == "shadow_of" for row in rows)
    assert {edge[1] for edge in edges} == set(child_ids)
    assert all(edge[2] == "derived_from" for edge in edges)
    for row in rows:
        provenance = json.loads(row[6])
        assert provenance["dataset_id"] == dataset["id"]
        assert provenance["plot_project_id"] == plot["id"]
        assert ".work" not in json.dumps(provenance)
        path = Path(row[9])
        assert path.is_file()
        assert not list(path.parent.glob(".*.work.*"))


@pytest.mark.parametrize("failure", ["second_stage", "commit"])
def test_plot_shadow_failure_compensates_files_and_rows(
    client, auth_headers, monkeypatch, failure
):
    from backend.app.config import get_settings
    from backend.app.services.artifact_registry_service import ArtifactRegistryService

    _project, _dataset, plot = _create_plot(client, auth_headers)
    before = _counts()
    plot_dir = Path(get_settings().file_storage_root) / "plots" / str(plot["id"])
    before_files = {item for item in plot_dir.rglob("*") if item.is_file()}
    if failure == "second_stage":
        original = ArtifactRegistryService.stage_publication
        calls = 0

        async def fail_second(self, *args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise RuntimeError("plot second stage failure")
            return await original(self, *args, **kwargs)

        monkeypatch.setattr(ArtifactRegistryService, "stage_publication", fail_second)
        message = "plot second stage failure"
    else:
        async def fail_commit(self):
            raise RuntimeError("plot registry commit failure")

        monkeypatch.setattr(ArtifactRegistryService, "commit", fail_commit)
        message = "plot registry commit failure"

    with pytest.raises(RuntimeError, match=message):
        client.post(
            f"/api/v1/plotting/projects/{plot['id']}/render",
            headers=auth_headers,
            json={"format": "png", "dpi": 80},
        )
    assert _counts() == before
    assert {item for item in plot_dir.rglob("*") if item.is_file()} == before_files
    assert not list(plot_dir.rglob(".*.work.*"))


def test_dataset_delete_invalidates_shadow_artifacts_and_removes_bindings(
    client, auth_headers
):
    _project, dataset, plot = _create_plot(client, auth_headers)
    rendered = client.post(
        f"/api/v1/plotting/projects/{plot['id']}/render",
        headers=auth_headers,
        json={"format": "png", "dpi": 80},
    )
    assert rendered.status_code == 200, rendered.text
    legacy_ids = [item["id"] for item in rendered.json()["artifacts"]]
    placeholders = ",".join("?" for _ in legacy_ids)
    with _database() as connection:
        paths = [Path(row[0]) for row in connection.execute(
            "SELECT file_path FROM figure_artifacts "
            f"WHERE id IN ({placeholders})",
            legacy_ids,
        ).fetchall()]
        shadow_ids = [row[0] for row in connection.execute(
            "SELECT artifact_id FROM artifact_bindings "
            f"WHERE figure_artifact_id IN ({placeholders})",
            legacy_ids,
        ).fetchall()]

    deleted = client.delete(
        f"/api/v1/plotting/datasets/{dataset['id']}", headers=auth_headers
    )
    assert deleted.status_code == 200, deleted.text
    shadow_placeholders = ",".join("?" for _ in shadow_ids)
    with _database() as connection:
        states = connection.execute(
            "SELECT status, invalidated_at, invalidation_reason FROM artifacts "
            f"WHERE id IN ({shadow_placeholders})",
            shadow_ids,
        ).fetchall()
        bindings = connection.execute(
            "SELECT COUNT(*) FROM artifact_bindings "
            f"WHERE artifact_id IN ({shadow_placeholders})",
            shadow_ids,
        ).fetchone()[0]
    assert len(states) == 4
    assert all(row[0] == "invalidated" and row[1] for row in states)
    assert all(row[2] == "figure_artifact_deleted_with_dataset" for row in states)
    assert bindings == 0
    assert all(not path.exists() for path in paths)
