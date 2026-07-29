# -*- coding: utf-8 -*-
"""OF旷场自动标定 — 从追踪CSV推算arena范围和pixel2cm"""
import os
import glob
import json
import numpy as np
import pandas as pd
from backend.app.tools.base import ToolProtocol, PipelineContext


class OFCaptureTool(ToolProtocol):
    name = "of_auto"

    async def execute(self, ctx: PipelineContext, params: dict) -> PipelineContext:
        experiment_id = ctx.experiment_id
        experiment_dir = self.store.get_path(f"experiments/{experiment_id}")
        if not experiment_dir:
            experiments_root = self.store.ensure_dir("experiments")
            experiment_dir = experiments_root / str(experiment_id)

        # 收集所有追踪CSV
        csv_files = glob.glob(str(experiment_dir / "*.csv"))
        # 过滤掉 analyzed/ 和 _all.csv / _sep.csv
        csv_files = [f for f in csv_files if 'analyzed' not in f and '_all' not in f and '_sep' not in f]
        if not csv_files:
            ctx.set("roi_configs", {})
            return ctx

        all_xs, all_ys = [], []
        for cf in csv_files[:10]:  # 最多10个文件
            try:
                df = pd.read_csv(cf)
                if 'X' not in df.columns:
                    continue
                xs, ys = df['X'].dropna().values, df['Y'].dropna().values
                if len(xs) >= 100:
                    all_xs.append(xs)
                    all_ys.append(ys)
            except Exception:
                continue

        if not all_xs:
            ctx.set("roi_configs", {})
            return ctx

        arena_cm = params.get("arena_cm", 40.0)
        xs_all = np.concatenate(all_xs)
        ys_all = np.concatenate(all_ys)
        x1, x2 = np.percentile(xs_all, [1, 99])
        y1, y2 = np.percentile(ys_all, [1, 99])
        p2cm = arena_cm / (x2 - x1) if (x2 - x1) > 0 else 1.0

        cfg = {
            "arena": {"x1": float(x1), "y1": float(y1), "x2": float(x2), "y2": float(y2)},
            "pixel2cm": float(p2cm),
        }
        roi_configs = {os.path.basename(f).replace('.csv', ''): cfg for f in csv_files}

        # 保存到磁盘
        cal_dir = self.store.ensure_dir(f"experiments/{experiment_id}/calibrations")
        for name, roi in roi_configs.items():
            with open(os.path.join(str(cal_dir), f"{name}.json"), 'w') as f:
                json.dump(roi, f, indent=2)

        ctx.set("roi_configs", roi_configs)
        return ctx
