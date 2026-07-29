"""pytest 全局夹具"""
from pathlib import Path
import pytest
import os

TEST_RUNTIME = Path(__file__).resolve().parents[2] / "data" / "test"
TEST_RUNTIME.mkdir(parents=True, exist_ok=True)
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{TEST_RUNTIME / 'test_behavapp.db'}"
os.environ["RAW_LIBRARY_ROOT"] = str(TEST_RUNTIME / "raw")


@pytest.fixture
def client():
    """同步 HTTP 测试客户端"""
    from backend.app.main import app
    from fastapi.testclient import TestClient
    with TestClient(app, base_url="http://test") as tc:
        yield tc


@pytest.fixture
def auth_headers(client):
    """注册新用户并返回认证头"""
    import uuid
    uid = uuid.uuid4().hex[:8]
    email = f"test_{uid}@lab.org"
    resp = client.post("/api/v1/auth/register", json={
        "email": email,
        "password": "test123",
        "display_name": "测试用户",
        "organization_name": f"测试实验室_{uid}",
    })
    assert resp.status_code in (200, 201)
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
