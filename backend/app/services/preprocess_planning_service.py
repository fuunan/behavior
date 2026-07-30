"""不可变预处理配方与技术变换计划边界。"""
from __future__ import annotations

from typing import Any

from backend.app.services.preprocessing_kernel import (
    PreprocessingService as PreprocessingKernel,
)


class PreprocessPlanningService:
    """创建和读取技术配方，并集中校验时间切段。"""

    def __init__(self, kernel: PreprocessingKernel):
        self._kernel = kernel

    async def create_recipe(self, *args, **kwargs):
        return await self._kernel.create_recipe(*args, **kwargs)

    async def list_recipes(self, *args, **kwargs):
        return await self._kernel.list_recipes(*args, **kwargs)

    @staticmethod
    def validate_segments(
        duration_sec: float, segments: list[dict[str, Any]]
    ) -> dict[str, Any]:
        duration = float(duration_sec)
        normalized: list[dict[str, Any]] = []
        errors: list[dict[str, Any]] = []
        for index, segment in enumerate(segments, start=1):
            try:
                start = float(segment.get("start_sec"))
                end = float(segment.get("end_sec"))
            except (TypeError, ValueError):
                errors.append({
                    "index": index,
                    "message": "开始和结束时间必须是数字",
                })
                continue
            if start < 0 or end <= start or end > duration:
                errors.append({
                    "index": index,
                    "message": (
                        f"时间段必须位于 0–{duration:.3f} 秒内"
                        "且结束时间大于开始时间"
                    ),
                })
                continue
            normalized.append({
                "label": str(segment.get("label") or f"T{index:02d}"),
                "start_sec": round(start, 3),
                "end_sec": round(end, 3),
            })
        ordered = sorted(normalized, key=lambda item: item["start_sec"])
        for previous, current in zip(ordered, ordered[1:]):
            if current["start_sec"] < previous["end_sec"]:
                errors.append({
                    "index": normalized.index(current) + 1,
                    "message": (
                        f"{previous['label']} 与 {current['label']} 存在重叠"
                    ),
                })
        return {
            "valid": not errors,
            "segments": ordered,
            "errors": errors,
            "estimated_segment_count": len(ordered),
        }
