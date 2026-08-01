"""R4.2-B shadow registration for newly generated preprocessing files."""
from pathlib import Path
import json
import sqlite3
import uuid

import cv2
import numpy as np
import pytest


def _video(path: Path) -> None:
    writer = cv2.VideoWriter(
        str(path), cv2.VideoWriter_fourcc(*"MJPG"), 8.0, (48, 40)
    )
    assert writer.isOpened()
    for _ in range(8):
        writer.write(np.full((40, 48, 3), 180, dtype=np.uint8))
    writer.release()


def _artifact_rows() -> list[tuple]:
    from backend.tests.conftest import TEST_DATABASE

    with sqlite3.connect(TEST_DATABASE) as connection:
        return connection.execute(
            "SELECT a.artifact_type, a.storage_key, a.sha256, a.byte_size, "
            "b.preprocess_output_id, b.relation_type, a.project_id, "
            "a.parameters_json, a.provenance_json FROM artifacts a "
            "JOIN artifact_bindings b ON b.artifact_id = a.id "
            "WHERE b.preprocess_output_id IS NOT NULL"
        ).fetchall()


def _count(table: str) -> int:
    from backend.tests.conftest import TEST_DATABASE

    with sqlite3.connect(TEST_DATABASE) as connection:
        return connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def test_preprocess_materialization_shadows_video_mask_and_lineage(
    client, auth_headers, tmp_path
):
    suffix = uuid.uuid4().hex[:8]
    project = client.post(
        "/api/v1/projects", headers=auth_headers,
        json={"name": f"artifact-shadow-{suffix}"},
    ).json()
    source = tmp_path / "source.avi"
    _video(source)
    recording = client.post(
        "/api/v1/preprocessing/recordings/register", headers=auth_headers,
        json={"project_id": project["id"], "paths": [str(source)]},
    ).json()[0]
    recipe = client.post(
        "/api/v1/preprocessing/recipes", headers=auth_headers,
        json={
            "project_id": project["id"], "name": "mask", "materialize": True,
            "operations": [{"type": "activity_mask", "mask": {
                "shape": "circle", "coordinate_space": "normalized",
                "center": {"x": 0.5, "y": 0.5}, "radius": 0.3,
            }}],
        },
    ).json()
    result = client.post(
        "/api/v1/preprocessing/runs", headers=auth_headers,
        json={"recording_id": recording["id"], "recipe_id": recipe["id"]},
    )
    assert result.status_code == 200, result.text
    output = result.json()["outputs"][0]
    rows = [row for row in _artifact_rows() if row[4] == output["id"]]
    assert {row[0] for row in rows} == {"preprocessed_video", "activity_mask"}
    assert all(row[1].startswith(f"preprocessing/{recording['id']}/") for row in rows)
    assert all(len(row[2]) == 64 and row[3] > 0 for row in rows)
    assert all(row[5] == "output_of" and row[6] == project["id"] for row in rows)
    parameters = [json.loads(row[7]) for row in rows]
    provenance = [json.loads(row[8]) for row in rows]
    assert all("behaviorapp-preprocess-" not in json.dumps(item) for item in parameters)
    assert all("behaviorapp-preprocess-" not in json.dumps(item) for item in provenance)
    assert all(item["recording_id"] == recording["id"] for item in provenance)
    assert all(item["output_id"] == output["id"] for item in provenance)
    assert Path(output["file_path"]).is_file()
    assert Path(output["mask_path"]).is_file()
    assert not list(Path(output["file_path"]).parent.glob(".*.work.*"))

    from backend.tests.conftest import TEST_DATABASE

    with sqlite3.connect(TEST_DATABASE) as connection:
        lineage = connection.execute(
            "SELECT edge.relation_type FROM artifact_lineage edge "
            "JOIN artifacts parent ON parent.id = edge.parent_artifact_id "
            "JOIN artifacts child ON child.id = edge.child_artifact_id "
            "WHERE parent.artifact_type = 'preprocessed_video' "
            "AND child.artifact_type = 'activity_mask'"
        ).fetchall()
    assert ("mask_of",) in lineage


