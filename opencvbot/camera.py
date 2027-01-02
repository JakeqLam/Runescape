"""Shared camera geometry helpers for bots (startup ~45 deg player view)."""

from __future__ import annotations

import random

#: OSRS camera pitch uses a 14-bit angle table (16384 units = 360 degrees).
#: 1024 units is the flat ~22.5 deg limit, 2048 is ~45 deg (standard angled
#: view looking at the player), and 4096 is ~90 deg straight top-down.
THIRD_PERSON_CAMERA_PITCH = 1024
TOP_DOWN_CAMERA_PITCH = 4096
PLAYER_VIEW_CAMERA_PITCH = 2048  # ~45 degrees looking at the player
#: Backwards-compatible alias for the startup target constant.
STARTUP_CAMERA_PITCH = PLAYER_VIEW_CAMERA_PITCH
CAMERA_PITCH_UNITS_PER_DEGREE = 16384.0 / 360.0
STARTUP_PITCH_OFFSET_DEG = 3.0
#: Live-calibrated pitch change per pixel of posted middle-button drag (used
#: for the closed-loop step and the no-feed fallback; feedback corrects drift).
CAMERA_PITCH_UNITS_PER_DRAG_PX = 17.0

#: Human-like startup tilt pacing: a brief reach/pause, a few imperfect
#: corrections with natural settle pauses, and no mechanical retry loop.
STARTUP_MAX_DRAGS = 4
STARTUP_PITCH_TOLERANCE = 60
STARTUP_PRE_PAUSE = (0.18, 0.45)
STARTUP_SETTLE_PAUSE = (0.32, 0.72)
STARTUP_LONG_PAUSE_CHANCE = 0.18
STARTUP_LONG_PAUSE = (0.25, 0.55)
STARTUP_DRAG_MIN_PX = 3.0
STARTUP_DRAG_MAX_PX = 180.0
STARTUP_FIRST_CORRECTION = (0.72, 0.94)
STARTUP_NEXT_CORRECTION = (0.84, 1.02)
STARTUP_STALL_UNITS = 5


def startup_pitch_target(rng: random.Random) -> tuple[int, float]:
    """Return ``(target_pitch, offset_deg)`` for the ~45 deg startup camera."""
    offset_deg = rng.uniform(-STARTUP_PITCH_OFFSET_DEG, STARTUP_PITCH_OFFSET_DEG)
    target = round(
        PLAYER_VIEW_CAMERA_PITCH + offset_deg * CAMERA_PITCH_UNITS_PER_DEGREE
    )
    return target, offset_deg


def tilt_start_fraction(rng: random.Random, pixels: float) -> tuple[float, float]:
    """Randomised interior drag start for a vertical camera tilt.

    The x fraction varies within a small central band (no horizontal drag is
    sent, so yaw stays unchanged); downward drags start high and upward drags
    start low so each drag stays inside the canvas.
    """
    x_frac = rng.uniform(0.46, 0.56)
    if pixels > 0:
        y_frac = rng.uniform(0.18, 0.27)
    else:
        y_frac = rng.uniform(0.73, 0.81)
    return x_frac, y_frac


def startup_tilt_pixels(
    error: float,
    units_per_px: float,
    rng: random.Random,
    attempt: int,
) -> float:
    """Signed human-like tilt drag for the remaining pitch ``error``.

    The first correction deliberately under-shoots a little and later ones
    allow small natural overshoot; feedback in the caller trims any residual.
    """
    band = STARTUP_FIRST_CORRECTION if attempt == 0 else STARTUP_NEXT_CORRECTION
    fraction = rng.uniform(*band)
    scale = max(4.0, float(units_per_px))
    pixels = max(
        STARTUP_DRAG_MIN_PX,
        min(STARTUP_DRAG_MAX_PX, abs(float(error)) * fraction / scale),
    )
    return pixels if error > 0 else -pixels


def startup_settle_pause(rng: random.Random) -> float:
    """Human-like pause to check the camera after a tilt drag."""
    pause = rng.uniform(*STARTUP_SETTLE_PAUSE)
    if rng.random() < STARTUP_LONG_PAUSE_CHANCE:
        pause += rng.uniform(*STARTUP_LONG_PAUSE)
    return pause
