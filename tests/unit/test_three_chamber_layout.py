from types import SimpleNamespace

import pytest

from backend.app.api.v1.workflows import _three_chamber_layout_social_side


def _readiness(spatial_index: int) -> dict:
    return {
        "observation_units": [{
            "slot_key": "phase2",
            "metadata": {
                "transformation": {"spatial_index": spatial_index},
            },
        }],
    }


@pytest.mark.parametrize(
    ("placement", "spatial_index", "expected"),
    [
        ("out", 1, "right"),
        ("out", 2, "left"),
        ("out", 3, "left"),
        ("in", 1, "left"),
        ("in", 2, "right"),
        ("in", 3, "right"),
    ],
)
def test_three_chamber_layout_mapping(placement, spatial_index, expected):
    experiment = SimpleNamespace(
        paradigm="3CT",
        params={"placement": placement},
    )

    assert _three_chamber_layout_social_side(
        experiment, _readiness(spatial_index)
    ) == expected


def test_three_chamber_layout_does_not_guess_without_metadata():
    experiment = SimpleNamespace(paradigm="3CT", params={})

    assert _three_chamber_layout_social_side(experiment, {}) is None
