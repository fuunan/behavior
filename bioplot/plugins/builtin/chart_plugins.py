"""
内置图表插件 —— 将现有 5 种图表类型注册为插件
"""
from bioplot.plugins.base import Plugin
from bioplot.plots import BarChart, ScatterPlot, BoxPlot, LineChart, DoseResponse


class BarChartPlugin(Plugin):
    name = "柱状图"
    version = "0.1.0"
    description = "单系列/多系列组合柱状图 + 误差棒 + 个体散点"
    category = "chart"

    @classmethod
    def get_chart_class(cls):
        return BarChart


class ScatterPlotPlugin(Plugin):
    name = "散点图"
    version = "0.1.0"
    description = "XY 散点图 + Pearson 线性回归"
    category = "chart"

    @classmethod
    def get_chart_class(cls):
        return ScatterPlot


class BoxPlotPlugin(Plugin):
    name = "箱线图"
    version = "0.1.0"
    description = "箱线图 + 可选 Violin + 蜂群散点"
    category = "chart"

    @classmethod
    def get_chart_class(cls):
        return BoxPlot


class LineChartPlugin(Plugin):
    name = "折线图"
    version = "0.1.0"
    description = "折线图 + 误差带 + 多系列颜色/marker区分"
    category = "chart"

    @classmethod
    def get_chart_class(cls):
        return LineChart


class DoseResponsePlugin(Plugin):
    name = "剂量反应"
    version = "0.1.0"
    description = "4PL 非线性拟合 + EC50 + 置信带"
    category = "chart"

    @classmethod
    def get_chart_class(cls):
        return DoseResponse
