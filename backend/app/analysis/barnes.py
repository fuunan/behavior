"""Barnes 迷宫轨迹分析。

分析器只消费关键点轨迹和标定参数，不依赖具体姿态模型。这样 DeepLabCut、
SLEAP、YOLO-pose 或人工修订后的 CSV 都可以通过同一接口进入分析链路。
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import re
from typing import Iterable

import numpy as np
import pandas as pd

from backend.app.analysis.base import AnalysisResult


def _normalized(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.lower())


def _find_column(df: pd.DataFrame, *names: str) -> str | None:
    lookup = {_normalized(str(column)): str(column) for column in df.columns}
    for name in names:
        column = lookup.get(_normalized(name))
        if column is not None:
            return column
    return None


def _point_columns(df: pd.DataFrame, point: str, fallback: bool = False) -> tuple[str | None, str | None]:
    aliases = {
        "nose": ("nose", "snout"),
        "head": ("head", "neck"),
        "body": ("body", "center", "centroid"),
        "tailbase": ("tailbase", "tailroot", "tail_base"),
    }[point]
    x_names = [f"{name}_x" for name in aliases] + [f"{name}x" for name in aliases]
    y_names = [f"{name}_y" for name in aliases] + [f"{name}y" for name in aliases]
    if fallback:
        x_names.extend(["x"])
        y_names.extend(["y"])
    return _find_column(df, *x_names), _find_column(df, *y_names)


@dataclass(frozen=True)
class Hole:
    number: int
    cx: float
    cy: float
    radius: float


def _parse_holes(raw: object, default_radius: float) -> list[Hole]:
    holes: list[Hole] = []
    if isinstance(raw, dict):
        items: Iterable[tuple[object, object]] = raw.items()
    elif isinstance(raw, list):
        items = enumerate(raw, start=1)
    else:
        return holes

    for key, value in items:
        if not isinstance(value, dict):
            continue
        number = int(value.get("number", value.get("id", key)))
        cx = value.get("cx", value.get("x"))
        cy = value.get("cy", value.get("y"))
        if cx is None or cy is None:
            continue
        holes.append(Hole(number, float(cx), float(cy), float(value.get("radius", default_radius))))
    return sorted(holes, key=lambda hole: hole.number)


def _inside(x: float, y: float, hole: Hole, radius_scale: float = 1.0) -> bool:
    if not np.isfinite(x) or not np.isfinite(y):
        return False
    return (x - hole.cx) ** 2 + (y - hole.cy) ** 2 <= (hole.radius * radius_scale) ** 2


def _safe_float(value: object, default: float = 0.0) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if math.isfinite(number) else default


class BarnesAnalyzer:
    paradigm = "BARNES"

    def analyze(self, tracking_df: pd.DataFrame, params: dict) -> AnalysisResult:
        name = str(params.get("name", "unknown"))
        if tracking_df.empty:
            return AnalysisResult(mouse_id=name, errors=["轨迹为空"])

        body_x, body_y = _point_columns(tracking_df, "body", fallback=True)
        nose_x, nose_y = _point_columns(tracking_df, "nose")
        tail_x, tail_y = _point_columns(tracking_df, "tailbase")
        if body_x is None or body_y is None:
            return AnalysisResult(mouse_id=name, errors=["CSV 缺少 Body_X/Body_Y 或 X/Y 列"])
        if nose_x is None or nose_y is None:
            nose_x, nose_y = body_x, body_y

        fps = _safe_float(params.get("fps"), 30.0)
        if fps <= 0:
            return AnalysisResult(mouse_id=name, errors=["fps 必须大于 0"])
        max_duration_sec = _safe_float(params.get("max_duration_sec"), 300.0)
        if max_duration_sec <= 0:
            max_duration_sec = 300.0

        roi_config = params.get("roi_config") or {}
        default_hole_radius = _safe_float(params.get("hole_radius_px", roi_config.get("hole_radius_px")), 18.0)
        holes = _parse_holes(params.get("holes", roi_config.get("holes")), default_hole_radius)
        if not holes:
            return AnalysisResult(mouse_id=name, errors=["缺少 Barnes 洞位标定 holes"])

        target_hole_number = int(params.get("target_hole", roi_config.get("target_hole", 1)))
        target_hole = next((hole for hole in holes if hole.number == target_hole_number), None)
        if target_hole is None:
            return AnalysisResult(mouse_id=name, errors=[f"目标洞 {target_hole_number} 不在标定洞位中"])

        frame_column = _find_column(tracking_df, "frame", "frame_index")
        if frame_column:
            frame_values = pd.to_numeric(tracking_df[frame_column], errors="coerce").fillna(0).to_numpy(dtype=float)
        else:
            frame_values = np.arange(len(tracking_df), dtype=float)

        start_frame = _safe_float(params.get("start_frame"), 0.0)
        if "start_time_sec" in params:
            start_frame = _safe_float(params.get("start_time_sec"), 0.0) * fps
        stop_frame = start_frame + max_duration_sec * fps
        mask = (frame_values >= start_frame) & (frame_values <= stop_frame)
        df = tracking_df.loc[mask].copy()
        frames = frame_values[mask]
        if df.empty:
            return AnalysisResult(mouse_id=name, errors=["开始时间之后没有可分析轨迹"])

        bx = pd.to_numeric(df[body_x], errors="coerce").to_numpy(dtype=float)
        by = pd.to_numeric(df[body_y], errors="coerce").to_numpy(dtype=float)
        nx = pd.to_numeric(df[nose_x], errors="coerce").to_numpy(dtype=float)
        ny = pd.to_numeric(df[nose_y], errors="coerce").to_numpy(dtype=float)
        tx = pd.to_numeric(df[tail_x], errors="coerce").to_numpy(dtype=float) if tail_x else None
        ty = pd.to_numeric(df[tail_y], errors="coerce").to_numpy(dtype=float) if tail_y else None

        pixel2cm = _safe_float(params.get("pixel2cm", roi_config.get("pixel2cm")), 1.0)
        if pixel2cm <= 0:
            pixel2cm = 1.0
        dx = np.diff(bx, prepend=bx[0])
        dy = np.diff(by, prepend=by[0])
        distances = np.sqrt(dx ** 2 + dy ** 2)
        distances[~np.isfinite(distances)] = 0.0
        path_length_cm = float(distances.sum() * pixel2cm)

        visits: list[dict] = []
        active_hole: int | None = None
        for index, (x, y) in enumerate(zip(nx, ny)):
            current = next((hole.number for hole in holes if _inside(x, y, hole)), None)
            if current is not None and current != active_hole:
                visits.append({
                    "hole": current,
                    "frame": int(frames[index]),
                    "time_sec": float((frames[index] - start_frame) / fps),
                    "is_target": current == target_hole_number,
                })
            active_hole = current

        target_visits = [visit for visit in visits if visit["is_target"]]
        first_target_latency = target_visits[0]["time_sec"] if target_visits else None
        first_target_index = visits.index(target_visits[0]) if target_visits else len(visits)
        primary_errors = sum(1 for visit in visits[:first_target_index] if not visit["is_target"])
        total_errors = sum(1 for visit in visits if not visit["is_target"])

        manual_escape_time = params.get("escape_time_sec")
        escape_index: int | None = None
        auto_escape_uses_tail = tx is not None and ty is not None
        if manual_escape_time is not None:
            escape_latency = min(max(_safe_float(manual_escape_time), 0.0), max_duration_sec)
            escaped = bool(params.get("escaped", True))
        else:
            for index, (body_px, body_py) in enumerate(zip(bx, by)):
                body_inside = _inside(body_px, body_py, target_hole, radius_scale=1.35)
                tail_inside = (
                    _inside(tx[index], ty[index], target_hole, radius_scale=1.55)
                    if auto_escape_uses_tail else body_inside
                )
                if body_inside and tail_inside:
                    escape_index = index
                    break
            escaped = escape_index is not None
            escape_latency = (
                min(float((frames[escape_index] - start_frame) / fps), max_duration_sec)
                if escape_index is not None else max_duration_sec
            )

        confidence_columns = [
            column for point in ("nose", "body", "tailbase")
            for column in [_find_column(df, f"{point}_confidence", f"{point}_likelihood")]
            if column is not None
        ]
        escape_confidence = 1.0
        if escape_index is not None and confidence_columns:
            values = [
                _safe_float(pd.to_numeric(df[column], errors="coerce").iloc[escape_index], 0.0)
                for column in confidence_columns
            ]
            escape_confidence = float(np.mean(values)) if values else 1.0
        elif escaped and not auto_escape_uses_tail and manual_escape_time is None:
            escape_confidence = 0.65

        confidence_threshold = _safe_float(params.get("review_confidence_threshold"), 0.8)
        review_required = bool(escaped and escape_confidence < confidence_threshold)

        arena = params.get("arena", roi_config.get("arena", {})) or {}
        arena_cx = _safe_float(arena.get("cx"), float(np.nanmedian(bx)))
        arena_cy = _safe_float(arena.get("cy"), float(np.nanmedian(by)))
        target_angle = math.atan2(target_hole.cy - arena_cy, target_hole.cx - arena_cx)
        body_angles = np.arctan2(by - arena_cy, bx - arena_cx)
        angle_delta = np.angle(np.exp(1j * (body_angles - target_angle)))
        target_quadrant_mask = np.abs(angle_delta) <= math.pi / 4
        target_quadrant_time = float(np.count_nonzero(target_quadrant_mask) / fps)
        observed_duration = min(float((frames[-1] - start_frame) / fps), max_duration_sec)
        target_quadrant_percent = (
            float(target_quadrant_time / observed_duration * 100.0) if observed_duration > 0 else 0.0
        )

        visit_numbers = [visit["hole"] for visit in visits[:max(first_target_index + 1, 1)]]
        if primary_errors <= 1:
            search_strategy = "direct"
        elif len(visit_numbers) >= 3:
            ring_size = len(holes)
            adjacent = 0
            for left, right in zip(visit_numbers, visit_numbers[1:]):
                step = abs(left - right)
                if min(step, ring_size - step) <= 1:
                    adjacent += 1
            search_strategy = "serial" if adjacent / (len(visit_numbers) - 1) >= 0.6 else "random"
        else:
            search_strategy = "random"

        events = [
            {"type": "start", "frame": int(start_frame), "time_sec": 0.0, "confidence": 1.0},
            *[
                {"type": "hole_visit", **visit, "confidence": 1.0}
                for visit in visits
            ],
        ]
        if escaped:
            events.append({
                "type": "escape",
                "frame": int(start_frame + escape_latency * fps),
                "time_sec": float(escape_latency),
                "confidence": float(escape_confidence),
                "review_required": review_required,
            })

        duration_for_speed = escape_latency if escaped else max(observed_duration, 1 / fps)
        indicators = {
            "escaped": bool(escaped),
            "censored": not bool(escaped),
            "escape_latency_sec": float(escape_latency),
            "first_target_latency_sec": float(first_target_latency) if first_target_latency is not None else None,
            "path_length_cm": path_length_cm,
            "average_speed_cm_s": float(path_length_cm / max(duration_for_speed, 1 / fps)),
            "primary_errors": int(primary_errors),
            "total_errors": int(total_errors),
            "total_hole_visits": int(len(visits)),
            "target_hole_visits": int(len(target_visits)),
            "search_strategy": search_strategy,
            "target_quadrant_time_sec": target_quadrant_time,
            "target_quadrant_percent": target_quadrant_percent,
            "target_hole": target_hole_number,
            "max_duration_sec": max_duration_sec,
            "review_required": review_required,
            "events": events,
        }
        return AnalysisResult(mouse_id=name, indicators=indicators)