def test_virtual_output_only_shadows_its_independent_mask(
    client, auth_headers, tmp_path
):
    suffix = uuid.uuid4().hex[:8]
    project = client.post(
        "/api/v1/projects", headers=auth_headers,
        json={"name": f"artifact-virtual-{suffix}"},
    ).json()
    source = tmp_path / "source.avi"
    _video(source)
    recording = client.post(
        "/api/v1/preprocessing/recordings/register", headers=auth_headers,
        json={"project_id": project["id"], "paths": [str(source)]},
    ).json()[0]
    recipe = client.post(
        "/api/v1/preprocessing/recipes", headers=auth_headers,
        json={
            "project_id": project["id"], "name": "virtual-mask", "materialize": False,
            "operations": [{"type": "activity_mask", "mask": {
                "shape": "circle", "coordinate_space": "normalized",
                "center": {"x": 0.5, "y": 0.5}, "radius": 0.3,
            }}],
        },
    ).json()
    result = client.post(
        "/api/v1/preprocessing/runs", headers=auth_headers,
        json={"recording_id": recording["id"], "recipe_id": recipe["id"]},
    )
    assert result.status_code == 200, result.text
    output = result.json()["outputs"][0]
    rows = [row for row in _artifact_rows() if row[4] == output["id"]]
    assert [row[0] for row in rows] == ["activity_mask"]
    assert output["file_path"] == str(source.resolve())
    assert Path(output["mask_path"]).is_file()


def test_virtual_output_without_mask_does_not_create_an_artifact_uuid_dir(
    client, auth_headers, tmp_path
):
    from backend.app.config import get_settings

    suffix = uuid.uuid4().hex[:8]
    project = client.post(
        "/api/v1/projects", headers=auth_headers,
        json={"name": f"artifact-virtual-none-{suffix}"},
    ).json()
    source = tmp_path / "source.avi"
    _video(source)
    recording = client.post(
        "/api/v1/preprocessing/recordings/register", headers=auth_headers,
        json={"project_id": project["id"], "paths": [str(source)]},
    ).json()[0]
    recipe = client.post(
        "/api/v1/preprocessing/recipes", headers=auth_headers,
        json={
            "project_id": project["id"], "name": "virtual", "materialize": False,
            "operations": [{"type": "grid_split", "rows": 1, "cols": 1}],
        },
    ).json()
    result = client.post(
        "/api/v1/preprocessing/runs", headers=auth_headers,
        json={"recording_id": recording["id"], "recipe_id": recipe["id"]},
    )
    assert result.status_code == 200, result.text
    assert result.json()["outputs"][0]["is_virtual"] is True
    artifact_recording_dir = (
        Path(get_settings().file_storage_root) / "preprocessing" / str(recording["id"])
    )
    assert not artifact_recording_dir.exists()


def test_mask_registration_failure_compensates_video_and_output(
    client, auth_headers, tmp_path, monkeypatch
):
    from backend.app.config import get_settings
    from backend.app.services.artifact_registry_service import ArtifactRegistryService

    suffix = uuid.uuid4().hex[:8]
    project = client.post(
        "/api/v1/projects", headers=auth_headers,
        json={"name": f"artifact-failure-{suffix}"},
    ).json()
    source = tmp_path / "source.avi"
    _video(source)
    recording = client.post(
        "/api/v1/preprocessing/recordings/register", headers=auth_headers,
        json={"project_id": project["id"], "paths": [str(source)]},
    ).json()[0]
    recipe = client.post(
        "/api/v1/preprocessing/recipes", headers=auth_headers,
        json={
            "project_id": project["id"], "name": "broken-mask", "materialize": True,
            "operations": [{"type": "activity_mask", "mask": {
                "shape": "circle", "coordinate_space": "normalized",
                "center": {"x": 0.5, "y": 0.5}, "radius": 0.3,
            }}],
        },
    ).json()
    original_stage = ArtifactRegistryService.stage_publication

    async def fail_mask(self, *args, **kwargs):
        if kwargs["artifact_type"] == "activity_mask":
            raise RuntimeError("mask registry failure")
        return await original_stage(self, *args, **kwargs)

    monkeypatch.setattr(ArtifactRegistryService, "stage_publication", fail_mask)
    storage_root = Path(get_settings().file_storage_root)
    before_files = {path for path in storage_root.rglob("*") if path.is_file()}
    before_artifacts = _count("artifacts")
    before_outputs = _count("preprocess_outputs")
    with pytest.raises(RuntimeError, match="mask registry failure"):
        client.post(
            "/api/v1/preprocessing/runs", headers=auth_headers,
            json={"recording_id": recording["id"], "recipe_id": recipe["id"]},
        )
    after_files = {path for path in storage_root.rglob("*") if path.is_file()}
    assert after_files == before_files
    assert _count("artifacts") == before_artifacts
    assert _count("preprocess_outputs") == before_outputs
    recording_dir = storage_root / "preprocessing" / str(recording["id"])
    assert not recording_dir.exists() or not list(recording_dir.iterdir())


