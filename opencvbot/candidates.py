"""Zoom-agnostic candidate points for hover probing.

Two independent candidate generators are merged and interleaved by rank so
both get a share of the probe budget, then every candidate is confirmed with
the top-left action tooltip before anything is clicked:

1. **Motion blobs** - pixels that changed between two frames taken ~0.15 s
   apart.  Works at any camera zoom/pitch and catches walking/animated
   monsters even when they are only a few pixels tall or huge when zoomed in.
   Skipped when the whole view changed (camera rotate/pitch, teleport), where
   a global mean difference above the threshold indicates a scene change.
2. **Colour-class windows** - a sliding box filter requiring light
   (grey/white armour), orange (tunic) and lime (skin) palette pixels at
   several window sizes: 17x27, 23x35, 33x51, 45x69 and 61x93.  The scales
   cover a zoomed-out view where goblins are tiny up to a zoomed-in view
   where they are large, so stationary monsters are proposed at any zoom.

Huts, signposts, flowers and water sparkles also pass sometimes - the hover
verifier rejects them.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import cv2
import numpy as np

from opencvbot.vision import Detection

Rect = tuple[int, int, int, int]

DEFAULT_WINDOW = (33, 51)
#: Minimum pixel counts inside a 33x51 window for (light, orange, lime).
DEFAULT_THRESHOLDS = (40, 6, 15)

#: (window (w, h), min pixel counts (light, orange, lime)) per zoom scale,
#: ordered from zoomed-out (small sprites) to zoomed-in (large sprites).
COLOR_SCALES: tuple[tuple[tuple[int, int], tuple[int, int, int]], ...] = (
    ((17, 27), (11, 2, 4)),
    ((23, 35), (19, 3, 7)),
    ((33, 51), (40, 6, 15)),
    ((45, 69), (74, 11, 28)),
    ((61, 93), (135, 20, 50)),
)

_BASE_AREA = float(DEFAULT_WINDOW[0] * DEFAULT_WINDOW[1])
_MAX_PER_SCALE = 24


@dataclass(frozen=True)
class Candidate:
    """A point to hover, in client-frame coordinates."""

    x: int
    y: int
    score: float
    source: str  # "template", "motion" or "color"


def _valid_mask(
    shape: tuple[int, int], exclude: Iterable[Sequence[int]] | None
) -> np.ndarray:
    height, width = shape
    valid = np.ones((height, width), dtype=np.uint8)
    if not exclude:
        return valid
    for zone in exclude:
        if len(zone) != 4:
            raise ValueError("exclusion zones must be (x1, y1, x2, y2)")
        x1, y1, x2, y2 = (int(v) for v in zone)
        x1, x2 = max(0, min(width, x1)), max(0, min(width, x2))
        y1, y2 = max(0, min(height, y1)), max(0, min(height, y2))
        if x2 > x1 and y2 > y1:
            valid[y1:y2, x1:x2] = 0
    return valid


def in_zones(x: int, y: int, zones: Iterable[Sequence[int]] | None) -> bool:
    if not zones:
        return False
    for zone in zones:
        x1, y1, x2, y2 = (int(v) for v in zone)
        if x1 <= x < x2 and y1 <= y < y2:
            return True
    return False


def _palette_masks(frame: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV).astype(np.int16)
    hue, sat, val = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    light = (sat <= 95) & (val >= 140)
    orange = (hue >= 8) & (hue <= 21) & (sat >= 160) & (val >= 95) & (val <= 215)
    lime = (hue >= 20) & (hue <= 48) & (sat >= 100) & (val >= 140)
    return light, orange, lime


def _color_candidates_from_masks(
    valid: np.ndarray,
    masks: tuple[np.ndarray, np.ndarray, np.ndarray],
    window: tuple[int, int],
    thresholds: tuple[int, int, int],
    min_coverage: float,
    exclude: Iterable[Sequence[int]] | None = None,
) -> list[Candidate]:
    height, width = valid.shape
    ww, wh = int(window[0]), int(window[1])
    if ww < 4 or wh < 4 or ww > width or wh > height:
        return []
    valid_bool = valid.astype(bool)
    area = float(ww * wh)
    light, orange, lime = masks

    def density(mask: np.ndarray) -> np.ndarray:
        data = (mask & valid_bool).astype(np.float32)
        return (
            cv2.blur(data, (ww, wh), anchor=(0, 0), borderType=cv2.BORDER_CONSTANT)
            * area
        )

    light_count = density(light)
    orange_count = density(orange)
    lime_count = density(lime)
    coverage = cv2.blur(
        valid.astype(np.float32),
        (ww, wh),
        anchor=(0, 0),
        borderType=cv2.BORDER_CONSTANT,
    )

    need_light, need_orange, need_lime = (int(v) for v in thresholds)
    passed = (
        (light_count >= need_light)
        & (orange_count >= need_orange)
        & (lime_count >= need_lime)
        & (coverage >= float(min_coverage))
        & valid_bool
    ).astype(np.uint8)

    count, labels, stats, _centroids = cv2.connectedComponentsWithStats(
        passed, connectivity=8
    )
    norm = _BASE_AREA / area  # make scores comparable across zoom scales
    candidates: list[Candidate] = []
    for index in range(1, count):
        if int(stats[index, cv2.CC_STAT_AREA]) < 4:
            continue
        ys, xs = np.where(labels == index)
        # Combined density score of each window, each class capped so no single
        # class dominates, then pick the best window of the region.
        combined = (
            np.minimum(light_count[ys, xs], 140.0 * area / _BASE_AREA)
            + np.minimum(orange_count[ys, xs], 120.0 * area / _BASE_AREA)
            + 0.35 * np.minimum(lime_count[ys, xs], 420.0 * area / _BASE_AREA)
        )
        best = int(np.argmax(combined))
        top_left_x, top_left_y = int(xs[best]), int(ys[best])
        cx = top_left_x + ww // 2
        cy = top_left_y + wh // 2
        if not (0 <= cx < width and 0 <= cy < height) or in_zones(cx, cy, exclude):
            continue
        candidates.append(Candidate(cx, cy, float(combined[best]) * norm, "color"))
    candidates.sort(key=lambda c: c.score, reverse=True)
    return candidates[:_MAX_PER_SCALE]


def color_candidates(
    frame: np.ndarray,
    exclude: Iterable[Sequence[int]] | None = None,
    window: tuple[int, int] = DEFAULT_WINDOW,
    thresholds: tuple[int, int, int] = DEFAULT_THRESHOLDS,
    min_coverage: float = 0.85,
) -> list[Candidate]:
    """Single-scale goblin-palette density windows (see :func:`multi_scale_color_candidates`)."""
    if not isinstance(frame, np.ndarray) or frame.ndim != 3 or frame.shape[2] != 3:
        raise ValueError("frame must be a BGR numpy array of shape (h, w, 3)")
    height, width = frame.shape[:2]
    ww, wh = int(window[0]), int(window[1])
    if ww < 4 or wh < 4 or ww > width or wh > height:
        return []
    valid = _valid_mask((height, width), exclude)
    masks = _palette_masks(frame)
    return _color_candidates_from_masks(
        valid, masks, window, thresholds, min_coverage, exclude
    )


def multi_scale_color_candidates(
    frame: np.ndarray,
    exclude: Iterable[Sequence[int]] | None = None,
    scales: Sequence[tuple[tuple[int, int], tuple[int, int, int]]] = COLOR_SCALES,
    min_coverage: float = 0.82,
) -> list[Candidate]:
    """Run the palette-window detector at several window sizes (zoom agnostic)."""
    if not isinstance(frame, np.ndarray) or frame.ndim != 3 or frame.shape[2] != 3:
        raise ValueError("frame must be a BGR numpy array of shape (h, w, 3)")
    height, width = frame.shape[:2]
    valid = _valid_mask((height, width), exclude)
    masks = _palette_masks(frame)
    merged: list[Candidate] = []
    for window, thresholds in scales:
        merged.extend(
            _color_candidates_from_masks(
                valid, masks, window, thresholds, min_coverage, exclude
            )
        )
    merged.sort(key=lambda c: c.score, reverse=True)
    return merged


def motion_candidates(
    prev_frame: np.ndarray,
    curr_frame: np.ndarray,
    exclude: Iterable[Sequence[int]] | None = None,
    diff_threshold: int = 18,
    min_area: int = 14,
    max_area: int = 9000,
    max_side: int = 170,
    max_global_diff: float = 9.0,
) -> list[Candidate]:
    """Candidate points from pixels that changed between two frames.

    Goblins animate and walk, so a pair of frames taken ~0.1-0.2 s apart
    reveals them as motion blobs regardless of camera pitch or sprite size
    (from a few pixels tall when zoomed out to large sprites when zoomed in).
    If the whole scene changed (camera rotate/pitch, teleport, loading) the
    global mean difference is too high and no motion candidates are made.
    """
    if prev_frame.shape != curr_frame.shape or curr_frame.ndim != 3:
        return []
    height, width = curr_frame.shape[:2]
    prev_gray = cv2.cvtColor(prev_frame, cv2.COLOR_BGR2GRAY)
    curr_gray = cv2.cvtColor(curr_frame, cv2.COLOR_BGR2GRAY)
    diff = cv2.absdiff(prev_gray, curr_gray)
    valid = _valid_mask((height, width), exclude)
    global_diff = float(diff.astype(np.float32)[valid.astype(bool)].mean())
    if global_diff > max_global_diff:
        return []  # camera moved / scene changed globally

    changed = ((diff >= int(diff_threshold)) & valid.astype(bool)).astype(
        np.uint8
    ) * 255
    changed = cv2.morphologyEx(changed, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    changed = cv2.morphologyEx(changed, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    count, _labels, stats, centroids = cv2.connectedComponentsWithStats(
        changed, connectivity=8
    )
    candidates: list[Candidate] = []
    for index in range(1, count):
        bw = int(stats[index, cv2.CC_STAT_WIDTH])
        bh = int(stats[index, cv2.CC_STAT_HEIGHT])
        area = int(stats[index, cv2.CC_STAT_AREA])
        if not (min_area <= area <= max_area):
            continue
        if bw < 3 or bh < 3 or bw > max_side or bh > max_side:
            continue
        cx, cy = (int(v) for v in centroids[index])
        if not (0 <= cx < width and 0 <= cy < height) or in_zones(cx, cy, exclude):
            continue
        score = 5.0 + min(3.0, area / 600.0)
        candidates.append(Candidate(cx, cy, score, "motion"))
    return candidates


def propose_candidates(
    frame: np.ndarray,
    exclude: Iterable[Sequence[int]] | None = None,
    template_hits: Iterable[Detection] = (),
    motion_hits: Iterable[Candidate] = (),
    max_candidates: int = 18,
    min_distance: int = 22,
    use_multi_scale: bool = True,
    prefer_motion: bool = False,
    include_color: bool = True,
) -> list[Candidate]:
    """Merge template hits, motion blobs and colour candidates for probing.

    Template hits come first.  Motion and colour candidates are each sorted by
    a centre-of-viewport bias and then **interleaved by rank** so both sources
    get a share of the probe budget (at a zoomed-out view motion blobs can be
    mostly other moving things while colour windows catch stationary goblins).
    With ``prefer_motion=True`` all motion blobs come before the colour
    windows instead (realistic mode: hovering is expensive and live probes
    hit moving creatures far more often than colour windows).  Nearby
    duplicates within ``min_distance`` pixels are merged.
    """
    exclude_list = list(exclude) if exclude else None
    merged: list[Candidate] = []
    for det in template_hits:
        cx, cy = det.center
        if not in_zones(cx, cy, exclude_list):
            merged.append(Candidate(cx, cy, 10.0 + float(det.score), "template"))
    merged.sort(key=lambda c: -c.score)
    height, width = frame.shape[:2]
    cx0, cy0 = width * 0.5, height * 0.5

    def _nearness(candidate: Candidate) -> float:
        distance = ((candidate.x - cx0) ** 2 + (candidate.y - cy0) ** 2) ** 0.5
        return candidate.score / (1.0 + distance / 300.0)

    motion = [c for c in motion_hits if not in_zones(c.x, c.y, exclude_list)]
    motion.sort(key=lambda c: -_nearness(c))
    if include_color:
        color = (
            multi_scale_color_candidates(frame, exclude=exclude_list)
            if use_multi_scale
            else color_candidates(frame, exclude=exclude_list)
        )
        color.sort(key=lambda c: -_nearness(c))
    else:
        # The caller already has enough motion candidates to fill its probe
        # budget; skip the multi-scale colour scan (most expensive step).
        color = []

    if prefer_motion:
        merged.extend(motion)
        merged.extend(color)
    else:
        for index in range(max(len(motion), len(color))):
            if index < len(motion):
                merged.append(motion[index])
            if index < len(color):
                merged.append(color[index])

    kept: list[Candidate] = []
    min_d2 = int(min_distance) ** 2
    for cand in merged:
        if all(
            (cand.x - other.x) ** 2 + (cand.y - other.y) ** 2 >= min_d2
            for other in kept
        ):
            kept.append(cand)
        if len(kept) >= max_candidates:
            break
    return kept
