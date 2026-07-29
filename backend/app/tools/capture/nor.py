# -*- coding: utf-8 -*-
"""NOR新物体识别自动标定 — 当前在analysis/nor.py中已有完整的detect_roi_from_background()"""
from backend.app.tools.base import ToolProtocol, PipelineContext


class NORCaptureTool(ToolProtocol):
    name = "nor_auto"

    async def execute(self, ctx: PipelineContext, params: dict) -> PipelineContext:
        # NORCapture直接返回空roi_configs让分析器用auto-detection
        return ctx
