"""预处理计划执行与技术子单元生成边界。"""
from __future__ import annotations

from backend.app.services.preprocessing_kernel import (
    PreprocessingService as PreprocessingKernel,
)


class PreprocessExecutionService:
    """执行已保存配方；不负责实验分配或采集语义。"""

    def __init__(self, kernel: PreprocessingKernel):
        self._kernel = kernel

    async def execute(self, *args, **kwargs):
        return await self._kernel.execute(*args, **kwargs)
