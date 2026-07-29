"""分析引擎 — 四种范式分析器"""
from backend.app.analysis.base import AnalysisResult, AnalyzerProtocol
from backend.app.analysis.of import OFAnalyzer
from backend.app.analysis.nor import NORAnalyzer
from backend.app.analysis.epm import EPMAnalyzer
from backend.app.analysis.three_chamber import ThreeChamberAnalyzer
from backend.app.analysis.barnes import BarnesAnalyzer

ANALYZER_REGISTRY = {
    "OF": OFAnalyzer,
    "NOR": NORAnalyzer,
    "EPM": EPMAnalyzer,
    "3CT": ThreeChamberAnalyzer,
    "BARNES": BarnesAnalyzer,
}

__all__ = [
    "AnalysisResult", "AnalyzerProtocol",
    "OFAnalyzer", "NORAnalyzer", "EPMAnalyzer", "ThreeChamberAnalyzer", "BarnesAnalyzer",
    "ANALYZER_REGISTRY",
]
