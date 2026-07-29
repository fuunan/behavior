"""工具注册表 — 按 step_type 分组"""
from backend.app.tools.base import PipelineContext, ToolProtocol

# 延迟导入，避免循环依赖
TOOL_REGISTRY: dict[str, dict[str, type]] = {
    "split": {},
    "match": {},
    "track": {},
    "capture": {},
    "analyze": {},
    "visualize": {},
}


def register_tool(step_type: str, tool_name: str, tool_cls: type):
    """注册一个工具到注册表"""
    TOOL_REGISTRY[step_type][tool_name] = tool_cls


def get_tool(step_type: str, tool_name: str) -> type:
    """从注册表获取工具类"""
    return TOOL_REGISTRY[step_type][tool_name]


def list_tools() -> dict:
    """列出所有可用工具"""
    return {
        cat: list(tools.keys())
        for cat, tools in TOOL_REGISTRY.items()
    }


# 导入子包触发注册
from backend.app.tools import split      # noqa: F401
from backend.app.tools import match      # noqa: F401
from backend.app.tools import track      # noqa: F401
from backend.app.tools import capture    # noqa: F401
from backend.app.tools import analyze    # noqa: F401
from backend.app.tools import visualize  # noqa: F401

__all__ = ["TOOL_REGISTRY", "register_tool", "get_tool", "list_tools",
           "PipelineContext", "ToolProtocol"]
