"""统一 REST、SDK 与 MCP 能力使用同一范式契约。"""
from __future__ import annotations

import json
from pathlib import Path
import uuid

from sdk import BehaviorAppClient


def _project_and_experiment(client, auth_headers):
    suffix = uuid.uuid4().hex[:8]
    project_response = client.post(
        "/api/v1/projects",
        headers=auth_headers,
        json={"name": f"统一接口测试-{suffix}", "description": ""},
    )
    assert project_response.status_code == 201
    project = project_response.json()
    experiment_response = client.post(
        f"/api/v1/experiments?project_id={project['id']}",
        headers=auth_headers,
        json={"name": f"OF-{suffix}", "paradigm": "OF"},
    )
    assert experiment_response.status_code == 201
    return experiment_response.json()


def test_rest_sdk_and_mcp_discover_the_same_five_paradigms(client, auth_headers):
    experiment = _project_and_experiment(client, auth_headers)

    rest = client.get("/api/v1/workflows/paradigms", headers=auth_headers)
    assert rest.status_code == 200
    rest_codes = [item["code"] for item in rest.json()]
    assert rest_codes == ["OF", "NOR", "EPM", "3CT", "BARNES"]

    sdk = BehaviorAppClient(http_client=client, token=auth_headers["Authorization"].split(" ", 1)[1])
    assert [item["code"] for item in sdk.workflows.paradigms()] == rest_codes
    assert sdk.workflows.get(experiment["id"])["paradigm"] == "OF"
    of_definition = next(item for item in rest.json() if item["code"] == "OF")
    sdk.workflows.set_calibration(
        experiment["id"], "experiment", of_definition["default_calibration"]
    )
    analyzed = sdk.workflows.analyze(
        experiment["id"],
        "mouse-01",
        tracking_data=[
            {"X": 150 + index * 5 % 700, "Y": 150 + index * 7 % 700}
            for index in range(120)
        ],
        params={"fps": 30},
    )
    assert "center_time" in analyzed["indicators"]
    assert analyzed["tracking_qc"]["status"] == "warning"
    assert sdk.experiments.get(experiment["id"])["status"] == "completed"
    workflow_results = sdk.workflows.results(experiment["id"])
    assert {
        event["type"] for event in workflow_results["review_events"]
    } >= {"trajectory_quality", "tracking_jump"}
    assert not any(
        event["status"] == "pending"
        for event in workflow_results["review_events"]
    )
    first_results = sdk.workflows.results(experiment["id"])
    assert first_results["analyses"][-1]["review_status"] == "available"

    sdk.workflows.analyze(
        experiment["id"],
        "mouse-01",
        tracking_data=[
            {"X": 160 + index * 5 % 680, "Y": 160 + index * 7 % 680}
            for index in range(120)
        ],
        params={"fps": 30},
    )
    versioned_results = sdk.workflows.results(experiment["id"])
    assert versioned_results["analyses"][-2]["review_status"] == "superseded"
    assert versioned_results["analyses"][-1]["review_status"] == "available"

    tools = client.post(
        "/api/v1/agent/mcp",
        headers=auth_headers,
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
    ).json()["result"]["tools"]
    tool_names = {tool["name"] for tool in tools}
    assert {
        "behaviorapp.list_mice",
        "behaviorapp.set_experiment_mice",
        "behaviorapp.list_paradigms",
        "behaviorapp.get_workflow",
        "behaviorapp.set_calibration",
        "behaviorapp.analyze",
        "behaviorapp.resolve_review",
    }.issubset(tool_names)

    called = client.post(
        "/api/v1/agent/mcp",
        headers=auth_headers,
        json={
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {
                "name": "behaviorapp.get_workflow",
                "arguments": {"experiment_id": experiment["id"]},
            },
        },
    ).json()
    assert called["result"]["structuredContent"]["paradigm"] == "OF"


