from pathlib import Path
import uuid

import cv2
import numpy as np


def _video(path: Path) -> None:
    writer = cv2.VideoWriter(
        str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10.0, (64, 48)
    )
    assert writer.isOpened()
    for index in range(8):
        frame = np.zeros((48, 64, 3), dtype=np.uint8)
        cv2.circle(frame, (10 + index, 24), 4, (255, 255, 255), -1)
        writer.write(frame)
    writer.release()


def _project_mouse_experiment(client, headers):
    suffix = uuid.uuid4().hex[:8]
    project = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": f"Raw素材库-{suffix}"},
    ).json()
    mouse = client.post(
        f"/api/v1/mice?project_id={project['id']}",
        headers=headers,
        json={"mouse_id": f"RAW-{suffix}", "genotype": "WT"},
    ).json()
    experiment = client.post(
        f"/api/v1/experiments?project_id={project['id']}",
        headers=headers,
        json={
            "name": f"Raw溯源-{suffix}",
            "paradigm": "OF",
            "mouse_ids": [mouse["id"]],
        },
    ).json()
    return project, mouse, experiment


def _upload(client, headers, source: Path):
    response = client.post(
        "/api/v1/preprocessing/recordings/upload-folder",
        headers=headers,
        data={"relative_paths": ["采集A/camera.avi"]},
        files=[(
            "files",
            ("camera.avi", source.read_bytes(), "video/x-msvideo"),
        )],
    )
    assert response.status_code == 200, response.text
    return response.json()[0]


def test_raw_library_crud_uses_project_relative_storage(
    client, auth_headers, tmp_path
):
    source = tmp_path / "source.avi"
    _video(source)
    recording = _upload(client, auth_headers, source)

    assert recording["storage_key"].startswith("originals/")
    assert Path(recording["original_path"]).is_file()
    info = client.get(
        "/api/v1/preprocessing/recordings/library-info",
        headers=auth_headers,
    ).json()
    assert Path(recording["original_path"]).is_relative_to(Path(info["root"]))

    updated = client.patch(
        f"/api/v1/preprocessing/recordings/{recording['id']}",
        headers=auth_headers,
        json={
            "display_name": "三箱采集相机A",
            "notes": "四鼠同录",
            "tags": ["三箱", "批次A", "三箱"],
        },
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["display_name"] == "三箱采集相机A"
    assert updated.json()["tags"] == ["三箱", "批次A"]

    lineage = client.get(
        f"/api/v1/preprocessing/recordings/{recording['id']}/lineage",
        headers=auth_headers,
    ).json()
    assert lineage["output_count"] == 0
    deleted = client.delete(
        f"/api/v1/preprocessing/recordings/{recording['id']}",
        headers=auth_headers,
    )
    assert deleted.status_code == 200, deleted.text
    assert deleted.json()["status"] == "deleted"
    assert deleted.json()["storage_key"].startswith("trash/")


def test_confirmed_acquisition_generates_assignment_and_protects_raw(
    client, auth_headers, tmp_path
):
    project, mouse, experiment = _project_mouse_experiment(
        client, auth_headers
    )
    source = tmp_path / "source.avi"
    _video(source)
    recording = _upload(client, auth_headers, source)
    recipe = client.post(
        "/api/v1/preprocessing/recipes",
        headers=auth_headers,
        json={
            "name": "完整画面",
            "materialize": False,
            "operations": [{
                "type": "grid_split",
                "rows": 1,
                "cols": 1,
            }],
        },
    ).json()
    output = client.post(
        "/api/v1/preprocessing/runs",
        headers=auth_headers,
        json={"recording_id": recording["id"], "recipe_id": recipe["id"]},
    ).json()["outputs"][0]
    identity = output["transformation"]["identity"]

    acquisition_response = client.post(
        "/api/v1/preprocessing/acquisitions",
        headers=auth_headers,
        json={
            "project_id": project["id"],
            "name": "已确认旷场采集",
            "paradigm": "OF",
            "recording_ids": [recording["id"]],
            "assignment_rules": [{
                "match": {
                    "recording_id": recording["id"],
                    "time_code": identity["time_code"],
                    "spatial_code": identity["spatial_code"],
                },
                "target": {
                    "experiment_id": experiment["id"],
                    "mouse_id": mouse["id"],
                    "slot_key": "test",
                    "role": "focal",
                },
            }],
        },
    )
    assert acquisition_response.status_code == 200, acquisition_response.text
    acquisition = acquisition_response.json()
    drafts = client.get(
        f"/api/v1/preprocessing/acquisitions/{acquisition['id']}/assignment-drafts",
        headers=auth_headers,
    ).json()
    assert drafts[0]["status"] == "ready"

    confirmed = client.post(
        f"/api/v1/preprocessing/acquisitions/{acquisition['id']}/assignment-drafts/confirm",
        headers=auth_headers,
        json={"output_ids": [output["id"]]},
    )
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()[0]["slot_key"] == "test"

    lineage = client.get(
        f"/api/v1/preprocessing/recordings/{recording['id']}/lineage",
        headers=auth_headers,
    ).json()
    assert lineage["assignment_count"] == 1
    assignment = lineage["outputs"][0]["assignments"][0]
    assert assignment["mouse_label"] == mouse["mouse_id"]
    assert assignment["experiment_name"] == experiment["name"]

    protected = client.delete(
        f"/api/v1/preprocessing/recordings/{recording['id']}",
        headers=auth_headers,
    )
    assert protected.status_code == 409
    assert "不能删除" in protected.json()["detail"]
