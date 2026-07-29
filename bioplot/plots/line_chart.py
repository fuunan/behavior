"""
折线图 —— 基于 GroupedData 的统一渲染
  - 单系列：一条均值折线 + 误差带 + 个体散点
  - 多系列：每条系列独立折线，颜色 + marker 形状区分
"""

import numpy as np
from .base_chart import BaseChart, ChartConfig
from .grouped_data import GroupedData


class LineChart(BaseChart):
    """分组折线图 + 误差带"""

    chart_type = "line"
    chart_label = "折线图 (Line)"

    # 多系列时用于区分不同线的 marker 形状（按顺序轮换）
    _MARKERS = ['o', 's', 'D', '^', 'v', '<', '>', 'p', 'h', '*']

    def __init__(self, config: ChartConfig | None = None):
        super().__init__(config)

    def do_draw(self, data: GroupedData,
                error_type: str = "SEM",
                show_points: bool = True):
        """核心绑图

        Parameters
        ----------
        data : GroupedData
            categories → X 轴位置（时间点/分组）
            series   → 不同折线（颜色 + marker 区分）
            values[category][series] → 该位置的重复观测值
        error_type : 误差类型 "SEM" / "SD" / "CI95"
        show_points : 是否叠加个体散点
        """
        ax = self.ax
        cfg = self.config
        palette = cfg.color_palette

        n_cats = data.n_categories
        n_series = data.n_series
        categories = data.categories
        x = np.arange(n_cats)

        # 将数据转为按系列组织：lines[series_index][cat_index] = np.ndarray
        series_lines = data.as_series_lines()

        for si in range(n_series):
            # ── 颜色 & marker：单系列用配置默认，多系列逐系列轮换 ──
            color = palette[si % len(palette)]
            if n_series > 1:
                marker = self._MARKERS[si % len(self._MARKERS)]
            else:
                marker = cfg.marker_style
            label = data.series_labels[si]

            # ── 逐类别计算均值 & 误差 ──
            means = np.full(n_cats, np.nan)
            errors = np.zeros(n_cats)
            valid_mask = np.zeros(n_cats, dtype=bool)

            for ci in range(n_cats):
                vals = series_lines[si][ci]
                vals = vals[~np.isnan(vals)]
                if len(vals) == 0:
                    continue
                means[ci] = np.mean(vals)
                n = len(vals)
                if n >= 2:
                    sd = np.std(vals, ddof=1)
                    if error_type == "SEM":
                        errors[ci] = sd / np.sqrt(n)
                    elif error_type == "CI95":
                        errors[ci] = 1.96 * sd / np.sqrt(n)
                    else:
                        errors[ci] = sd
                    valid_mask[ci] = True

            # ── 误差带 ──
            if valid_mask.any():
                x_valid = x[valid_mask]
                ax.fill_between(
                    x_valid,
                    means[valid_mask] - errors[valid_mask],
                    means[valid_mask] + errors[valid_mask],
                    color=color, alpha=cfg.grid_alpha * 0.8, zorder=2,
                )
                # 误差棒短线（叠加在误差带上方，更清晰）
                ax.errorbar(
                    x_valid, means[valid_mask], yerr=errors[valid_mask],
                    fmt='none', ecolor=color,
                    capsize=cfg.error_cap_size * 0.6,
                    linewidth=cfg.error_line_width, zorder=12,
                )

            # ── 均值折线 ──
            ax.plot(
                x, means, color=color, linewidth=cfg.line_width,
                marker=marker, markersize=cfg.marker_size,
                markerfacecolor=color,
                markeredgecolor=cfg.marker_edge_color,
                markeredgewidth=cfg.marker_edge_width,
                label=label, zorder=10, clip_on=True,
            )

            # ── 个体数据散点 ──
            if show_points:
                rng = np.random.default_rng(42 + si * 100)
                for ci in range(n_cats):
                    vals = series_lines[si][ci]
                    vals = vals[~np.isnan(vals)]
                    if len(vals) == 0:
                        continue
                    jx = x[ci] + rng.uniform(-cfg.individual_jitter, cfg.individual_jitter, len(vals))
                    ax.scatter(
                        jx, vals, color=color, alpha=cfg.individual_alpha,
                        s=cfg.marker_size * 2, zorder=6, edgecolors='none',
                    )

        # ── 公共坐标轴 ──
        ax.set_xticks(x)
        ax.set_xticklabels(categories, fontsize=cfg.tick_size)
        ax.set_xlabel(cfg.x_label or "", fontsize=cfg.label_size)
        ax.set_ylabel(cfg.y_label or "Value", fontsize=cfg.label_size)

        # ── 图例 ──
        if cfg.show_legend and n_series > 0:
            ax.legend(
                loc=cfg.legend_position, fontsize=cfg.legend_font_size,
                frameon=cfg.legend_frame,
            )

        # ── Y 轴范围 ──
        if cfg.y_min is None and cfg.y_max is None:
            all_vals = []
            for si in range(n_series):
                for ci in range(n_cats):
                    v = series_lines[si][ci]
                    all_vals.extend(v[~np.isnan(v)].tolist())
            if all_vals:
                y_min = min(all_vals) * 0.9 if min(all_vals) > 0 else min(all_vals) * 1.05
                ax.set_ylim(y_min, max(all_vals) * 1.1)
