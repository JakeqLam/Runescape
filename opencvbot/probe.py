"""Hover probing: confirm candidate points with the OSRS action tooltip.

``HoverScanner.find_target`` proposes candidates (template hits first, then
colour-class windows), hovers each one, grabs the frame and asks the
:class:`~opencvbot.hover.HoverVerifier` whether the top-left tooltip shows the
wanted word (``goblin``).  On success the cursor is still resting on the
confirmed target, so the caller can click immediately.
"""

from __future__ import annotations

import random
import time
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass

import numpy as np

from opencvbot.antiban import HumanMouse
from opencvbot.candidates import (
    Candidate,
    in_zones,
    motion_candidates,
    propose_candidates,
)
from opencvbot.hover import HoverVerifier
from opencvbot.vision import Detection

StopFn = Callable[[], bool]


@dataclass(frozen=True)
class VerifiedTarget:
    """A candidate whose hover tooltip matched ``label``."""

    label: str
    x: int  # client-frame coordinates of the hovered point
    y: int
    source: str  # "template", "color" or "runelite"
    candidate_score: float
    hover_score: float
    probes: int
    npc_index: int | None = None  # RuneLite NPC index when source == "runelite"


class HoverScanner:
    """Probe candidate points with the mouse and verify them via the tooltip."""

    def __init__(
        self,
        *,
        mouse: HumanMouse,
        grab: Callable[[], np.ndarray],
        verifier: HoverVerifier,
        offset: tuple[int, int] = (0, 0),
        rng: random.Random | None = None,
        settle: tuple[float, float] = (0.08, 0.16),
        max_probes: int = 18,
        max_candidates: int = 24,
        probe_speed: float = 1.2,
    ) -> None:
        self.mouse = mouse
        self.grab = grab
        self.verifier = verifier
        self.offset = (int(offset[0]), int(offset[1]))
        self.rng = rng or random.Random()
        self.settle = (float(settle[0]), float(settle[1]))
        self.max_probes = int(max_probes)
        self.max_candidates = int(max_candidates)
        self.probe_speed = float(probe_speed)
        self.probes = 0
        self.verified = 0

    def set_offset(self, offset: tuple[int, int]) -> None:
        self.offset = (int(offset[0]), int(offset[1]))

    def find_target(
        self,
        frame: np.ndarray,
        *,
        exclude: Iterable[Sequence[int]] | None = None,
        template_hits: Iterable[Detection] = (),
        prev_frame: np.ndarray | None = None,
        labels: Sequence[str] = ("goblin",),
        max_probes: int | None = None,
        stop: StopFn | None = None,
        candidates: Iterable[Candidate] | None = None,
        candidate_filter: Callable[[list[Candidate]], list[Candidate]] | None = None,
        on_reject: Callable[[Candidate], None] | None = None,
        probe_gap: tuple[float, float] = (0.0, 0.0),
        prefer_motion: bool = False,
        include_color: bool = True,
        priority_candidates: Iterable[Candidate] | None = None,
    ) -> VerifiedTarget | None:
        """Hover candidates until one's tooltip matches ``labels``.

        ``prev_frame`` (an earlier frame of the same view) enables motion
        candidates for walking/animated targets.  ``candidates`` overrides the
        candidate generator entirely (e.g. tree canopies or object grids).
        ``on_reject`` is called for each candidate whose tooltip did not match
        (used to cache failed spots so the mouse is not moved there again),
        ``probe_gap`` adds an interruptible pause between consecutive probes
        and ``prefer_motion`` ranks moving motion blobs before colour windows.
        ``priority_candidates`` (e.g. minimap-projected NPC positions) are
        tried first, ahead of the generated candidates.
        Returns the verified target (mouse resting on it) or ``None`` if all
        probes were rejected, the probe budget ran out, the mouse guard aborted
        (game lost foreground) or ``stop()`` became true.
        """
        if candidates is not None:
            pool = [c for c in candidates if not in_zones(c.x, c.y, exclude)]
        else:
            hits = list(template_hits)
            motion: list[Candidate] = []
            if prev_frame is not None:
                motion = motion_candidates(prev_frame, frame, exclude=exclude)
            # Callers that want the fast path pass include_color=False; when
            # colour is wanted (default / escalated looks) it is always
            # generated and placed after the motion blobs (prefer_motion) or
            # interleaved with them.
            pool = propose_candidates(
                frame,
                exclude=exclude,
                template_hits=hits,
                motion_hits=motion,
                max_candidates=self.max_candidates,
                prefer_motion=prefer_motion,
                include_color=bool(include_color),
            )
        priority = [
            c for c in (priority_candidates or ()) if not in_zones(c.x, c.y, exclude)
        ]
        if priority:
            merged_pool: list[Candidate] = []
            for cand in [*priority, *pool]:
                if all(
                    (cand.x - other.x) ** 2 + (cand.y - other.y) ** 2 >= 14**2
                    for other in merged_pool
                ):
                    merged_pool.append(cand)
            pool = merged_pool
        if candidate_filter is not None:
            pool = list(candidate_filter(list(pool)))
        budget = self.max_probes if max_probes is None else int(max_probes)
        for did_probe, candidate in enumerate(pool, start=1):
            if did_probe > budget:
                break
            if stop is not None and stop():
                return None
            self.probes += 1
            screen_x = candidate.x + self.offset[0]
            screen_y = candidate.y + self.offset[1]
            if not self.mouse.hover(screen_x, screen_y, speed=self.probe_speed):
                return None  # guard aborted: lost foreground or stopping
            time.sleep(self.rng.uniform(*self.settle))
            if stop is not None and stop():
                return None
            check_frame = self.grab()
            result = self.verifier.verify(check_frame, labels=labels)
            if result.matched and result.label is not None:
                self.verified += 1
                return VerifiedTarget(
                    label=result.label,
                    x=candidate.x,
                    y=candidate.y,
                    source=candidate.source,
                    candidate_score=candidate.score,
                    hover_score=result.score,
                    probes=did_probe,
                )
            if on_reject is not None:
                on_reject(candidate)
            if probe_gap[1] > 0.0 and did_probe < min(budget, len(pool)):
                deadline = time.monotonic() + self.rng.uniform(*probe_gap)
                while time.monotonic() < deadline:
                    if stop is not None and stop():
                        return None
                    time.sleep(min(0.03, max(0.0, deadline - time.monotonic())))
        return None
