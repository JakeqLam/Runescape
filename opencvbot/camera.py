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


def startup_pitch_target(rng: random.Random) -> tuple[int, float]:
    """Return ``(target_pitch, offset_deg)`` for the ~45 deg startup camera."""
    offset_deg = rng.uniform(-STARTUP_PITCH_OFFSET_DEG, STARTUP_PITCH_OFFSET_DEG)
    target = round(
        PLAYER_VIEW_CAMERA_PITCH + offset_deg * CAMERA_PITCH_UNITS_PER_DEGREE
    )
    return target, offset_deg
