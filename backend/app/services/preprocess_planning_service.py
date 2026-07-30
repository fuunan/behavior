"""不可变预处理配方与技术变换计划边界。"""
from __future__ import annotations

from typing import Any

from sqlalchemy import select

from backend.app.models.preprocessing import PreprocessRecipe
from backend.app.models.project import Project
from backend.app.schemas.preprocessing import PreprocessOperation
from backend.app.services.preprocessing_support import PreprocessingContext


class PreprocessPlanningService:
    """创建和读取技术配方，并集中校验时间切段。"""

    def __init__(self, context: PreprocessingContext):
        self.context = context
        self.db = context.db
    async def create_recipe(
        self,
        project_id: int,
        name: str,
        operations: list[PreprocessOperation],
        materialize: bool,
    ) -> PreprocessRecipe:
        if await self.db.get(Project, project_id) is None:
            raise ValueError("项目不存在")
        recipe = PreprocessRecipe(
            project_id=project_id,
            name=name,
            operations=[operation.model_dump() for operation in operations],
            materialize=materialize,
        )
        self.db.add(recipe)
        await self.db.flush()
        return recipe

    async def list_recipes(
        self, project_id: int | None = None
    ) -> list[PreprocessRecipe]:
        query = select(PreprocessRecipe).order_by(PreprocessRecipe.id.desc())
        if project_id is not None:
            query = query.where(PreprocessRecipe.project_id == project_id)
        result = await self.db.execute(query)
        return list(result.scalars().all())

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
