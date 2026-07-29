"""认证服务"""
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from backend.app.models.user import User
from backend.app.models.organization import Organization
from backend.app.utils.security import hash_password, verify_password, create_token


class AuthService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def register(self, email: str, password: str, display_name: str, org_name: str = "默认实验室") -> dict:
        # 检查邮箱
        result = await self.db.execute(select(User).where(User.email == email))
        if result.scalar_one_or_none():
            raise ValueError("邮箱已注册")

        # 生成唯一 slug
        import uuid
        slug = f"{org_name.lower().replace(' ', '-')}-{uuid.uuid4().hex[:6]}"

        # 创建组织
        org = Organization(name=org_name, slug=slug)
        self.db.add(org)
        await self.db.flush()

        # 创建用户（第一个用户为 owner）
        user = User(
            email=email,
            password_hash=hash_password(password),
            display_name=display_name,
            org_id=org.id,
            role="owner",
        )
        self.db.add(user)
        await self.db.flush()

        token = create_token(user.id)
        return {
            "access_token": token,
            "user_id": user.id,
            "email": user.email,
            "display_name": user.display_name,
            "role": user.role,
        }

    async def login(self, email: str, password: str) -> dict:
        result = await self.db.execute(select(User).where(User.email == email))
        user = result.scalar_one_or_none()
        if not user or not verify_password(password, user.password_hash):
            raise ValueError("邮箱或密码错误")
        if not user.is_active:
            raise ValueError("账户已被禁用")

        token = create_token(user.id)
        return {
            "access_token": token,
            "user_id": user.id,
            "email": user.email,
            "display_name": user.display_name,
            "role": user.role,
        }
