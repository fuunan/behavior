"""FastAPI 依赖注入"""
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.models.base import get_db
from backend.app.utils.security import decode_token
from backend.app.config import get_settings

security = HTTPBearer(auto_error=False)


async def _get_or_create_local_user(db: AsyncSession):
    """单机版的固定本地身份；不要求用户创建账号。"""
    from sqlalchemy import select
    from backend.app.models.user import User
    from backend.app.models.organization import Organization

    settings = get_settings()
    result = await db.execute(select(User).where(User.email == settings.local_user_email))
    user = result.scalar_one_or_none()
    if user is not None:
        return user

    org_result = await db.execute(select(Organization).where(Organization.slug == "local"))
    organization = org_result.scalar_one_or_none()
    if organization is None:
        organization = Organization(name="本地工作区", slug="local", plan_tier="standalone")
        db.add(organization)
        await db.flush()

    user = User(
        email=settings.local_user_email,
        password_hash="!standalone-no-login",
        display_name="本地研究者",
        org_id=organization.id,
        role="owner",
        is_active=True,
    )
    db.add(user)
    await db.flush()
    return user


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
    db: AsyncSession = Depends(get_db),
):
    """从 JWT token 获取当前用户"""
    if credentials is None and get_settings().standalone_mode:
        return await _get_or_create_local_user(db)
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="缺少认证令牌",
        )
    token = credentials.credentials
    payload = decode_token(token)
    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="无效的认证令牌",
        )
    user_id = payload.get("sub")
    if user_id is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="无效的令牌载荷")

    from backend.app.models.user import User
    from sqlalchemy import select
    result = await db.execute(select(User).where(User.id == int(user_id)))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户不存在")
    return user
