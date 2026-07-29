"""认证 API 路由"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.models.base import get_db
from backend.app.schemas.auth import RegisterRequest, LoginRequest, TokenResponse
from backend.app.services.auth_service import AuthService

router = APIRouter()


@router.post("/register", response_model=TokenResponse, summary="用户注册", description="注册新账户并自动创建组织")
async def register(req: RegisterRequest, db: AsyncSession = Depends(get_db)):
    svc = AuthService(db)
    try:
        result = await svc.register(
            email=req.email,
            password=req.password,
            display_name=req.display_name,
            org_name=req.organization_name,
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/login", response_model=TokenResponse, summary="用户登录", description="邮箱密码登录，返回 JWT access token")
async def login(req: LoginRequest, db: AsyncSession = Depends(get_db)):
    svc = AuthService(db)
    try:
        result = await svc.login(req.email, req.password)
        return result
    except ValueError as e:
        raise HTTPException(status_code=401, detail=str(e))
