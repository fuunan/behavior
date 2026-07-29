"""跨范式通用追踪质量控制。"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd


DEFAULT_MIN_JUMP_DISTANCE_CM = 5.0
DEFAULT_MAX_SPEED_CM_S = 120.0
MAX_REPORTED_JUMPS = 500


def _column(frame: pd.DataFrame, *names: str):
    normalized = {str(item).strip().lower(): item for item in frame.columns}
    for name in names:
        if name in normalized:
            return normalized[name]
    return None


def tracking_coordinate_columns(frame: pd.DataFrame):
    candidates = [
        ("x", "y"),
        ("body_x", "body_y"),
        ("centroid_x", "centroid_y"),
        ("center_x", "center_y"),
        ("centre_x", "centre_y"),
        ("nose_x", "nose_y"),
    ]
    for x_name, y_name in candidates:
        x_column = _column(frame, x_name)
        y_column = _column(frame, y_name)
        if x_column is not None and y_column is not None:
            return x_column, y_column
    return None


def _phase_quality(
    frame: pd.DataFrame,
    phase: str,
    *,
    fps: float,
    pixel2cm: float,
    min_jump_distance_cm: float,
    max_speed_cm_s: float,
) -> dict[str, Any]:
    columns = tracking_coordinate_columns(frame)
    if columns is None:
        return {
            "phase": phase,
            "status": "unavailable",
            "point_count": 0,
            "jump_count": 0,
            "jumps": [],
            "reason": "追踪数据缺少可识别的坐标列",
        }

    x_column, y_column = columns
    x_values = pd.to_numeric(frame[x_column], errors="coerce").to_numpy(dtype=float)
    y_values = pd.to_numeric(frame[y_column], errors="coerce").to_numpy(dtype=float)
    frame_column = _column(frame, "frame", "frame_index")
    if frame_column is None:
        frame_values = np.arange(len(frame), dtype=float)
    else:
        frame_values = pd.to_numeric(
            frame[frame_column], errors="coerce"
        ).to_numpy(dtype=float)
    source_point_count = int(len(frame))
    detected_column = _column(frame, "detected")
    detection_mask = np.ones(len(frame), dtype=bool)
    if detected_column is not None:
        detected_values = pd.to_numeric(
            frame[detected_column], errors="coerce"
        ).fillna(0).to_numpy(dtype=float)
        detection_mask = detected_values > 0.5
    missing_mask = ~detection_mask
    padded = np.r_[False, missing_mask, False].astype(np.int8)
    transitions = np.diff(padded)
    gap_starts = np.flatnonzero(transitions == 1)
    gap_ends = np.flatnonzero(transitions == -1)
    gap_lengths = gap_ends - gap_starts
    max_gap_frames = int(gap_lengths.max()) if len(gap_lengths) else 0
    missing_point_count = int(np.count_nonzero(missing_mask))
    missing_fraction = float(
        missing_point_count / max(source_point_count, 1)
    )
    valid = (
        np.isfinite(x_values)
        & np.isfinite(y_values)
        & np.isfinite(frame_values)
        & detection_mask
    )
    source_indices = np.flatnonzero(valid)
    x_values = x_values[valid]
    y_values = y_values[valid]
    frame_values = frame_values[valid]
    if len(x_values) < 2:
        return {
            "phase": phase,
            "status": "unavailable",
            "point_count": int(len(x_values)),
            "jump_count": 0,
            "jumps": [],
            "reason": "有效追踪点不足",
        }

    frame_delta = np.diff(frame_values)
    frame_delta[frame_delta <= 0] = 1.0
    distance_px = np.hypot(np.diff(x_values), np.diff(y_values))
    distance_cm = distance_px * pixel2cm
    allowed_cm = np.maximum(
        min_jump_distance_cm,
        max_speed_cm_s * frame_delta / fps,
    )
    jump_indices = np.flatnonzero(distance_cm > allowed_cm)
    jumps: list[dict[str, Any]] = []
    for jump_index in jump_indices[:MAX_REPORTED_JUMPS]:
        jumps.append({
            "from_index": int(source_indices[jump_index]),
            "to_index": int(source_indices[jump_index + 1]),
            "from_frame": float(frame_values[jump_index]),
            "to_frame": float(frame_values[jump_index + 1]),
            "from_x": round(float(x_values[jump_index]), 3),
            "from_y": round(float(y_values[jump_index]), 3),
            "to_x": round(float(x_values[jump_index + 1]), 3),
            "to_y": round(float(y_values[jump_index + 1]), 3),
            "distance_px": round(float(distance_px[jump_index]), 3),
            "distance_cm": round(float(distance_cm[jump_index]), 3),
            "allowed_cm": round(float(allowed_cm[jump_index]), 3),
            "speed_cm_s": round(
                float(distance_cm[jump_index] * fps / frame_delta[jump_index]),
                3,
            ),
        })

    gap_warning = max_gap_frames > round(fps) or missing_fraction > 0.05
    return {
        "phase": phase,
        "status": "warning" if len(jump_indices) or gap_warning else "passed",
        "coordinate_columns": [str(x_column), str(y_column)],
        "source_point_count": source_point_count,
        "point_count": int(len(x_values)),
        "missing_point_count": missing_point_count,
        "missing_fraction": round(missing_fraction, 6),
        "gap_count": int(len(gap_lengths)),
        "max_gap_frames": max_gap_frames,
        "jump_count": int(len(jump_indices)),
        "jump_fraction": round(float(len(jump_indices) / max(len(x_values) - 1, 1)), 6),
        "max_step_px": round(float(distance_px.max()), 3),
        "max_step_cm": round(float(distance_cm.max()), 3),
        "reported_jump_count": len(jumps),
        "jumps_truncated": len(jump_indices) > len(jumps),
        "jumps": jumps,
    }


def evaluate_tracking_quality(
    tracking: pd.DataFrame | dict[str, pd.DataFrame],
    *,
    fps: float | int | None,
    pixel2cm: float | int | None,
    min_jump_distance_cm: float | int | None = None,
    max_speed_cm_s: float | int | None = None,
) -> dict[str, Any]:
    """检测不符合物理连续性的相邻追踪点，不修改原始轨迹。"""
    safe_fps = max(float(fps or 30.0), 0.001)
    safe_pixel2cm = max(float(pixel2cm or 1.0), 0.000001)
    safe_min_distance = max(
        float(min_jump_distance_cm or DEFAULT_MIN_JUMP_DISTANCE_CM),
        0.001,
    )
    safe_max_speed = max(
        float(max_speed_cm_s or DEFAULT_MAX_SPEED_CM_S),
        0.001,
    )
    phases = tracking if isinstance(tracking, dict) else {"test": tracking}
    phase_results = [
        _phase_quality(
            frame,
            str(phase),
            fps=safe_fps,
            pixel2cm=safe_pixel2cm,
            min_jump_distance_cm=safe_min_distance,
            max_speed_cm_s=safe_max_speed,
        )
        for phase, frame in phases.items()
    ]
    jump_count = sum(item["jump_count"] for item in phase_results)
    point_count = sum(item["point_count"] for item in phase_results)
    missing_point_count = sum(
        int(item.get("missing_point_count") or 0) for item in phase_results
    )
    source_point_count = sum(
        int(item.get("source_point_count") or item["point_count"])
        for item in phase_results
    )
    max_step_cm = max(
        (float(item.get("max_step_cm") or 0) for item in phase_results),
        default=0.0,
    )
    return {
        "schema_version": "behaviorapp.tracking-qc/1.0",
        "status": (
            "warning"
            if any(item["status"] == "warning" for item in phase_results)
            else "passed"
        ),
        "source_point_count": source_point_count,
        "point_count": point_count,
        "missing_point_count": missing_point_count,
        "missing_fraction": round(
            float(missing_point_count / max(source_point_count, 1)), 6
        ),
        "jump_count": jump_count,
        "jump_fraction": round(
            float(jump_count / max(point_count - len(phase_results), 1)),
            6,
        ),
        "max_step_cm": round(max_step_cm, 3),
        "parameters": {
            "fps": safe_fps,
            "pixel2cm": safe_pixel2cm,
            "min_jump_distance_cm": safe_min_distance,
            "max_speed_cm_s": safe_max_speed,
        },
        "phases": phase_results,
    }
