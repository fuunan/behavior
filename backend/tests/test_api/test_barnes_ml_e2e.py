"""Barnes auxiliary calibration Dataset -> Worker -> Artifact E2E."""
from __future__ import annotations

import math
import time

from sdk import BehaviorAppClient


def _holes():
    return [
        {
            "number": index + 1,
            "cx": 100 + math.cos(index / 20 * math.tau - math.pi / 2) * 70,
            "cy": 100 + math.sin(index / 20 * math.tau - math.pi / 2) * 70,
            "radius": 9,
        }
        for index in range(20)
    ]


def _calibration():
    return {
        "target_hole": 7,
        "holes": _holes(),
        "arena": {"cx": 100, "cy": 100, "radius": 80},
        "pixel2cm": 0.2,
        "max_duration_sec": 300,
        "canvas_size": {"width": 1280, "height": 960},
        "scale_line": {
            "x1": 100, "y1": 480, "x2": 1100, "y2": 480,
            "real_length_cm": 100, "unit": "cm",
        },
    }


def _wait_job(client, experiment_id: int, job_id: int) -> dict:
    for _ in range(80):
        response = client.get(
            f"/api/v1/barnes/experiments/{experiment_id}/ml/jobs/{job_id}"
        )
        assert response.status_code == 200, response.text
        payload = response.json()
        if payload["status"] in {"completed", "failed", "canceled"}:
            return payload
        time.sleep(0.05)
    raise AssertionError(f"ML job did not finish: {job_id}")


def test_barnes_ml_calibration_worker_and_artifact_flow(client, tmp_path):
    project = client.post("/api/v1/projects", json={"name": "Barnes ML"}).json()
    mouse = client.post(
        f"/api/v1/mice?project_id={project['id']}",
        json={"mouse_id": "ml-mouse-1", "genotype": "WT"},
    ).json()
    experiment = client.post(
        f"/api/v1/experiments?project_id={project['id']}",
        json={"name": "Barnes ML experiment", "paradigm": "BARNES", "mouse_ids": [mouse["id"]]},
    ).json()
    source = tmp_path / "technical-video.avi"
    source.write_bytes(b"not decoded by the explicit reference fixture")
    imported = client.post(
        f"/api/v1/barnes/experiments/{experiment['id']}/import/confirm",
        json={
            "project_id": project["id"],
            "materialize": False,
            "ingestion_strategy": "reference",
            "rows": [{
                "id": "technical-subunit-1",
                "source_path": str(source),
                "file_name": source.name,
                "mouse_label": "ml-mouse-1",
                "mouse_id": mouse["id"],
                "phase": "training",
                "day_index": 1,
                "trial_index": 1,
                "trial_in_day": 1,
                "recognition_status": "confirmed",
            }],
        },
    )
    assert imported.status_code == 200, imported.text
    readiness = client.get(
        f"/api/v1/workflows/experiments/{experiment['id']}/mice/{mouse['id']}/readiness"
    )
    assert readiness.status_code == 200, readiness.text
    unit_id = readiness.json()["observation_units"][0]["id"]

    capabilities = client.get("/api/v1/ml/capabilities")
    assert capabilities.status_code == 200
    assert "barnes.calibration.train" in capabilities.json()["task_types"]
    sdk = BehaviorAppClient("http://test", http_client=client)
    assert sdk.ml.capabilities()["formal_result_policy"] == "human_confirmation_required"
    mcp_tools = sdk.agent.mcp("tools/list")["result"]["tools"]
    assert any(tool["name"] == "behaviorapp.train_barnes_calibration" for tool in mcp_tools)
    contract = client.get(f"/api/v1/barnes/experiments/{experiment['id']}/ml/contract")
    assert contract.status_code == 200
    assert contract.json()["readiness_rule"] == "explicit_observation_unit_selection"

    dataset = client.post(
        f"/api/v1/barnes/experiments/{experiment['id']}/ml/datasets",
        json={
            "name": "explicit Barnes calibration dataset",
            "observation_unit_ids": [unit_id],
        },
    )
    assert dataset.status_code == 201, dataset.text
    dataset_id = dataset.json()["id"]
    suggested = client.post(
        f"/api/v1/barnes/experiments/{experiment['id']}/ml/datasets/{dataset_id}/suggestions",
        json={},
    )
    assert suggested.status_code == 200, suggested.text
    annotation_id = suggested.json()["annotations"][0]["id"]
    assert suggested.json()["annotations"][0]["status"] == "suggested"
    assert suggested.json()["annotations"][0]["suggestion"]["target_hole"] is None

    confirmed = client.post(
        f"/api/v1/barnes/experiments/{experiment['id']}/ml/annotations/{annotation_id}/confirm",
        json={"calibration": _calibration(), "note": "人工确认目标洞 7"},
    )
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["status"] == "confirmed"
    assert confirmed.json()["artifact_id"] is not None
    frozen = client.post(
        f"/api/v1/barnes/experiments/{experiment['id']}/ml/datasets/{dataset_id}/freeze"
    )
    assert frozen.status_code == 200

    train = client.post(
        f"/api/v1/barnes/experiments/{experiment['id']}/ml/models/train",
        json={"dataset_id": dataset_id, "version_label": "v-e2e"},
    )
    assert train.status_code == 202, train.text
    model_id = train.json()["model"]["id"]
    train_job = _wait_job(client, experiment["id"], train.json()["job"]["id"])
    assert train_job["status"] == "completed", train_job
    assert train_job["output_artifact_ids"]

    evaluate = client.post(
        f"/api/v1/barnes/experiments/{experiment['id']}/ml/models/{model_id}/evaluate",
        json={"model_version_id": model_id},
    )
    assert evaluate.status_code == 202, evaluate.text
    evaluate_job = _wait_job(client, experiment["id"], evaluate.json()["job"]["id"])
    assert evaluate_job["status"] == "completed", evaluate_job
    published = client.post(
        f"/api/v1/barnes/experiments/{experiment['id']}/ml/models/{model_id}/publish",
        json={"model_version_id": model_id, "approval_note": "E2E approved"},
    )
    assert published.status_code == 200, published.text
    assert published.json()["status"] == "published"

    inference = client.post(
        f"/api/v1/barnes/experiments/{experiment['id']}/ml/inference",
        json={"model_version_id": model_id, "observation_unit_id": unit_id},
    )
    assert inference.status_code == 202, inference.text
    inference_job = _wait_job(client, experiment["id"], inference.json()["job"]["id"])
    assert inference_job["status"] == "completed", inference_job
    run_id = inference.json()["inference"]["id"]
    run = client.get(
        f"/api/v1/barnes/experiments/{experiment['id']}/ml/inference/{run_id}"
    )
    assert run.status_code == 200, run.text
    assert run.json()["status"] == "completed"
    assert run.json()["output_artifact_id"] in inference_job["output_artifact_ids"]
    assert run.json()["result"]["formal"] is False
