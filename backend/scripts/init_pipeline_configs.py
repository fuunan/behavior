#!/usr/bin/env python3
"""初始化 4 个范式的默认 Pipeline 配置"""
import os, sys, asyncio
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from sqlalchemy import select
from backend.app.models.base import async_session
from backend.app.models.pipeline_config import PipelineConfig

PARADIGM_CONFIGS = {
    "OF": {
        "name": "OF标准流程",
        "description": "四分割 → 手动匹配 → 背景差分追踪 → 自动标定 → 旷场分析 → 可视化",
        "steps": [
            {"type": "split", "tool": "four_way", "params": {}, "order": 0},
            {"type": "match", "tool": "manual", "params": {}, "order": 1},
            {"type": "track", "tool": "bg_subtract", "params": {}, "order": 2},
            {"type": "capture", "tool": "of_auto", "params": {"arena_cm": 40.0}, "order": 3},
            {"type": "analyze", "tool": "OF", "params": {"total_min": 10}, "order": 4},
            {"type": "visualize", "tool": "route_plot", "params": {}, "order": 5},
            {"type": "visualize", "tool": "heatmap", "params": {}, "order": 6},
        ]
    },
    "NOR": {
        "name": "NOR标准流程",
        "description": "四分割 → 匹配 → 追踪 → NOR自动检测物体 → NOR分析",
        "steps": [
            {"type": "split", "tool": "four_way", "params": {}, "order": 0},
            {"type": "match", "tool": "manual", "params": {}, "order": 1},
            {"type": "track", "tool": "bg_subtract", "params": {}, "order": 2},
            {"type": "capture", "tool": "nor_auto", "params": {}, "order": 3},
            {"type": "analyze", "tool": "NOR", "params": {"total_min": 5}, "order": 4},
            {"type": "visualize", "tool": "route_plot", "params": {}, "order": 5},
            {"type": "visualize", "tool": "heatmap", "params": {}, "order": 6},
        ]
    },
    "EPM": {
        "name": "EPM标准流程",
        "description": "四分割 → 匹配 → 追踪 → EPM分析",
        "steps": [
            {"type": "split", "tool": "four_way", "params": {}, "order": 0},
            {"type": "match", "tool": "manual", "params": {}, "order": 1},
            {"type": "track", "tool": "bg_subtract", "params": {}, "order": 2},
            {"type": "capture", "tool": "epm_auto", "params": {}, "order": 3},
            {"type": "analyze", "tool": "EPM", "params": {"total_min": 5}, "order": 4},
            {"type": "visualize", "tool": "route_plot", "params": {}, "order": 5},
        ]
    },
    "3CT": {
        "name": "3CT标准流程",
        "description": "掩膜分割 → 匹配 → 追踪 → 3CT腔室分析",
        "steps": [
            {"type": "split", "tool": "mask", "params": {}, "order": 0},
            {"type": "match", "tool": "manual", "params": {}, "order": 1},
            {"type": "track", "tool": "bg_subtract", "params": {}, "order": 2},
            {"type": "capture", "tool": "3ct_auto", "params": {}, "order": 3},
            {"type": "analyze", "tool": "3CT", "params": {"phase_min": 5}, "order": 4},
            {"type": "visualize", "tool": "route_plot", "params": {}, "order": 5},
        ]
    },
}


async def main():
    # 确保表已创建
    from backend.app.models.base import engine, Base
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with async_session() as db:
        for paradigm, cfg in PARADIGM_CONFIGS.items():
            # 检查是否已存在
            result = await db.execute(
                select(PipelineConfig).where(
                    PipelineConfig.paradigm == paradigm,
                    PipelineConfig.is_default == 1,
                )
            )
            existing = result.scalar_one_or_none()
            if existing:
                print(f"  SKIP {paradigm}: 已存在 id={existing.id}")
                continue

            config = PipelineConfig(
                name=cfg["name"],
                description=cfg["description"],
                paradigm=paradigm,
                steps=cfg["steps"],
                is_default=1,
                org_id=None,  # 全局默认
            )
            db.add(config)
            print(f"  CREATE {paradigm}: {cfg['name']}")

        await db.commit()
        print(f"\n完成! {len(PARADIGM_CONFIGS)} 个范式模板已创建")


if __name__ == "__main__":
    asyncio.run(main())
