"""
测试图表基类 —— ChartConfig / BaseChart 配置与样式
"""
import matplotlib
matplotlib.use("Agg")  # 无头模式，不弹窗

import numpy as np
from bioplot.plots.base_chart import BaseChart, ChartConfig
from bioplot.plots.grouped_data import GroupedData


class TestChartConfig:
    """ChartConfig 数据类测试"""

    def test_default_values(self):
        cfg = ChartConfig()
        assert cfg.figure_width == 6.0
        assert cfg.figure_height == 4.5
        assert cfg.dpi == 100
        assert cfg.font_size == 11
        assert cfg.line_width == 2.0
        assert len(cfg.color_palette) == 8

    def test_to_matplotlib_rcparams(self):
        cfg = ChartConfig(font_size=14, title_size=18)
        params = cfg.to_matplotlib_rcparams()
        assert params["font.size"] == 14
        assert params["axes.titlesize"] == 18


class TestBaseChartLifecycle:
    """图表生命周期测试"""

    def test_create_figure_standalone(self):
        chart = BaseChart(ChartConfig())
        fig, ax = chart.create_figure()
        assert fig is not None
        assert ax is not None
        assert chart._owns_figure
        chart.clear()

    def test_set_figure_embedded(self):
        chart = BaseChart(ChartConfig())
        fig, ax = chart.create_figure()
        chart.clear()
        chart.set_figure(fig, ax)
        assert chart.fig is fig
        assert chart.ax is ax
        assert not chart._owns_figure

    def test_draw_standalone(self):
        """独立 draw 应创建 Figure 并返回"""
        chart = BaseChart(ChartConfig())

        class _TestChart(BaseChart):
            chart_type = "test"
            chart_label = "测试"

            def do_draw(self, **kwargs):
                self.ax.text(0.5, 0.5, "Hello", ha="center", transform=self.ax.transAxes)

        chart = _TestChart(ChartConfig())
        fig = chart.draw()
        assert fig is not None
        chart.clear()

    def test_clear(self):
        chart = BaseChart(ChartConfig())
        chart.create_figure()
        chart.clear()
        assert chart.fig is None
        assert chart.ax is None
        assert not chart._owns_figure

    def test_export_png(self):
        """导出为 PNG"""
        import tempfile, os
        class _TestChart(BaseChart):
            chart_type = "test"
            chart_label = "测试"

            def do_draw(self, **kwargs):
                self.ax.plot([0, 1], [0, 1])

        chart = _TestChart(ChartConfig())
        chart.draw()
        out_dir = tempfile.mkdtemp()
        out = os.path.join(out_dir, "test.png")
        chart.export(out, fmt="png", dpi=100)
        assert os.path.exists(out)
        chart.clear()


class TestBaseChartHelpers:
    """辅助方法测试"""

    def test_p_to_stars(self):
        assert BaseChart._p_to_stars(0.5) == "ns"
        assert BaseChart._p_to_stars(0.03) == "*"
        assert BaseChart._p_to_stars(0.005) == "**"
        assert BaseChart._p_to_stars(0.0005) == "***"
        assert BaseChart._p_to_stars(0.00005) == "****"

    def test_format_p_value(self):
        assert BaseChart._format_p_value(0.5) == "0.5000"
        assert BaseChart._format_p_value(0.005) == "0.0050"
        assert BaseChart._format_p_value(0.0005) == "5.00e-04"
        assert BaseChart._format_p_value(0.00005) == "< 0.0001"

    def test_add_significance(self):
        """显著性标注不抛异常"""
        class _TestChart(BaseChart):
            chart_type = "test"
            chart_label = "测试"

            def do_draw(self, **kwargs):
                self.ax.bar([0, 1], [10, 20])
                self.add_significance(
                    group_pairs=[(0, 1)],
                    p_values=[0.001],
                    label_mode="stars",
                )

        chart = _TestChart(ChartConfig())
        chart.draw()
        # The bracket and its label must be included in the axes limits so
        # they cannot collide with the title during tight-bbox export.
        assert chart.ax.get_ylim()[1] > max(
            line.get_ydata().max() for line in chart.ax.lines
        )
        chart.clear()

    def test_add_significance_length_mismatch(self):
        """group_pairs 与 p_values 长度不一致 → ValueError"""
        import pytest
        class _TestChart(BaseChart):
            chart_type = "test"
            chart_label = "测试"

            def do_draw(self, **kwargs):
                self.ax.bar([0, 1], [10, 20])
                self.add_significance(
                    group_pairs=[(0, 1), (0, 2)],
                    p_values=[0.001],  # 长度不匹配
                )

        chart = _TestChart(ChartConfig())
        with pytest.raises(ValueError, match="不一致"):
            chart.draw()
        chart.clear()

    def test_add_individual_points(self):
        class _TestChart(BaseChart):
            chart_type = "test"
            chart_label = "测试"

            def do_draw(self, **kwargs):
                self.ax.bar([0, 1], [10, 20])
                data = [np.array([9.5, 10.3, 10.8]), np.array([19.0, 21.5])]
                self.add_individual_points(data, [0, 1])

        chart = _TestChart(ChartConfig())
        chart.draw()
        chart.clear()

    def test_add_sample_annotations(self):
        class _TestChart(BaseChart):
            chart_type = "test"
            chart_label = "测试"

            def do_draw(self, **kwargs):
                self.ax.bar([0, 1], [10, 20])
                self.add_sample_annotations([0, 1], [5, 3])

        chart = _TestChart(ChartConfig())
        chart.draw()
        annotation = next(text for text in chart.ax.texts if text.get_text() == "n=5")
        assert annotation.get_position()[1] == -0.13
        assert annotation.get_transform() is chart.ax.get_xaxis_transform()
        assert chart.ax.xaxis.labelpad >= 30
        chart.clear()
