"""五范式统一工作流的端到端服务验收。"""
from __future__ import annotations

import math

import pandas as pd
import pytest

from backend.app.paradigms import get_paradigm_definition, list_paradigm_definitions
from backend.app.services.workflow_service import WorkflowService
from backend.app.storage.local import LocalFileStore


def _xy() -> list[dict[str, float]]:
    return [
        {"X": 150 + index * 6 % 700, "Y": 150 + index * 9 % 700}
        for index in range(180)
    ]


def _nor() -> list[dict[str, float]]:
    return (
        [{"X": 300 + index % 4, "Y": 500 + index % 3} for index in range(60)]
        + [{"X": 700 + index % 4, "Y": 500 + index % 3} for index in range(100)]
        + [{"X": 500, "Y": 500} for _ in range(20)]
    )


def _epm() -> list[dict[str, float]]:
    return (
        [{"X": 150 + index, "Y": 500} for index in range(100)]
        + [{"X": 500, "Y": 150 + index} for index in range(80)]
    )


def _three_chamber() -> dict[str, list[dict[str, float]]]:
    return {
        "phase1": _xy(),
        "phase2": (
            [{"X": 100, "Y": 300} for _ in range(130)]
            + [{"X": 800, "Y": 300} for _ in range(50)]
        ),
        "phase3": (
            [{"X": 100, "Y": 300} for _ in range(50)]
            + [{"X": 800, "Y": 300} for _ in range(130)]
        ),
    }


def _barnes(calibration: dict) -> list[dict[str, float]]:
    target = next(
        hole for hole in calibration["holes"]
        if hole["number"] == calibration["target_hole"]
    )
    rows = []
    for frame in range(100):
        progress = min(frame / 70, 1)
        x = 640 + (target["cx"] - 640) * progress
        y = 480 + (target["cy"] - 480) * progress
        rows.append({
            "Frame": frame,
            "Nose_X": x,
            "Nose_Y": y,
            "Head_X": x,
            "Head_Y": y,
            "Body_X": x,
            "Body_Y": y,
            "TailBase_X": x,
            "TailBase_Y": y,
        })
    return rows


@pytest.mark.parametrize(
    ("paradigm", "tracking", "expected_metric"),
    [
        ("OF", _xy, "center_time"),
        ("NOR", _nor, "DI"),
        ("EPM", _epm, "open_time"),
        ("3CT", _three_chamber, "P2_SI"),
        ("BARNES", None, "escape_latency_sec"),
    ],
)
def test_all_paradigms_share_one_workflow(
    tmp_path,
    paradigm,
    tracking,
    expected_metric,
):
    service = WorkflowService(LocalFileStore(str(tmp_path)))
    definition = get_paradigm_definition(paradigm)
    scope = "mouse-01" if definition["calibration_scope"] == "subject" else "experiment"

    calibrated = service.set_calibration(
        101,
        7,
        paradigm,
        scope,
        definition["default_calibration"],
    )
    assert calibrated["state"] == "calibrated"

    tracking_data = (
        _barnes(definition["default_calibration"])
        if paradigm == "BARNES"
        else tracking()
    )
    result = service.analyze(
        101,
        7,
        paradigm,
        "mouse-01",
        tracking_data=tracking_data,
        tracking_csv_path=None,
        tracking_csv_paths=None,
        video_id="video-01",
        params={},
    )

    assert result["errors"] == []
    assert expected_metric in result["indicators"]
    workflow = service.load_manifest(101, 7, paradigm)
    assert workflow["state"] == "completed"
    assert any(
        event["type"] == "trajectory_quality"
        and event["status"] == "informational"
        and event["nonblocking"] is True
        for event in workflow["review_events"]
    )
    assert workflow["analyses"][0]["subject_label"] == "mouse-01"
    assert (tmp_path / "experiments" / "101" / "analyzed" / "indicator.csv").exists()


def test_capability_registry_is_the_single_five_paradigm_contract():
    definitions = list_paradigm_definitions()
    assert [item["code"] for item in definitions] == ["OF", "NOR", "EPM", "3CT", "BARNES"]
    for definition in definitions:
        assert definition["required_calibration"]
        assert definition["default_calibration"]
        assert definition["metrics"]
        assert definition["tracking_shape"] in {"single", "phased", "keypoints"}


def test_barnes_keeps_all_training_trials_and_probe_independent(tmp_path):
    service = WorkflowService(LocalFileStore(str(tmp_path)))
    definition = get_paradigm_definition("BARNES")
    service.set_calibration(
        202,
        8,
        "BARNES",
        "mouse-13",
        definition["default_calibration"],
    )

    tracking_data = {}
    observation_contexts = {}
    unit_id = 100
    for day in range(1, 5):
        for trial in range(1, 4):
            unit_id += 1
            key = f"training__s{day:02d}__t{trial:02d}__u{unit_id}"
            tracking_data[key] = _barnes(definition["default_calibration"])
            observation_contexts[key] = {
                "observation_key": key,
                "observation_unit_id": unit_id,
                "slot_key": "training",
                "session_number": day,
                "trial_number": trial,
                "fps": 10,
            }
    unit_id += 1
    probe_key = f"probe__s05__t01__u{unit_id}"
    tracking_data[probe_key] = _barnes(definition["default_calibration"])
    observation_contexts[probe_key] = {
        "observation_key": probe_key,
        "observation_unit_id": unit_id,
        "slot_key": "probe",
        "session_number": 5,
        "trial_number": 1,
        "fps": 10,
    }

    result = service.analyze(
        202,
        8,
        "BARNES",
        "mouse-13",
        tracking_data=tracking_data,
        tracking_csv_path=None,
        tracking_csv_paths=None,
        video_id=None,
        params={"observation_contexts": observation_contexts},
        observation_unit_ids=[
            context["observation_unit_id"]
            for context in observation_contexts.values()
        ],
    )

    assert result["errors"] == []
    assert result["indicators"]["observation_count"] == 13
    assert len(result["observation_results"]) == 13
    assert len(result["tracking_artifacts"]) == 13
    assert {
        item["context"]["observation_unit_id"]
        for item in result["observation_results"]
    } == set(range(101, 114))
    assert all(
        "escape_latency_sec" in item["indicators"]
        for item in result["observation_results"]
    )
