# -*- coding: utf-8 -*-
"""路线图可视化工具 — 实际绘图已在 analysis step 中完成"""
from backend.app.tools.base import ToolProtocol, PipelineContext


class RoutePlotTool(ToolProtocol):
    name = "route_plot"

    async def execute(self, ctx: PipelineContext, params: dict) -> PipelineContext:
        # 实际绘图已在 analysis step 中完成（_draw_*_route 函数）
        return ctx
