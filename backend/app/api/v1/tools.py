"""工具注册表 API"""
from fastapi import APIRouter, Depends
from backend.app.models.user import User
from backend.app.api.deps import get_current_user
from backend.app.tools import list_tools

router = APIRouter()


@router.get("", summary="列出所有可用工具")
async def get_tools(
    user: User = Depends(get_current_user),
):
    """返回按 step_type 分组的工具注册表"""
    return list_tools()
