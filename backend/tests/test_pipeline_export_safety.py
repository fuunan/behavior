from pathlib import Path
import asyncio

import pytest

from backend.app.services.pipeline_service import PipelineService
from backend.app.storage.local import LocalFileStore


@pytest.mark.parametrize("output_path", ["../../outside.csv", "C:/outside.csv", "\\\\server\\share\\x.csv", "../exports/x.csv"])
def test_export_rejects_paths_outside_export_root(output_path: str, tmp_path: Path, monkeypatch) -> None:
    service = PipelineService(None, LocalFileStore(tmp_path / "files"))
    monkeypatch.setattr(service, "aggregate", _non_empty_aggregate)
    with pytest.raises(ValueError, match="invalid_export_path"):
        asyncio.run(service.export([1], output_path=output_path))


def test_export_uses_unique_name_and_never_overwrites(tmp_path: Path, monkeypatch) -> None:
    service = PipelineService(None, LocalFileStore(tmp_path / "files"))
    monkeypatch.setattr(service, "aggregate", _non_empty_aggregate)
    first = asyncio.run(service.export([1]))
    second = asyncio.run(service.export([1]))
    assert first != second
    assert Path(first).read_bytes() == Path(second).read_bytes()


async def _non_empty_aggregate(*args, **kwargs):
    import pandas as pd

    return pd.DataFrame([{"mouse_id": "m1", "experiment_id": 1, "distance": 2.0}])
