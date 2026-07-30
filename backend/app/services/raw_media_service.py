"""Raw 素材登记、来源解析与引用删除保护边界。"""
from __future__ import annotations

from typing import Any

from backend.app.models.preprocessing import RawRecording
from backend.app.services.preprocessing_kernel import (
    PreprocessingService as PreprocessingKernel,
)


class RawMediaService:
    """管理 Raw 素材生命周期，不处理变换、产物或实验语义。"""

    def __init__(self, kernel: PreprocessingKernel):
        self._kernel = kernel

    @property
    def raw_library_root(self):
        return self._kernel.raw_library_root

    def recording_path(self, recording: RawRecording):
        return self._kernel.recording_path(recording)

    async def register_recordings(self, *args, **kwargs):
        return await self._kernel.register_recordings(*args, **kwargs)

    async def upload_recordings(self, *args, **kwargs):
        return await self._kernel.upload_recordings(*args, **kwargs)

    async def list_recordings(self, *args, **kwargs):
        return await self._kernel.list_recordings(*args, **kwargs)

    async def sync_library(self, *args, **kwargs):
        return await self._kernel.sync_library(*args, **kwargs)

    async def update_recording(
        self, recording_id: int, changes: dict[str, Any]
    ) -> RawRecording:
        return await self._kernel.update_recording(recording_id, changes)

    async def delete_recording(self, recording_id: int) -> RawRecording:
        return await self._kernel.delete_recording(recording_id)
