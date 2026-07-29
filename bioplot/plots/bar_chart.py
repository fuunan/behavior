"""
柱状图 —— 基于 GroupedData 的统一渲染
  - 单系列：普通分组柱状图 + 个体散点
  - 多系列：组合柱状图（每组多根柱、图例区分）
"""

import numpy as np
from .base_chart import BaseChart, ChartConfig
from .grouped_data import GroupedData


class BarChart(BaseChart):
    chart_type = "bar"
    chart_label = "柱状图 (Bar Chart)"

    def __init__(self, config: ChartConfig | None = None):
        super().__init__(config)

    def do_draw(self, data: GroupedData,
                error_type: str = "SEM",
                show_points: bool = True):
        """核心绑图"""
        ax = self.ax
        cfg = self.config
        palette = cfg.color_palette

        n_cats = data.n_categories
        n_series = data.n_series
        categories = data.categories
        x = np.arange(n_cats)
        bar_width = 0.6

        # ---- 计算每条的均值和误差 ----
        means = np.zeros((n_cats, n_series))
        errors = np.zeros((n_cats, n_series))
        n_list = []
        for ci in range(n_cats):
            cat_n = 0
            for si in range(n_series):
                vals = data.values[ci][si]
                vals = vals[~np.isnan(vals)]
                n = len(vals)
                if si == 0:
                    cat_n = n
                if n == 0:
                    continue
                means[ci, si] = np.mean(vals)
                if n >= 2:
                    sd = np.std(vals, ddof=1)
                    if error_type == "SEM":
                        errors[ci, si] = sd / np.sqrt(n)
                    elif error_type == "CI95":
                        errors[ci, si] = 1.96 * sd / np.sqrt(n)
                    else:
                        errors[ci, si] = sd
            n_list.append(cat_n)

        if data.is_multi_series:
            # ---- 多系列组合柱状图 ----
            sub_w = bar_width / n_series
            for ci in range(n_cats):
                for si in range(n_series):
                    if np.isnan(means[ci, si]) and errors[ci, si] == 0:
                        continue
                    offset = (si - (n_series - 1) / 2) * sub_w
                    x_pos = x[ci] + offset
                    color = palette[si % len(palette)]
                    label = data.series_labels[si] if ci == 0 else None
                    ax.bar(x_pos, means[ci, si], width=sub_w * 0.85,
                           color=color, edgecolor=cfg.marker_edge_color,
                           linewidth=cfg.marker_edge_width,
                           label=label, zorder=3)
                    if errors[ci, si] > 0:
                        ax.errorbar(x_pos, means[ci, si], yerr=errors[ci, si],
                                    fmt='none', ecolor=cfg.axes_edgecolor,
                                    capsize=cfg.error_cap_size * 0.7,
                                    linewidth=cfg.error_line_width, zorder=15)
                    # ── 叠加个体散点 ──
                    if show_points:
                        vals = data.values[ci][si]
                        vals = vals[~np.isnan(vals)]
                        if len(vals) > 0:
                            rng = np.random.default_rng(42 + ci * 100 + si)
                            jx = x_pos + rng.uniform(-cfg.individual_jitter * sub_w, cfg.individual_jitter * sub_w, len(vals))
                            ax.scatter(jx, vals, color=color,
                                       alpha=cfg.individual_alpha,
                                       s=cfg.marker_size ** 2, zorder=10,
                                       edgecolors=cfg.marker_edge_color,
                                       linewidth=cfg.marker_edge_width)
            if cfg.show_legend and n_series > 1:
                ax.legend(loc=cfg.legend_position, fontsize=cfg.legend_font_size,
                         frameon=cfg.legend_frame)
            # 多系列模式也添加样本量注释
            self.add_sample_annotations(x.tolist(), n_list)
        else:
            # ---- 单系列普通柱状图 ----
            m = means[:, 0]
            e = errors[:, 0]
            ax.bar(x, m, width=bar_width,
                   color=[palette[i % len(palette)] for i in range(n_cats)],
                   edgecolor=cfg.marker_edge_color,
                   linewidth=cfg.marker_edge_width, zorder=3)
            ax.errorbar(x, m, yerr=e, fmt='none',
                        ecolor=cfg.axes_edgecolor, capsize=cfg.error_cap_size,
                        linewidth=cfg.error_line_width, zorder=15)
            if show_points:
                flat = data.get_flat_data()
                self.add_individual_points(flat, x.tolist())
            self.add_sample_annotations(x.tolist(), n_list)

        # ---- 公共轴 + y 范围 ----
        ax.set_xticks(x)
        ax.set_xticklabels(categories, fontsize=cfg.tick_size)
        ax.axhline(y=0, color='black', linewidth=0.8, zorder=1)
        if cfg.y_min is None and cfg.y_max is None and np.any(means):
            y_top = np.nanmax(means + errors) * 1.25
            y_bot = 0
            if np.any(means < 0):
                y_bot = np.nanmin(means - errors) * 1.15
            ax.set_ylim(y_bot, y_top)
