import cv2

from backend.app.services.preprocessing_service import _activity_mask


def test_activity_mask_supports_normalized_ellipse():
    mask, coverage = _activity_mask(
        {
            "shape": "ellipse",
            "coordinate_space": "normalized",
            "center": {"x": 0.5, "y": 0.5},
            "radius_x": 0.4,
            "radius_y": 0.25,
            "margin_px": 0,
        },
        width=200,
        height=100,
    )

    assert mask[50, 175] == 255
    assert mask[80, 100] == 0
    assert 0.30 < coverage < 0.34
    assert cv2.countNonZero(mask) > 0
