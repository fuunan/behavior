"""R4.2-C shadow registration for immutable analysis outputs."""
from pathlib import Path
import json
import sqlite3
import uuid

import pytest


def _database():
    from backend.tests.conftest import TEST_DATABASE

    return sqlite3.connect(TEST_DATABASE)


def _setup_of(client, auth_headers):
    suffix = uuid.uuid4().hex[:8]
    project = client.post(
        "/api/v1/projects", headers=auth_headers,
        json={"name": f"analysis-shadow-{suffix}"},
    ).json()
    mouse = client.post(
        f"/api/v1/mice?project_id={project['id']}", headers=auth_headers,
        json={"mouse_id": f"AS-{suffix}", "sex": "M"},
    ).json()
    response = client.post(
        f"/api/v1/experiments?project_id={project['id']}",
        headers=auth_headers,
        json={
            "name": f"OF-{suffix}", "paradigm": "OF",
            "mouse_ids": [mouse["id"]],
        },
    )
    assert response.status_code == 201, response.text
    experiment = response.json()
    definition = next(
        item for item in client.get(
            "/api/v1/workflows/paradigms", headers=auth_headers
        ).json() if item["code"] == "OF"
    )
    calibrated = client.put(
        f"/api/v1/workflows/experiments/{experiment['id']}"
        "/calibrations/experiment",
        headers=auth_headers,
        json={"config": definition["default_calibration"]},
    )
    assert calibrated.status_code == 200, calibrated.text
    return project, mouse, experiment


def _analyze(client, auth_headers, mouse, experiment, offset=0):
    return client.post(
        f"/api/v1/workflows/experiments/{experiment['id']}/analyze",
        headers=auth_headers,
        json={
            "subject_label": mouse["mouse_id"],
            "mouse_id": mouse["id"],
            "tracking_data": [
                {"X": 150 + ((frame * 5 + offset) % 680),
                 "Y": 150 + ((frame * 7 + offset) % 680)}
                for frame in range(120)
            ],
            "params": {"fps": 30},
        },
    )


def _counts() -> tuple[int, int, int]:
    with _database() as connection:
        return tuple(connection.execute(
            f"SELECT COUNT(*) FROM {table}"
        ).fetchone()[0] for table in (
            "analysis_results", "artifacts", "artifact_bindings"
        ))


def test_analysis_shadows_tracking_and_indicator_with_explicit_bindings(
    client, auth_headers
):
    from backend.app.config import get_settings

    project, mouse, experiment = _setup_of(client, auth_headers)
    response = _analyze(client, auth_headers, mouse, experiment)
    assert response.status_code == 200, response.text
    analysis = response.json()
    with _database() as connection:
        result_id = connection.execute(
            "SELECT id FROM analysis_results WHERE experiment_id=? "
            "ORDER BY id DESC LIMIT 1", (experiment["id"],),
        ).fetchone()[0]
        rows = connection.execute(
            "SELECT a.id, a.artifact_type, a.storage_key, a.sha256, "
            "a.byte_size, a.project_id, a.experiment_id, "
            "a.experiment_record_id, a.provenance_json, "
            "b.analysis_result_id, b.observation_unit_id, b.relation_type "
            "FROM artifacts a JOIN artifact_bindings b ON b.artifact_id=a.id "
            "WHERE json_extract(a.provenance_json, '$.workflow_analysis_id')=?",
            (analysis["id"],),
        ).fetchall()

    artifact_types = {row[1] for row in rows}
    assert artifact_types == {"tracking_csv", "indicator_table"}
    artifact_ids = {row[0] for row in rows}
    assert len(artifact_ids) == 2
    assert all(row[2].startswith(f"analysis/{experiment['id']}/") for row in rows)
    assert all("workflow_manifest" not in row[2] for row in rows)
    assert all(len(row[3]) == 64 and row[4] > 0 for row in rows)
    assert all(
        row[5] == project["id"] and row[6] == experiment["id"] and row[7]
        for row in rows
    )
    assert any(row[9] == result_id and row[11] == "output_of" for row in rows)
    assert any(row[10] is not None and row[11] == "captures" for row in rows)
    root = Path(get_settings().file_storage_root)
    for artifact_id in artifact_ids:
        row = next(item for item in rows if item[0] == artifact_id)
        assert (root / Path(*row[2].split("/"))).is_file()
        provenance = json.loads(row[8])
        assert provenance["workflow_analysis_id"] == analysis["id"]
        assert ".work" not in json.dumps(provenance)
    legacy_paths = [Path(item) for item in analysis["tracking_artifacts"].values()]
    assert all(path.is_file() for path in legacy_paths)
    assert (
        root / "experiments" / str(experiment["id"])
        / "analyzed" / "indicator.csv"
    ).is_file()


