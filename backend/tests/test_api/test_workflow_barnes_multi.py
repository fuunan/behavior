from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from backend.app.api.v1 import workflows
from backend.app.services.analysis_run_service import AnalysisRunCoordinator
from backend.app.services.media_resolution_service import AssignedMediaResolver
from backend.app.storage.local import LocalFileStore


_TEST_LOOP = asyncio.new_event_loop()


def _run(coroutine):
    asyncio.set_event_loop(_TEST_LOOP)
    return _TEST_LOOP.run_until_complete(coroutine)


def _analysis(count: int = 13) -> dict:
    observations = []
    for index in range(count):
        unit_id = 100 + index
        slot_key = "training" if index < 12 else "probe"
        session = index // 3 + 1 if index < 12 else 5
        trial = index % 3 + 1 if index < 12 else 1
        key = f"{slot_key}__s{session:02d}__t{trial:02d}__u{unit_id}"
        observations.append({
            "context": {
                "observation_key": key,
                "observation_unit_id": unit_id,
                "slot_key": slot_key,
                "session_number": session,
                "trial_number": trial,
            },
            "indicators": {"escape_latency_sec": float(index + 1)},
        })
    return {
        "id": "workflow-analysis-1",
        "mouse_id": 7,
        "review_status": "available",
        "observation_results": observations,
    }


def test_barnes_observations_are_persisted_as_independent_results():
    membership = SimpleNamespace(id=55, status="ready")
    membership_result = MagicMock()
    membership_result.scalar_one_or_none.return_value = membership
    existing_result = MagicMock()
    existing_result.scalars.return_value.all.return_value = []
    db = MagicMock()
    db.execute = AsyncMock(side_effect=[membership_result, existing_result])
    db.flush = AsyncMock()
    added = []
    db.add.side_effect = added.append
    experiment = SimpleNamespace(id=9, paradigm="BARNES")

    changed = _run(
        AnalysisRunCoordinator(db).persist_available_analysis(
            experiment, _analysis()
        )
    )

    assert changed is True
    assert membership.status == "analyzed"
    assert len(added) == 13
    assert {tuple(item.observation_unit_ids) for item in added} == {
        (unit_id,) for unit_id in range(100, 113)
    }
    assert {
        item.indicators["__workflow_video_id"] for item in added
    } == {
        item["context"]["observation_key"]
        for item in _analysis()["observation_results"]
    }
    assert all(item.analysis_revision == 1 for item in added)


def test_automatic_tracking_keeps_every_unit_in_a_multi_asset_slot(
    monkeypatch, tmp_path
):
    video = tmp_path / "source.avi"
    video.write_bytes(b"video")
    tracking_dir = tmp_path / "tracking"
    tracking_dir.mkdir()
    manifest = {
        "videos": [],
        "calibrations": {
            "mouse-7": {
                "config": {
                    "holes": [
                        {"number": 1, "cx": 10, "cy": 10, "radius": 2}
                    ],
                    "target_hole": 1,
                }
            }
        },
    }
    service = SimpleNamespace(
        load_manifest=lambda *_: manifest,
        store=SimpleNamespace(ensure_dir=lambda *_: tracking_dir),
    )
    def fake_track(
        _video_path,
        output_dir,
        _figure_dir,
        _mask_path,
        *,
        output_name,
        parameters,
        transformation,
    ):
        csv_path = Path(output_dir, f"{output_name}.csv")
        if not csv_path.exists():
            csv_path.write_text("Frame,X,Y\n0,1,1\n", encoding="utf-8")
        return {}, True

    monkeypatch.setattr(
        "backend.app.services.analysis_run_service.track_one_mouse",
        fake_track,
    )
    db = SimpleNamespace(
        get=AsyncMock(return_value=SimpleNamespace(
            media_info={
                "duration_sec": 10,
                "width": 100,
                "height": 100,
                "fps": 30,
            },
            is_virtual=False,
            file_path=str(video),
            transformation={},
        ))
    )
    units = [
        {
            "id": unit_id,
            "slot_key": "training",
            "session_number": 1,
            "trial_number": trial,
            "source_ref": f"video-{trial}",
            "preprocess_output_id": unit_id,
        }
        for trial, unit_id in enumerate((101, 102, 103), start=1)
    ]
    readiness = {
        "mouse_id": 7,
        "resolved_assets": {"training": [101, 102, 103]},
        "observation_units": units,
    }
    experiment = SimpleNamespace(
        id=9, project_id=3, paradigm="BARNES"
    )

    coordinator = AnalysisRunCoordinator(db, service)
    coordinator.store = service.store
    single, paths, params, _ = _run(
        coordinator.automatic_tracking_sources(experiment, readiness, {})
    )

    assert single is None
    assert len(paths) == 3
    assert set(params["observation_contexts"]) == set(paths)
    assert {
        item["observation_unit_id"]
        for item in params["observation_contexts"].values()
    } == {101, 102, 103}

    damaged_path = Path(paths[next(iter(paths))])
    damaged_path.write_bytes(b"")
    _, repaired_paths, _, _ = _run(
        coordinator.automatic_tracking_sources(experiment, readiness, {})
    )
    assert repaired_paths is not None
    assert damaged_path.stat().st_size > 0


