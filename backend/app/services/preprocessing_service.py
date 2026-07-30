"""R3 完整预处理服务组装边界。"""
from __future__ import annotations

from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.services.acquisition_draft_service import AcquisitionDraftService
from backend.app.services.assignment_service import AssignmentService
from backend.app.services.media_inspection_service import MediaInspectionService
from backend.app.services.preprocess_catalog_service import PreprocessCatalogService
from backend.app.services.preprocess_execution_service import PreprocessExecutionService
from backend.app.services.preprocess_planning_service import PreprocessPlanningService
from backend.app.services.preprocessing_support import (
    PreprocessingContext,
    PreviewGenerationError,
    _activity_mask,
    _materialize_video,
    _preview_frame,
)
from backend.app.services.raw_media_service import RawMediaService
from backend.app.storage.local import LocalFileStore


class PreprocessingServices:
    """共享一个事务上下文的七个预处理职责服务。"""

    def __init__(
        self,
        db: AsyncSession,
        store: LocalFileStore,
        raw_library_root: str | Path | None = None,
    ):
        context = PreprocessingContext.create(
            db, store, raw_library_root
        )
        self.raw_media = RawMediaService(context)
        self.media_inspection = MediaInspectionService(
            context, self.raw_media
        )
        self.planning = PreprocessPlanningService(context)
        self.execution = PreprocessExecutionService(
            context, self.raw_media
        )
        self.catalog = PreprocessCatalogService(
            context, self.raw_media
        )
        self.assignments = AssignmentService(
            context, self.raw_media
        )
        self.acquisition_drafts = AcquisitionDraftService(
            context, self.assignments
        )


__all__ = [
    "PreprocessingServices",
    "PreviewGenerationError",
    "_activity_mask",
    "_materialize_video",
    "_preview_frame",
]