def test_registry_commit_failure_compensates_every_preprocess_publication(
    client, auth_headers, tmp_path, monkeypatch
):
    from backend.app.config import get_settings
    from backend.app.services.artifact_registry_service import ArtifactRegistryService

    suffix = uuid.uuid4().hex[:8]
    project = client.post(
        "/api/v1/projects", headers=auth_headers,
        json={"name": f"artifact-commit-failure-{suffix}"},
    ).json()
    source = tmp_path / "source.avi"
    _video(source)
    recording = client.post(
        "/api/v1/preprocessing/recordings/register", headers=auth_headers,
        json={"project_id": project["id"], "paths": [str(source)]},
    ).json()[0]
    recipe = client.post(
        "/api/v1/preprocessing/recipes", headers=auth_headers,
        json={
            "project_id": project["id"], "name": "commit-failure", "materialize": True,
            "operations": [{"type": "activity_mask", "mask": {
                "shape": "circle", "coordinate_space": "normalized",
                "center": {"x": 0.5, "y": 0.5}, "radius": 0.3,
            }}],
        },
    ).json()

    async def fail_commit(self):
        raise RuntimeError("registry commit failure")

    monkeypatch.setattr(ArtifactRegistryService, "commit", fail_commit)
    storage_root = Path(get_settings().file_storage_root)
    before_files = {path for path in storage_root.rglob("*") if path.is_file()}
    before_artifacts = _count("artifacts")
    before_outputs = _count("preprocess_outputs")
    with pytest.raises(RuntimeError, match="registry commit failure"):
        client.post(
            "/api/v1/preprocessing/runs", headers=auth_headers,
            json={"recording_id": recording["id"], "recipe_id": recipe["id"]},
        )
    assert {path for path in storage_root.rglob("*") if path.is_file()} == before_files
    assert _count("artifacts") == before_artifacts
    assert _count("preprocess_outputs") == before_outputs
    recording_dir = storage_root / "preprocessing" / str(recording["id"])
    assert not recording_dir.exists() or not list(recording_dir.iterdir())


def test_second_output_stage_failure_compensates_the_entire_run(
    client, auth_headers, tmp_path, monkeypatch
):
    from backend.app.config import get_settings
    from backend.app.services.artifact_registry_service import ArtifactRegistryService

    suffix = uuid.uuid4().hex[:8]
    project = client.post(
        "/api/v1/projects", headers=auth_headers,
        json={"name": f"artifact-second-stage-{suffix}"},
    ).json()
    source = tmp_path / "source.avi"
    _video(source)
    recording = client.post(
        "/api/v1/preprocessing/recordings/register", headers=auth_headers,
        json={"project_id": project["id"], "paths": [str(source)]},
    ).json()[0]
    recipe = client.post(
        "/api/v1/preprocessing/recipes", headers=auth_headers,
        json={
            "project_id": project["id"], "name": "second-stage", "materialize": True,
            "operations": [{"type": "grid_split", "rows": 1, "cols": 2}],
        },
    ).json()
    original_stage = ArtifactRegistryService.stage_publication
    calls = 0

    async def fail_second_stage(self, *args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise RuntimeError("second output stage failure")
        return await original_stage(self, *args, **kwargs)

    monkeypatch.setattr(ArtifactRegistryService, "stage_publication", fail_second_stage)
    storage_root = Path(get_settings().file_storage_root)
    before_files = {path for path in storage_root.rglob("*") if path.is_file()}
    before_artifacts = _count("artifacts")
    before_outputs = _count("preprocess_outputs")
    with pytest.raises(RuntimeError, match="second output stage failure"):
        client.post(
            "/api/v1/preprocessing/runs", headers=auth_headers,
            json={"recording_id": recording["id"], "recipe_id": recipe["id"]},
        )
    assert {path for path in storage_root.rglob("*") if path.is_file()} == before_files
    assert _count("artifacts") == before_artifacts
    assert _count("preprocess_outputs") == before_outputs
    recording_dir = storage_root / "preprocessing" / str(recording["id"])
    assert not recording_dir.exists() or not list(recording_dir.iterdir())
