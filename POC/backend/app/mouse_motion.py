"""Human-like mouse motion paths: eased, slightly curved and jittered, exact endpoint."""
from __future__ import annotations

import math
import random

MIN_MOVE_MS = 80
MAX_MOVE_MS = 280
MS_PER_PIXEL = 0.6
DEFAULT_JITTER_PX = 1.2
DEFAULT_CURVE_FRACTION = 0.12


def human_duration_ms(start: tuple[float, float], end: tuple[float, float],
                      rng: random.Random | None = None, *, min_ms: int = MIN_MOVE_MS,
                      max_ms: int = MAX_MOVE_MS, ms_per_px: float = MS_PER_PIXEL) -> int:
    """Distance-proportional duration with a small random variation."""
    distance = math.hypot(end[0] - start[0], end[1] - start[1])
    if distance <= 1.0:
        return 0
    rng = rng or random.Random()
    raw = distance * ms_per_px * rng.uniform(0.85, 1.2)
    return round(max(min_ms, min(max_ms, raw)))


def human_path(start: tuple[float, float], end: tuple[float, float],
               rng: random.Random | None = None, *, steps: int | None = None,
               duration_ms: float | None = None, jitter_px: float = DEFAULT_JITTER_PX,
               curve_fraction: float = DEFAULT_CURVE_FRACTION) -> list[tuple[int, int]]:
    """Return rounded integer points from just after start to exact end.

    Uses a quadratic Bezier with a random perpendicular bow, smoothstep easing and
    damped jitter that vanishes at the endpoint. Consecutive duplicates are collapsed;
    the last point is always exactly the rounded destination.
    """
    rng = rng or random.Random()
    sx, sy = float(start[0]), float(start[1])
    ex, ey = float(end[0]), float(end[1])
    final = (round(ex), round(ey))
    dx, dy = ex - sx, ey - sy
    distance = math.hypot(dx, dy)
    if distance <= 1.0:
        return [final]
    if steps is None:
        if duration_ms is not None and duration_ms > 0:
            steps = max(2, min(30, round(duration_ms / 16.0)))
        else:
            steps = max(3, min(24, round(distance / 7.0) + rng.randint(1, 4)))
    steps = max(1, int(steps))
    nx, ny = -dy / distance, dx / distance
    bend = rng.uniform(-1.0, 1.0) * min(28.0, distance * curve_fraction)
    cx = (sx + ex) / 2.0 + nx * bend + dx * rng.uniform(-0.04, 0.04)
    cy = (sy + ey) / 2.0 + ny * bend + dy * rng.uniform(-0.04, 0.04)
    points: list[tuple[int, int]] = []
    for index in range(1, steps + 1):
        t = index / steps
        eased = t * t * (3.0 - 2.0 * t)  # slow start, accelerate, slow finish
        inv = 1.0 - eased
        bx = inv * inv * sx + 2.0 * inv * eased * cx + eased * eased * ex
        by = inv * inv * sy + 2.0 * inv * eased * cy + eased * eased * ey
        if index < steps and jitter_px > 0:
            damp = math.sin(math.pi * t)
            bx += rng.uniform(-jitter_px, jitter_px) * damp
            by += rng.uniform(-jitter_px, jitter_px) * damp
        point = (round(bx), round(by))
        if not points or point != points[-1]:
            points.append(point)
    if not points or points[-1] != final:
        points.append(final)
    return points


__all__ = [
    "DEFAULT_CURVE_FRACTION",
    "DEFAULT_JITTER_PX",
    "MAX_MOVE_MS",
    "MIN_MOVE_MS",
    "MS_PER_PIXEL",
    "human_duration_ms",
    "human_path",
]
