"""五种范式的稳定指标显示信息和推荐图。"""

METRIC_CATALOG: dict[str, dict[str, tuple[str, str]]] = {
    "OF": {
        "total_dist": ("总运动距离", "cm"),
        "velocity": ("平均速度", "cm/s"),
        "immobility_time": ("不动时间", "s"),
        "center_time": ("中心区时间", "s"),
        "periphery_time": ("外周区时间", "s"),
        "center_entries": ("中心区进入次数", "count"),
    },
    "NOR": {
        "T_familiar": ("熟悉物探索时间", "s"),
        "T_novel": ("新物体探索时间", "s"),
        "DI": ("辨别指数", ""),
        "PI": ("偏好指数", ""),
        "total_exploration_time": ("总探索时间", "s"),
        "total_dist": ("总运动距离", "cm"),
    },
    "EPM": {
        "open_time": ("开放臂时间", "s"),
        "close_time": ("闭合臂时间", "s"),
        "center_time": ("中心区时间", "s"),
        "open_entries": ("开放臂进入次数", "count"),
        "close_entries": ("闭合臂进入次数", "count"),
        "open_pct": ("开放臂时间比例", "%"),
        "total_dist": ("总运动距离", "cm"),
    },
    "3CT": {
        "P2_SI": ("社交指数", ""),
        "P3_NPI": ("社交新奇偏好指数", ""),
        "P2_social_zone_time": ("社交区时间", "s"),
        "P3_novel_zone_time": ("新奇鼠交互区时间", "s"),
        "qc_low_activity": ("低活动质控", ""),
    },
    "BARNES": {
        "escape_latency_sec": ("逃生潜伏期", "s"),
        "primary_errors": ("首次到达目标洞前错误", "count"),
        "total_errors": ("总错误次数", "count"),
        "path_length_cm": ("路径长度", "cm"),
        "search_strategy": ("搜索策略", ""),
        "target_quadrant_percent": ("目标象限时间比例", "%"),
    },
}

RECOMMENDED_METRIC = {
    "OF": "center_time",
    "NOR": "DI",
    "EPM": "open_pct",
    "3CT": "P2_SI",
    "BARNES": "escape_latency_sec",
}

# English labels are the default for publication figures.  The Chinese
# catalogue remains available to the application UI and exported metadata.
METRIC_ENGLISH: dict[str, dict[str, tuple[str, str]]] = {
    "OF": {
        "total_dist": ("Total distance", "cm"),
        "velocity": ("Mean velocity", "cm/s"),
        "immobility_time": ("Immobility time", "s"),
        "center_time": ("Center time", "s"),
        "periphery_time": ("Periphery time", "s"),
        "center_entries": ("Center entries", "count"),
    },
    "NOR": {
        "T_familiar": ("Familiar-object exploration", "s"),
        "T_novel": ("Novel-object exploration", "s"),
        "DI": ("Discrimination index", ""),
        "PI": ("Preference index", ""),
        "total_exploration_time": ("Total exploration time", "s"),
        "total_dist": ("Total distance", "cm"),
    },
    "EPM": {
        "open_time": ("Open-arm time", "s"),
        "close_time": ("Closed-arm time", "s"),
        "center_time": ("Center time", "s"),
        "open_entries": ("Open-arm entries", "count"),
        "close_entries": ("Closed-arm entries", "count"),
        "open_pct": ("Open-arm time", "%"),
        "total_dist": ("Total distance", "cm"),
    },
    "3CT": {
        "P2_SI": ("Sociability index", ""),
        "P3_NPI": ("Social novelty preference index", ""),
        "P2_social_zone_time": ("Social-zone time", "s"),
        "P3_novel_zone_time": ("Novel-mouse interaction-zone time", "s"),
        "qc_low_activity": ("Low-activity QC", ""),
    },
    "BARNES": {
        "escape_latency_sec": ("Escape latency", "s"),
        "primary_errors": ("Primary errors", "count"),
        "total_errors": ("Total errors", "count"),
        "path_length_cm": ("Path length", "cm"),
        "search_strategy": ("Search strategy", ""),
        "target_quadrant_percent": ("Target-quadrant time", "%"),
    },
}

CORE_FIGURE_METRICS = {
    "OF": ["center_time", "center_entries", "total_dist", "velocity"],
    "NOR": ["DI", "T_novel", "T_familiar", "total_exploration_time"],
    "EPM": ["open_pct", "open_time", "open_entries", "total_dist"],
    "3CT": ["P2_SI", "P3_NPI", "P2_social_zone_time", "P3_novel_zone_time"],
    "BARNES": [
        "escape_latency_sec", "primary_errors", "path_length_cm",
        "target_quadrant_percent",
    ],
}


def metric_info(paradigm: str, metric_key: str) -> tuple[str, str]:
    return METRIC_CATALOG.get(paradigm, {}).get(
        metric_key, (metric_key.replace("_", " "), "")
    )


def metric_info_english(paradigm: str, metric_key: str) -> tuple[str, str]:
    return METRIC_ENGLISH.get(paradigm, {}).get(
        metric_key, (metric_key.replace("_", " ").strip().title(), "")
    )
