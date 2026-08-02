"""Persistent worker lease protocol acceptance tests."""

import asyncio
from datetime import datetime, timedelta, timezone
import time
import threading
import uuid


def _create_job(client, auth_headers):
    project = client.post(
        "/api/v1/projects",
        headers=auth_headers,
        json={"name": f"lease-{uuid.uuid4().hex[:8]}"},
    ).json()
    mouse = client.post(
        f"/api/v1/mice?project_id={project['id']}",
        headers=auth_headers,
        json={"mouse_id": f"LEASE-{uuid.uuid4().hex[:6]}", "genotype": "WT"},
    ).json()
    experiment = client.post(
        f"/api/v1/experiments?project_id={project['id']}",
        headers=auth_headers,
        json={"name": "lease-experiment", "paradigm": "OF", "mouse_ids": [mouse["id"]]},
    ).json()
    record = next(
        item
        for item in client.get(
            f"/api/v1/experiments/records?project_id={project['id']}",
            headers=auth_headers,
        ).json()
        if item["experiment_id"] == experiment["id"]
    )
    batch = client.post(
        "/api/v1/analysis-batches",
        headers=auth_headers,
        json={"project_id": project["id"], "record_ids": [record["id"]]},
    ).json()
    return batch["id"], batch["jobs"][0]["id"]


async def _expire_attempt(job_id: int, attempt_id: int) -> None:
    from backend.app.models.analysis_batch import AnalysisJob, AnalysisJobAttempt
    from backend.app.models.base import async_session

    expired_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(seconds=1)
    async with async_session() as db:
        job = await db.get(AnalysisJob, job_id)
        attempt = await db.get(AnalysisJobAttempt, attempt_id)
        assert job is not None
        assert attempt is not None
        job.lease_expires_at = expired_at
        attempt.lease_expires_at = expired_at
        await db.commit()


def test_worker_lease_lifecycle_and_stale_attempt_rejected(client, auth_headers):
    batch_id, job_id = _create_job(client, auth_headers)
    claim = client.post(
        f"/api/v1/analysis-batches/jobs/{job_id}/claim",
        headers=auth_headers,
        json={"worker_id": "worker-a"},
    )
    assert claim.status_code == 200, claim.text
    lease = claim.json()
    assert lease["attempt_number"] == 1
    assert lease["lease_token"]

    legacy_update = client.patch(
        f"/api/v1/analysis-batches/{batch_id}/jobs/{job_id}",
        headers=auth_headers,
        json={"status": "completed", "progress": 100, "current_stage": "completed"},
    )
    assert legacy_update.status_code == 409

    heartbeat = client.post(
        f"/api/v1/analysis-batches/jobs/{job_id}/heartbeat",
        headers=auth_headers,
        json={
            "attempt_id": lease["attempt_id"],
            "lease_token": lease["lease_token"],
        },
    )
    assert heartbeat.status_code == 200
    progress = client.post(
        f"/api/v1/analysis-batches/jobs/{job_id}/progress",
        headers=auth_headers,
        json={
            "attempt_id": lease["attempt_id"],
            "lease_token": lease["lease_token"],
            "progress": 45,
            "current_stage": "tracking",
            "checkpoint": {"frame": 120},
        },
    )
    assert progress.status_code == 200

    invalid_output = client.post(
        f"/api/v1/analysis-batches/jobs/{job_id}/complete",
        headers=auth_headers,
        json={
            "attempt_id": lease["attempt_id"],
            "lease_token": lease["lease_token"],
            "output_artifact_ids": [999999999],
        },
    )
    assert invalid_output.status_code == 409
    assert invalid_output.json()["detail"]["code"] == "OUTPUT_ARTIFACT_INVALID"

    complete = client.post(
        f"/api/v1/analysis-batches/jobs/{job_id}/complete",
        headers=auth_headers,
        json={
            "attempt_id": lease["attempt_id"],
            "lease_token": lease["lease_token"],
        },
    )
    assert complete.status_code == 200
    assert complete.json()["status"] == "completed"

    stale_heartbeat = client.post(
        f"/api/v1/analysis-batches/jobs/{job_id}/heartbeat",
        headers=auth_headers,
        json={
            "attempt_id": lease["attempt_id"],
            "lease_token": lease["lease_token"],
        },
    )
    assert stale_heartbeat.status_code == 409


def test_expired_attempt_is_recovered_and_cannot_overwrite_new_success(
    client, auth_headers
):
    _, job_id = _create_job(client, auth_headers)
    first = client.post(
        f"/api/v1/analysis-batches/jobs/{job_id}/claim",
        headers=auth_headers,
        json={"worker_id": "worker-a"},
    ).json()
    asyncio.run(_expire_attempt(job_id, first["attempt_id"]))

    recovered = client.post(
        "/api/v1/analysis-batches/recover-expired",
        headers=auth_headers,
    )
    assert recovered.status_code == 200
    assert job_id in [item["id"] for item in recovered.json()["recovered"]]

    second = client.post(
        f"/api/v1/analysis-batches/jobs/{job_id}/claim",
        headers=auth_headers,
        json={"worker_id": "worker-b"},
    )
    assert second.status_code == 200, second.text
    second_lease = second.json()
    assert second_lease["attempt_number"] == 2

    stale_complete = client.post(
        f"/api/v1/analysis-batches/jobs/{job_id}/complete",
        headers=auth_headers,
        json={
            "attempt_id": first["attempt_id"],
            "lease_token": first["lease_token"],
        },
    )
    assert stale_complete.status_code == 409

    done = client.post(
        f"/api/v1/analysis-batches/jobs/{job_id}/complete",
        headers=auth_headers,
        json={
            "attempt_id": second_lease["attempt_id"],
            "lease_token": second_lease["lease_token"],
        },
    )
    assert done.status_code == 200
    assert done.json()["status"] == "completed"


def test_cancel_request_is_acknowledged_by_worker(client, auth_headers):
    _, job_id = _create_job(client, auth_headers)
    lease = client.post(
        f"/api/v1/analysis-batches/jobs/{job_id}/claim",
        headers=auth_headers,
        json={"worker_id": "worker-c"},
    ).json()
    request = client.post(
        f"/api/v1/analysis-batches/jobs/{job_id}/cancel-request",
        headers=auth_headers,
    )
    assert request.status_code == 200
    assert request.json()["cancel_requested"] is True

    canceled = client.post(
        f"/api/v1/analysis-batches/jobs/{job_id}/cancel",
        headers=auth_headers,
        json={
            "attempt_id": lease["attempt_id"],
            "lease_token": lease["lease_token"],
        },
    )
    assert canceled.status_code == 200
    assert canceled.json()["status"] == "canceled"


def test_standalone_dispatch_runs_outside_api_event_loop(monkeypatch):
    import backend.app.api.v1.analysis_batches as batches

    started = threading.Event()
    finished = threading.Event()

    async def fake_run(batch_id):
        assert batch_id == 42
        started.set()
        await asyncio.sleep(0.05)
        finished.set()

    monkeypatch.setattr(batches, "_run_batch", fake_run)
    begin = time.perf_counter()
    batches._start_batch(42)
    elapsed = time.perf_counter() - begin
    assert elapsed < 0.05
    assert started.wait(1)
    assert finished.wait(1)
    with batches._RUNNING_BATCHES_LOCK:
        worker = batches._RUNNING_BATCHES.get(42)
    assert worker is not None
    worker.join(1)
    with batches._RUNNING_BATCHES_LOCK:
        assert 42 not in batches._RUNNING_BATCHES
