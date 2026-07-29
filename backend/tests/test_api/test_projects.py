"""项目 API 测试"""
def test_create_project(client, auth_headers):
    resp = client.post("/api/v1/projects", json={
        "name": "旷场实验",
        "description": "测试项目",
    }, headers=auth_headers)
    assert resp.status_code == 201
    data = resp.json()
    assert data["name"] == "旷场实验"
    assert data["mouse_count"] == 0


def test_list_projects(client, auth_headers):
    # 先创建
    client.post("/api/v1/projects", json={"name": "P1"}, headers=auth_headers)
    client.post("/api/v1/projects", json={"name": "P2"}, headers=auth_headers)
    resp = client.get("/api/v1/projects", headers=auth_headers)
    assert resp.status_code == 200
    assert len(resp.json()) >= 2


def test_delete_project(client, auth_headers):
    resp = client.post("/api/v1/projects", json={"name": "待删除"}, headers=auth_headers)
    pid = resp.json()["id"]
    resp2 = client.delete(f"/api/v1/projects/{pid}", headers=auth_headers)
    assert resp2.status_code == 204
