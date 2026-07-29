"""仓库内 Barnes 样例数据的命名识别回归。"""
from pathlib import Path

import pytest

from backend.app.services.barnes_service import BarnesService
from backend.app.storage.local import LocalFileStore


def test_barnes_sample_folder_is_recognized_as_12_training_plus_probe(tmp_path):
    sample = (
        Path(__file__).resolve().parents[3]
        / "tests"
        / "fixtures"
        / "videos"
        / "巴恩斯"
        / "1het-m-1"
    )
    if not sample.is_dir():
        pytest.skip("Barnes 样例视频未加入工作区")

    service = BarnesService(LocalFileStore(str(tmp_path / "store")))
    preview = service.preview_import([str(sample)], inspect_video=False)

    assert preview["summary"]["video_count"] == 13
    assert preview["summary"]["mouse_count"] == 1
    assert preview["summary"]["training_count"] == 12
    assert preview["summary"]["probe_count"] == 1
    assert {row["day_index"] for row in preview["rows"]} == {1, 2, 3, 4, 5}
    assert preview["rows"][-1]["phase"] == "probe"
