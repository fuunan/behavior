"""分析工具 — 复用已有 ANALYZER_REGISTRY"""
from backend.app.tools import register_tool
from backend.app.analysis import ANALYZER_REGISTRY

for paradigm, cls in ANALYZER_REGISTRY.items():
    register_tool("analyze", paradigm, cls)
