# -*- coding: utf-8 -*-
"""自动匹配工具 — 从文件名模式解析"""
import os
import re
from backend.app.tools.base import ToolProtocol, PipelineContext


class AutoMatchTool(ToolProtocol):
    name = "auto"

    async def execute(self, ctx: PipelineContext, params: dict) -> PipelineContext:
        videos = ctx.get("quadrant_videos", [])
        pattern = params.get("pattern", r"(.+?)_(\d+)$")
        mouse_map = []

        for v in videos:
            name = os.path.basename(v).rsplit('.', 1)[0]
            mouse_id = name
            genotype = ""
            sex = ""
            m = re.search(pattern, name)
            if m:
                source = m.group(1) if m.lastindex >= 1 else name
                qid = m.group(2) if m.lastindex >= 2 else ""
                mouse_id = f"{source}_{qid}"
            mouse_map.append({"video": name, "mouse_id": mouse_id, "genotype": genotype, "sex": sex})

        ctx.set("mouse_map", mouse_map)
        ctx.set("mouse_names", [m["mouse_id"] for m in mouse_map])
        return ctx
