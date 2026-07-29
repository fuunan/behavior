from backend.app.paradigms.registry import get_paradigm_definition
from backend.app.pipeline.tracker import TRACKER_ALGORITHM_VERSION


def test_barnes_defaults_reject_hole_shimmer_and_allow_full_mouse_blob():
    tracking = get_paradigm_definition("BARNES")["tracking_defaults"]

    assert tracking["background_method"] == "bright_percentile"
    assert tracking["min_area_px"] >= 250
    assert tracking["max_area_px"] >= 5000
    assert tracking["max_link_distance_px"] == 75
    assert tracking["max_gap_frames"] == 20
    assert "barnes-dark-subject" in TRACKER_ALGORITHM_VERSION
