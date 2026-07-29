"""小鼠 API 测试"""
def test_create_mouse(client, auth_headers):
    # 先创建项目
    proj = client.post("/api/v1/projects", json={"name": "鼠测试"}, headers=auth_headers).json()
    resp = client.post(f"/api/v1/mice?project_id={proj['id']}", json={
        "mouse_id": "001", "genotype": "WT", "sex": "M", "strain_name": "C57BL/6",
    }, headers=auth_headers)
    assert resp.status_code == 201
    assert resp.json()["mouse_id"] == "001"
    assert resp.json()["genotype"] == "WT"


def test_list_mice(client, auth_headers):
    proj = client.post("/api/v1/projects", json={"name": "鼠列表测试"}, headers=auth_headers).json()
    client.post(f"/api/v1/mice?project_id={proj['id']}", json={
        "mouse_id": "A1", "genotype": "KO", "sex": "M",
    }, headers=auth_headers)
    client.post(f"/api/v1/mice?project_id={proj['id']}", json={
        "mouse_id": "A2", "genotype": "WT", "sex": "F",
    }, headers=auth_headers)

    # 全部
    resp = client.get(f"/api/v1/mice?project_id={proj['id']}", headers=auth_headers)
    assert len(resp.json()) == 2

    # 按基因型筛选
    resp = client.get(f"/api/v1/mice?project_id={proj['id']}&genotype=KO", headers=auth_headers)
    assert len(resp.json()) == 1
    assert resp.json()[0]["genotype"] == "KO"


def test_batch_update(client, auth_headers):
    proj = client.post("/api/v1/projects", json={"name": "批量测试"}, headers=auth_headers).json()
    m1 = client.post(f"/api/v1/mice?project_id={proj['id']}", json={"mouse_id": "B1"}, headers=auth_headers).json()
    m2 = client.post(f"/api/v1/mice?project_id={proj['id']}", json={"mouse_id": "B2"}, headers=auth_headers).json()

    resp = client.post("/api/v1/mice/batch", json={
        "mouse_ids": [m1["id"], m2["id"]],
        "updates": {"cage_id": "Cage-X", "status": "sacrificed"},
    }, headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["count"] == 2


def test_add_life_event(client, auth_headers):
    proj = client.post("/api/v1/projects", json={"name": "事件测试"}, headers=auth_headers).json()
    mouse = client.post(f"/api/v1/mice?project_id={proj['id']}", json={"mouse_id": "E1"}, headers=auth_headers).json()
    resp = client.post(f"/api/v1/mice/{mouse['id']}/life-events", json={
        "event_date": "2026-07-01", "event_type": "出生", "detail": "正常分娩",
    }, headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["event_type"] == "出生"
