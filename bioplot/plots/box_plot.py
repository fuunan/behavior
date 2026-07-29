"""
箱线图 —— 基于 GroupedData 的统一渲染
  - 单系列：一组一个箱体，颜色区分
  - 多系列：每组内多个箱体并列（组合箱线图），图例区分
"""

import numpy as np
from matplotlib.patches import Patch
from .base_chart import BaseChart, ChartConfig
from .grouped_data import GroupedData


class BoxPlot(BaseChart):
    """分组箱线图 + 可选 Violin + 蜂群散点"""

    chart_type = "box"
    chart_label = "箱线图 (Box Plot)"

    def __init__(self, config: ChartConfig | None = None):
        super().__init__(config)

    def do_draw(self, data: GroupedData,
                show_violin: bool = True,
                show_points: bool = True,
                show_outliers: bool = True):
        """核心绑图

        Parameters
        ----------
        data : GroupedData
            categories → X 轴分组
            series     → 数据系列（多系列 = 每组内多个箱）
            values[cat][series] → 该位置的值
        show_violin : 是否叠加 Violin 图
        show_points : 是否叠加蜂群散点
        show_outliers : 是否标注异常值（> 1.5 IQR）
        """
        ax = self.ax
        cfg = self.config
        palette = cfg.color_palette

        n_cats = data.n_categories
        n_series = data.n_series
        categories = data.categories
        x = np.arange(n_cats)

        # 空数据保护：无分类时直接返回
        if n_cats == 0:
            return

        if data.is_multi_series:
            # ════════════════════════════════════════════
            # 多系列：组合箱线图（每组内多箱并列，图例区分）
            # ════════════════════════════════════════════
            gap = 0.15                # 组间空隙
            total_w = 0.70            # 该组所有箱体总宽度
            box_w = total_w / n_series

            for ci in range(n_cats):
                for si in range(n_series):
                    vals = data.values[ci][si]
                    vals = vals[~np.isnan(vals)]
                    if len(vals) == 0:
                        continue

                    offset = (si - (n_series - 1) / 2) * box_w
                    pos = x[ci] + offset
                    color = palette[si % len(palette)]

                    bp = ax.boxplot(
                        [vals],
                        positions=[pos],
                        widths=box_w * 0.75,
                        patch_artist=True,
                        showfliers=show_outliers,
                        boxprops=dict(
                            facecolor=color, edgecolor=cfg.axes_edgecolor,
                            linewidth=cfg.spine_width, alpha=0.75, zorder=6,
                        ),
                        whiskerprops=dict(
                            color=cfg.axes_edgecolor, linewidth=cfg.spine_width, zorder=6,
                        ),
                        capprops=dict(
                            color=cfg.axes_edgecolor, linewidth=cfg.spine_width, zorder=6,
                        ),
                        medianprops=dict(
                            color='white', linewidth=1.5, zorder=7,
                        ),
                        flierprops=dict(
                            marker=cfg.marker_style, markerfacecolor=color,
                            markersize=cfg.marker_size * 0.7, alpha=0.5, zorder=8,
                        ),
                    )

                    # ── 个体散点（蜂群效果，每箱内偏置）──
                    if show_points:
                        rng = np.random.default_rng(42 + ci * 100 + si)
                        jx = np.full(len(vals), pos) + rng.uniform(
                            -box_w * 0.2, box_w * 0.2, len(vals)
                        )
                        ax.scatter(
                            jx, vals, color=color, alpha=cfg.individual_alpha,
                            s=cfg.marker_size ** 2, zorder=9,
                            edgecolors=cfg.marker_edge_color,
                            linewidth=cfg.marker_edge_width,
                        )

            # ── X 轴刻度放在组中心 ──
            ax.set_xticks(x)
            ax.set_xticklabels(categories, fontsize=cfg.tick_size)

            # ── 图例 ──
            if cfg.show_legend:
                handles = [
                    Patch(facecolor=palette[i % len(palette)], alpha=0.75,
                          label=data.series_labels[i])
                    for i in range(n_series)
                ]
                ax.legend(
                    handles=handles,
                    loc=cfg.legend_position, fontsize=cfg.legend_font_size,
                    frameon=cfg.legend_frame,
                )

        else:
            # ════════════════════════════════════════════
            # 单系列：普通分组箱线图
            # ════════════════════════════════════════════
            flat_data = []
            for ci in range(n_cats):
                d = data.values[ci][0]
                flat_data.append(d[~np.isnan(d)] if len(d) > 0 else [np.nan])

            # ── Violin 背景 ──
            if show_violin:
                violin_parts = ax.violinplot(
                    flat_data,
                    positions=x.tolist(),
                    showmeans=False,
                    showmedians=False,
                    showextrema=False,
                    widths=0.7,
                )
                for i, body in enumerate(violin_parts['bodies']):
                    body.set_facecolor(palette[i % len(palette)])
                    body.set_alpha(0.25)
                    body.set_edgecolor('none')

            # ── 箱线图 ──
            bp = ax.boxplot(
                flat_data,
                positions=x.tolist(),
                widths=0.45,
                patch_artist=True,
                showfliers=show_outliers,
                boxprops=dict(
                    facecolor=cfg.axes_facecolor,
                    edgecolor=cfg.axes_edgecolor,
                    linewidth=cfg.spine_width, zorder=6,
                ),
                whiskerprops=dict(
                    color=cfg.axes_edgecolor,
                    linewidth=cfg.spine_width, zorder=6,
                ),
                capprops=dict(
                    color=cfg.axes_edgecolor,
                    linewidth=cfg.spine_width, zorder=6,
                ),
                medianprops=dict(
                    color=palette[3 % len(palette)],
                    linewidth=cfg.line_width, zorder=7,
                ),
                flierprops=dict(
                    marker=cfg.marker_style,
                    markerfacecolor=cfg.axes_edgecolor,
                    markersize=cfg.marker_size, alpha=cfg.individual_alpha, zorder=8,
                ),
            )

            # 箱体边框用色板颜色
            for i, box in enumerate(bp['boxes']):
                box.set_facecolor(cfg.axes_facecolor)
                box.set_edgecolor(palette[i % len(palette)])
                box.set_linewidth(cfg.spine_width)

            # ── 个体散点 ──
            if show_points:
                expanded = [data.values[ci][0] for ci in range(n_cats)]
                self.add_individual_points(expanded, x.tolist(), jitter=cfg.individual_jitter * 1.5)

            # ── X 轴 ──
            ax.set_xticks(x)
            ax.set_xticklabels(categories, fontsize=cfg.tick_size)

        # ── 公共: Y 轴标签 & 范围 ──
        ax.set_ylabel(cfg.y_label or "Value", fontsize=cfg.label_size)

        if cfg.y_min is None and cfg.y_max is None:
            all_vals = []
            for ci in range(n_cats):
                for si in range(n_series):
                    v = data.values[ci][si]
                    all_vals.extend(v[~np.isnan(v)].tolist())
            if all_vals:
                ax.set_ylim(min(all_vals) * 0.95, max(all_vals) * 1.1)
            else:
                ax.set_ylim(0, 1)  # 空数据时使用默认范围
