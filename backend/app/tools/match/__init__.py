"""匹配工具注册"""
from backend.app.tools import register_tool
from backend.app.tools.match.manual import ManualMatchTool
from backend.app.tools.match.auto import AutoMatchTool

register_tool("match", "manual", ManualMatchTool)
register_tool("match", "auto", AutoMatchTool)
