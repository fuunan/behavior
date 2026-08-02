"""批量分析持久化计划的 API 验收。"""
import uuid


def test_analysis_batch_persists_jobs_and_updates_status(client, auth_headers):
    project = client.post(
        "/api/v1/projects",
        headers=auth_headers,
        json={"name": f"batch-{uuid.uuid4().hex[:8]}"},
    ).json()
    mouse = client.post(
        f"/api/v1/mice?project_id={project['id']}",
        headers=auth_headers,
        json={"mouse_id": "BATCH-001", "sex": "M", "genotype": "WT"},
    ).json()
    experiment = client.post(
        f"/api/v1/experiments?project_id={project['id']}",
        headers=auth_headers,
        json={"name": "batch-of", "paradigm": "OF", "mouse_ids": [mouse["id"]]},
    ).json()
    records = client.get(
        f"/api/v1/experiments/records?project_id={project['id']}",
        headers=auth_headers,
    ).json()
    record_id = next(
        item["id"] for item in records if item["experiment_id"] == experiment["id"]
    )

    capabilities = client.get(
        "/api/v1/analysis-batches/capabilities", headers=auth_headers
    )
    assert capabilities.status_code == 200
    assert "supported_backends" in capabilities.json()

    created = client.post(
        "/api/v1/analysis-batches",
        headers=auth_headers,
        json={
            "project_id": project["id"],
            "record_ids": [record_id],
            "requested_backend": "auto",
        },
    )
    assert created.status_code == 201, created.text
    batch = created.json()
    assert batch["status"] == "queued"
    assert len(batch["jobs"]) == 1

    job = batch["jobs"][0]
    updated = client.patch(
        f"/api/v1/analysis-batches/{batch['id']}/jobs/{job['id']}",
        headers=auth_headers,
        json={
            "status": "completed",
            "progress": 100,
            "current_stage": "completed",
            "actual_backend": "cpu_opencv",
        },
    )
    assert updated.status_code == 200
    persisted = client.get(
        f"/api/v1/analysis-batches/{batch['id']}",
        headers=auth_headers,
    ).json()
    assert persisted["status"] == "completed"
    assert persisted["jobs"][0]["status"] == "completed"
    started = client.post(
        f"/api/v1/analysis-batches/{batch['id']}/start",
        headers=auth_headers,
    )
    assert started.status_code == 200


def test_analysis_job_can_be_rediscovered_by_record_and_canceled(
    client, auth_headers
):
    project = client.post(
        "/api/v1/projects",
        headers=auth_headers,
        json={"name": f"background-{uuid.uuid4().hex[:8]}"},
    ).json()
    mouse = client.post(
        f"/api/v1/mice?project_id={project['id']}",
        headers=auth_headers,
        json={"mouse_id": "BACKGROUND-001", "genotype": "WT"},
    ).json()
    experiment = client.post(
        f"/api/v1/experiments?project_id={project['id']}",
        headers=auth_headers,
        json={
            "name": "background-of",
            "paradigm": "OF",
            "mouse_ids": [mouse["id"]],
        },
    ).json()
    record = next(
        item for item in client.get(
            f"/api/v1/experiments/records?project_id={project['id']}",
            headers=auth_headers,
        ).json()
        if item["experiment_id"] == experiment["id"]
    )
    batch = client.post(
        "/api/v1/analysis-batches",
        headers=auth_headers,
        json={
            "project_id": project["id"],
            "record_ids": [record["id"]],
            "settings_snapshot": {
                "source": "experiment-workspace",
                "tracking_params": {"difference_threshold": 42},
            },
        },
    ).json()
    active = client.get(
        "/api/v1/analysis-batches/active-job",
        headers=auth_headers,
        params={"experiment_record_id": record["id"]},
    )
    assert active.status_code == 200
    assert active.json()["job"]["id"] == batch["jobs"][0]["id"]

    persisting = client.patch(
        f"/api/v1/analysis-batches/{batch['id']}/jobs/{batch['jobs'][0]['id']}",
        headers=auth_headers,
        json={
            "status": "persisting",
            "progress": 96,
            "current_stage": "persisting",
        },
    )
    assert persisting.status_code == 200, persisting.text
    active_during_persist = client.get(
        "/api/v1/analysis-batches/active-job",
        headers=auth_headers,
        params={"experiment_record_id": record["id"]},
    )
    assert active_during_persist.status_code == 200
    assert active_during_persist.json()["job"]["status"] == "persisting"

    # Persistence is a protected finalization window. Put this synthetic job
    # back in the queued state before exercising the cancellation contract.
    reset = client.patch(
        f"/api/v1/analysis-batches/{batch['id']}/jobs/{batch['jobs'][0]['id']}",
        headers=auth_headers,
        json={"status": "queued", "progress": 0, "current_stage": "queued"},
    )
    assert reset.status_code == 200, reset.text

    canceled = client.post(
        f"/api/v1/analysis-batches/{batch['id']}/cancel",
        headers=auth_headers,
    )
    assert canceled.status_code == 200
    assert canceled.json()["status"] == "canceled"
    assert canceled.json()["jobs"][0]["status"] == "canceled"
    assert client.get(
        "/api/v1/analysis-batches/active-job",
        headers=auth_headers,
        params={"experiment_record_id": record["id"]},
    ).json()["job"] is None
