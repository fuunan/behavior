"""R3 视频预处理服务边界与向后兼容门面。

新适配层应使用 :class:`PreprocessingServices` 的显式职责成员。旧的领域服务调用方
可暂时使用 :class:`PreprocessingService`；它只转发到同一组职责服务，不包含业务
实现。这样可保持 R1/R2 已验收接口稳定，同时禁止路由继续依赖实现内核。
"""
from __future__ import annotations

from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.services.acquisition_draft_service import (
    AcquisitionDraftService,
)
from backend.app.services.assignment_service import AssignmentService
from backend.app.services.media_inspection_service import (
    MediaInspectionService,
)
from backend.app.services.preprocess_catalog_service import (
    PreprocessCatalogService,
)
from backend.app.services.preprocess_execution_service import (
    PreprocessExecutionService,
)
from backend.app.services.preprocess_planning_service import (
    PreprocessPlanningService,
)
from backend.app.services.preprocessing_kernel import (
    PreprocessingService as PreprocessingKernel,
    PreviewGenerationError,
    _activity_mask,
    _materialize_video,
    _preview_frame,
)
from backend.app.services.raw_media_service import RawMediaService
from backend.app.storage.local import LocalFileStore


class PreprocessingServices:
    """共享一个事务上下文的七个 R3.1 预处理职责服务。"""

    def __init__(
        self,
        db: AsyncSession,
        store: LocalFileStore,
        raw_library_root: str | Path | None = None,
    ):
        kernel = PreprocessingKernel(db, store, raw_library_root)
        self.raw_media = RawMediaService(kernel)
        self.media_inspection = MediaInspectionService(kernel)
        self.planning = PreprocessPlanningService(kernel)
        self.execution = PreprocessExecutionService(kernel)
        self.catalog = PreprocessCatalogService(kernel)
        self.acquisition_drafts = AcquisitionDraftService(kernel)
        self.assignments = AssignmentService(kernel)


class PreprocessingService:
    """兼容门面；新代码应选择 ``PreprocessingServices`` 的职责成员。"""

    def __init__(
        self,
        db: AsyncSession,
        store: LocalFileStore,
        raw_library_root: str | Path | None = None,
    ):
        self.services = PreprocessingServices(db, store, raw_library_root)

    @property
    def raw_library_root(self):
        return self.services.raw_media.raw_library_root

    def recording_path(self, recording):
        return self.services.raw_media.recording_path(recording)

    async def register_recordings(self, *args, **kwargs):
        return await self.services.raw_media.register_recordings(*args, **kwargs)

    async def upload_recordings(self, *args, **kwargs):
        return await self.services.raw_media.upload_recordings(*args, **kwargs)

    async def list_recordings(self, *args, **kwargs):
        return await self.services.raw_media.list_recordings(*args, **kwargs)

    async def sync_library(self, *args, **kwargs):
        return await self.services.raw_media.sync_library(*args, **kwargs)

    async def update_recording(self, *args, **kwargs):
        return await self.services.raw_media.update_recording(*args, **kwargs)

    async def delete_recording(self, *args, **kwargs):
        return await self.services.raw_media.delete_recording(*args, **kwargs)

    async def preview_frame(self, *args, **kwargs):
        return await self.services.media_inspection.preview_frame(*args, **kwargs)

    async def preview_frame_at(self, *args, **kwargs):
        return await self.services.media_inspection.preview_frame_at(
            *args, **kwargs
        )

    async def preview_manifest(self, *args, **kwargs):
        return await self.services.media_inspection.preview_manifest(
            *args, **kwargs
        )

    async def create_recipe(self, *args, **kwargs):
        return await self.services.planning.create_recipe(*args, **kwargs)

    async def list_recipes(self, *args, **kwargs):
        return await self.services.planning.list_recipes(*args, **kwargs)

    async def execute(self, *args, **kwargs):
        return await self.services.execution.execute(*args, **kwargs)

    async def list_outputs(self, *args, **kwargs):
        return await self.services.catalog.list_outputs(*args, **kwargs)

    async def preview_output_frame(self, *args, **kwargs):
        return await self.services.catalog.preview_output_frame(*args, **kwargs)

    async def recording_lineage(self, *args, **kwargs):
        return await self.services.catalog.recording_lineage(*args, **kwargs)

    async def create_acquisition(self, *args, **kwargs):
        return await self.services.acquisition_drafts.create_acquisition(
            *args, **kwargs
        )

    async def update_acquisition(self, *args, **kwargs):
        return await self.services.acquisition_drafts.update_acquisition(
            *args, **kwargs
        )

    async def list_acquisitions(self, *args, **kwargs):
        return await self.services.acquisition_drafts.list_acquisitions(
            *args, **kwargs
        )

    async def acquisition_drafts(self, *args, **kwargs):
        return await self.services.acquisition_drafts.acquisition_drafts(
            *args, **kwargs
        )

    async def confirm_acquisition_drafts(self, *args, **kwargs):
        return await self.services.acquisition_drafts.confirm_acquisition_drafts(
            *args, **kwargs
        )

    async def assign(self, *args, **kwargs):
        return await self.services.assignments.assign(*args, **kwargs)

    async def delete_assignment(self, *args, **kwargs):
        return await self.services.assignments.delete_assignment(*args, **kwargs)

    async def list_assignments(self, *args, **kwargs):
        return await self.services.assignments.list_assignments(*args, **kwargs)


__all__ = [
    "PreprocessingService",
    "PreprocessingServices",
    "PreviewGenerationError",
    "_activity_mask",
    "_materialize_video",
    "_preview_frame",
]
