"""同一小鼠多次实验在绘图前的独立样本处理。"""
import numpy as np

from backend.app.plotting.bioplot_adapter import BioPlotAdapter


def _rows():
    return [
        {
            "mouse_db_id": 1, "mouse_id": "M1", "genotype": "WT",
            "metric_key": "distance", "value": 10.0, "repeat_number": 1,
            "performed_at": "2026-01-01T10:00:00", "qc_status": "passed",
        },
        {
            "mouse_db_id": 1, "mouse_id": "M1", "genotype": "WT",
            "metric_key": "distance", "value": 14.0, "repeat_number": 2,
            "performed_at": "2026-01-08T10:00:00", "qc_status": "passed",
        },
        {
            "mouse_db_id": 2, "mouse_id": "M2", "genotype": "WT",
            "metric_key": "distance", "value": 20.0, "repeat_number": 1,
            "performed_at": "2026-01-01T10:00:00", "qc_status": "passed",
        },
    ]


def test_mouse_mean_uses_each_mouse_once():
    selected, names, arrays = BioPlotAdapter._group_data(
        _rows(), "distance", "genotype", "mouse_mean"
    )
    assert names == ["WT"]
    assert len(selected) == 2
    np.testing.assert_allclose(np.sort(arrays[0]), [12.0, 20.0])


def test_latest_and_all_sessions_are_explicit_alternatives():
    _, _, latest = BioPlotAdapter._group_data(
        _rows(), "distance", "genotype", "latest"
    )
    _, _, all_sessions = BioPlotAdapter._group_data(
        _rows(), "distance", "genotype", "all_sessions"
    )
    np.testing.assert_allclose(np.sort(latest[0]), [14.0, 20.0])
    np.testing.assert_allclose(np.sort(all_sessions[0]), [10.0, 14.0, 20.0])
