"""
图表基类 —— 所有科学图表的父类
统一管理坐标轴、图例、主题应用、显著性标注、导出等功能

两种使用模式：
1. 独立模式：chart = BarChart(config); chart.draw(...) → 自建 Figure（用于导出）
2. 嵌入模式：chart.set_figure(canvas_fig, ax); chart.do_draw(...) → 在已有 Figure 上绑图（用于 UI 刷新）
"""

from dataclasses import dataclass, field
import matplotlib.pyplot as plt
import matplotlib as mpl
import numpy as np
from matplotlib.figure import Figure
from matplotlib.axes import Axes


@dataclass
class ChartConfig:
    """图表配置（对标 GraphPad Prism 的 Format Graph 对话框）"""
    # ---- 图表基础 ----
    figure_width: float = 6.0
    figure_height: float = 4.5
    dpi: int = 100
    figure_facecolor: str = "#FFFFFF"
    axes_facecolor: str = "#FFFFFF"
    axes_edgecolor: str = "#333333"

    # ---- 坐标轴 ----
    x_label: str = ""
    y_label: str = ""
    title: str = ""
    x_min: float | None = None
    x_max: float | None = None
    y_min: float | None = None
    y_max: float | None = None

    # ---- 脊柱 ----
    spine_width: float = 1.0
    spine_top_visible: bool = False
    spine_right_visible: bool = False

    # ---- 刻度 ----
    tick_direction: str = "in"       # in / out / inout
    tick_length: float = 4.0

    # ---- 网格 ----
    x_grid: bool = False
    y_grid: bool = True
    grid_color: str = "#DDDDDD"
    grid_linestyle: str = "--"        # - / -- / -. / :
    grid_alpha: float = 0.3
    grid_line_width: float = 0.5

    # ---- 字体 ----
    font_size: int = 11
    title_size: int = 14
    label_size: int = 12
    tick_size: int = 10

    # ---- 颜色 ----
    color_palette: list = field(default_factory=lambda: [
        "#E64B35", "#4DBBD5", "#00A087", "#3C5488",
        "#F39B7F", "#8491B4", "#91D1C2", "#DC0000",
    ])

    # ---- 主线 ----
    line_width: float = 2.0

    # ---- 散点 ----
    scatter_alpha: float = 0.8

    # ---- 个体数据 ----
    individual_alpha: float = 0.3
    individual_line_width: float = 0.8
    individual_jitter: float = 0.1     # 个体散点 jitter 宽度

    # ---- 标记 ----
    marker_style: str = "o"          # o / s / D / ^ / v
    marker_size: int = 6
    marker_edge_width: float = 0.5
    marker_edge_color: str = "#FFFFFF"

    # ---- 图例 ----
    show_legend: bool = True
    legend_position: str = "upper right"
    legend_font_size: int = 9
    legend_frame: bool = False

    # ---- 误差棒 ----
    error_cap_size: float = 3.0
    error_line_width: float = 1.0

    def to_matplotlib_rcparams(self) -> dict:
        """转换为 matplotlib rcParams 字典"""
        return {
            "font.size": self.font_size,
            "axes.titlesize": self.title_size,
            "axes.labelsize": self.label_size,
            "xtick.labelsize": self.tick_size,
            "ytick.labelsize": self.tick_size,
            "legend.fontsize": self.legend_font_size,
            "figure.dpi": self.dpi,
        }


