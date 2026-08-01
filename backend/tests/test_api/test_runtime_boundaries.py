"""Runtime and deployment-boundary smoke checks."""


def test_liveness_and_database_readiness_are_separate_endpoints(client):
    live = client.get("/health/live")
    ready = client.get("/health/ready")

    assert live.status_code == 200
    assert live.json()["status"] == "ok"
    assert ready.status_code == 200
    assert ready.json()["status"] == "ready"
    assert ready.json()["database"] == "ok"


def test_legacy_health_contract_exposes_runtime_role(client):
    response = client.get("/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service_role"]
    assert "capabilities" in payload
