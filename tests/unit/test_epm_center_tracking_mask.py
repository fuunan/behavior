from pathlib import Path

import cv2

from backend.app.analysis.epm import derive_epm_center_region
from backend.app.api.v1.workflows import _tracking_mask_from_calibration


OPEN_ARMS = [
    {"x1": 100, "y1": 400, "x2": 400, "y2": 600},
    {"x1": 600, "y1": 400, "x2": 900, "y2": 600},
]
CLOSE_ARMS = [
    {"x1": 400, "y1": 100, "x2": 600, "y2": 400},
    {"x1": 400, "y1": 600, "x2": 600, "y2": 900},
]


def test_epm_center_is_derived_from_perpendicular_arm_corridors():
    assert derive_epm_center_region(OPEN_ARMS, CLOSE_ARMS) == {
        "x1": 400.0,
        "y1": 400.0,
        "x2": 600.0,
        "y2": 600.0,
    }


def test_epm_tracking_mask_includes_entire_junction(tmp_path: Path):
    path = _tracking_mask_from_calibration(
        {
            "calibrations": {
                "experiment": {
                    "config": {
                        "open_arms": OPEN_ARMS,
                        "close_arms": CLOSE_ARMS,
                        "_canvas": {"width": 1000, "height": 1000},
                    }
                }
            }
        },
        {"calibration_scope": "experiment"},
        tmp_path,
        1000,
        1000,
    )

    mask = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    assert mask[500, 500] == 255
    assert mask[401, 599] == 255
    assert mask[300, 300] == 0

