import uuid


def _register(client, label: str):
    suffix = uuid.uuid4().hex[:8]
    response = client.post("/api/v1/auth/register", json={
        "email": f"{label}-{suffix}@lab.org",
        "password": "test123",
        "display_name": label,
        "organization_name": f"org-{label}-{suffix}",
    })
    assert response.status_code in (200, 201), response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_cross_organization_crud_and_batch_operations_are_isolated(client):
    owner_a = _register(client, "owner-a")
    owner_b = _register(client, "owner-b")

    project_a = client.post("/api/v1/projects", headers=owner_a, json={"name": "A"}).json()
    project_b = client.post("/api/v1/projects", headers=owner_b, json={"name": "B"}).json()
    mouse_a = client.post(
        f"/api/v1/mice?project_id={project_a['id']}", headers=owner_a,
        json={"mouse_id": "A-1"},
    ).json()
    mouse_b = client.post(
        f"/api/v1/mice?project_id={project_b['id']}", headers=owner_b,
        json={"mouse_id": "B-1"},
    ).json()
    experiment_b = client.post(
        f"/api/v1/experiments?project_id={project_b['id']}", headers=owner_b,
        json={"name": "B-exp", "paradigm": "OF", "mouse_ids": [mouse_b["id"]]},
    ).json()
    config_b = client.post(
        "/api/v1/pipeline-configs?name=B-config&paradigm=OF",
        headers=owner_b,
    ).json()

    assert client.get(f"/api/v1/mice/{mouse_b['id']}/experiments", headers=owner_a).status_code == 404
    assert client.patch(
        f"/api/v1/mice/{mouse_b['id']}", headers=owner_a,
        json={"status": "died"},
    ).status_code == 404
    batch = client.post(
        "/api/v1/mice/batch", headers=owner_a,
        json={"mouse_ids": [mouse_a["id"], mouse_b["id"]], "updates": {"status": "died"}},
    )
    assert batch.status_code == 200
    assert batch.json()["count"] == 1
    assert client.get(f"/api/v1/experiments/{experiment_b['id']}", headers=owner_a).status_code == 404
    assert client.delete(f"/api/v1/experiments/{experiment_b['id']}", headers=owner_a).status_code == 404
    assert client.get(f"/api/v1/pipeline-configs/{config_b['id']}", headers=owner_a).status_code == 404
    assert client.delete(f"/api/v1/pipeline-configs/{config_b['id']}", headers=owner_a).status_code == 404

    assert client.get(
        f"/api/v1/experiments?project_id={project_b['id']}", headers=owner_a
    ).json() == []
    assert client.get(
        "/api/v1/pipeline-configs?paradigm=OF", headers=owner_a
    ).json() == []
    assert client.get(f"/api/v1/mice/{mouse_b['id']}/experiments", headers=owner_b).status_code == 200
