from pathlib import Path

import cv2

from backend.app.api.v1.workflows import _tracking_mask_from_calibration


def test_barnes_tracking_mask_uses_independent_ellipse_axes(tmp_path: Path):
    manifest = {
        "calibrations": {
            "mouse-1": {
                "config": {
                    "_canvas": {"width": 200, "height": 120},
                    "arena": {
                        "cx": 100,
                        "cy": 60,
                        "radius": 50,
                        "rx": 70,
                        "ry": 30,
                    },
                },
            },
        },
    }

    path = _tracking_mask_from_calibration(
        manifest,
        {"code": "BARNES", "calibration_scope": "subject"},
        tmp_path,
        200,
        120,
    )

    mask = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    assert mask[60, 165] == 255
    assert mask[95, 100] == 0
