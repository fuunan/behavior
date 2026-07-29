"""五种行为学范式的稳定能力描述。"""
from __future__ import annotations

from copy import deepcopy
from typing import Any


def _rect(x1: float, y1: float, x2: float, y2: float) -> dict[str, float]:
    return {"x1": x1, "y1": y1, "x2": x2, "y2": y2}


def _barnes_holes(count: int = 20) -> list[dict[str, float | int]]:
    import math

    return [
        {
            "number": index + 1,
            "cx": 640 + math.cos(index / count * math.tau - math.pi / 2) * 350,
            "cy": 480 + math.sin(index / count * math.tau - math.pi / 2) * 350,
            "radius": 24,
        }
        for index in range(count)
    ]


def _slot(
    key: str,
    label: str,
    *,
    required: bool = True,
    min_assets: int = 1,
    max_assets: int | None = 1,
    dimensions: list[str] | None = None,
    roles: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "key": key,
        "label": label,
        "required": required,
        "min_assets": min_assets,
        "max_assets": max_assets,
        "dimensions": dimensions or [],
        "roles": roles or ["focal", "stimulus", "partner", "reference"],
        "asset_types": ["video", "video_virtual"],
    }


def _tracking_defaults(
    *,
    min_area_px: int = 100,
    max_area_px: int = 1800,
    max_link_distance_px: int = 45,
    difference_threshold: int = 50,
    erosion_iterations: int = 2,
    background_method: str = "mean",
    component_merge_distance_px: int = 15,
    max_gap_frames: int = 15,
) -> dict[str, float | int | str]:
    return {
        "background_samples": 100,
        "difference_threshold": difference_threshold,
        "min_area_px": min_area_px,
        "max_area_px": max_area_px,
        "max_link_distance_px": max_link_distance_px,
        "max_gap_frames": max_gap_frames,
        "component_merge_distance_px": component_merge_distance_px,
        "erosion_iterations": erosion_iterations,
        "background_method": background_method,
    }


def _tracking_qc_defaults(
    *,
    min_jump_distance_cm: float = 5.0,
    max_speed_cm_s: float = 120.0,
) -> dict[str, float]:
    return {
        "min_jump_distance_cm": min_jump_distance_cm,
        "max_speed_cm_s": max_speed_cm_s,
    }


