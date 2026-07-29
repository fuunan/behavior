"""追踪工具注册"""
from backend.app.tools import register_tool
from backend.app.tools.track.bg_subtract import BgSubtractTool

register_tool("track", "bg_subtract", BgSubtractTool)
