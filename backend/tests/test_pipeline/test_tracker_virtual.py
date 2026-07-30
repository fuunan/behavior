import cv2
import numpy as np
import pandas as pd
import pytest

from backend.app.pipeline.tracker import (
    TrackingCanceled, _group_nearby_contours, track_one_mouse,
)


def test_nearby_foreground_fragments_are_grouped_as_one_mouse():
    first = np.array([[[0, 0]], [[20, 0]], [[20, 20]], [[0, 20]]])
    second = np.array([[[40, 21]], [[60, 21]], [[60, 41]], [[40, 41]]])
    distant = np.array([[[150, 150]], [[170, 150]], [[170, 170]], [[150, 170]]])

    groups = _group_nearby_contours([first, second, distant], 25)

    assert sorted(len(group) for group in groups) == [1, 2]


def test_tracker_honors_cancellation_before_start(tmp_path):
    with pytest.raises(TrackingCanceled, match="用户取消"):
        track_one_mouse(
            str(tmp_path / "unused.avi"),
            str(tmp_path),
            str(tmp_path),
            cancel_check=lambda: True,
        )


def test_virtual_time_and_crop_transform_are_tracked_without_materialization(
    tmp_path,
):
    source = tmp_path / "source.avi"
    writer = cv2.VideoWriter(
        str(source),
        cv2.VideoWriter_fourcc(*"MJPG"),
        10.0,
        (80, 60),
    )
    assert writer.isOpened()
    for index in range(50):
        frame = np.full((60, 80, 3), 230, dtype=np.uint8)
        cv2.circle(frame, (20 + index % 30, 30), 5, (15, 15, 15), -1)
        writer.write(frame)
    writer.release()

    progress = []
    name, ok = track_one_mouse(
        str(source),
        str(tmp_path),
        str(tmp_path),
        output_name="virtual",
        parameters={
            "background_samples": 20,
            "difference_threshold": 20,
            "min_area_px": 10,
            "max_area_px": 500,
            "erosion_iterations": 0,
            "background_method": "bright_percentile",
        },
        transformation={
            "start_sec": 1.0,
            "end_sec": 3.0,
            "crop": {"x": 10, "y": 0, "width": 50, "height": 60},
        },
        progress_callback=progress.append,
    )

    assert ok is True
    assert name == "virtual"
    tracking = pd.read_csv(tmp_path / "virtual.csv")
    assert len(tracking) == 20
    assert tracking["Frame"].tolist() == list(range(20))
    assert tracking["X"].between(0, 49).all()
    assert {
        "Body_X", "Body_Y", "Nose_X", "Nose_Y",
        "Tailbase_X", "Tailbase_Y", "Detected",
    }.issubset(tracking.columns)
    assert tracking["Detected"].mean() > 0.8
    assert progress[0] == 0.0
    assert progress[-1] == 1.0
