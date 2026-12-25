"""Tests for opencvbot.pathing (camera search sweeps and pauses)."""

from __future__ import annotations

import random

from opencvbot.pathing import SearchPath, SearchStep


def test_search_path_rotates_every_nth_idle_scan_with_bounded_hold() -> None:
    path = SearchPath(random.Random(1), nudge_every=3, camera_hold=(0.09, 0.22))
    for idle in range(9):
        step = path.plan(idle)
        assert isinstance(step, SearchStep)
        assert step.pause > 0.3
        rotating = idle % 3 == 2
        if rotating:
            assert step.rotate in (-1, 1)
            assert 0.09 <= step.rotate_hold <= 0.22
            assert step.drift is False
        else:
            assert step.rotate == 0 and step.rotate_hold == 0.0


def test_search_path_sweeps_one_direction_then_reverses() -> None:
    path = SearchPath(random.Random(3), nudge_every=3, sweep_length=(2, 2))
    directions = [path.plan(idle).rotate for idle in (2, 5, 8, 11)]
    first, second, third, fourth = directions
    assert first == second and first in (-1, 1)
    assert third == fourth == -first


def test_search_path_drift_only_happens_on_non_rotating_scans() -> None:
    path = SearchPath(random.Random(4), nudge_every=3, drift_chance=1.0)
    drifts = [path.plan(idle).drift for idle in range(9)]
    assert drifts == [True, True, False, True, True, False, True, True, False]
    radius = path.plan(0).drift_radius
    assert 12 <= radius <= 22