def test_known_preprocess_binding_creates_analysis_lineage(
    client, auth_headers, monkeypatch
):
    from backend.app.models.experiment import ObservationUnit
    from backend.app.services.analysis_run_service import AnalysisRunCoordinator

    project, mouse, experiment = _setup_of(client, auth_headers)
    synthetic_output_id = 900_000_000 + int(experiment["id"])
    parent_uid = str(uuid.uuid4())
    with _database() as connection:
        cursor = connection.execute(
            "INSERT INTO artifacts (artifact_uid, artifact_type, status, "
            "schema_name, schema_version, storage_backend, external_uri, "
            "project_id, parameters_json, provenance_json) "
            "VALUES (?, 'preprocessed_video', 'ready', 'test', '1.0', "
            "'external', 'https://example.invalid/preprocessed', ?, '{}', '{}')",
            (parent_uid, project["id"]),
        )
        parent_id = cursor.lastrowid
        connection.execute(
            "INSERT INTO artifact_bindings "
            "(artifact_id, relation_type, preprocess_output_id) "
            "VALUES (?, 'output_of', ?)",
            (parent_id, synthetic_output_id),
        )
        connection.commit()

    original_run = AnalysisRunCoordinator.run_workflow_analysis

    async def attach_known_preprocess(self, *args, **kwargs):
        observation_ids = kwargs["observation_unit_ids"]
        for observation_id in observation_ids:
            observation = await self.db.get(ObservationUnit, observation_id)
            observation.preprocess_output_id = synthetic_output_id
        tracking_dir = self.store.ensure_dir(
            f"experiments/{experiment['id']}/tracking"
        )
        automatic_path = tracking_dir / "explicit-automatic-source.csv"
        automatic_path.write_text("X,Y\n1,1\n2,2\n", encoding="utf-8")
        (tracking_dir / "calibration_tracking_mask.png").write_bytes(b"mask")
        self._pending_automatic_tracking = [{
            "path": automatic_path,
            "artifact_key": "test",
            "observation_unit_id": int(observation_ids[0]),
            "generated": True,
        }]
        kwargs["params"] = {
            **kwargs["params"],
            "run_provenance": {"tracking_execution": "full_rerun"},
        }
        await self.db.flush()
        return await original_run(self, *args, **kwargs)

    monkeypatch.setattr(
        AnalysisRunCoordinator, "run_workflow_analysis", attach_known_preprocess
    )
    analyzed = _analyze(client, auth_headers, mouse, experiment)
    assert analyzed.status_code == 200, analyzed.text
    with _database() as connection:
        child_rows = connection.execute(
            "SELECT id, artifact_type FROM artifacts WHERE artifact_type IN "
            "('tracking_csv', 'automatic_tracking_csv', "
            "'calibration_mask_snapshot') "
            "AND json_extract(provenance_json, '$.workflow_analysis_id')=?",
            (analyzed.json()["id"],),
        ).fetchall()
        child_ids = [row[0] for row in child_rows]
        edges = connection.execute(
            "SELECT child_artifact_id, relation_type FROM artifact_lineage "
            "WHERE parent_artifact_id=?", (parent_id,),
        ).fetchall()
    assert child_ids
    assert {row[1] for row in child_rows} == {
        "tracking_csv", "automatic_tracking_csv", "calibration_mask_snapshot"
    }
    assert {row[0] for row in edges} >= set(child_ids)
    assert all(row[1] == "derived_from" for row in edges)


@pytest.mark.parametrize("failure", ["second_stage", "commit"])
def test_analysis_shadow_failure_restores_legacy_outputs_and_database(
    client, auth_headers, monkeypatch, failure
):
    from backend.app.config import get_settings
    from backend.app.services.artifact_registry_service import ArtifactRegistryService

    _project, mouse, experiment = _setup_of(client, auth_headers)
    root = Path(get_settings().file_storage_root)
    experiment_root = root / "experiments" / str(experiment["id"])
    manifest_path = experiment_root / "workflow_manifest.json"
    indicator_path = experiment_root / "analyzed" / "indicator.csv"
    manifest_before = manifest_path.read_bytes()
    indicator_before = indicator_path.read_bytes() if indicator_path.is_file() else None
    before = _counts()
    if failure == "second_stage":
        original = ArtifactRegistryService.stage_publication
        calls = 0

        async def fail_second(self, *args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise RuntimeError("analysis second stage failure")
            return await original(self, *args, **kwargs)

        monkeypatch.setattr(ArtifactRegistryService, "stage_publication", fail_second)
        message = "analysis second stage failure"
    else:
        async def fail_commit(self):
            raise RuntimeError("analysis registry commit failure")

        monkeypatch.setattr(ArtifactRegistryService, "commit", fail_commit)
        message = "analysis registry commit failure"

    with pytest.raises(RuntimeError, match=message):
        _analyze(client, auth_headers, mouse, experiment)
    assert _counts() == before
    assert manifest_path.read_bytes() == manifest_before
    if indicator_before is None:
        assert not indicator_path.exists()
    else:
        assert indicator_path.read_bytes() == indicator_before
    review_root = experiment_root / "tracking" / "review"
    assert not review_root.exists() or not list(review_root.glob("*.csv"))
    analysis_root = root / "analysis" / str(experiment["id"])
    assert not analysis_root.exists() or not list(analysis_root.rglob("*.*"))
