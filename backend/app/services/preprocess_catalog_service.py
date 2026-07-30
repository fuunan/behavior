"""预处理产物登记、查询、预览与溯源目录边界。"""
from __future__ import annotations

from backend.app.services.preprocessing_kernel import (
    PreprocessingService as PreprocessingKernel,
)


class PreprocessCatalogService:
    """读取技术子单元及其来源，不建立正式实验分配。"""

    def __init__(self, kernel: PreprocessingKernel):
        self._kernel = kernel

    async def list_outputs(self, *args, **kwargs):
        return await self._kernel.list_outputs(*args, **kwargs)

    async def preview_output_frame(self, *args, **kwargs):
        return await self._kernel.preview_output_frame(*args, **kwargs)

    async def recording_lineage(self, *args, **kwargs):
        return await self._kernel.recording_lineage(*args, **kwargs)