def test_automatic_tracking_resolves_imported_video_from_observation_metadata(
    monkeypatch, tmp_path
):
    video = tmp_path / "imported.avi"
    video.write_bytes(b"video")
    tracking_dir = tmp_path / "tracking"
    tracking_dir.mkdir()
    manifest = {
        "videos": [],
        "calibrations": {
            "mouse-7": {
                "config": {
                    "arena": {"cx": 50, "cy": 50, "radius": 40},
                    "holes": [
                        {"number": 1, "cx": 10, "cy": 10, "radius": 2}
                    ],
                    "target_hole": 1,
                }
            }
        },
    }
    service = SimpleNamespace(
        load_manifest=lambda *_: manifest,
        store=SimpleNamespace(ensure_dir=lambda *_: tracking_dir),
    )
    captured_paths = []

    def fake_track(
        video_path,
        output_dir,
        _figure_dir,
        _mask_path,
        *,
        output_name,
        parameters,
        transformation,
    ):
        captured_paths.append(Path(video_path))
        csv_path = Path(output_dir, f"{output_name}.csv")
        csv_path.write_text("Frame,X,Y\n0,1,1\n", encoding="utf-8")
        return {}, True

    monkeypatch.setattr(
        "backend.app.services.analysis_run_service.track_one_mouse",
        fake_track,
    )
    db = SimpleNamespace(get=AsyncMock())
    readiness = {
        "mouse_id": 7,
        "resolved_assets": {"probe": [201]},
        "observation_units": [{
            "id": 201,
            "slot_key": "probe",
            "session_number": 5,
            "trial_number": None,
            "source_ref": "imported-video-id",
            "preprocess_output_id": None,
            "metadata": {
                "stored_path": str(video),
                "fps": 30,
                "duration_sec": 10,
                "width": 100,
                "height": 100,
            },
        }],
    }
    experiment = SimpleNamespace(
        id=9, project_id=3, paradigm="BARNES"
    )

    coordinator = AnalysisRunCoordinator(db, service)
    coordinator.store = service.store
    single, paths, params, _ = _run(
        coordinator.automatic_tracking_sources(experiment, readiness, {})
    )

    assert single is not None
    assert paths is None
    assert captured_paths == [video]
    assert params["observation_contexts"]["probe__s05__t00__u201"][
        "observation_unit_id"
    ] == 201


