# -*- coding: utf-8 -*-
"""背景差分追踪工具"""
import os
import glob
from pathlib import Path
from sqlalchemy import select
from backend.app.tools.base import ToolProtocol, PipelineContext
from backend.app.pipeline.tracker import track_one_mouse
from backend.app.models.preprocessing import AssetAssignment, PreprocessOutput


class BgSubtractTool(ToolProtocol):
    name = "bg_subtract"

    async def execute(self, ctx: PipelineContext, params: dict) -> PipelineContext:
        experiment_id = ctx.experiment_id
        exp_dir = self.store.get_path(f"experiments/{experiment_id}")
        if not exp_dir:
            exp_dir = self.store.ensure_dir(f"experiments/{experiment_id}")

        csv_dir = str(exp_dir)
        bg_dir = str(exp_dir)

        videos: dict[str, str | None] = {
            path: None for path in glob.glob(str(exp_dir / "*.mp4"))
        }
        assigned = await self.db.execute(
            select(PreprocessOutput)
            .join(
                AssetAssignment,
                AssetAssignment.output_id == PreprocessOutput.id,
            )
            .where(AssetAssignment.experiment_id == experiment_id)
        )
        for output in assigned.scalars().all():
            if Path(output.file_path).is_file():
                videos[output.file_path] = (
                    (output.transformation or {}).get("mask_path")
                )
        tracking_csvs = []
        backgrounds = []

        for vpath, mask_path in videos.items():
            name, ok = track_one_mouse(
                vpath, bg_dir, csv_dir, mask_path
            )
            if ok:
                tracking_csvs.append(os.path.join(csv_dir, f"{name}.csv"))
                backgrounds.append(os.path.join(bg_dir, f"{name}.png"))

        ctx.set("tracking_csvs", tracking_csvs)
        ctx.set("backgrounds", backgrounds)
        return ctx
