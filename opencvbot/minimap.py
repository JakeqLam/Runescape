"""Minimap sensing: yellow NPC dots and red ground-item dots.

OSRS draws every NPC/monster as a yellow dot and every ground item as a red
dot on the minimap, whatever the monster type, animation or camera zoom.
That makes the minimap a universal "is there anything to kill / loot near the
player" sensor and, because the minimap is camera-aligned (its top is the
direction the camera faces), a where-to-turn sensor as well.

Geometry comes from :func:`opencvbot.layout.minimap_geometry` (pixel-anchored
in the resizable RuneLite layout) and the player marker sits at the circle
centre.  This module never moves the mouse: it only reads dots from a frame.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass

import cv2
import numpy as np

from opencvbot.candidates import Candidate
from opencvbot.layout import minimap_geometry, minimap_geometry_in_canvas

#: A dot closer than this (minimap pixels) to the player marker counts as
#: "nearby".  The usable minimap radius is ~78 px (circle radius 82 minus the
#: rim); projected into the viewport that is ~530 px at the default scale, so
#: every dot that can still be on screen is included.
DEFAULT_NEAR_RADIUS = 78.0

#: A dot within this bearing of the top of the minimap is considered in front
#: of the camera (in the main viewport).
DEFAULT_FRONT_DEG = 45.0

#: Arrow-key camera turn speed measured live on resizable RuneLite: holding
#: RIGHT for 0.5 s rotated the minimap content by ~50 deg (~100 deg/s).
CAMERA_DEG_PER_SECOND = 100.0

#: Longest single arrow-key hold when steering toward a dot (split into
#: several turns across looks rather than one giant hold).
MAX_STEER_HOLD = 0.6
MIN_STEER_HOLD = 0.06

#: Default viewport pixels per minimap pixel.  A grid of 560 hover probes on
#: a 1282x812 resizable client found 32 verified "Attack Goblin" spots; fitting
#: those against the same frame's yellow minimap dots gave about 20 px per
#: minimap px (a perspective fit with body lift landed 24.5 px/dot at the
#: player's depth; the bot learns kx/ky per axis online from verified hits).
#: The older 6.8 estimate was from before background hover coordinates were
#: fixed and was far too small, so projected dots clustered around the player.
DEFAULT_PROJECTION_SCALE = 20.0


@dataclass(frozen=True)
class MinimapDot:
    """One minimap marker in client-frame pixels."""

    x: int
    y: int
    dx: int  # offset from the player marker, +right
    dy: int  # offset from the player marker, +down
    area: int = 0

    @property
    def distance(self) -> float:
        return math.hypot(self.dx, self.dy)

    @property
    def bearing_deg(self) -> float:
        """Bearing in degrees: 0 = straight ahead (top of the minimap).

        Positive is clockwise (to the right of the camera), range (-180, 180].
        """
        return math.degrees(math.atan2(self.dx, -self.dy))

    def is_front(self, tolerance: float = DEFAULT_FRONT_DEG) -> bool:
        return abs(self.bearing_deg) <= float(tolerance)


def _require_frame(frame: np.ndarray) -> None:
    if not isinstance(frame, np.ndarray) or frame.ndim != 3 or frame.shape[2] != 3:
        raise ValueError("frame must be a BGR numpy array of shape (h, w, 3)")


def _dot_mask(frame: np.ndarray, kind: str) -> np.ndarray:
    if kind == "npc":
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV).astype(np.int16)
        hue, sat, val = hsv[..., 0], hsv[..., 1], hsv[..., 2]
        return (hue >= 25) & (hue <= 35) & (sat >= 180) & (val >= 200)
    blue, green, red = (
        frame[..., 0].astype(np.int16),
        frame[..., 1].astype(np.int16),
        frame[..., 2].astype(np.int16),
    )
    # Ground-item dots are pure red (2-4 px), unlike the darker roof reds.
    return (red >= 210) & (green <= 85) & (blue <= 85)


def _detect_dots(
    frame: np.ndarray,
    layout: str,
    kind: str,
    *,
    canvas_offset: tuple[int, int] | None = None,
    canvas_size: tuple[int, int] | None = None,
) -> list[MinimapDot]:
    _require_frame(frame)
    height, width = frame.shape[:2]
    cx, cy, radius = minimap_geometry(width, height, layout)
    if (
        canvas_offset is not None
        and canvas_size is not None
        and int(canvas_size[0]) > 0
        and int(canvas_size[1]) > 0
    ):
        cx, cy, radius = minimap_geometry_in_canvas(
            int(canvas_size[0]),
            int(canvas_size[1]),
            (int(canvas_offset[0]), int(canvas_offset[1])),
            layout=layout,
        )
    x0 = max(0, cx - radius)
    x1 = min(width, cx + radius + 1)
    y0 = max(0, cy - radius)
    y1 = min(height, cy + radius + 1)
    if x1 <= x0 or y1 <= y0:
        return []
    roi = frame[y0:y1, x0:x1]
    mask = _dot_mask(roi, kind)
    yy, xx = np.mgrid[y0:y1, x0:x1]
    inside = (xx - cx) ** 2 + (yy - cy) ** 2 <= (radius - 4) ** 2
    mask = (mask & inside).astype(np.uint8)
    if not mask.any():
        return []
    count, _labels, stats, centroids = cv2.connectedComponentsWithStats(mask, 8)
    min_area = 3 if kind == "npc" else 2
    max_area = 60 if kind == "npc" else 40
    max_w = 12 if kind == "npc" else 8
    max_h = 10 if kind == "npc" else 8
    dots: list[MinimapDot] = []
    for index in range(1, count):
        area = int(stats[index, cv2.CC_STAT_AREA])
        bw = int(stats[index, cv2.CC_STAT_WIDTH])
        bh = int(stats[index, cv2.CC_STAT_HEIGHT])
        if not (min_area <= area <= max_area):
            continue
        if bw > max_w or bh > max_h:
            continue
        if bw >= 8 and bh >= 8:  # map icon, not a dot
            continue
        x = round(float(centroids[index][0])) + x0
        y = round(float(centroids[index][1])) + y0
        dots.append(MinimapDot(x=x, y=y, dx=x - cx, dy=y - cy, area=area))
    dots.sort(key=lambda d: (d.distance, d.bearing_deg))
    return dots


def detect_npc_dots(
    frame: np.ndarray,
    layout: str = "auto",
    *,
    canvas_offset: tuple[int, int] | None = None,
    canvas_size: tuple[int, int] | None = None,
) -> list[MinimapDot]:
    """Yellow NPC/monster dots on the minimap, nearest first."""
    return _detect_dots(
        frame,
        layout,
        "npc",
        canvas_offset=canvas_offset,
        canvas_size=canvas_size,
    )


def detect_item_dots(
    frame: np.ndarray,
    layout: str = "auto",
    *,
    canvas_offset: tuple[int, int] | None = None,
    canvas_size: tuple[int, int] | None = None,
) -> list[MinimapDot]:
    """Red ground-item dots on the minimap, nearest first."""
    return _detect_dots(
        frame,
        layout,
        "item",
        canvas_offset=canvas_offset,
        canvas_size=canvas_size,
    )


def near_dots(
    dots: Iterable[MinimapDot], max_distance: float = DEFAULT_NEAR_RADIUS
) -> list[MinimapDot]:
    """Dots within ``max_distance`` minimap pixels of the player marker."""
    return [dot for dot in dots if dot.distance <= float(max_distance)]


def nearest_dot(
    dots: Iterable[MinimapDot], max_distance: float | None = None
) -> MinimapDot | None:
    pool = [
        dot
        for dot in dots
        if max_distance is None or dot.distance <= float(max_distance)
    ]
    if not pool:
        return None
    return min(pool, key=lambda d: (d.distance, abs(d.bearing_deg)))


def choose_npc_dot(
    dots: Iterable[MinimapDot],
    near_radius: float = DEFAULT_NEAR_RADIUS,
    front_deg: float = DEFAULT_FRONT_DEG,
) -> tuple[MinimapDot | None, bool]:
    """Pick which NPC dot to act on.

    Returns ``(dot, in_front)``.  When any nearby dot is already in the
    camera's front cone, the closest such dot is chosen and ``in_front`` is
    true (the monster should be visible: go and verify/attack).  Otherwise the
    closest nearby dot is returned with ``in_front`` false (turn the camera
    toward it).  ``(None, False)`` means no NPC dots near the player.
    """
    near = near_dots(dots, near_radius)
    if not near:
        return None, False
    front = [dot for dot in near if abs(dot.bearing_deg) <= float(front_deg)]
    if front:
        return min(front, key=lambda d: (d.distance, abs(d.bearing_deg))), True
    return min(near, key=lambda d: (d.distance, abs(d.bearing_deg))), False


def steering_hold(
    bearing_deg: float,
    deg_per_second: float = CAMERA_DEG_PER_SECOND,
    max_hold: float = MAX_STEER_HOLD,
) -> tuple[int, float]:
    """Arrow-key turn that brings a dot at ``bearing_deg`` toward the front.

    Returns ``(direction, hold_seconds)`` where direction is +1 for the RIGHT
    arrow (dot is right of the camera / positive bearing), -1 for LEFT and
    0 when the dot is already straight ahead.
    """
    if abs(bearing_deg) < 1.0 or deg_per_second <= 0:
        return 0, 0.0
    direction = 1 if bearing_deg > 0 else -1
    hold = abs(float(bearing_deg)) / float(deg_per_second)
    hold = max(MIN_STEER_HOLD, min(float(max_hold), hold))
    return direction, hold


def player_anchor(
    frame: np.ndarray | None = None,
    width: int | None = None,
    height: int | None = None,
) -> tuple[float, float]:
    """Screen position of the player, for projecting minimap dots.

    RuneLite's tile marker draws a cyan diamond around the tile the player
    stands on; its bounding-box centre is the player's viewport position
    (measured (646.5, 345.5) on 1307x667, about 7 px left / 12 px below the
    raw client centre).  When the marker is not visible (plugin off, dark
    colour, UI covering it), fall back to the client centre shifted by that
    typical offset so projections stay close.
    """
    if frame is not None and isinstance(frame, np.ndarray) and frame.ndim == 3:
        frame_h, frame_w = frame.shape[:2]
        x0, x1 = int(frame_w * 0.30), int(frame_w * 0.70)
        y0, y1 = int(frame_h * 0.30), int(frame_h * 0.70)
        if x1 > x0 and y1 > y0:
            roi = frame[y0:y1, x0:x1]
            hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV).astype(np.int16)
            hue, sat, val = hsv[..., 0], hsv[..., 1], hsv[..., 2]
            mask = ((hue >= 80) & (hue <= 100) & (sat >= 120) & (val >= 140)).astype(
                np.uint8
            )
            count, _labels, stats, centroids = cv2.connectedComponentsWithStats(mask, 8)
            best: tuple[int, float, float] | None = None
            for index in range(1, count):
                bw = int(stats[index, cv2.CC_STAT_WIDTH])
                bh = int(stats[index, cv2.CC_STAT_HEIGHT])
                area = int(stats[index, cv2.CC_STAT_AREA])
                if bw < 14 or bh < 14 or bw > 90 or bh > 90 or area < 40:
                    continue
                if best is None or area > best[0]:
                    best = (
                        area,
                        x0 + float(centroids[index][0]),
                        y0 + float(centroids[index][1]),
                    )
            if best is not None:
                return best[1], best[2]
    if width is None or height is None:
        if frame is not None:
            height, width = frame.shape[:2]
        else:
            raise ValueError("width and height are required without a frame")
    return width * 0.5 - 7.0, height * 0.5 + 12.0


def project_dot(
    dot: MinimapDot,
    anchor_x: float,
    anchor_y: float,
    scale: float = DEFAULT_PROJECTION_SCALE,
    scale_y: float | None = None,
) -> tuple[int, int]:
    """Project a minimap dot into client-frame viewport pixels.

    The player sits at ``anchor_x, anchor_y`` (usually the cyan tile marker);
    both the minimap and the main view are camera-aligned, so a dot offset
    ``(dx, dy)`` lands roughly ``scale * dx`` right and ``scale_y * dy`` below
    the player.  Horizontal and vertical scales are separate because the
    oblique camera compresses forward/back distance differently.
    """
    sy = float(scale) if scale_y is None else float(scale_y)
    return (
        round(anchor_x + float(scale) * dot.dx),
        round(anchor_y + sy * dot.dy),
    )


def project_npc_candidates(
    dots: Iterable[MinimapDot],
    width: int,
    height: int,
    scale: float = DEFAULT_PROJECTION_SCALE,
    near_radius: float = DEFAULT_NEAR_RADIUS,
    max_distance: float = 0.0,
    exclude: Iterable[Iterable[int]] | None = None,
    anchor: tuple[float, float] | None = None,
    limit: int = 8,
    scale_y: float | None = None,
) -> list[Candidate]:
    """Priority ``Candidate`` points at the projected positions of NPC dots.

    Only nearby dots (``<= near_radius``), inside the client frame, outside
    HUD exclusions and within ``max_distance`` (0 = off) of the player anchor
    are projected; closer dots score higher.  Duplicate projections within
    10 px are merged.  The caller still hover-verifies each candidate, so a
    non-attackable NPC dot simply gets rejected and cached.
    """
    ax, ay = anchor if anchor is not None else (width * 0.5, height * 0.5)
    zones = [tuple(int(v) for v in zone) for zone in (exclude or ())]
    out: list[Candidate] = []
    for dot in near_dots(dots, near_radius):
        if dot.distance < 2.5:  # noise around the player marker
            continue
        px, py = project_dot(dot, ax, ay, scale, scale_y)
        if not (6 <= px < width - 6 and 28 <= py < height - 6):
            continue
        if any(x1 <= px < x2 and y1 <= py < y2 for x1, y1, x2, y2 in zones):
            continue
        if max_distance > 0 and math.hypot(px - ax, py - ay) > float(max_distance):
            continue
        out.append(Candidate(px, py, 20.0 - dot.distance * 0.05, "minimap"))
    out.sort(key=lambda c: (-c.score, c.y, c.x))
    kept: list[Candidate] = []
    for cand in out:
        if all(
            (cand.x - other.x) ** 2 + (cand.y - other.y) ** 2 >= 10**2 for other in kept
        ):
            kept.append(cand)
        if len(kept) >= int(limit):
            break
    return kept


def estimate_projection_scales(
    dots: Iterable[MinimapDot],
    point_x: float,
    point_y: float,
    anchor_x: float,
    anchor_y: float,
    scale_x: float = DEFAULT_PROJECTION_SCALE,
    scale_y: float = DEFAULT_PROJECTION_SCALE,
) -> tuple[float, float] | None:
    """Refine the minimap -> viewport scales from one verified target hit.

    Associates the hit with a green/yellow dot by **ray direction** rather
    than by the current projection, so it works even when the initial scale
    is far off (e.g. after a camera zoom change).  Returns ``(kx, ky)``
    measured from the best-aligned dot where that axis has at least 5 px of
    offset, or ``None`` when no dot lies along the hit's direction.
    """
    ox = float(point_x) - float(anchor_x)
    oy = float(point_y) - float(anchor_y)
    distance = math.hypot(ox, oy)
    if distance < 30.0:
        return None  # too close to the player for a reliable bearing
    best: tuple[float, MinimapDot] | None = None
    for dot in dots:
        d2 = float(dot.dx * dot.dx + dot.dy * dot.dy)
        if d2 < 16.0:
            continue  # dot within 4 px of player: angle too noisy
        k = (ox * dot.dx + oy * dot.dy) / d2
        if not (3.0 <= k <= 45.0):
            continue
        # Perpendicular distance of the target offset from the dot's ray.
        perp = abs(ox * dot.dy - oy * dot.dx) / math.sqrt(d2)
        if perp > max(35.0, 0.22 * distance):
            continue
        if best is None or perp < best[0]:
            best = (perp, dot)
    if best is None:
        return None
    dot = best[1]
    new_x, new_y = float(scale_x), float(scale_y)
    measured = False
    if abs(dot.dx) >= 5:
        candidate = ox / dot.dx
        if 3.0 <= candidate <= 45.0:
            new_x = candidate
            measured = True
    if abs(dot.dy) >= 5:
        candidate = oy / dot.dy
        if 3.0 <= candidate <= 45.0:
            new_y = candidate
            measured = True
    if not measured:
        return None
    return new_x, new_y


def estimate_projection_scale(
    dots: Iterable[MinimapDot],
    point_x: float,
    point_y: float,
    anchor_x: float,
    anchor_y: float,
) -> float | None:
    """Infer a single isotropic viewport px per minimap px from a hit.

    Rays through the anchor are searched without assuming a direction; kept
    for callers/tests that only need an isotropic estimate.
    """
    ox = float(point_x) - float(anchor_x)
    oy = float(point_y) - float(anchor_y)
    best: tuple[float, float] | None = None
    for dot in dots:
        d2 = dot.dx * dot.dx + dot.dy * dot.dy
        if d2 < 25:  # dot within 5 px of the player: angle too noisy
            continue
        k = (ox * dot.dx + oy * dot.dy) / float(d2)
        if not (3.5 <= k <= 12.5):
            continue
        err = math.hypot(ox - k * dot.dx, oy - k * dot.dy)
        if best is None or err < best[0]:
            best = (err, k)
    if best is None or best[0] > 20.0:
        return None
    return float(best[1])