class BaseChart:
    """
    图表基类 —— 所有图表继承此类

    子类只需实现 do_draw() 方法（核心绑图逻辑）
    draw() 方法负责管理 Figure/Axes 生命周期
    """

    chart_type: str = "base"
    chart_label: str = "基础图表"

    def __init__(self, config: ChartConfig | None = None):
        self.config = config or ChartConfig()
        self.fig: Figure | None = None
        self.ax: Axes | None = None
        self._owns_figure = False  # 是否自己创建的 Figure（独立模式）

    # ========================================
    # 嵌入模式：在已有 Figure 上绑图（UI 刷新用）
    # ========================================

    def set_figure(self, fig: Figure, ax: Axes):
        """设置外部提供的 Figure 和 Axes，不拥有所有权"""
        self.fig = fig
        self.ax = ax
        self._owns_figure = False
        self._apply_style()

    # ========================================
    # 独立模式：自建 Figure（导出/测试用）
    # ========================================

    def create_figure(self) -> tuple[Figure, Axes]:
        """创建独立的 Figure 和 Axes，应用基础样式"""
        self.fig, self.ax = plt.subplots(
            figsize=(self.config.figure_width, self.config.figure_height),
            dpi=self.config.dpi,
        )
        self._owns_figure = True
        self._apply_style()
        return self.fig, self.ax

    # ========================================
    # 样式应用
    # ========================================

    def _apply_style(self):
        """将 ChartConfig 应用到当前 Axes"""
        ax = self.ax
        if ax is None:
            return
        cfg = self.config

        # 标题、轴标签
        ax.set_title(cfg.title, fontsize=cfg.title_size, fontweight="bold")
        ax.set_xlabel(cfg.x_label, fontsize=cfg.label_size)
        ax.set_ylabel(cfg.y_label, fontsize=cfg.label_size)

        # 坐标区背景色
        ax.set_facecolor(cfg.axes_facecolor)

        # 网格（显式开关，避免旧状态残留）
        ax.grid(False)  # 先全部关闭
        if cfg.y_grid:
            ax.grid(axis='y', visible=True, alpha=cfg.grid_alpha,
                    linestyle=cfg.grid_linestyle, linewidth=cfg.grid_line_width,
                    color=cfg.grid_color)
        if cfg.x_grid:
            ax.grid(axis='x', visible=True, alpha=cfg.grid_alpha,
                    linestyle=cfg.grid_linestyle, linewidth=cfg.grid_line_width,
                    color=cfg.grid_color)

        # 坐标轴范围
        if cfg.x_min is not None or cfg.x_max is not None:
            ax.set_xlim(cfg.x_min, cfg.x_max)
        if cfg.y_min is not None or cfg.y_max is not None:
            ax.set_ylim(cfg.y_min, cfg.y_max)

        # 脊柱可见性 + 粗细
        ax.spines["top"].set_visible(cfg.spine_top_visible)
        ax.spines["right"].set_visible(cfg.spine_right_visible)
        for sp in ["left", "bottom"]:
            ax.spines[sp].set_linewidth(cfg.spine_width)
        ax.spines["left"].set_color(cfg.axes_edgecolor)
        ax.spines["bottom"].set_color(cfg.axes_edgecolor)

        # 刻度
        ax.tick_params(axis='both', direction=cfg.tick_direction,
                       length=cfg.tick_length, width=cfg.spine_width,
                       labelsize=cfg.tick_size)

    # ========================================
    # 绑图接口
    # ========================================

    def draw(self, **kwargs) -> Figure:
        """
        独立模式入口：自建 Figure → 绑图 → 返回 Figure

        如果已通过 set_figure() 设置了外部 Figure，则直接在外部 Figure 上绑定
        这保证了嵌入模式和独立模式都能工作
        """
        if self.fig is None or self.ax is None:
            self.create_figure()
        elif not self._owns_figure:
            # 外部 Figure，清空旧的 axes（clear 会移除所有 axes）
            self.fig.clear()
            self.ax = self.fig.add_subplot(111)
            self._apply_style()

        self.do_draw(**kwargs)

        if self._owns_figure:
            self.fig.tight_layout()

        return self.fig

    def do_draw(self, **kwargs):
        """子类重写：核心绑图逻辑（假设 self.fig 和 self.ax 已就绪）"""
        raise NotImplementedError

    # ========================================
    # 显著性标注
    # ========================================

    def add_significance(self, group_pairs: list[tuple[int, int]],
                         p_values: list[float],
                         y_offset: float = 0.05,
                         label_mode: str = "stars",
                         auto_offset: bool = True):
        """
        添加显著性标注横线和标注文字

        Parameters:
        -----------
        group_pairs : [(0, 1), (0, 2), ...] 要比较的分组索引对
        p_values : [0.03, 0.001, ...] 对应的 p 值
        y_offset : 每组比较线之间的垂直偏移比例（auto_offset=True 时自动计算）
        label_mode : "stars" 只显示星号 / "pvalue" 只显示 p 值 / "both" 两者都显示
        auto_offset : 是否自动计算合适的 y_offset（考虑图例位置避免重叠）
        """
        ax = self.ax
        if ax is None:
            return

        # 输入长度一致性校验
        if len(group_pairs) != len(p_values):
            raise ValueError(
                f"group_pairs 长度 ({len(group_pairs)}) 与 p_values 长度 "
                f"({len(p_values)}) 不一致"
            )

        y_min, y_max = ax.get_ylim()
        y_range = y_max - y_min

        # ---- 自动偏移计算：检测图例位置 ----
        if auto_offset:
            legend = ax.get_legend()
            if legend is not None and legend.get_visible():
                # 图例在上方时增加额外空间
                legend_loc = legend._loc if hasattr(legend, '_loc') else 2  # default upper right
                if isinstance(legend_loc, str):
                    loc_map = {
                        'upper right': 1, 'upper left': 2, 'upper center': 9,
                        'lower left': 3, 'lower right': 4, 'lower center': 8,
                        'right': 5, 'center left': 6, 'center right': 7,
                        'center': 10,
                    }
                    legend_loc = loc_map.get(legend_loc, 2)
                if legend_loc in (1, 2, 9):  # 图例在右上/左上/中上
                    y_offset = max(y_offset, 0.08)
            # 多组比较时增加堆叠偏移
            if len(group_pairs) > 1:
                y_offset = max(y_offset, 0.06)

        # 起始标注线高度：从数据最大值上方开始
        bar_height = y_max + y_range * 0.05

        for i, ((g1, g2), p) in enumerate(zip(group_pairs, p_values)):
            line_y = bar_height + y_range * y_offset * i

            ax.plot([g1, g1, g2, g2],
                    [line_y - y_range * 0.01, line_y, line_y,
                     line_y - y_range * 0.01],
                    lw=1.0, color='black', clip_on=False)

            # 根据 label_mode 生成标注文字
            if label_mode == "pvalue":
                label = f"p = {self._format_p_value(p)}"
            elif label_mode == "both":
                stars = self._p_to_stars(p)
                label = f"{stars}\np = {self._format_p_value(p)}"
            else:  # "stars"
                label = self._p_to_stars(p)

            ax.text((g1 + g2) / 2, line_y + y_range * 0.005,
                    label, ha='center', va='bottom',
                    fontsize=self.config.font_size, fontweight='bold',
                    linespacing=1.2)

        if group_pairs:
            # Keep the significance bracket and its two-line label inside the
            # axes.  Otherwise bbox_inches may place them over the title.
            last_line_y = bar_height + y_range * y_offset * (len(group_pairs) - 1)
            ax.set_ylim(y_min, max(ax.get_ylim()[1], last_line_y + y_range * 0.14))

    @staticmethod
    def _p_to_stars(p: float) -> str:
        """p 值 → 星号"""
        if p < 0.0001:
            return "****"
        elif p < 0.001:
            return "***"
        elif p < 0.01:
            return "**"
        elif p < 0.05:
            return "*"
        return "ns"

    @staticmethod
    def _format_p_value(p: float) -> str:
        """格式化 p 值为短字符串（不含前缀）"""
        if p < 0.0001:
            return "< 0.0001"
        elif p < 0.001:
            return f"{p:.2e}"
        elif p < 0.01:
            return f"{p:.4f}"
        else:
            return f"{p:.4f}"

    def add_individual_points(self, data: list[np.ndarray], x_positions: list[float],
                               jitter: float = 0.1, color: str | None = None,
                               alpha: float | None = None, size: float | None = None):
        """在柱状图/箱线图上叠加个体数据点（蜂群散点效果）"""
        ax = self.ax
        if ax is None:
            return
        cfg = self.config
        edge_c = cfg.marker_edge_color
        if color is None:
            color = cfg.axes_edgecolor
        if alpha is None:
            alpha = cfg.individual_alpha
        if size is None:
            # Matplotlib scatter uses marker area (pt²), while boxplot uses a
            # linear marker size.  Squaring here gives all individual mice the
            # same apparent diameter across chart types.
            size = float(cfg.marker_size ** 2)
        for i, (vals, x) in enumerate(zip(data, x_positions)):
            if len(vals) == 0:
                continue
            jittered_x = np.random.default_rng(42 + i).uniform(
                -jitter, jitter, size=len(vals)
            ) + x
            ax.scatter(jittered_x, vals, color=color, alpha=alpha,
                       s=size, zorder=10, edgecolors=edge_c,
                       linewidth=cfg.marker_edge_width)

    def add_sample_annotations(self, x_positions: list[float], n_list: list[int]):
        """添加样本量注释（n= 标签）"""
        ax = self.ax
        if ax is None:
            return
        # Keep sample size on its own row below tick labels and reserve a
        # separate row for the X-axis title.  The previous -0.04 position
        # overlapped labels such as HET/WT in compact multi-panel figures.
        ax.xaxis.labelpad = max(float(ax.xaxis.labelpad), 30.0)
        for x_pos, n_val in zip(x_positions, n_list):
            # y uses the axes coordinate system here (0=bottom, 1=top).
            # Multiplying it by the data-space y limit can place the label
            # hundreds of axes-heights below the chart and make bbox_inches
            # expand a normal figure into a gigantic blank image.
            ax.text(x_pos, -0.13, f"n={n_val}",
                    ha='center', va='top',
                    fontsize=self.config.tick_size - 1,
                    color='#666666', transform=ax.get_xaxis_transform())

    # ========================================
    # 主题 / 导出 / 清理
    # ========================================

    def apply_theme(self, theme_dict: dict):
        """从 JSON 主题文件应用样式"""
        rc = self.config.to_matplotlib_rcparams()
        rc.update(theme_dict)
        plt.rcParams.update(rc)

    def export(self, path: str, fmt: str = "pdf", dpi: int = 300):
        """导出图表为出版级矢量/位图格式"""
        if self.fig is None:
            return
        self.fig.savefig(path, format=fmt, dpi=dpi,
                         bbox_inches='tight', transparent=False)

    def clear(self):
        """清除图表（仅关闭自己创建的 Figure）"""
        if self._owns_figure and self.fig:
            plt.close(self.fig)
        self.fig = None
        self.ax = None
        self._owns_figure = False
