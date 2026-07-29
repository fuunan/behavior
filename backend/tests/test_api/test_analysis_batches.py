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