def test_automatic_multiphase_tracking_uses_slot_keys_and_persists_contexts(
    monkeypatch, tmp_path
):
    """3CT/NOR analyzers consume semantic slot keys, never display keys."""
    video = tmp_path / "three-chamber.avi"
    video.write_bytes(b"video")
    tracking_dir = tmp_path / "tracking"
    tracking_dir.mkdir()
    manifest = {
        "videos": [],
        "calibrations": {
            "experiment": {
                "config": {
                    "_canvas": {"width": 100, "height": 80},
                    "left_rect": {"x1": 0, "y1": 0, "x2": 30, "y2": 80},
                    "right_rect": {"x1": 70, "y1": 0, "x2": 100, "y2": 80},
                }
            }
        },
    }
    service = SimpleNamespace(
        load_manifest=lambda *_: manifest,
        store=SimpleNamespace(ensure_dir=lambda *_: tracking_dir),
    )

    output_names = []

    def fake_track(
        _video_path, output_dir, _figure_dir, _mask_path, *, output_name,
        parameters, transformation,
    ):
        output_names.append(output_name)
        Path(output_dir, f"{output_name}.csv").write_text(
            "Frame,X,Y\\n0,10,10\\n1,11,11\\n", encoding="utf-8"
        )
        return {}, True

    monkeypatch.setattr(
        "backend.app.services.analysis_run_service.track_one_mouse",
        fake_track,
    )
    db = SimpleNamespace(
        get=AsyncMock(return_value=SimpleNamespace(
            media_info={"duration_sec": 10, "width": 100, "height": 80, "fps": 30},
            is_virtual=False,
            file_path=str(video),
            transformation={},
        ))
    )
    readiness = {
        "mouse_id": 7,
        "resolved_assets": {"phase1": [101], "phase2": [102], "phase3": [103]},
        "observation_units": [
            {
                "id": unit_id,
                "slot_key": slot_key,
                "session_number": None,
                "trial_number": None,
                "source_ref": f"video-{slot_key}",
                "preprocess_output_id": unit_id,
            }
            for unit_id, slot_key in ((101, "phase1"), (102, "phase2"), (103, "phase3"))
        ],
    }
    coordinator = AnalysisRunCoordinator(db, service)
    coordinator.store = service.store
    _, paths, params, _ = _run(
        coordinator.automatic_tracking_sources(
            SimpleNamespace(id=9, project_id=3, paradigm="3CT"), readiness, {}
        )
    )

    assert set(paths) == {"phase1", "phase2", "phase3"}
    assert set(params["observation_contexts"]) == {"phase1", "phase2", "phase3"}
    assert params["observation_contexts"]["phase1"]["observation_unit_id"] == 101

    _, forced_paths, forced_params, _ = _run(
        coordinator.automatic_tracking_sources(
            SimpleNamespace(id=9, project_id=3, paradigm="3CT"),
            readiness,
            {},
            force_rerun=True,
            run_nonce="job42-attempt1",
        )
    )
    assert set(paths.values()).isdisjoint(set(forced_paths.values()))
    assert len(output_names) == 6
    assert forced_params["run_provenance"]["tracking_execution"] == "full_rerun"
    assert forced_params["run_provenance"]["tracking_run_id"] == "job42-attempt1"



def test_analysis_phase_uses_persisted_context_and_legacy_slot_key_fallback(tmp_path):
    video = tmp_path / "assigned.avi"
    video.write_bytes(b"video")
    unit = SimpleNamespace(
        id=249,
        slot_key="phase1",
        source_kind="workflow_import",
        source_ref="phase1-video",
        preprocess_output_id=None,
        metadata_json={
            "stored_path": str(video), "width": 640, "height": 480, "fps": 30,
        },
    )
    db = SimpleNamespace(get=AsyncMock(return_value=unit))
    resolver = AssignedMediaResolver(
        db, LocalFileStore(str(tmp_path / "files")), str(tmp_path / "raw")
    )
    manifest = {"videos": []}
    contextual = _run(resolver.resolve_analysis_phase(
        {
            "observation_unit_ids": [249],
            "tracking_contexts": {
                "phase1": {"observation_unit_id": 249, "slot_key": "phase1"}
            },
        },
        "phase1",
        manifest,
    ))
    assert contextual.path == video
    assert contextual.media_info["width"] == 640

    # Analyses produced before R2-A stored an internal artifact key only.
    legacy = _run(resolver.resolve_analysis_phase(
        {"observation_unit_ids": [249]},
        "phase1__s00__t00__u249",
        manifest,
    ))
    assert legacy.path == video


def test_calibration_frame_resolves_imported_observation_metadata(
    monkeypatch, tmp_path
):
    video = tmp_path / "imported.avi"
    video.write_bytes(b"video")
    unit = SimpleNamespace(
        preprocess_output_id=None,
        metadata_json={"stored_path": str(video)},
    )
    no_assignment = MagicMock()
    no_assignment.scalar_one_or_none.return_value = None
    assigned_unit = MagicMock()
    assigned_unit.scalar_one_or_none.return_value = unit
    db = SimpleNamespace(
        execute=AsyncMock(side_effect=[no_assignment, assigned_unit])
    )
    experiment = SimpleNamespace(
        id=9, project_id=3, paradigm="BARNES"
    )
    service = SimpleNamespace(load_manifest=lambda *_: {"videos": []})
    monkeypatch.setattr(workflows, "_service", lambda: service)
    monkeypatch.setattr(
        "backend.app.services.media_resolution_service._preview_frame",
        lambda path: f"preview:{Path(path).name}".encode(),
    )

    content = _run(workflows._calibration_frame_content(experiment, db))

    assert content == b"preview:imported.avi"
