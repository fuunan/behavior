# -*- coding: utf-8 -*-
"""MouseTrack Bug 探查测试套件 — conftest 配置"""
import os
import sys
import asyncio
from pathlib import Path
import pytest
import pytest_asyncio

# 确保项目根目录在 path 中
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

# 使用测试数据库
TEST_RUNTIME = Path(__file__).resolve().parents[2] / "data" / "test"
TEST_RUNTIME.mkdir(parents=True, exist_ok=True)
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{TEST_RUNTIME / 'test_bug_probe.db'}"
os.environ["SECRET_KEY"] = "test-secret-key-for-bug-probe"
os.environ["DEBUG"] = "false"
os.environ["COMPUTE_BACKEND"] = "cpu_opencv"
os.environ["GPU_WORKER_ENABLED"] = "false"
os.environ["ML_RUNTIME"] = "disabled"


@pytest.fixture(scope="function")
def event_loop():
    """创建 session 级别的 event loop"""
    previous = None
    try:
        previous = asyncio.get_event_loop()
    except RuntimeError:
        pass
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    yield loop
    loop.close()
    asyncio.set_event_loop(previous)


@pytest_asyncio.fixture(scope="session")
async def db_engine():
    """创建测试数据库引擎"""
    from backend.app.models.base import Base, engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest_asyncio.fixture
async def db_session(db_engine):
    """提供测试数据库会话"""
    from sqlalchemy.ext.asyncio import AsyncSession
    from backend.app.models.base import async_session

    session = async_session()
    try:
        yield session
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


@pytest_asyncio.fixture
async def test_user(db_session):
    """创建测试用户"""
    from backend.app.models.user import User, Organization
    from backend.app.utils.security import hash_password

    org = Organization(name="测试组织")
    db_session.add(org)
    await db_session.flush()

    user = User(
        email="bug_probe@test.com",
        password_hash=hash_password("test123"),
        display_name="Bug探查员",
        org_id=org.id,
        role="owner",
    )
    db_session.add(user)
    await db_session.flush()
    return user


@pytest_asyncio.fixture
async def auth_token(test_user):
    """生成认证 token"""
    from backend.app.utils.security import create_token
    return create_token(test_user.id)


@pytest.fixture
def auth_headers(auth_token):
    """返回带 Authorization 的 headers dict"""
    return {"Authorization": f"Bearer {auth_token}"}
