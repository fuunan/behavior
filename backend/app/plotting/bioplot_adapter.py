"""将 BioPlot 的绘图与统计核心适配为无界面服务。"""
from __future__ import annotations

from dataclasses import asdict
import math
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")

import numpy as np
from matplotlib import font_manager
import matplotlib.pyplot as plt

from bioplot.plots import BarChart, BoxPlot, ChartConfig, GroupedData, LineChart
from bioplot.stats import (
    kruskal_wallis,
    mann_whitney_u,
    one_way_anova,
    unpaired_ttest,
)
from backend.app.plotting.metric_catalog import metric_info, metric_info_english


THEME_PALETTES = {
    "Nature": [
        "#E64B35", "#4DBBD5", "#00A087", "#3C5488",
        "#F39B7F", "#8491B4", "#91D1C2", "#DC0000",
    ],
    "Nature Wong": [
        "#E69F00", "#56B4E9", "#009E73", "#F0E442",
        "#0072B2", "#D55E00", "#CC79A7", "#000000",
    ],
    "Science": [
        "#D62728", "#1F77B4", "#2CA02C", "#9467BD",
        "#8C564B", "#E377C2", "#7F7F7F", "#BCBD22",
    ],
    "Gray": [
        "#252525", "#525252", "#737373", "#969696",
        "#BDBDBD", "#D9D9D9", "#F0F0F0", "#FFFFFF",
    ],
}


def _configure_cjk_font() -> None:
    """为服务端出版图配置可用中文字体，不依赖 BioPlot Qt 入口。"""
    available = {font.name for font in font_manager.fontManager.ttflist}
    preferred = next(
        (
            name for name in (
                "Microsoft YaHei", "SimHei", "Noto Sans CJK SC",
                "WenQuanYi Micro Hei", "PingFang SC",
            )
            if name in available
        ),
        None,
    )
    if preferred:
        current = list(matplotlib.rcParams.get("font.sans-serif", []))
        matplotlib.rcParams["font.sans-serif"] = [
            preferred, *[name for name in current if name != preferred]
        ]
    matplotlib.rcParams["axes.unicode_minus"] = False


_configure_cjk_font()


def _json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    return value


