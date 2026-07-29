"""分析引擎基类 + 公共类型"""
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable
import pandas as pd


@dataclass
class AnalysisResult:
    """单只小鼠分析结果"""
    mouse_id: str = ""
    indicators: dict = field(default_factory=dict)  # {"total_dist": 1234.5, ...}
    errors: list[str] = field(default_factory=list)


@runtime_checkable
class AnalyzerProtocol(Protocol):
    """分析器协议"""
    paradigm: str  # "OF" / "NOR" / "EPM" / "3CT"

    def analyze(self, tracking_df: pd.DataFrame, params: dict) -> AnalysisResult:
        ...
