# -*- coding: utf-8 -*-
"""背景差分追踪工具"""
import os
import glob
from pathlib import Path
from sqlalchemy import select
from backend.app.tools.base import ToolProtocol, PipelineContext
from backend.app.pipeline.tracker import track_one_mouse
from backend.app.models.preprocessing import AssetAssignment, PreprocessOutput
from backend.app.services.media_resolution_service import AssignedMediaResolver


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
        resolver = AssignedMediaResolver(self.db, self.store, "raw/originals")
        for output in assigned.scalars().all():
            media_path, _, _ = await resolver.resolve_preprocess_path(
                output, label=f"预处理产物 {output.id}"
            )
            mask_path = await resolver.resolve_preprocess_mask(
                output, label=f"预处理产物 {output.id}"
            )
            videos[str(media_path)] = str(mask_path) if mask_path else None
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
