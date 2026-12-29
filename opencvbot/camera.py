"""Shared camera geometry helpers for bots (startup mid-angle pitch)."""

from __future__ import annotations

import random

#: OSRS camera pitch uses a 14-bit angle table (16384 units = 360 degrees).
#: The client's normal third-person pitch is 1024 (~22.5 deg) and its
#: top-down limit is 4160 (~91.4 deg); startup uses halfway between them.
THIRD_PERSON_CAMERA_PITCH = 1024
TOP_DOWN_CAMERA_PITCH = 4160
STARTUP_CAMERA_PITCH = (THIRD_PERSON_CAMERA_PITCH + TOP_DOWN_CAMERA_PITCH) // 2
CAMERA_PITCH_UNITS_PER_DEGREE = 16384.0 / 360.0
STARTUP_PITCH_OFFSET_DEG = 5.0
#: Approximate pitch change per pixel of middle-button drag (used for the
#: first closed-loop step and the no-feed fallback; feed feedback corrects it).
CAMERA_PITCH_UNITS_PER_DRAG_PX = 12.0


def startup_pitch_target(rng: random.Random) -> tuple[int, float]:
    """Return ``(target_pitch, offset_deg)`` for the mid-angle startup camera."""
    offset_deg = rng.uniform(-STARTUP_PITCH_OFFSET_DEG, STARTUP_PITCH_OFFSET_DEG)
    target = round(STARTUP_CAMERA_PITCH + offset_deg * CAMERA_PITCH_UNITS_PER_DEGREE)
    return target, offset_deg
