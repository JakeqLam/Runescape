"""Tests for human-like mouse motion path generation."""
from __future__ import annotations

import itertools
import random

from backend.app.mouse_motion import human_duration_ms, human_path


def test_human_path_exact_endpoints_and_deterministic_seed():
    first = human_path((10, 20), (410, 320), random.Random(7), steps=12)
    second = human_path((10, 20), (410, 320), random.Random(7), steps=12)
    assert first == second
    assert len(first) == 12
    assert first[-1] == (410, 320)
    assert first[0] != first[-1]
    assert all(0 <= x <= 450 and 0 <= y <= 360 for x, y in first)


def test_human_path_collapses_tiny_distance_and_duplicates():
    assert human_path((5, 5), (5, 5), random.Random(1)) == [(5, 5)]
    assert human_path((5, 5), (5.4, 5.2), random.Random(1)) == [(5, 5)]
    path = human_path((0, 0), (100, 0), random.Random(3), steps=30, jitter_px=0.0)
    assert path[-1] == (100, 0)
    assert all(a != b for a, b in itertools.pairwise(path))


def test_human_duration_bounds_and_distance_scaling():
    rng = random.Random(2)
    assert human_duration_ms((10, 10), (10, 10), rng) == 0
    near = [human_duration_ms((0, 0), (40, 0), random.Random(i)) for i in range(10)]
    far = [human_duration_ms((0, 0), (600, 400), random.Random(i)) for i in range(10)]
    assert all(80 <= value <= 280 for value in near + far)
    assert sum(far) / len(far) > sum(near) / len(near)
    value = human_duration_ms((0, 0), (10, 0), rng, min_ms=10, max_ms=20, ms_per_px=1.0)
    assert 10 <= value <= 20
