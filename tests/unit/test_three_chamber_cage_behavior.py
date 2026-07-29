import pandas as pd

from backend.app.analysis.three_chamber import ThreeChamberAnalyzer


def test_cage_top_time_is_retained_but_not_counted_as_social_interaction():
    phase = pd.DataFrame({
        "X": [150, 50, 80, 250, 220],
        "Y": [150, 50, 50, 50, 50],
        "Nose_X": [150, 50, 80, 250, 220],
        "Nose_Y": [150, 50, 50, 50, 50],
    })
    params = {
        "name": "cage-climber",
        "phase_min": 1,
        "roi_config": {
            "left_rect": {"x1": 0, "y1": 0, "x2": 100, "y2": 200},
            "right_rect": {"x1": 200, "y1": 0, "x2": 300, "y2": 200},
            "left_zone": {"x1": 20, "y1": 20, "x2": 90, "y2": 90},
            "right_zone": {"x1": 210, "y1": 20, "x2": 280, "y2": 90},
            "tracking_exclusions": [
                {"shape": "circle", "cx": 50, "cy": 50, "radius": 20},
                {"shape": "circle", "cx": 250, "cy": 50, "radius": 20},
            ],
            "social_side": "left",
            "pixel2cm": 1,
        },
    }

    result = ThreeChamberAnalyzer().analyze(
        {"phase1": phase, "phase2": phase, "phase3": phase}, params
    )

    assert not result.errors
    # Four post-initial frames at 12 seconds each: two cage-core frames and
    # two genuine interaction-ring frames.
    assert result.indicators["P2_cage_climb_candidate_time"] == 24.0
    assert result.indicators["P2_social_cage_time"] == 12.0
    assert result.indicators["P2_social_zone_time"] == 12.0
    assert result.indicators["P2_empty_zone_time"] == 12.0
    assert result.indicators["P2_SI"] == 0.0
