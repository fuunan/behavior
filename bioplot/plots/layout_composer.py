"""
组合图排版引擎 —— 多图表网格布局 + 统一导出
对标 GraphPad Prism 的 Layout 页面，支持任意行列组合已有图表
"""

from dataclasses import dataclass, field
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
from matplotlib.figure import Figure
import numpy as np

from .base_chart import ChartConfig
from .grouped_data import GroupedData
from .bar_chart import BarChart
from .scatter_plot import ScatterPlot
from .box_plot import BoxPlot
from .line_chart import LineChart
from .dose_response import DoseResponse


@dataclass
class LayoutCell:
    """组合图中的一个子图单元格配置
    
    三种填充模式：
    1. 手动模式：通过 chart_type + table_name 自主选择渲染参数
    2. 快照模式：引用预先捕获的 LayoutSnapshot（继承已调好的样式）
    3. 图片模式：加载外部图片文件直接显示
    """
    chart_type: str = ""           # 留空 = 不显示
    table_name: str = ""           # 数据表名（手动模式）
    title: str = ""
    show_points: bool = True
    error_type: str = "SEM"
    # 剂量反应专属
    fix_top: float | None = None
    fix_bottom: float | None = None
    # 快照模式
    snapshot_index: int = -1       # -1 = 不使用，>=0 = 引用快照
    # 图片模式
    image_path: str = ""           # 外部图片文件路径

    @property
    def is_empty(self) -> bool:
        return not self.chart_type and not self.image_path

    @property
    def use_snapshot(self) -> bool:
        return self.snapshot_index >= 0

    @property
    def use_image(self) -> bool:
        return bool(self.image_path)


@dataclass
class LayoutSnapshot:
    """单图渲染状态快照 —— 在主界面调好样式后拍摄，用于组合图复用
    
    捕获内容：
    - 图表类型 + 完整的 ChartConfig（含所有已调参数）
    - 已构建的 GroupedData
    - 轴标签、误差类型等渲染参数
    """
    caption: str = ""                # 用户命名的快照名，如 "Fig1A 柱状图"
    chart_type: str = "bar"
    chart_config: ChartConfig = field(default_factory=ChartConfig)
    grouped_data: GroupedData | None = None
    x_label: str = ""
    y_label: str = ""
    error_type: str = "SEM"
    show_points: bool = True
    # 散点/剂量反应专属
    x_data: np.ndarray | None = None
    y_data: np.ndarray | None = None

    @property
    def is_xy_type(self) -> bool:
        return self.chart_type in ("scatter", "dose_response")


@dataclass
class LayoutConfig:
    """组合图全局配置"""
    rows: int = 2
    cols: int = 2
    figure_width: float = 12.0
    figure_height: float = 10.0
    dpi: int = 150
    hspace: float = 0.35          # 行间距
    wspace: float = 0.30          # 列间距
    shared_x: bool = False        # 共享 X 轴
    shared_y: bool = False        # 共享 Y 轴
    super_title: str = ""         # 组合图总标题
    super_title_size: int = 16
    cells: list[list[LayoutCell]] = field(default_factory=list)
    # 面板标签（A, B, C, D... 自动标注）
    panel_labels: bool = True
    panel_label_size: int = 14
    panel_label_weight: str = "bold"
    snapshots: list = field(default_factory=list)  # LayoutSnapshot 列表

    def get_cell(self, row: int, col: int) -> LayoutCell | None:
        """安全获取单元格配置"""
        if 0 <= row < len(self.cells) and 0 <= col < len(self.cells[row]):
            return self.cells[row][col]
        return None

    def resize(self, rows: int, cols: int):
        """调整网格大小，保留已有配置"""
        old_cells = self.cells
        self.rows = rows
        self.cols = cols
        self.cells = []
        for r in range(rows):
            row_cells = []
            for c in range(cols):
                if r < len(old_cells) and c < len(old_cells[r]):
                    row_cells.append(old_cells[r][c])
                else:
                    row_cells.append(LayoutCell())
            self.cells.append(row_cells)


# 图表类型 → 构造器映射
_CHART_CLASSES = {
    "bar": BarChart,
    "box": BoxPlot,
    "line": LineChart,
    "scatter": ScatterPlot,
    "dose_response": DoseResponse,
}

# 图表类型显示名
_CHART_LABELS = {
    "bar": "柱状图",
    "box": "箱线图",
    "line": "折线图",
    "scatter": "散点图",
    "dose_response": "剂量反应",
}


