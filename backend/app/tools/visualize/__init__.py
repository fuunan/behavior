"""可视化工具注册"""
from backend.app.tools import register_tool
from backend.app.tools.visualize.route import RoutePlotTool
from backend.app.tools.visualize.heatmap import HeatmapTool

register_tool("visualize", "route_plot", RoutePlotTool)
register_tool("visualize", "heatmap", HeatmapTool)
