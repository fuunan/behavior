import pandas as pd

from backend.app.analysis.tracking_qc import evaluate_tracking_quality
from backend.app.paradigms import get_paradigm_definition


def test_continuous_trajectory_passes_jump_quality_control():
    tracking = pd.DataFrame({
        "Frame": range(6),
        "X": [100, 102, 104, 106, 108, 110],
        "Y": [100, 101, 102, 103, 104, 105],
    })

    quality = evaluate_tracking_quality(
        tracking,
        fps=30,
        pixel2cm=0.1,
        min_jump_distance_cm=5,
        max_speed_cm_s=120,
    )

    assert quality["status"] == "passed"
    assert quality["jump_count"] == 0


def test_cross_arena_jump_is_reported_with_frames_and_distance():
    tracking = pd.DataFrame({
        "Frame": [0, 1, 2, 3],
        "X": [100, 102, 500, 502],
        "Y": [100, 101, 500, 501],
    })

    quality = evaluate_tracking_quality(
        tracking,
        fps=30,
        pixel2cm=0.1,
        min_jump_distance_cm=5,
        max_speed_cm_s=120,
    )

    assert quality["status"] == "warning"
    assert quality["jump_count"] == 1
    jump = quality["phases"][0]["jumps"][0]
    assert jump["from_frame"] == 1
    assert jump["to_frame"] == 2
    assert jump["distance_cm"] > 50


def test_barnes_body_coordinates_use_the_same_jump_detector():
    tracking = pd.DataFrame({
        "Frame": [0, 1, 2],
        "Body_X": [10, 12, 300],
        "Body_Y": [10, 12, 300],
    })

    quality = evaluate_tracking_quality(
        tracking,
        fps=10,
        pixel2cm=0.2,
    )

    assert quality["status"] == "warning"
    assert quality["phases"][0]["coordinate_columns"] == ["Body_X", "Body_Y"]


def test_short_detection_gap_uses_real_frame_delta_instead_of_false_jump():
    tracking = pd.DataFrame({
        "Frame": [0, 1, 2, 3, 4, 5],
        "X": [0.0, 1.0, 1.0, 1.0, 1.0, 20.0],
        "Y": [0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
        "Detected": [1, 1, 0, 0, 0, 1],
    })
    quality = evaluate_tracking_quality(
        tracking,
        fps=10,
        pixel2cm=1,
        min_jump_distance_cm=5,
        max_speed_cm_s=50,
    )
    assert quality["jump_count"] == 0
    assert quality["missing_point_count"] == 3
    assert quality["phases"][0]["max_gap_frames"] == 3


def test_epm_recommended_area_limit_covers_validated_mouse_contours():
    epm = get_paradigm_definition("EPM")
    of = get_paradigm_definition("OF")
    three_chamber = get_paradigm_definition("3CT")
    barnes = get_paradigm_definition("BARNES")

    assert epm["tracking_defaults"]["max_area_px"] == 3000
    assert of["tracking_defaults"]["max_area_px"] == 1800
    assert of["tracking_defaults"]["max_link_distance_px"] == 45
    assert epm["tracking_defaults"]["max_link_distance_px"] == 60
    assert epm["tracking_defaults"]["component_merge_distance_px"] == 25
    assert epm["tracking_defaults"]["background_method"] == "mean"
    assert epm["tracking_defaults"]["erosion_iterations"] == 2
    assert epm["tracking_qc_defaults"]["min_jump_distance_cm"] == 10
    assert three_chamber["tracking_defaults"]["min_area_px"] == 8
    assert three_chamber["tracking_defaults"]["max_area_px"] == 4000
    assert three_chamber["tracking_defaults"]["difference_threshold"] == 15
    assert three_chamber["tracking_defaults"]["erosion_iterations"] == 0
    assert three_chamber["tracking_defaults"]["background_method"] == "mean"
    assert barnes["tracking_defaults"]["min_area_px"] == 250
    assert barnes["tracking_defaults"]["max_area_px"] == 5000
    assert barnes["tracking_defaults"]["max_link_distance_px"] == 75
    assert barnes["tracking_defaults"]["background_method"] == "bright_percentile"
    assert epm["tracking_qc_defaults"] == {
        "min_jump_distance_cm": 10.0,
        "max_speed_cm_s": 120.0,
    }