class LayoutComposer:
    """组合图排版引擎"""

    def __init__(self, layout: LayoutConfig, data_tables: dict[str, object],
                 chart_config: ChartConfig | None = None):
        """
        Parameters:
        -----------
        layout : 排版配置（含 snapshots）
        data_tables : {name: ColumnTable} 所有可用的数据表字典
        chart_config : 共享的图表样式配置（仅传统模式使用）
        """
        self.layout = layout
        self.data_tables = data_tables
        self.chart_config = chart_config or ChartConfig()
        self.fig: Figure | None = None
        self._axes: list[list] = []

    def render(self) -> Figure:
        """执行组合排版，返回含所有子图的 Figure"""
        n_rows = self.layout.rows
        n_cols = self.layout.cols

        # 创建 Figure + GridSpec
        self.fig = Figure(
            figsize=(self.layout.figure_width, self.layout.figure_height),
            dpi=self.layout.dpi,
            facecolor=self.chart_config.figure_facecolor,
        )

        gs = gridspec.GridSpec(
            n_rows, n_cols,
            figure=self.fig,
            hspace=self.layout.hspace,
            wspace=self.layout.wspace,
        )

        if self.layout.super_title:
            self.fig.suptitle(
                self.layout.super_title,
                fontsize=self.layout.super_title_size,
                fontweight="bold",
            )

        self._axes = []
        panel_labels = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"

        for r in range(n_rows):
            row_axes = []
            for c in range(n_cols):
                cell = self.layout.get_cell(r, c)
                ax = self.fig.add_subplot(gs[r, c])

                if cell and not cell.is_empty:
                    self._render_cell(ax, cell, r, c)

                # 面板标签
                if self.layout.panel_labels:
                    label_idx = r * n_cols + c
                    if label_idx < len(panel_labels):
                        ax.text(
                            -0.10, 1.05, panel_labels[label_idx],
                            transform=ax.transAxes,
                            fontsize=self.layout.panel_label_size,
                            fontweight=self.layout.panel_label_weight,
                            va='bottom', ha='right',
                        )

                row_axes.append(ax)
            self._axes.append(row_axes)

        # 应用间距
        self.fig.subplots_adjust(
            left=0.08, right=0.96, bottom=0.06, top=0.93
        )

        return self.fig

    def _render_cell(self, ax, cell: LayoutCell, row: int, col: int):
        """在指定 Axes 上渲染单个子图"""
        # --- 图片模式：直接显示外部图片 ---
        if cell.use_image:
            self._render_image(ax, cell)
            return

        # --- 快照模式：使用预捕获的完整渲染状态 ---
        if cell.use_snapshot:
            idx = cell.snapshot_index
            snapshots = self.layout.snapshots
            if 0 <= idx < len(snapshots):
                self._render_from_snapshot(ax, snapshots[idx], cell)
                return
            else:
                ax.text(0.5, 0.5, f"快照 #{idx} 不存在",
                        ha='center', va='center', transform=ax.transAxes,
                        fontsize=10, color='#999')
                return

        # --- 传统模式：从数据表重新渲染 ---
        # 获取数据表
        table = self.data_tables.get(cell.table_name)
        if table is None:
            ax.text(0.5, 0.5, f"数据表未找到:\n{cell.table_name}",
                    ha='center', va='center', transform=ax.transAxes,
                    fontsize=10, color='#999')
            return

        # 构建 GroupedData（宽格式 → 单系列）
        all_data = table.get_all_data()
        valid_indices = [i for i, d in enumerate(all_data) if len(d) > 0]
        if not valid_indices:
            ax.text(0.5, 0.5, "无有效数据",
                    ha='center', va='center', transform=ax.transAxes,
                    fontsize=10, color='#999')
            return
        valid_data = [all_data[i] for i in valid_indices]
        valid_names = [table.group_names[i] for i in valid_indices]
        gdata = GroupedData.from_wide_format(valid_data, valid_names)

        # 复制一份 chart_config 以支持每个单元格独立调整
        cfg = ChartConfig()
        # 将共享配置的关键参数复制过来
        for attr in ["color_palette", "font_size", "label_size", "tick_size",
                     "line_width", "marker_size", "marker_style",
                     "individual_alpha", "individual_jitter",
                     "spine_width", "spine_top_visible", "spine_right_visible",
                     "tick_direction", "tick_length",
                     "grid_color", "grid_linestyle", "grid_alpha", "grid_line_width",
                     "legend_frame", "legend_position", "legend_font_size",
                     "error_cap_size", "error_line_width", "scatter_alpha",
                     "dpi"]:
            if hasattr(self.chart_config, attr):
                setattr(cfg, attr, getattr(self.chart_config, attr))

        # 特化：散点图/剂量反应需要特殊处理
        if cell.chart_type in ("scatter", "dose_response"):
            if len(valid_data) >= 2:
                x_data = valid_data[0]
                y_data = valid_data[1]
            else:
                ax.text(0.5, 0.5, "散点/剂量反应需要至少2列数据",
                        ha='center', va='center', transform=ax.transAxes,
                        fontsize=9, color='#999')
                return

        try:
            chart_cls = _CHART_CLASSES.get(cell.chart_type)
            if chart_cls is None:
                ax.text(0.5, 0.5, f"未知图表:\n{cell.chart_type}",
                        ha='center', va='center', transform=ax.transAxes,
                        fontsize=10, color='#999')
                return

            chart = chart_cls(cfg)
            chart.set_figure(self.fig, ax)

            if cell.chart_type in ("scatter", "dose_response"):
                # XY 类型图表
                kwargs = dict(
                    x_data=x_data, y_data=y_data,
                    show_regression=True, show_ci=True,
                )
                if cell.chart_type == "dose_response":
                    kwargs["y_label"] = "Response"
                    kwargs["fix_top"] = cell.fix_top
                    kwargs["fix_bottom"] = cell.fix_bottom
                chart.do_draw(**kwargs)
            else:
                # 分组类型图表
                kwargs = dict(data=gdata,
                              error_type=cell.error_type,
                              show_points=cell.show_points)
                if cell.chart_type == "box":
                    kwargs["show_violin"] = True
                chart.do_draw(**kwargs)

            # 设置子图标题
            if cell.title:
                ax.set_title(cell.title, fontsize=cfg.title_size, fontweight="bold")

        except Exception as e:
            ax.text(0.5, 0.5, f"渲染失败:\n{str(e)[:60]}",
                    ha='center', va='center', transform=ax.transAxes,
                    fontsize=9, color='#E74C3C')

    def _render_from_snapshot(self, ax, snap: LayoutSnapshot, cell: LayoutCell):
        """使用快照的完整渲染状态直接绑图（继承主界面已调好的样式）"""
        cfg = snap.chart_config  # 直接使用快照中的完整配置

        try:
            chart_cls = _CHART_CLASSES.get(snap.chart_type)
            if chart_cls is None:
                return

            chart = chart_cls(cfg)
            chart.set_figure(self.fig, ax)

            if snap.is_xy_type:
                chart.do_draw(
                    x_data=snap.x_data, y_data=snap.y_data,
                    x_label=snap.x_label or "X",
                    y_label=snap.y_label or "Y",
                    show_regression=True, show_ci=True,
                )
            else:
                chart.do_draw(
                    data=snap.grouped_data,
                    error_type=snap.error_type,
                    show_points=snap.show_points,
                )

            # 子图标题
            title = cell.title or snap.caption
            if title:
                ax.set_title(title, fontsize=cfg.title_size, fontweight="bold")

        except Exception as e:
            ax.text(0.5, 0.5, f"快照渲染失败:\n{str(e)[:60]}",
                    ha='center', va='center', transform=ax.transAxes,
                    fontsize=9, color='#E74C3C')

    def _render_image(self, ax, cell: LayoutCell):
        """加载并显示外部图片"""
        try:
            from matplotlib.image import imread
            img = imread(cell.image_path)
            ax.imshow(img, aspect='auto')
            ax.axis('off')  # 图片模式关闭坐标轴
            if cell.title:
                ax.set_title(cell.title, fontsize=self.chart_config.title_size,
                             fontweight="bold")
        except FileNotFoundError:
            ax.text(0.5, 0.5, f"图片未找到:\n{cell.image_path}",
                    ha='center', va='center', transform=ax.transAxes,
                    fontsize=10, color='#E74C3C')
        except Exception as e:
            ax.text(0.5, 0.5, f"图片加载失败:\n{str(e)[:60]}",
                    ha='center', va='center', transform=ax.transAxes,
                    fontsize=9, color='#E74C3C')

    def export(self, path: str, fmt: str = "pdf", dpi: int = 300):
        """导出组合图为文件"""
        if self.fig is None:
            self.render()
        if self.fig:
            self.fig.savefig(path, format=fmt, dpi=dpi,
                             bbox_inches='tight', facecolor=self.fig.get_facecolor())

    def get_cell_axes(self, row: int, col: int):
        """获取指定单元格的 Axes（用于后续修改）"""
        if 0 <= row < len(self._axes) and 0 <= col < len(self._axes[row]):
            return self._axes[row][col]
        return None
