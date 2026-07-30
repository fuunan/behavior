"""视频可读性、媒体元数据和技术预览边界。"""
from __future__ import annotations

from backend.app.services.preprocessing_kernel import (
    PreprocessingService as PreprocessingKernel,
)


class MediaInspectionService:
    """只读取媒体并生成检查/预览结果，不写入实验语义。"""

    def __init__(self, kernel: PreprocessingKernel):
        self._kernel = kernel

    async def preview_frame(self, *args, **kwargs):
        return await self._kernel.preview_frame(*args, **kwargs)

    async def preview_frame_at(self, *args, **kwargs):
        return await self._kernel.preview_frame_at(*args, **kwargs)

    async def preview_manifest(self, *args, **kwargs):
        return await self._kernel.preview_manifest(*args, **kwargs)
