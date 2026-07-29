"""
散点图 + 线性回归 —— X-Y 数据可视化
支持：Pearson/Spearman 相关系数、线性回归线、95% 置信带
"""

import numpy as np
from scipy import stats as scipy_stats
from .base_chart import BaseChart, ChartConfig


class ScatterPlot(BaseChart):
    """X-Y 散点图 + 可选回归线 + 相关系数"""

    chart_type = "scatter"
    chart_label = "散点图 (Scatter)"

    def __init__(self, config: ChartConfig | None = None):
        super().__init__(config)

    def do_draw(self, x_data: np.ndarray, y_data: np.ndarray,
                group_name: str = "Data",
                show_regression: bool = True,
                show_ci: bool = True):
        """核心绑图逻辑"""
        ax = self.ax
        cfg = self.config

        # ---- 散点 ----
        ax.scatter(x_data, y_data, s=cfg.marker_size,
                   color=cfg.color_palette[0],
                   edgecolors=cfg.marker_edge_color,
                   linewidth=cfg.marker_edge_width, zorder=5,
                   alpha=cfg.scatter_alpha)

        # ---- 回归分析 ----
        if show_regression and len(x_data) >= 3:
            # 零方差保护：所有 X 值相同时跳过回归
            if np.allclose(x_data, x_data[0]):
                ax.text(0.5, 0.5, "X 值全部相同，\n无法计算回归",
                        ha='center', va='center', transform=ax.transAxes,
                        fontsize=cfg.font_size - 1, color='#999999')
            else:
                self._draw_regression(x_data, y_data, show_ci)

        # ---- 坐标轴 ----
        ax.set_xlabel(cfg.x_label or "X", fontsize=cfg.label_size)
        ax.set_ylabel(cfg.y_label or "Y", fontsize=cfg.label_size)

        # 轴范围微调（留 8% 边距）
        x_range = x_data.max() - x_data.min()
        y_range = y_data.max() - y_data.min()
        if x_range > 0:
            x_pad = x_range * 0.08
        else:
            x_pad = abs(x_data[0]) * 0.08 if len(x_data) > 0 else 0.1
        if y_range > 0:
            y_pad = y_range * 0.08
        else:
            y_pad = abs(y_data[0]) * 0.08 if len(y_data) > 0 else 0.1
        if cfg.x_min is None:
            ax.set_xlim(x_data.min() - x_pad, x_data.max() + x_pad)
        if cfg.y_min is None:
            ax.set_ylim(y_data.min() - y_pad, y_data.max() + y_pad)

    def _draw_regression(self, x_data: np.ndarray, y_data: np.ndarray,
                         show_ci: bool):
        """绘制回归线和置信带（内部方法）"""
        ax = self.ax
        cfg = self.config

        slope, intercept, r_value, p_value, std_err = scipy_stats.linregress(
            x_data, y_data
        )
        r_squared = r_value ** 2

        # 趋势线
        x_line = np.linspace(x_data.min(), x_data.max(), 100)
        y_line = slope * x_line + intercept
        ax.plot(x_line, y_line, color=cfg.color_palette[1],
                linewidth=cfg.line_width, zorder=4,
                label=f"y = {slope:.3f}x + {intercept:.3f}")

        # 95% 置信带
        if show_ci:
            n = len(x_data)
            x_mean = np.mean(x_data)
            x_sum_sq = np.sum((x_data - x_mean)**2)
            if x_sum_sq > 0:
                se_fit = std_err * np.sqrt(
                    1 / n + (x_line - x_mean)**2 / x_sum_sq
                )
                t_val = scipy_stats.t.ppf(0.975, n - 2)
                ci_band = t_val * se_fit
                ax.fill_between(x_line, y_line - ci_band, y_line + ci_band,
                                color=cfg.color_palette[1], alpha=cfg.grid_alpha,
                                zorder=3, label="95% CI")

        # 在图上标注统计结果
        stats_text = (
            f"Pearson r = {r_value:.3f}\n"
            f"R² = {r_squared:.3f}\n"
            f"p = {p_value:.4f}"
        )
        ax.text(0.03, 0.97, stats_text,
                transform=ax.transAxes,
                ha='left', va='top',
                fontsize=cfg.font_size - 1,
                color='#555555',
                bbox=dict(boxstyle='round,pad=0.4',
                          facecolor='white', alpha=0.8))