class BioPlotAdapter:
    """不导入 BioPlot Qt UI 的确定性渲染适配器。"""

    GROUP_FIELDS = {
        "genotype", "sex", "strain_name", "cage_id", "experiment_id",
        "experiment_name", "phase", "trial", "repeat_number",
        "age_weeks",
    }

    @classmethod
    def available_group_fields(cls, rows: list[dict]) -> list[str]:
        return [
            field for field in sorted(cls.GROUP_FIELDS)
            if any(row.get(field) not in (None, "") for row in rows)
        ]

    @staticmethod
    def numeric_metrics(rows: list[dict]) -> list[dict]:
        metrics: dict[str, dict] = {}
        for row in rows:
            value = row.get("value")
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                continue
            key = str(row["metric_key"])
            metrics.setdefault(key, {
                "key": key,
                "label": row.get("metric_label") or key,
                "unit": row.get("unit") or "",
            })
        return list(metrics.values())

    @staticmethod
    def _group_data(
        rows: list[dict],
        metric_key: str,
        group_by: str,
        repeat_handling: str = "mouse_mean",
    ):
        selected = [
            row for row in rows
            if row.get("metric_key") == metric_key
            and not isinstance(row.get("value"), bool)
            and isinstance(row.get("value"), (int, float))
            and row.get("qc_status", "passed") != "excluded"
        ]
        if repeat_handling == "latest":
            latest: dict[object, dict] = {}
            for row in selected:
                subject = row.get("mouse_db_id") or row.get("mouse_id")
                rank = (
                    row.get("performed_at") or "",
                    row.get("repeat_number") or 0,
                    row.get("experiment_id") or 0,
                )
                current = latest.get(subject)
                current_rank = (
                    current.get("performed_at") or "",
                    current.get("repeat_number") or 0,
                    current.get("experiment_id") or 0,
                ) if current else None
                if current_rank is None or rank > current_rank:
                    latest[subject] = row
            selected = list(latest.values())
        elif repeat_handling == "mouse_mean":
            per_mouse: dict[tuple[object, object], list[dict]] = {}
            for row in selected:
                subject = row.get("mouse_db_id") or row.get("mouse_id")
                raw_group = row.get(group_by) if group_by else None
                per_mouse.setdefault((subject, raw_group), []).append(row)
            aggregated: list[dict] = []
            for items in per_mouse.values():
                row = dict(items[-1])
                row["value"] = float(np.mean([
                    float(item["value"]) for item in items
                ]))
                row["repeat_count"] = len(items)
                aggregated.append(row)
            selected = aggregated
        grouped: dict[str, list[float]] = {}
        for row in selected:
            raw_group = row.get(group_by) if group_by else None
            group = str(raw_group) if raw_group not in (None, "") else "全部"
            grouped.setdefault(group, []).append(float(row["value"]))
        names = sorted(grouped, key=str.casefold)
        arrays = [np.asarray(grouped[name], dtype=float) for name in names]
        return selected, names, arrays

    @staticmethod
    def _statistics(method: str, names: list[str], arrays: list[np.ndarray]) -> dict:
        if len(arrays) < 2 or method == "none":
            return {"method": "none", "summary": "有效分组不足，未执行组间统计。"}
        resolved = method
        if method == "auto":
            resolved = "unpaired_ttest" if len(arrays) == 2 else "one_way_anova"
        try:
            import warnings

            with warnings.catch_warnings():
                warnings.filterwarnings(
                    "ignore", category=RuntimeWarning, module=r"scipy\..*"
                )
                if resolved == "unpaired_ttest" and len(arrays) == 2:
                    result = unpaired_ttest(arrays[0], arrays[1], names[0], names[1])
                elif resolved == "mann_whitney" and len(arrays) == 2:
                    result = mann_whitney_u(arrays[0], arrays[1], names[0], names[1])
                elif resolved == "kruskal_wallis":
                    result = kruskal_wallis(arrays, names)
                else:
                    result = one_way_anova(arrays, names)
            data = asdict(result)
            data["requested_method"] = method
            data["resolved_method"] = resolved
            return _json_safe(data)
        except (ValueError, ZeroDivisionError, FloatingPointError) as error:
            return {
                "method": resolved,
                "requested_method": method,
                "status": "unavailable",
                "summary": f"统计无法完成：{error}",
            }

    @staticmethod
    def _config(recipe: dict, dpi: int) -> ChartConfig:
        style = recipe.get("style") or {}
        theme = recipe.get("theme") or "Nature"
        config = ChartConfig(
            title=recipe.get("title") or "",
            x_label=recipe.get("x_label") or "",
            y_label=recipe.get("y_label") or "",
            dpi=dpi,
            color_palette=list(THEME_PALETTES.get(theme, THEME_PALETTES["Nature"])),
        )
        allowed = {
            "figure_width", "figure_height", "figure_facecolor",
            "axes_facecolor", "axes_edgecolor", "font_size", "title_size",
            "label_size", "tick_size", "line_width", "marker_size",
            "individual_alpha", "show_legend", "legend_position",
            "spine_top_visible", "spine_right_visible", "y_grid", "x_grid",
        }
        for key, value in style.items():
            if key in allowed:
                setattr(config, key, value)
        return config

    @staticmethod
    def _labels(recipe: dict, paradigm: str, metric_key: str) -> tuple[str, str]:
        if recipe.get("language", "en") == "zh":
            return metric_info(paradigm, metric_key)
        return metric_info_english(paradigm, metric_key)

    def _draw_metric(
        self,
        figure,
        axis,
        rows: list[dict],
        recipe: dict,
        metric_key: str,
        dpi: int,
        *,
        panel_letter: str = "",
    ) -> dict:
        paradigm = str(next((row.get("paradigm") for row in rows if row.get("paradigm")), ""))
        label, unit = self._labels(recipe, paradigm, metric_key)
        resolved = dict(recipe)
        resolved["metric_key"] = metric_key
        if recipe.get("auto_labels", True):
            resolved["x_label"] = (
                str(recipe.get("group_by") or "All subjects").replace("_", " ").title()
            )
            resolved["y_label"] = f"{label} ({unit})" if unit else label
            resolved["title"] = f"{panel_letter}  {label}".strip()
        _, names, arrays = self._group_data(
            rows,
            metric_key,
            recipe.get("group_by") or "",
            recipe.get("repeat_handling") or "mouse_mean",
        )
        if not names:
            raise ValueError(f"指标 {metric_key} 没有可绘制的数值数据")
        grouped = GroupedData.from_wide_format(arrays, names)
        config = self._config(resolved, dpi)
        chart_type = recipe.get("chart_type", "box")
        if chart_type == "box":
            chart = BoxPlot(config)
        elif chart_type == "line":
            chart = LineChart(config)
        else:
            chart = BarChart(config)
        chart.set_figure(figure, axis)
        if chart_type == "box":
            chart.do_draw(
                data=grouped,
                show_violin=bool(recipe.get("show_violin", False)),
                show_points=bool(recipe.get("show_points", True)),
                # When every observation is already drawn, a second flier
                # marker would make outliers look larger than other mice.
                show_outliers=not bool(recipe.get("show_points", True)),
            )
        elif chart_type == "line":
            chart.do_draw(
                data=grouped,
                error_type=recipe.get("error_type", "SEM"),
                show_points=bool(recipe.get("show_points", True)),
            )
        else:
            chart.do_draw(
                data=grouped,
                error_type=recipe.get("error_type", "SEM"),
                show_points=bool(recipe.get("show_points", True)),
            )
        statistics_result = self._statistics(
            recipe.get("statistics_method", "auto"), names, arrays
        )
        if len(names) == 2 and statistics_result.get("p_value") is not None:
            chart.add_significance(
                [(0, 1)], [float(statistics_result["p_value"])],
                label_mode=recipe.get("significance_label", "stars"),
            )
        return {
            "metric_key": metric_key,
            "metric_label": label,
            "statistics": statistics_result,
            "groups": [
                {
                    "name": name,
                    "n": int(len(values)),
                    "mean": _json_safe(float(np.mean(values))) if len(values) else None,
                    "sd": _json_safe(float(np.std(values, ddof=1))) if len(values) > 1 else None,
                }
                for name, values in zip(names, arrays)
            ],
        }

    @staticmethod
    def _publication_checks(recipe: dict, image_format: str, dpi: int) -> dict:
        text = " ".join(str(recipe.get(key) or "") for key in ("title", "x_label", "y_label"))
        english_labels = not any("\u4e00" <= character <= "\u9fff" for character in text)
        vector = image_format in {"svg", "pdf"}
        checks = {
            "english_labels": english_labels or recipe.get("auto_labels", True),
            "resolution": vector or dpi >= 300,
            "vector_output": vector,
            "uniform_individual_points": True,
            "core_panel": recipe.get("figure_mode") == "core_panel",
        }
        warnings = []
        if not checks["english_labels"]:
            warnings.append("Figure labels contain Chinese text.")
        if not checks["resolution"]:
            warnings.append("Raster output should be at least 300 dpi.")
        if not vector:
            warnings.append("SVG or PDF is preferred for editable journal artwork.")
        return {"passed": not warnings or (len(warnings) == 1 and not vector), "checks": checks, "warnings": warnings}

    def render(
        self,
        rows: list[dict],
        recipe: dict,
        output_path: Path,
        *,
        image_format: str,
        dpi: int,
    ) -> dict:
        metric_key = recipe["metric_key"]
        panel_metrics = list(dict.fromkeys(recipe.get("panel_metrics") or []))
        if recipe.get("figure_mode") == "core_panel" and len(panel_metrics) >= 2:
            columns = 2
            row_count = math.ceil(len(panel_metrics) / columns)
            style = recipe.get("style") or {}
            figure, axes = plt.subplots(
                row_count,
                columns,
                figsize=(float(style.get("figure_width", 7.2)), float(style.get("figure_height", 3.2 * row_count))),
                dpi=dpi,
                squeeze=False,
            )
            panels = []
            for index, panel_metric in enumerate(panel_metrics):
                panel = self._draw_metric(
                    figure, axes.flat[index], rows, recipe, panel_metric, dpi,
                    panel_letter=chr(ord("A") + index),
                )
                panels.append(panel)
            for axis in axes.flat[len(panel_metrics):]:
                axis.set_visible(False)
            if recipe.get("title"):
                figure.suptitle(str(recipe["title"]), fontsize=12, fontweight="bold")
            figure.tight_layout(rect=(0, 0, 1, 0.97))
            statistics_result = {
                "method": "multi_panel",
                "summary": f"{len(panels)} core outcome panels",
                "panels": {item["metric_key"]: item["statistics"] for item in panels},
            }
            groups = {item["metric_key"]: item["groups"] for item in panels}
        else:
            style = recipe.get("style") or {}
            figure, axis = plt.subplots(
                figsize=(float(style.get("figure_width", 7.2)), float(style.get("figure_height", 4.5))),
                dpi=dpi,
            )
            panel = self._draw_metric(figure, axis, rows, recipe, metric_key, dpi)
            figure.tight_layout()
            statistics_result = panel["statistics"]
            groups = panel["groups"]

        output_path.parent.mkdir(parents=True, exist_ok=True)
        figure.savefig(
            output_path,
            format=image_format,
            dpi=dpi,
            bbox_inches="tight",
            facecolor=figure.get_facecolor(),
        )
        plt.close(figure)
        return {
            "statistics": statistics_result,
            "repeat_handling": recipe.get("repeat_handling") or "mouse_mean",
            "groups": groups,
            "publication_checks": self._publication_checks(recipe, image_format, dpi),
        }
