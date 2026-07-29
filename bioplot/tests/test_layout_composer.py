"""
测试组合图排版引擎 LayoutComposer
"""
import matplotlib
matplotlib.use("Agg")  # 无头模式

import numpy as np
import pandas as pd
from bioplot.plots.base_chart import ChartConfig
from bioplot.plots.grouped_data import GroupedData
from bioplot.plots.layout_composer import (
    LayoutConfig, LayoutCell, LayoutSnapshot, LayoutComposer,
)
from bioplot.core.table_models import ColumnTable


def _make_table(name="Test", groups=("Ctrl", "Treat")):
    """创建测试用 ColumnTable"""
    df = pd.DataFrame({"Ctrl": [1.0, 2.0, 3.0], "Treat": [4.0, 5.0, 6.0]})
    return ColumnTable.from_dataframe(df, name)


def _make_base_config() -> LayoutConfig:
    """基础 2x2 排版配置"""
    cfg = LayoutConfig(rows=2, cols=2)
    cfg.resize(2, 2)
    return cfg


class TestLayoutConfig:
    """LayoutConfig 配置测试"""

    def test_default_values(self):
        cfg = LayoutConfig()
        assert cfg.rows == 2
        assert cfg.cols == 2
        assert cfg.figure_width == 12.0
        assert cfg.figure_height == 10.0
        assert cfg.panel_labels

    def test_resize_preserve(self):
        cfg = _make_base_config()
        # 在 (0, 0) 放置一个柱状图
        cell = LayoutCell(chart_type="bar", table_name="Test", title="Fig A")
        cfg.cells[0][0] = cell
        # 展开到 3x3
        cfg.resize(3, 3)
        assert cfg.rows == 3
        assert cfg.cols == 3
        assert cfg.get_cell(0, 0).chart_type == "bar"
        assert cfg.get_cell(0, 0).title == "Fig A"
        # 新增单元格为空
        cell_new = cfg.get_cell(2, 2)
        assert cell_new.is_empty

    def test_get_cell_out_of_bounds(self):
        cfg = _make_base_config()
        assert cfg.get_cell(99, 99) is None


class TestLayoutCell:
    """LayoutCell 数据类测试"""

    def test_is_empty(self):
        empty = LayoutCell()
        assert empty.is_empty
        filled = LayoutCell(chart_type="bar", table_name="Data")
        assert not filled.is_empty

    def test_image_mode(self):
        cell = LayoutCell(image_path="test.png")
        assert cell.use_image
        assert not cell.use_snapshot

    def test_snapshot_mode(self):
        cell = LayoutCell(snapshot_index=0)
        assert cell.use_snapshot
        assert cell.is_empty  # chart_type 为空所以 is_empty=True


class TestLayoutComposer:
    """组合排版渲染测试"""

    def test_render_2x2_grid(self):
        """2x2 网格：4 格都放柱状图"""
        cfg = _make_base_config()
        for r in range(2):
            for c in range(2):
                cfg.cells[r][c] = LayoutCell(
                    chart_type="bar", table_name="Test",
                    title=f"Panel {r},{c}"
                )

        tables = {"Test": _make_table()}
        composer = LayoutComposer(cfg, tables)
        fig = composer.render()
        assert fig is not None
        assert len(fig.axes) == 4

    def test_render_empty_cells(self):
        """空单元格应保留空白 Axes"""
        cfg = _make_base_config()
        cfg.cells[0][0] = LayoutCell(chart_type="bar", table_name="Test")
        # 其余三个为空

        tables = {"Test": _make_table()}
        composer = LayoutComposer(cfg, tables)
        fig = composer.render()
        assert fig is not None

    def test_render_panel_labels(self):
        """面板标签 A/B/C/D 自动标注"""
        cfg = _make_base_config()
        for r in range(2):
            for c in range(2):
                cfg.cells[r][c] = LayoutCell(chart_type="bar", table_name="Test")

        tables = {"Test": _make_table()}
        composer = LayoutComposer(cfg, tables)
        fig = composer.render()
        assert fig is not None

    def test_render_missing_table(self):
        """引用不存在的数据表 → 显示错误文本"""
        cfg = _make_base_config()
        cfg.cells[0][0] = LayoutCell(chart_type="bar", table_name="Ghost")

        composer = LayoutComposer(cfg, {})
        fig = composer.render()
        assert fig is not None

    def test_render_super_title(self):
        cfg = LayoutConfig(rows=1, cols=1, super_title="Figure 1")
        cfg.resize(1, 1)
        cfg.cells[0][0] = LayoutCell(chart_type="bar", table_name="Test")

        tables = {"Test": _make_table()}
        composer = LayoutComposer(cfg, tables)
        fig = composer.render()
        assert fig is not None

    def test_render_from_snapshot(self):
        """快照模式渲染"""
        gdata = GroupedData.from_wide_format(
            [np.array([1.0, 2.0, 3.0]), np.array([4.0, 5.0, 6.0])],
            ["A", "B"],
        )
        snap = LayoutSnapshot(
            caption="MySnap",
            chart_type="bar",
            chart_config=ChartConfig(),
            grouped_data=gdata,
            x_label="Group", y_label="Value",
        )

        cfg = LayoutConfig(rows=1, cols=1, panel_labels=False)
        cfg.resize(1, 1)
        cfg.snapshots = [snap]
        cfg.cells[0][0] = LayoutCell(snapshot_index=0, title="Snapshot Test")

        composer = LayoutComposer(cfg, {})
        fig = composer.render()
        assert fig is not None

    def test_render_scatter_in_layout(self):
        """组合图中的散点图"""
        # 需要 2 列数据
        df = pd.DataFrame({"X": [1.0, 2.0, 3.0, 4.0], "Y": [2.0, 4.0, 6.0, 8.0]})
        table = ColumnTable.from_dataframe(df, "ScatterData")

        cfg = LayoutConfig(rows=1, cols=1)
        cfg.resize(1, 1)
        cfg.cells[0][0] = LayoutCell(chart_type="scatter", table_name="ScatterData")

        tables = {"ScatterData": table}
        composer = LayoutComposer(cfg, tables)
        fig = composer.render()
        assert fig is not None

    def test_export(self):
        """导出为 PNG"""
        import tempfile, os
        cfg = LayoutConfig(rows=1, cols=1)
        cfg.resize(1, 1)
        cfg.cells[0][0] = LayoutCell(chart_type="bar", table_name="Test")

        tables = {"Test": _make_table()}
        composer = LayoutComposer(cfg, tables)
        composer.render()
        out_dir = tempfile.mkdtemp()
        out = os.path.join(out_dir, "layout.png")
        composer.export(out, fmt="png", dpi=100)
        assert os.path.exists(out)

    def test_render_unknown_chart_type(self):
        """未知图表类型 → 显示错误文本"""
        cfg = LayoutConfig(rows=1, cols=1)
        cfg.resize(1, 1)
        cfg.cells[0][0] = LayoutCell(chart_type="nonexistent", table_name="Test")

        tables = {"Test": _make_table()}
        composer = LayoutComposer(cfg, tables)
        fig = composer.render()
        assert fig is not None
