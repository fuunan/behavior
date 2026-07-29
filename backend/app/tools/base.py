"""工具协议 — 所有 Pipeline 工具的基类"""
from dataclasses import dataclass, field
from typing import Protocol, Any


@dataclass
class PipelineContext:
    """步骤间数据传递上下文"""
    experiment_id: int
    project_id: int
    _data: dict = field(default_factory=dict)

    def set(self, key: str, value: Any):
        self._data[key] = value

    def get(self, key: str, default: Any = None):
        return self._data.get(key, default)

    def update(self, d: dict):
        self._data.update(d)


class ToolProtocol:
    """所有 Pipeline 工具的基类"""
    name: str = ""

    def __init__(self, db=None, store=None):
        self.db = db
        self.store = store

    async def execute(self, ctx: PipelineContext, params: dict) -> PipelineContext:
        """执行工具，返回更新后的 context"""
        raise NotImplementedError


# 向后兼容：保留旧接口
from backend.app.analysis.base import AnalyzerProtocol, AnalysisResult
__all__ = ["PipelineContext", "ToolProtocol", "AnalyzerProtocol", "AnalysisResult"]
