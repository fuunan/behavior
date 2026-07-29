"""
测试所有图表渲染 —— BarChart / BoxPlot / ScatterPlot / LineChart
"""
import matplotlib
matplotlib.use("Agg")  # 无头模式

import numpy as np
from bioplot.plots.base_chart import ChartConfig
from bioplot.plots.grouped_data import GroupedData
from bioplot.plots.bar_chart import BarChart
from bioplot.plots.box_plot import BoxPlot
from bioplot.plots.scatter_plot import ScatterPlot
from bioplot.plots.line_chart import LineChart
from bioplot.plots.dose_response import DoseResponse


# ================================================================
# 测试数据集
# ================================================================

def _make_single_series_gdata() -> GroupedData:
    """单系列 GroupedData（Control / Treatment 两组）"""
    return GroupedData.from_wide_format(
        [np.array([1.0, 2.0, 3.0]), np.array([4.0, 5.0, 6.0])],
        ["Control", "Treatment"],
    )


def _make_multi_series_gdata() -> GroupedData:
    """多系列 GroupedData（Weight / Height 双系列）"""
    return GroupedData.from_groupby(
        ["Ctrl", "DrugA"],
        ["Weight", "Height"],
        [
            [np.array([21.0, 22.0, 23.0]), np.array([10.0, 11.0, 12.0])],
            [np.array([25.0, 26.0, 27.0]), np.array([12.0, 13.0, 14.0])],
        ],
    )


# ================================================================
# BarChart
# ================================================================

class TestBarChart:
    """柱状图渲染测试"""

    def test_single_series(self):
        chart = BarChart(ChartConfig())
        data = _make_single_series_gdata()
        fig = chart.draw(data=data, error_type="SEM", show_points=True)
        assert fig is not None
        assert len(fig.axes) == 1
        chart.clear()

    def test_multi_series(self):
        chart = BarChart(ChartConfig())
        data = _make_multi_series_gdata()
        fig = chart.draw(data=data, error_type="SD", show_points=True)
        assert fig is not None
        chart.clear()

    def test_error_types(self):
        """测试所有误差类型不报错"""
        for err in ["SEM", "SD", "CI95"]:
            chart = BarChart(ChartConfig())
            data = _make_single_series_gdata()
            fig = chart.draw(data=data, error_type=err)
            assert fig is not None
            chart.clear()

    def test_no_points(self):
        chart = BarChart(ChartConfig())
        data = _make_single_series_gdata()
        fig = chart.draw(data=data, show_points=False)
        assert fig is not None
        chart.clear()

    def test_single_group(self):
        """只有 1 组数据"""
        gdata = GroupedData.from_wide_format(
            [np.array([1.0, 2.0, 3.0])], ["Only"]
        )
        chart = BarChart(ChartConfig())
        fig = chart.draw(data=gdata)
        assert fig is not None
        chart.clear()

    def test_empty_data(self):
        """空数据不崩溃"""
        gdata = GroupedData.from_wide_format([], [])
        chart = BarChart(ChartConfig())
        fig = chart.draw(data=gdata)
        assert fig is not None
        chart.clear()


# ================================================================
# BoxPlot
# ================================================================

class TestBoxPlot:
    """箱线图渲染测试"""

    def test_single_series_with_violin(self):
        chart = BoxPlot(ChartConfig())
        data = _make_single_series_gdata()
        fig = chart.draw(data=data, show_violin=True, show_points=True)
        assert fig is not None
        chart.clear()

    def test_single_series_without_violin(self):
        chart = BoxPlot(ChartConfig())
        data = _make_single_series_gdata()
        fig = chart.draw(data=data, show_violin=False, show_points=False)
        assert fig is not None
        chart.clear()

    def test_multi_series(self):
        chart = BoxPlot(ChartConfig())
        data = _make_multi_series_gdata()
        fig = chart.draw(data=data, show_points=True)
        assert fig is not None
        chart.clear()

    def test_empty_data(self):
        gdata = GroupedData.from_wide_format([], [])
        chart = BoxPlot(ChartConfig())
        fig = chart.draw(data=gdata)
        assert fig is not None
        chart.clear()


