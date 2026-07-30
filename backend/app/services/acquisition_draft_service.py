"""用户定义采集记录和可审阅分配草稿边界。"""
from __future__ import annotations

from backend.app.services.preprocessing_kernel import (
    PreprocessingService as PreprocessingKernel,
)


class AcquisitionDraftService:
    """草稿规则只产生待确认建议，不从文件名推断正式语义。"""

    def __init__(self, kernel: PreprocessingKernel):
        self._kernel = kernel

    async def create_acquisition(self, *args, **kwargs):
        return await self._kernel.create_acquisition(*args, **kwargs)

    async def update_acquisition(self, *args, **kwargs):
        return await self._kernel.update_acquisition(*args, **kwargs)

    async def list_acquisitions(self, *args, **kwargs):
        return await self._kernel.list_acquisitions(*args, **kwargs)

    async def acquisition_drafts(self, *args, **kwargs):
        return await self._kernel.acquisition_drafts(*args, **kwargs)

    async def confirm_acquisition_drafts(self, *args, **kwargs):
        return await self._kernel.confirm_acquisition_drafts(*args, **kwargs)
