# -*- coding: utf-8 -*-
"""3CT三箱标定 — 需要用户手动标定腔室"""
from backend.app.tools.base import ToolProtocol, PipelineContext


class ThreeChamberCaptureTool(ToolProtocol):
    name = "3ct_auto"

    async def execute(self, ctx: PipelineContext, params: dict) -> PipelineContext:
        # 3CT需要用户输入腔室坐标，返回空让分析器跳过
        return ctx
