# -*- coding: utf-8 -*-
"""EPM十字高架标定 — 需要用户手动标定开/闭臂，或使用默认"""
from backend.app.tools.base import ToolProtocol, PipelineContext


class EPMCaptureTool(ToolProtocol):
    name = "epm_auto"

    async def execute(self, ctx: PipelineContext, params: dict) -> PipelineContext:
        # EPM需要用户输入开/闭臂坐标，返回空让分析器跳过
        return ctx
