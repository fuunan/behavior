"""分析工具 — 复用已有 ANALYZER_REGISTRY"""
import pandas as pd
from backend.app.tools import register_tool
from backend.app.tools.base import ToolProtocol
from backend.app.analysis import ANALYZER_REGISTRY

class AnalyzerToolAdapter(ToolProtocol):
    analyzer_cls = None

    def __init__(self, db=None, store=None):
        super().__init__(db, store)
        self.analyzer = self.analyzer_cls()

    async def execute(self, ctx, params):
        data = ctx.get("tracking_df")
        if data is None:
            path = ctx.get("tracking_csv_path")
            if not path:
                raise ValueError("ANALYSIS_INPUT_MISSING")
            data = pd.read_csv(path)
        result = self.analyzer.analyze(data, params)
        ctx.set("analysis_result", result)
        return ctx


def _adapter_for(cls):
    return type(f"{cls.__name__}Tool", (AnalyzerToolAdapter,), {"analyzer_cls": cls})


for paradigm, cls in ANALYZER_REGISTRY.items():
    register_tool("analyze", paradigm, _adapter_for(cls))
