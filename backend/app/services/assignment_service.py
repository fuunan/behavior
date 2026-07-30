"""用户确认的技术子单元到逐鼠输入槽位分配边界。"""
from __future__ import annotations

from backend.app.services.preprocessing_kernel import (
    PreprocessingService as PreprocessingKernel,
)


class AssignmentService:
    """写入正式 ObservationUnit/兼容分配记录并维护独立删除。"""

    def __init__(self, kernel: PreprocessingKernel):
        self._kernel = kernel

    async def assign(self, *args, **kwargs):
        return await self._kernel.assign(*args, **kwargs)

    async def delete_assignment(self, *args, **kwargs):
        return await self._kernel.delete_assignment(*args, **kwargs)

    async def list_assignments(self, *args, **kwargs):
        return await self._kernel.list_assignments(*args, **kwargs)
