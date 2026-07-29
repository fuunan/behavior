from pathlib import Path

import cv2

from backend.app.api.v1.workflows import _tracking_mask_from_calibration


def test_three_chamber_tracking_mask_retains_stimulus_cage_pixels(tmp_path: Path):
    config = {
        "_canvas": {"width": 900, "height": 600},
        "left_rect": {"x1": 0, "y1": 0, "x2": 300, "y2": 600},
        "right_rect": {"x1": 600, "y1": 0, "x2": 900, "y2": 600},
        "tracking_exclusions": [
            {"shape": "circle", "cx": 105, "cy": 300, "radius": 70},
            {"shape": "circle", "cx": 795, "cy": 300, "radius": 70},
        ],
    }
    path = _tracking_mask_from_calibration(
        {"calibrations": {"experiment": {"config": config}}},
        {"code": "3CT", "calibration_scope": "experiment"},
        tmp_path,
        900,
        600,
    )

    mask = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    # The focal mouse may climb onto a cage. Cage footprints are therefore
    # semantic regions, never destructive tracking masks.
    assert mask[300, 105] == 255
    assert mask[300, 795] == 255
    assert mask[300, 154] == 255
    assert mask[300, 158] == 255
    assert mask[300, 176] == 255
    assert mask[300, 724] == 255