# ================================================================
# ScatterPlot
# ================================================================

class TestScatterPlot:
    """散点图渲染测试"""

    def test_with_regression(self):
        x = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
        y = np.array([2.1, 4.0, 6.1, 7.9, 10.2])
        chart = ScatterPlot(ChartConfig())
        fig = chart.draw(x_data=x, y_data=y, show_regression=True, show_ci=True)
        assert fig is not None
        chart.clear()

    def test_without_regression(self):
        x = np.array([1.0, 2.0, 3.0])
        y = np.array([2.0, 4.0, 6.0])
        chart = ScatterPlot(ChartConfig())
        fig = chart.draw(x_data=x, y_data=y, show_regression=False, show_ci=False)
        assert fig is not None
        chart.clear()

    def test_too_few_points(self):
        """< 3 个点：不画回归线也不报错"""
        x = np.array([1.0, 2.0])
        y = np.array([3.0, 4.0])
        chart = ScatterPlot(ChartConfig())
        fig = chart.draw(x_data=x, y_data=y)
        assert fig is not None
        chart.clear()

    def test_all_same_x(self):
        """所有 X 值相同：不崩溃，只显示散点"""
        x = np.array([5.0, 5.0, 5.0, 5.0])
        y = np.array([1.0, 2.0, 3.0, 4.0])
        chart = ScatterPlot(ChartConfig())
        fig = chart.draw(x_data=x, y_data=y)
        assert fig is not None
        chart.clear()


# ================================================================
# LineChart
# ================================================================

class TestLineChart:
    """折线图渲染测试"""

    def test_single_series(self):
        data = _make_single_series_gdata()
        chart = LineChart(ChartConfig())
        fig = chart.draw(data=data, error_type="SEM", show_points=True)
        assert fig is not None
        chart.clear()

    def test_multi_series(self):
        data = _make_multi_series_gdata()
        chart = LineChart(ChartConfig())
        fig = chart.draw(data=data, error_type="SD", show_points=True)
        assert fig is not None
        chart.clear()

    def test_no_points(self):
        data = _make_single_series_gdata()
        chart = LineChart(ChartConfig())
        fig = chart.draw(data=data, show_points=False)
        assert fig is not None
        chart.clear()

    def test_empty_data(self):
        gdata = GroupedData.from_wide_format([], [])
        chart = LineChart(ChartConfig())
        fig = chart.draw(data=gdata)
        assert fig is not None
        chart.clear()


# ================================================================
# DoseResponse
# ================================================================

class TestDoseResponseRendering:
    """剂量反应曲线渲染测试"""

    def _make_dose_data(self, n=10):
        rng = np.random.default_rng(42)
        x = np.linspace(-2, 2, n)
        y_true = 0.1 + 0.9 / (1 + 10 ** (-x))
        y = y_true + rng.normal(0, 0.02, n)
        return x, y

    def test_basic_plot(self):
        x, y = self._make_dose_data()
        chart = DoseResponse(ChartConfig())
        fig = chart.draw(x_data=x, y_data=y)
        assert fig is not None
        chart.clear()

    def test_fix_top_bottom(self):
        x, y = self._make_dose_data()
        chart = DoseResponse(ChartConfig())
        fig = chart.draw(x_data=x, y_data=y, fix_top=1.0, fix_bottom=0.0)
        assert fig is not None
        chart.clear()

    def test_too_few_points(self):
        """< 4 个点：不拟合只画散点"""
        x = np.array([0.0, 1.0, 2.0])
        y = np.array([0.2, 0.5, 0.8])
        chart = DoseResponse(ChartConfig())
        fig = chart.draw(x_data=x, y_data=y)
        assert fig is not None
        chart.clear()
