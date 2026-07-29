"""Barnes 分析器的科学规则与边界测试。"""
import math

import pandas as pd

from backend.app.analysis.barnes import BarnesAnalyzer


def _holes(count: int = 20, cx: float = 100, cy: float = 100, radius: float = 70):
    return [
        {
            "number": index + 1,
            "cx": cx + math.cos(index / count * math.tau - math.pi / 2) * radius,
            "cy": cy + math.sin(index / count * math.tau - math.pi / 2) * radius,
            "radius": 9,
        }
        for index in range(count)
    ]


def _tracking(holes: list[dict], target: int = 7, escaped: bool = True):
    rows = []
    target_hole = holes[target - 1]
    wrong_hole = holes[(target + 3) % len(holes)]
    for frame in range(100):
        body_x = 100 + frame * 0.15
        body_y = 100
        nose_x, nose_y = body_x, body_y
        tail_x, tail_y = body_x - 3, body_y
        if 20 <= frame <= 22:
            nose_x, nose_y = wrong_hole["cx"], wrong_hole["cy"]
        if 45 <= frame <= 47:
            nose_x, nose_y = target_hole["cx"], target_hole["cy"]
        if escaped and frame >= 60:
            body_x, body_y = target_hole["cx"], target_hole["cy"]
            tail_x, tail_y = target_hole["cx"], target_hole["cy"]
            nose_x, nose_y = target_hole["cx"], target_hole["cy"]
        rows.append({
            "Frame": frame,
            "Nose_X": nose_x,
            "Nose_Y": nose_y,
            "Body_X": body_x,
            "Body_Y": body_y,
            "TailBase_X": tail_x,
            "TailBase_Y": tail_y,
            "Nose_Confidence": 0.6 if frame >= 60 else 0.99,
            "Body_Confidence": 0.6 if frame >= 60 else 0.99,
            "TailBase_Confidence": 0.6 if frame >= 60 else 0.99,
        })
    return pd.DataFrame(rows)


def test_barnes_training_metrics_and_review_queue():
    holes = _holes()
    result = BarnesAnalyzer().analyze(_tracking(holes), {
        "name": "1het-m-1",
        "fps": 10,
        "target_hole": 7,
        "holes": holes,
        "arena": {"cx": 100, "cy": 100, "radius": 80},
        "pixel2cm": 0.2,
        "max_duration_sec": 300,
    })

    assert result.errors == []
    assert result.mouse_id == "1het-m-1"
    assert result.indicators["escaped"] is True
    assert result.indicators["escape_latency_sec"] == 6.0
    assert result.indicators["first_target_latency_sec"] == 4.5
    assert result.indicators["primary_errors"] == 1
    assert result.indicators["target_hole"] == 7
    assert result.indicators["review_required"] is True
    assert result.indicators["path_length_cm"] > 0


def test_barnes_no_escape_is_censored_at_300_seconds():
    holes = _holes()
    result = BarnesAnalyzer().analyze(_tracking(holes, escaped=False), {
        "name": "mouse-2",
        "fps": 10,
        "target_hole": 7,
        "holes": holes,
        "max_duration_sec": 300,
    })
    assert result.errors == []
    assert result.indicators["escaped"] is False
    assert result.indicators["censored"] is True
    assert result.indicators["escape_latency_sec"] == 300.0


def test_barnes_requires_calibrated_holes():
    result = BarnesAnalyzer().analyze(
        pd.DataFrame({"X": [1, 2], "Y": [1, 2]}),
        {"name": "mouse"},
    )
    assert result.indicators == {}
    assert "洞位标定" in result.errors[0]

