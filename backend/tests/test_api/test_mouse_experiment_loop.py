"""小鼠主数据到实验分析结果的闭环 API 验收。"""
from __future__ import annotations

import json
import uuid


def _project(client, headers, name: str):
    response = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": f"{name}-{uuid.uuid4().hex[:8]}"},
    )
    assert response.status_code == 201
    return response.json()


def _mouse(client, headers, project_id: int, label: str, **extra):
    response = client.post(
        f"/api/v1/mice?project_id={project_id}",
        headers=headers,
        json={"mouse_id": label, **extra},
    )
    assert response.status_code == 201
    return response.json()


def test_mouse_experiment_video_analysis_result_loop(client, auth_headers):
    project = _project(client, auth_headers, "闭环项目")
    mouse = _mouse(
        client,
        auth_headers,
        project["id"],
        "LOOP-001",
        sex="M",
        genotype="WT",
        cage_id="A-01",
    )

    duplicate = client.post(
        f"/api/v1/mice?project_id={project['id']}",
        headers=auth_headers,
        json={"mouse_id": "LOOP-001"},
    )
    assert duplicate.status_code == 409

    experiment_response = client.post(
        f"/api/v1/experiments?project_id={project['id']}",
        headers=auth_headers,
        json={
            "name": "LOOP-OF",
            "paradigm": "OF",
            "mouse_ids": [mouse["id"]],
        },
    )
    assert experiment_response.status_code == 201
    experiment = experiment_response.json()
    assert experiment["mouse_count"] == 1

    assigned = client.get(
        f"/api/v1/experiments/{experiment['id']}/mice",
        headers=auth_headers,
    ).json()
    assert [(item["id"], item["mouse_id"]) for item in assigned] == [
        (mouse["id"], "LOOP-001")
    ]

    paradigms = client.get(
        "/api/v1/workflows/paradigms", headers=auth_headers
    ).json()
    of_definition = next(item for item in paradigms if item["code"] == "OF")
    calibration = client.put(
        f"/api/v1/workflows/experiments/{experiment['id']}/calibrations/experiment",
        headers=auth_headers,
        json={"config": of_definition["default_calibration"]},
    )
    assert calibration.status_code == 200

    analyzed = client.post(
        f"/api/v1/workflows/experiments/{experiment['id']}/analyze",
        headers=auth_headers,
        json={
            "subject_label": "LOOP-001",
            "mouse_id": mouse["id"],
            "tracking_data": [
                {"X": 150 + index * 5 % 700, "Y": 150 + index * 7 % 700}
                for index in range(180)
            ],
        },
    )
    assert analyzed.status_code == 200
    assert analyzed.json()["mouse_id"] == mouse["id"]
    results = client.get(
        f"/api/v1/workflows/experiments/{experiment['id']}/results",
        headers=auth_headers,
    ).json()
    assert any(
        item.get("mouse_id") == mouse["id"]
        for item in results["analyses"]
    )

    linked_delete = client.delete(
        f"/api/v1/mice/{mouse['id']}", headers=auth_headers
    )
    assert linked_delete.status_code == 409


def test_mouse_edit_life_event_import_export_and_delete(client, auth_headers):
    project = _project(client, auth_headers, "鼠房维护")
    first = _mouse(client, auth_headers, project["id"], "ROOM-001", sex="F")
    second = _mouse(client, auth_headers, project["id"], "ROOM-002", sex="M")

    updated = client.patch(
        f"/api/v1/mice/{first['id']}",
        headers=auth_headers,
        json={"cage_id": "C-09", "wean_date": "2026-07-20"},
    )
    assert updated.status_code == 200
    assert updated.json()["cage_id"] == "C-09"

    batch_event = client.post(
        "/api/v1/mice/batch/life-events",
        headers=auth_headers,
        json={
            "mouse_ids": [first["id"], second["id"]],
            "event_date": "2026-07-25",
            "event_type": "换笼",
            "detail": "C-09",
        },
    )
    assert batch_event.status_code == 200
    assert batch_event.json()["count"] == 2

    imported = client.post(
        "/api/v1/mice/import",
        headers=auth_headers,
        json={
            "project_id": project["id"],
            "rows": [
                {"mouse_id": "ROOM-003", "sex": "F", "genotype": "HET"},
                {"mouse_id": "ROOM-004", "sex": "M", "genotype": "WT"},
            ],
        },
    )
    assert imported.status_code == 200
    assert len(imported.json()["created_ids"]) == 2

    exported = client.get(
        f"/api/v1/mice/export?project_id={project['id']}",
        headers=auth_headers,
    )
    assert exported.status_code == 200
    assert len(exported.json()["rows"]) == 4

    deleted = client.delete(
        f"/api/v1/mice/{second['id']}", headers=auth_headers
    )
    assert deleted.status_code == 204


