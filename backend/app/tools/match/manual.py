# -*- coding: utf-8 -*-
"""手动匹配工具 — 等待用户输入"""
import os
from backend.app.tools.base import ToolProtocol, PipelineContext


class ManualMatchTool(ToolProtocol):
    name = "manual"
    needs_user_input = True

    async def execute(self, ctx: PipelineContext, params: dict) -> PipelineContext:
        # 检查是否已有用户输入
        mouse_map = ctx.get("_user_mouse_map", None)
        if mouse_map is not None:
            ctx.set("mouse_map", mouse_map)
            # 更新 mouse_names 为真实耳标
            ctx.set("mouse_names", [m["mouse_id"] for m in mouse_map])
            # 更新数据库
            if ctx.project_id > 0:
                from backend.app.models.mouse import Mouse
                from sqlalchemy import select
                for entry in mouse_map:
                    video = entry.get("video", "")
                    mouse_id = entry.get("mouse_id", video)
                    existing = await self.db.execute(
                        select(Mouse).where(Mouse.project_id == ctx.project_id, Mouse.mouse_id == video)
                    )
                    row = existing.scalar_one_or_none()
                    if row:
                        row.mouse_id = mouse_id
                        row.genotype = entry.get("genotype", "")
                        row.sex = entry.get("sex", "")
                    else:
                        m = Mouse(project_id=ctx.project_id, mouse_id=mouse_id,
                                  genotype=entry.get("genotype", ""), sex=entry.get("sex", ""))
                        self.db.add(m)
                await self.db.flush()
        else:
            # 自动生成默认匹配表（象限名作为 mouse_id）
            videos = ctx.get("quadrant_videos", [])
            mouse_map = []
            for i, v in enumerate(videos):
                name = os.path.basename(v).rsplit('.', 1)[0]
                mouse_map.append({"video": name, "mouse_id": name, "genotype": "", "sex": ""})
            ctx.set("mouse_map", mouse_map)
            ctx.set("mouse_names", [m["mouse_id"] for m in mouse_map])
        return ctx