PARADIGM_REGISTRY: dict[str, dict[str, Any]] = {
    "OF": {
        "code": "OF",
        "name": "旷场",
        "description": "活动度、中心区探索与焦虑样行为",
        "calibration_scope": "experiment",
        "phases": ["test"],
        "input_contract": {
            "schema_version": "1.0",
            "record_scope": "mouse_experiment_record",
            "readiness_rule": "all_required_slots",
            "slots": [_slot("test", "测试阶段")],
        },
        "tracking_shape": "single",
        "tracking_defaults": _tracking_defaults(),
        "tracking_qc_defaults": _tracking_qc_defaults(),
        "keypoints": ["centroid"],
        "required_calibration": ["arena"],
        "default_params": {"total_min": 10, "arena_width_cm": 40.0},
        "default_calibration": {
            "arena": _rect(100, 100, 900, 900),
            "pixel2cm": 0.05,
        },
        "metrics": [
            "total_dist", "velocity", "immobility_time", "center_time",
            "periphery_time", "center_entries",
        ],
        "review_events": ["tracking_gap", "arena_exit"],
    },
    "NOR": {
        "code": "NOR",
        "name": "新物体识别",
        "description": "熟悉/新物体探索与辨别指数",
        "calibration_scope": "experiment",
        "phases": ["familiarization", "test"],
        "input_contract": {
            "schema_version": "1.0",
            "record_scope": "mouse_experiment_record",
            "readiness_rule": "all_required_slots",
            "slots": [
                _slot(
                    "familiarization", "熟悉阶段",
                    required=False, min_assets=0,
                ),
                _slot("test", "新旧物体测试阶段"),
            ],
        },
        "tracking_shape": "single",
        "tracking_defaults": _tracking_defaults(),
        "tracking_qc_defaults": _tracking_qc_defaults(),
        "keypoints": ["nose", "centroid"],
        "required_calibration": ["old_object", "new_object"],
        "default_params": {"total_min": 5},
        "default_calibration": {
            "arena": _rect(100, 100, 900, 900),
            "old_object": {"cx": 300, "cy": 500, "r": 80},
            "new_object": {"cx": 700, "cy": 500, "r": 80},
            "pixel2cm": 0.05,
        },
        "metrics": [
            "T_familiar", "T_novel", "DI", "PI",
            "total_exploration_time", "total_dist",
        ],
        "review_events": ["object_exploration", "tracking_gap"],
    },
    "EPM": {
        "code": "EPM",
        "name": "十字高架",
        "description": "开放臂/闭合臂进入和停留",
        "calibration_scope": "experiment",
        "phases": ["test"],
        "input_contract": {
            "schema_version": "1.0",
            "record_scope": "mouse_experiment_record",
            "readiness_rule": "all_required_slots",
            "slots": [_slot("test", "测试阶段")],
        },
        "tracking_shape": "single",
        # 1280×960 十字高架实测鼠体前景面积约为 1250–2300 px²；
        # 2000 px² 会在同一段运动中反复排除真实鼠体。
        "tracking_defaults": _tracking_defaults(
            min_area_px=300,
            max_area_px=3000,
            # EPM arm endpoints are visually similar to the mouse.  A short
            # link radius prevents reacquisition from jumping between the
            # upper/lower fixed apparatus contours after a missed frame.
            max_link_distance_px=60,
            component_merge_distance_px=25,
        ),
        "tracking_qc_defaults": _tracking_qc_defaults(
            min_jump_distance_cm=10.0,
        ),
        "keypoints": ["centroid"],
        "required_calibration": ["open_arms", "close_arms"],
        "default_params": {"total_min": 5},
        "default_calibration": {
            "open_arms": [_rect(0, 400, 400, 600), _rect(600, 400, 1000, 600)],
            "close_arms": [_rect(400, 0, 600, 400), _rect(400, 600, 600, 1000)],
            "pixel2cm": 0.05,
        },
        "metrics": [
            "open_time", "close_time", "center_time",
            "open_entries", "close_entries", "open_pct", "total_dist",
        ],
        "review_events": ["arm_entry", "tracking_jump", "tracking_gap"],
    },
    "3CT": {
        "code": "3CT",
        "name": "三箱社交",
        "description": "社交偏好与社交新奇偏好",
        "calibration_scope": "experiment",
        "phases": ["phase1", "phase2", "phase3"],
        "input_contract": {
            "schema_version": "1.0",
            "record_scope": "mouse_experiment_record",
            "readiness_rule": "all_required_slots",
            "slots": [
                _slot("phase1", "第一阶段"),
                _slot("phase2", "第二阶段"),
                _slot("phase3", "第三阶段"),
            ],
        },
        "tracking_shape": "phased",
        "tracking_defaults": _tracking_defaults(
            min_area_px=8,
            max_area_px=4000,
            difference_threshold=15,
            erosion_iterations=0,
            background_method="mean",
        ),
        "tracking_qc_defaults": _tracking_qc_defaults(),
        "keypoints": ["nose", "centroid"],
        "required_calibration": ["left_rect", "right_rect"],
        "default_params": {"total_min": 30, "phase_min": 10},
        "default_calibration": {
            "left_rect": _rect(0, 0, 300, 600),
            "right_rect": _rect(600, 0, 900, 600),
            "left_zone": _rect(30, 180, 180, 420),
            "right_zone": _rect(720, 180, 870, 420),
            "tracking_exclusions": [
                {"shape": "circle", "cx": 105, "cy": 300, "radius": 45},
                {"shape": "circle", "cx": 795, "cy": 300, "radius": 45},
            ],
            "social_side": "left",
            "pixel2cm": 0.05,
        },
        "metrics": [
            "P2_SI", "P3_NPI", "P2_social_zone_time",
            "P3_novel_zone_time", "qc_low_activity",
        ],
        "review_events": ["interaction_bout", "phase_boundary", "tracking_gap"],
    },
    "BARNES": {
        "code": "BARNES",
        "name": "Barnes 迷宫",
        "description": "空间学习、记忆与搜索策略",
        "calibration_scope": "subject",
        "phases": ["training", "probe"],
        "input_contract": {
            "schema_version": "1.0",
            "record_scope": "mouse_experiment_record",
            "readiness_rule": "all_required_slots",
            "slots": [
                _slot(
                    "training", "训练",
                    max_assets=None,
                    dimensions=["session_number", "trial_number"],
                ),
                _slot(
                    "probe", "空间探索",
                    required=False, min_assets=0,
                    max_assets=1,
                    dimensions=["session_number"],
                ),
            ],
        },
        "tracking_shape": "keypoints",
        "tracking_defaults": _tracking_defaults(
            min_area_px=250,
            max_area_px=5000,
            max_link_distance_px=75,
            difference_threshold=35,
            erosion_iterations=1,
            background_method="bright_percentile",
            component_merge_distance_px=20,
            max_gap_frames=20,
        ),
        "tracking_qc_defaults": _tracking_qc_defaults(),
        "keypoints": ["nose", "head", "body", "tailbase"],
        "required_calibration": ["holes", "target_hole"],
        "default_params": {
            "fps": 30,
            "max_duration_sec": 300,
            "start_rule": "cover_removed",
            "end_rule": "whole_body_in_escape_box",
        },
        "default_calibration": {
            "arena": {"cx": 640, "cy": 480, "radius": 350},
            "holes": _barnes_holes(),
            "target_hole": 1,
            "pixel2cm": 0.16,
            "max_duration_sec": 300,
            "start_rule": "cover_removed",
            "end_rule": "whole_body_in_escape_box",
        },
        "metrics": [
            "escape_latency_sec", "primary_errors", "total_errors",
            "path_length_cm", "search_strategy", "target_quadrant_percent",
        ],
        "review_events": ["start", "hole_visit", "escape"],
    },
}


def get_paradigm_definition(code: str) -> dict[str, Any]:
    normalized = code.upper()
    if normalized not in PARADIGM_REGISTRY:
        raise KeyError(f"未知范式: {code}")
    return deepcopy(PARADIGM_REGISTRY[normalized])


def list_paradigm_definitions() -> list[dict[str, Any]]:
    return [deepcopy(definition) for definition in PARADIGM_REGISTRY.values()]
