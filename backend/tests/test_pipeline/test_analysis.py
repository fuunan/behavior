"""分析器单元测试"""
import pandas as pd
import numpy as np
import pytest
from backend.app.analysis import OFAnalyzer, NORAnalyzer, EPMAnalyzer, ThreeChamberAnalyzer
from backend.app.analysis.base import AnalysisResult


def make_tracking_df(n=3000):
    """生成模拟追踪数据"""
    np.random.seed(42)
    return pd.DataFrame({
        'X': np.random.normal(320, 80, n).astype(float),
        'Y': np.random.normal(240, 80, n).astype(float),
    })


def test_of_analyzer():
    df = make_tracking_df()
    r = OFAnalyzer().analyze(df, {"name": "test", "total_min": 5})
    assert isinstance(r, AnalysisResult)
    assert r.mouse_id == "test"
    assert "total_dist" in r.indicators
    assert "center_time" in r.indicators
    assert "center_entries" in r.indicators
    assert r.indicators["total_dist"] > 0


def test_of_analyzer_with_roi():
    df = make_tracking_df()
    r = OFAnalyzer().analyze(df, {
        "name": "test", "total_min": 5,
        "roi_config": {
            "arena": {"x1": 100, "y1": 100, "x2": 500, "y2": 400},
            "pixel2cm": 0.1,
        }
    })
    assert "center_time" in r.indicators


def test_nor_analyzer():
    df = make_tracking_df()
    r = NORAnalyzer().analyze(df, {
        "name": "test", "total_min": 5,
        "roi_config": {
            "old_object": {"cx": 200, "cy": 150, "r": 60},
            "new_object": {"cx": 400, "cy": 300, "r": 60},
            "pixel2cm": 0.1,
        }
    })
    assert "DI" in r.indicators
    assert "PI" in r.indicators
    assert "valid" in r.indicators
    assert r.errors == []


def test_nor_analyzer_accepts_familiarization_and_test_phases():
    familiarization = make_tracking_df()
    test = make_tracking_df()
    r = NORAnalyzer().analyze(
        {"familiarization": familiarization, "test": test},
        {
            "name": "test",
            "total_min": 5,
            "roi_config": {
                "old_object": {"cx": 200, "cy": 150, "r": 60},
                "new_object": {"cx": 400, "cy": 300, "r": 60},
                "pixel2cm": 0.1,
            },
        },
    )
    assert "DI" in r.indicators
    assert r.errors == []


def test_nor_object_exploration_prefers_nose_keypoint_over_body_centroid():
    frame = pd.DataFrame({
        "X": [300.0, 300.0, 300.0],
        "Y": [300.0, 300.0, 300.0],
        "Nose_X": [400.0, 400.0, 400.0],
        "Nose_Y": [300.0, 300.0, 300.0],
    })
    r = NORAnalyzer().analyze(frame, {
        "name": "nose",
        "total_min": 1,
        "roi_config": {
            "old_object": {"cx": 200, "cy": 300, "r": 30},
            "new_object": {"cx": 400, "cy": 300, "r": 30},
        },
    })
    assert r.indicators["T_novel"] > 0
    assert r.indicators["T_familiar"] == 0


def test_nor_nose_near_object_but_facing_away_is_not_exploration():
    frame = pd.DataFrame({
        "X": [390.0, 390.0, 390.0],
        "Y": [300.0, 300.0, 300.0],
        "Nose_X": [380.0, 380.0, 380.0],
        "Nose_Y": [300.0, 300.0, 300.0],
    })
    r = NORAnalyzer().analyze(frame, {
        "name": "away",
        "total_min": 1,
        "roi_config": {
            "old_object": {"cx": 200, "cy": 300, "r": 30},
            "new_object": {"cx": 400, "cy": 300, "r": 30},
            "max_exploration_angle_deg": 60,
        },
    })
    assert r.indicators["T_novel"] == 0


def test_nor_analyzer_requires_test_phase_in_phase_mapping():
    r = NORAnalyzer().analyze(
        {"familiarization": make_tracking_df()},
        {
            "name": "test",
            "total_min": 5,
            "roi_config": {
                "old_object": {"cx": 200, "cy": 150, "r": 60},
                "new_object": {"cx": 400, "cy": 300, "r": 60},
            },
        },
    )
    assert r.errors == ["缺少 test 阶段轨迹"]


def test_nor_missing_roi():
    df = make_tracking_df()
    r = NORAnalyzer().analyze(df, {"name": "test"})
    assert len(r.errors) > 0


def test_epm_analyzer():
    df = make_tracking_df()
    r = EPMAnalyzer().analyze(df, {
        "name": "test", "total_min": 5,
        "roi_config": {
            "open_arms": [
                {"x1": 250, "y1": 50, "x2": 350, "y2": 400},
            ],
            "close_arms": [
                {"x1": 100, "y1": 250, "x2": 500, "y2": 350},
            ],
            "pixel2cm": 0.1,
        }
    })
    assert "open_time" in r.indicators
    assert "close_time" in r.indicators
    assert "open_entries" in r.indicators


def test_epm_analyzer_does_not_silently_modify_tracking_jumps():
    df = pd.DataFrame({
        "Frame": [0, 1, 2],
        "X": [10.0, 200.0, 10.0],
        "Y": [10.0, 10.0, 10.0],
    })
    r = EPMAnalyzer().analyze(df, {
        "name": "jump",
        "total_min": 1,
        "roi_config": {
            "open_arms": [],
            "close_arms": [],
            "pixel2cm": 1.0,
        },
    })
    assert r.indicators["total_dist"] == pytest.approx(380.0)


def test_epm_explicit_center_region_and_arm_entry_events():
    df = pd.DataFrame({
        "Frame": [0, 1, 2, 3, 4],
        "X": [640, 640, 640, 800, 820],
        "Y": [440, 440, 440, 440, 440],
    })
    r = EPMAnalyzer().analyze(df, {
        "name": "center",
        "total_min": 1,
        "roi_config": {
            "open_arms": [{"x1": 700, "y1": 400, "x2": 900, "y2": 500}],
            "close_arms": [{"x1": 600, "y1": 150, "x2": 700, "y2": 400}],
            "center_region": {"x1": 600, "y1": 400, "x2": 700, "y2": 500},
            "pixel2cm": 0.1,
        },
    })
    assert r.indicators["center_time"] > 0
    assert any(item["arm"] == "open" for item in r.indicators["events"])


def test_3ct_analyzer():
    """3CT 分析器测试"""
    p1 = make_tracking_df(3000)
    p2 = make_tracking_df(3000)
    p3 = make_tracking_df(3000)
    r = ThreeChamberAnalyzer().analyze(
        {"phase1": p1, "phase2": p2, "phase3": p3},
        {
            "name": "test", "total_min": 10,
            "roi_config": {
                "left_rect": {"x1": 50, "y1": 0, "x2": 250, "y2": 480},
                "right_rect": {"x1": 350, "y1": 0, "x2": 550, "y2": 480},
                "left_zone": {"x1": 180, "y1": 100, "x2": 250, "y2": 380},
                "right_zone": {"x1": 350, "y1": 100, "x2": 420, "y2": 380},
                "pixel2cm": 0.1,
            }
        }
    )
    assert "P1_total_dist" in r.indicators
    assert "P2_left_time" in r.indicators
    assert "P3_right_time" in r.indicators
