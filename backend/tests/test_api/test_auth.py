"""认证 API 测试"""
def test_register(client):
    import uuid
    resp = client.post("/api/v1/auth/register", json={
        "email": f"user_{uuid.uuid4().hex[:8]}@lab.org",
        "password": "test123",
        "display_name": "用户1",
        "organization_name": "实验室A",
    })
    assert resp.status_code == 200
    data = resp.json()
    assert "access_token" in data
    assert data["email"].startswith("user_")
    assert data["role"] == "owner"


def test_login(client, auth_headers):
    """先注册再登录 — 使用独立邮箱"""
    import uuid
    uid = uuid.uuid4().hex[:8]
    email = f"login_{uid}@lab.org"
    client.post("/api/v1/auth/register", json={
        "email": email,
        "password": "test123",
        "display_name": "登录测试",
        "organization_name": f"测试实验室_{uid}",
    })
    resp = client.post("/api/v1/auth/login", json={
        "email": email,
        "password": "test123",
    })
    assert resp.status_code == 200
    assert "access_token" in resp.json()


def test_login_invalid(client):
    resp = client.post("/api/v1/auth/login", json={
        "email": "nonexist@lab.org",
        "password": "wrong",
    })
    assert resp.status_code == 401


def test_health(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"
    assert resp.json()["version"] == "1.0.0"
    assert "folder_upload_v1" in resp.json()["capabilities"]
    assert "analysis_provenance_v1" in resp.json()["capabilities"]
