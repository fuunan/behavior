"""pytest 全局夹具"""
from pathlib import Path
import pytest
import os
import tempfile
import asyncio

TEST_RUNTIME = Path(__file__).resolve().parents[2] / "data" / "test"
TEST_RUNTIME.mkdir(parents=True, exist_ok=True)
TEST_DATABASE_RUNTIME = tempfile.TemporaryDirectory(
    prefix="behaviorapp-backend-tests-"
)
TEST_RUNTIME_ROOT = Path(TEST_DATABASE_RUNTIME.name)
TEST_DATABASE = TEST_RUNTIME_ROOT / "test_behaviorapp.db"
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{TEST_DATABASE.as_posix()}"
os.environ["RAW_LIBRARY_ROOT"] = str(TEST_RUNTIME_ROOT / "raw")
os.environ["FILE_STORAGE_ROOT"] = str(TEST_RUNTIME_ROOT / "files")
os.environ["LOCAL_PROJECT_ROOT"] = str(TEST_RUNTIME_ROOT / "projects")
os.environ["DEBUG"] = "false"
os.environ["COMPUTE_BACKEND"] = "cpu_opencv"
os.environ["GPU_WORKER_ENABLED"] = "false"
os.environ["ML_RUNTIME"] = "disabled"


@pytest.fixture(scope="session", autouse=True)
def migrated_test_database():
    """Prepare the isolated backend test database through explicit migrations."""
    from backend.app.database_migrations import (
        inspect_database,
        stamp_compatible_database,
        upgrade_database,
    )
    from backend.app.models.base import engine

    database_url = engine.url.render_as_string(hide_password=False)
    report = inspect_database(database_url)
    if report.state == "compatible_unversioned":
        stamp_compatible_database(database_url)
        report = inspect_database(database_url)
    if report.state in {"empty", "revision_mismatch"}:
        upgrade_database(database_url)
    yield
    asyncio.run(engine.dispose())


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