def test_mouse_centric_experiment_records_crud_repeat_and_age(
    client, auth_headers
):
    project = _project(client, auth_headers, "纵向实验档案")
    mouse = _mouse(
        client,
        auth_headers,
        project["id"],
        "LONG-001",
        birth_date="2026-01-01",
        genotype="WT",
    )

    first = client.post(
        f"/api/v1/mice/{mouse['id']}/experiments",
        headers=auth_headers,
        json={
            "name": "LONG-OF-1",
            "paradigm": "OF",
            "performed_at": "2026-03-12T09:30:00",
            "notes": "第一次旷场",
        },
    )
    assert first.status_code == 201, first.text
    assert first.json()["repeat_number"] == 1
    assert first.json()["age_days"] == 70
    assert first.json()["age_weeks"] == 10.0

    second = client.post(
        f"/api/v1/mice/{mouse['id']}/experiments",
        headers=auth_headers,
        json={
            "name": "LONG-OF-2",
            "paradigm": "OF",
            "performed_at": "2026-03-19T09:30:00",
        },
    )
    assert second.status_code == 201, second.text
    assert second.json()["repeat_number"] == 2

    duplicate_repeat = client.patch(
        f"/api/v1/mice/{mouse['id']}/experiments/{second.json()['id']}",
        headers=auth_headers,
        json={"repeat_number": 1},
    )
    assert duplicate_repeat.status_code == 422

    updated = client.patch(
        f"/api/v1/mice/{mouse['id']}/experiments/{second.json()['id']}",
        headers=auth_headers,
        json={
            "performed_at": "2026-03-20T14:00:00",
            "experiment_name": "LONG-OF-2-复核",
            "notes": "第二次复测",
        },
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["age_days"] == 78
    assert updated.json()["experiment_name"] == "LONG-OF-2-复核"
    assert updated.json()["notes"] == "第二次复测"

    records = client.get(
        f"/api/v1/mice/{mouse['id']}/experiments",
        headers=auth_headers,
    )
    assert records.status_code == 200
    assert [item["repeat_number"] for item in records.json()] == [2, 1]
    project_records = client.get(
        f"/api/v1/experiments/records?project_id={project['id']}",
        headers=auth_headers,
    )
    assert project_records.status_code == 200, project_records.text
    assert [item["id"] for item in project_records.json()] == [
        second.json()["id"],
        first.json()["id"],
    ]

    mcp_tools = client.post(
        "/api/v1/agent/mcp",
        headers=auth_headers,
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
    ).json()["result"]["tools"]
    assert "behaviorapp.list_mouse_experiments" in {
        item["name"] for item in mcp_tools
    }
    mcp_records = client.post(
        "/api/v1/agent/mcp",
        headers=auth_headers,
        json={
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {
                "name": "behaviorapp.list_mouse_experiments",
                "arguments": {"mouse_id": mouse["id"]},
            },
        },
    ).json()
    payload = json.loads(
        mcp_records["result"]["content"][0]["text"]
    )
    assert [item["repeat_number"] for item in payload] == [2, 1]

    deleted = client.delete(
        f"/api/v1/mice/{mouse['id']}/experiments/{first.json()['id']}",
        headers=auth_headers,
    )
    assert deleted.status_code == 204
    remaining = client.get(
        f"/api/v1/mice/{mouse['id']}/experiments",
        headers=auth_headers,
    ).json()
    assert [item["id"] for item in remaining] == [second.json()["id"]]


def test_batch_experiment_creates_one_archive_record_per_mouse(
    client, auth_headers
):
    project = _project(client, auth_headers, "多鼠实验批次")
    first = _mouse(client, auth_headers, project["id"], "BATCH-001")
    second = _mouse(client, auth_headers, project["id"], "BATCH-002")

    experiment = client.post(
        f"/api/v1/experiments?project_id={project['id']}",
        headers=auth_headers,
        json={
            "name": "同批录像",
            "paradigm": "EPM",
            "performed_at": "2026-07-25T10:15:00",
            "mouse_ids": [first["id"], second["id"]],
        },
    )
    assert experiment.status_code == 201, experiment.text

    for mouse in (first, second):
        records = client.get(
            f"/api/v1/mice/{mouse['id']}/experiments",
            headers=auth_headers,
        ).json()
        assert len(records) == 1
        assert records[0]["experiment_id"] == experiment.json()["id"]
        assert records[0]["repeat_number"] == 1
        assert records[0]["performed_at"] == "2026-07-25T10:15:00"