def test_analysis_is_persisted_immediately_and_rerun_refreshes_latest_result(
    client, auth_headers
):
    suffix = uuid.uuid4().hex[:8]
    project = client.post(
        "/api/v1/projects",
        headers=auth_headers,
        json={"name": f"nonblocking-{suffix}"},
    ).json()
    mouse = client.post(
        f"/api/v1/mice?project_id={project['id']}",
        headers=auth_headers,
        json={"mouse_id": f"NB-{suffix}", "sex": "M", "genotype": "WT"},
    ).json()
    experiment = client.post(
        f"/api/v1/experiments?project_id={project['id']}",
        headers=auth_headers,
        json={"name": "nonblocking-of", "paradigm": "OF", "mouse_ids": [mouse["id"]]},
    ).json()
    definition = client.get(
        "/api/v1/workflows/paradigms", headers=auth_headers
    ).json()[0]
    saved = client.put(
        f"/api/v1/workflows/experiments/{experiment['id']}/calibrations/experiment",
        headers=auth_headers,
        json={"config": definition["default_calibration"]},
    )
    assert saved.status_code == 200, saved.text

    def analyze(step: int):
        response = client.post(
            f"/api/v1/workflows/experiments/{experiment['id']}/analyze",
            headers=auth_headers,
            json={
                "subject_label": mouse["mouse_id"],
                "mouse_id": mouse["id"],
                "tracking_data": [
                    {"X": 200 + index * step, "Y": 220 + index * step}
                    for index in range(60)
                ],
                "params": {"fps": 30, "total_min": 1},
            },
        )
        assert response.status_code == 200, response.text
        return response.json()

    first = analyze(1)
    assert first["review_status"] == "available"
    first_dataset = client.post(
        "/api/v1/plotting/datasets",
        headers=auth_headers,
        json={"experiment_ids": [experiment["id"]]},
    )
    assert first_dataset.status_code == 200, first_dataset.text
    assert {row["analysis_revision"] for row in first_dataset.json()["rows"]} == {1}

    second = analyze(3)
    workflow = client.get(
        f"/api/v1/workflows/experiments/{experiment['id']}/results",
        headers=auth_headers,
    ).json()
    assert workflow["state"] == "completed"
    assert workflow["analyses"][-2]["review_status"] == "superseded"
    assert workflow["analyses"][-1]["id"] == second["id"]
    assert workflow["analyses"][-1]["review_status"] == "available"

    second_dataset = client.post(
        "/api/v1/plotting/datasets",
        headers=auth_headers,
        json={"experiment_ids": [experiment["id"]]},
    )
    assert second_dataset.status_code == 200, second_dataset.text
    payload = second_dataset.json()
    assert {row["analysis_revision"] for row in payload["rows"]} == {2}
    assert payload["source_analysis_ids"] != first_dataset.json()["source_analysis_ids"]


def test_results_fall_back_to_database_when_manifest_is_stale(
    client, auth_headers
):
    """A replaced disk projection must not hide formal analysis rows."""
    suffix = uuid.uuid4().hex[:8]
    project = client.post(
        "/api/v1/projects",
        headers=auth_headers,
        json={"name": f"manifest-recovery-{suffix}"},
    ).json()
    mouse = client.post(
        f"/api/v1/mice?project_id={project['id']}",
        headers=auth_headers,
        json={"mouse_id": f"REC-{suffix}", "sex": "M", "genotype": "WT"},
    ).json()
    experiment = client.post(
        f"/api/v1/experiments?project_id={project['id']}",
        headers=auth_headers,
        json={"name": "stale-manifest", "paradigm": "OF", "mouse_ids": [mouse["id"]]},
    ).json()
    definition = client.get(
        "/api/v1/workflows/paradigms", headers=auth_headers
    ).json()[0]
    calibration = client.put(
        f"/api/v1/workflows/experiments/{experiment['id']}/calibrations/experiment",
        headers=auth_headers,
        json={"config": definition["default_calibration"]},
    )
    assert calibration.status_code == 200, calibration.text
    analyzed = client.post(
        f"/api/v1/workflows/experiments/{experiment['id']}/analyze",
        headers=auth_headers,
        json={
            "subject_label": mouse["mouse_id"],
            "mouse_id": mouse["id"],
            "tracking_data": [
                {"X": 200 + index, "Y": 220 + index}
                for index in range(60)
            ],
            "params": {"fps": 30, "total_min": 1},
        },
    )
    assert analyzed.status_code == 200, analyzed.text

    from backend.app.config import get_settings

    manifest_path = (
        Path(get_settings().file_storage_root)
        / "experiments"
        / str(experiment["id"])
        / "workflow_manifest.json"
    )
    stale = json.loads(manifest_path.read_text(encoding="utf-8"))
    stale.update({"project_id": -999, "state": "created", "analyses": []})
    manifest_path.write_text(
        json.dumps(stale, ensure_ascii=False),
        encoding="utf-8",
    )

    results = client.get(
        f"/api/v1/workflows/experiments/{experiment['id']}/results",
        headers=auth_headers,
    )
    assert results.status_code == 200, results.text
    payload = results.json()
    assert payload["state"] == "completed"
    assert len(payload["analyses"]) == 1
    assert payload["analyses"][0]["mouse_id"] == mouse["id"]
    assert payload["analyses"][0]["legacy_database_only"] is False

    experiment_after = client.get(
        f"/api/v1/experiments/{experiment['id']}",
        headers=auth_headers,
    )
    assert experiment_after.status_code == 200
    assert experiment_after.json()["status"] == "completed"
