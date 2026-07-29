from backend.app.pipeline.tracker import _identity_candidate_allowed


EXCLUSIONS = [{"cx": 100.0, "cy": 100.0, "radius": 40.0}]


def candidate(x: float, y: float, area: float = 500.0) -> dict:
    return {"x": x, "y": y, "area": area}


def test_cage_core_is_not_an_initial_focal_mouse_candidate():
    assert not _identity_candidate_allowed(
        candidate(120, 100),
        EXCLUSIONS,
        conservative=True,
        has_previous=False,
        missed_frames=0,
        max_gap_frames=15,
        previous_area=500,
    )


def test_boundary_is_available_while_continuously_tracked():
    assert _identity_candidate_allowed(
        candidate(145, 100),
        EXCLUSIONS,
        conservative=True,
        has_previous=True,
        missed_frames=0,
        max_gap_frames=15,
        previous_area=500,
    )


def test_gap_does_not_reacquire_a_candidate_next_to_the_cage():
    assert not _identity_candidate_allowed(
        candidate(145, 100),
        EXCLUSIONS,
        conservative=True,
        has_previous=True,
        missed_frames=1,
        max_gap_frames=15,
        previous_area=500,
    )


def test_gap_rejects_implausible_area_change():
    assert not _identity_candidate_allowed(
        candidate(170, 100, area=1600),
        EXCLUSIONS,
        conservative=True,
        has_previous=True,
        missed_frames=1,
        max_gap_frames=15,
        previous_area=500,
    )


def test_long_gap_can_reacquire_outside_the_cage_core():
    assert _identity_candidate_allowed(
        candidate(145, 100, area=1600),
        EXCLUSIONS,
        conservative=True,
        has_previous=True,
        missed_frames=15,
        max_gap_frames=15,
        previous_area=500,
    )


def test_continuous_focal_mouse_can_enter_the_cage_core():
    assert _identity_candidate_allowed(
        candidate(120, 100),
        EXCLUSIONS,
        conservative=True,
        has_previous=True,
        missed_frames=0,
        max_gap_frames=15,
        previous_area=500,
    )


def test_gap_never_reacquires_inside_the_cage_core():
    assert not _identity_candidate_allowed(
        candidate(120, 100),
        EXCLUSIONS,
        conservative=True,
        has_previous=True,
        missed_frames=1,
        max_gap_frames=15,
        previous_area=500,
    )
