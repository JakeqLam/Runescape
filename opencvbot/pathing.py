"""Pathing: where the bot looks / how the camera sweeps when nothing is verified.

The bot attacks targets that are visible after hover verification.  When a
scan finds none, :class:`SearchPath` plans a human-ish search pattern:

* short pauses with occasional longer hesitation;
* every third empty scan the camera is nudged with LEFT/RIGHT arrow keys for a
  jittered duration (``rotate`` -1 / +1), sweeping several nudges in one
  direction before reversing;
* otherwise the mouse drifts a few pixels as a fidget.

The planner is pure logic (returns a :class:`SearchStep`); the bot executes
the step with the real input/background backend.  Background input mode
cannot press gameplay camera keys safely, so the bot falls back to drift.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from opencvbot.antiban import AntibanPolicy


@dataclass(frozen=True)
class SearchStep:
    """One search action decided by :class:`SearchPath`."""

    pause: float
    rotate: int = 0  # -1 = LEFT, +1 = RIGHT, 0 = no camera nudge this step
    rotate_hold: float = 0.0
    drift: bool = False
    drift_radius: int = 16


class SearchPath:
    """Sweep the camera in one direction, then reverse, with fidgets/pauses."""

    def __init__(
        self,
        rng: random.Random | None = None,
        *,
        policy: AntibanPolicy | None = None,
        nudge_every: int = 3,
        sweep_length: tuple[int, int] = (3, 6),
        pause_range: tuple[float, float] = (0.35, 0.9),
        extra_pause: tuple[float, float] = (0.2, 0.5),
        camera_hold: tuple[float, float] = (0.09, 0.22),
        drift_chance: float = 0.6,
        drift_radius: tuple[int, int] = (12, 22),
    ) -> None:
        self.rng = rng or random.Random()
        self.policy = policy or AntibanPolicy()
        self.nudge_every = max(1, int(nudge_every))
        self.sweep_length = sweep_length
        self.pause_range = pause_range
        self.extra_pause = extra_pause
        self.camera_hold = camera_hold
        self.drift_chance = drift_chance
        self.drift_radius = drift_radius
        self.direction = self.rng.choice((-1, 1))
        self._sweep_left = self.rng.randint(*sweep_length)

    def plan(self, idle_scans: int) -> SearchStep:
        """Decide what to do after ``idle_scans`` consecutive empty scans."""
        pause = self.rng.uniform(*self.pause_range)
        rotating = idle_scans % self.nudge_every == self.nudge_every - 1
        if rotating:
            pause += self.rng.uniform(*self.extra_pause)
            if self._sweep_left <= 0:
                self.direction = -self.direction
                self._sweep_left = self.rng.randint(*self.sweep_length)
            self._sweep_left -= 1
            return SearchStep(
                pause=pause,
                rotate=self.direction,
                rotate_hold=self.rng.uniform(*self.camera_hold),
            )
        radius = self.rng.randint(*self.drift_radius)
        return SearchStep(
            pause=pause,
            drift=self.rng.random() < self.drift_chance,
            drift_radius=radius,
        )
