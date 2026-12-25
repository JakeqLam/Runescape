"""Tests for minimap NPC/item dot sensing and camera steering."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pytest

from opencvbot.layout import minimap_geometry
from opencvbot.minimap import (
    CAMERA_DEG_PER_SECOND,
    DEFAULT_FRONT_DEG,
    DEFAULT_NEAR_RADIUS,
    DEFAULT_PROJECTION_SCALE,
    MinimapDot,
    choose_npc_dot,
    detect_item_dots,
    detect_npc_dots,
    estimate_projection_scale,
    estimate_projection_scales,
    near_dots,
    nearest_dot,
    player_anchor,
    project_dot,
    project_npc_candidates,
    steering_hold,
)

FIXTURES = Path(__file__).parent / "fixtures"
YELLOW_BGR = (0, 230, 255)  # OSRS NPC dot yellow (B, G, R)
RED_BGR = (0, 0, 255)  # OSRS ground-item dot red
WIDTH, HEIGHT = 1307, 667


def _map_frame() -> tuple[np.ndarray, int, int, int]:
    frame = np.full((HEIGHT, WIDTH, 3), (60, 80, 60), np.uint8)
    cx, cy, radius = minimap_geometry(WIDTH, HEIGHT, "resizable")
    cv2.circle(frame, (cx, cy), radius, (160, 110, 60), -1)
    return frame, cx, cy, radius


def _square(
    frame: np.ndarray, x: int, y: int, size: int, bgr: tuple[int, int, int]
) -> None:
    half = size // 2
    frame[y - half : y - half + size, x - half : x - half + size] = bgr


def test_minimap_geometry_for_resized_window() -> None:
    assert minimap_geometry(WIDTH, HEIGHT, "resizable") == (1197, 110, 82)


def test_detects_yellow_npc_dots_with_distance_and_bearing() -> None:
    frame, cx, cy, _radius = _map_frame()
    _square(frame, cx, cy - 22, 3, YELLOW_BGR)  # straight ahead
    _square(frame, cx + 28, cy, 3, YELLOW_BGR)  # to the right (+90 deg)
    _square(frame, cx - 18, cy + 20, 3, YELLOW_BGR)  # behind-left
    _square(frame, cx, cy - 70, 3, YELLOW_BGR)  # on minimap, but far
    _square(frame, cx, cy + 100, 3, YELLOW_BGR)  # outside the circle
    _square(frame, cx - 50, cy - 50, 12, YELLOW_BGR)  # map icon size
    _square(frame, cx + 40, cy + 40, 12, YELLOW_BGR)  # map icon size
    frame[cy - 5, cx + 5] = YELLOW_BGR  # single-pixel noise
    dots = detect_npc_dots(frame, "resizable")
    assert len(dots) == 4
    assert [round(d.distance) for d in dots] == [22, 27, 28, 70]
    ahead, left, right, far = dots
    assert ahead.dx == 0 and ahead.dy == -22 and abs(ahead.bearing_deg) < 1
    assert right.dx == 28 and right.bearing_deg == pytest.approx(90.0, abs=1.0)
    assert left.dx < 0 and left.bearing_deg < -90
    assert far.distance == pytest.approx(70.0, abs=0.5)
    assert all(d.x == cx + d.dx and d.y == cy + d.dy for d in dots)
    # Only dots within the near radius count as "nearby".
    near = near_dots(dots, 30)
    assert len(near) == 3
    assert nearest_dot(dots, 30) is ahead
    assert nearest_dot(dots, 5) is None


def test_detects_red_item_dots_and_ignores_red_scenery_and_icons() -> None:
    frame, cx, cy, _radius = _map_frame()
    _square(frame, cx + 4, cy + 2, 2, RED_BGR)
    _square(frame, cx - 20, cy + 4, 4, RED_BGR)
    _square(frame, cx + 30, cy - 10, 12, RED_BGR)  # too big (icon/flag)
    frame[cy + 15 : cy + 25, cx - 40 : cx - 25] = (20, 30, 140)  # dark red roof
    dots = detect_item_dots(frame, "resizable")
    assert len(dots) == 2
    assert dots[0].distance < 8
    assert all(d.distance < 78 for d in dots)


def test_choose_npc_dot_prefers_front_cone_then_nearest() -> None:
    ahead = MinimapDot(x=0, y=0, dx=0, dy=-30, area=9)  # bearing 0
    right = MinimapDot(x=0, y=0, dx=20, dy=0, area=9)  # bearing +90
    front_far = MinimapDot(x=0, y=0, dx=10, dy=-40, area=9)  # ~14 deg, far
    behind_near = MinimapDot(x=0, y=0, dx=2, dy=10, area=9)  # ~-169 deg, near
    dots = [front_far, ahead, right, behind_near]
    chosen, in_front = choose_npc_dot(dots)
    assert in_front and chosen is ahead  # closest of the two front-cone dots
    # A front dot is preferred over a nearer dot outside the front cone.
    chosen, in_front = choose_npc_dot([behind_near, front_far])
    assert in_front and chosen is front_far
    # Nothing in the front cone -> nearest dot and in_front False (steer).
    chosen, in_front = choose_npc_dot([behind_near, right])
    assert not in_front and chosen is behind_near
    # Beyond the near radius -> no NPC.
    far = MinimapDot(x=0, y=0, dx=0, dy=90, area=9)
    assert choose_npc_dot([far], near_radius=DEFAULT_NEAR_RADIUS) == (None, False)
    assert choose_npc_dot([], DEFAULT_NEAR_RADIUS, DEFAULT_FRONT_DEG) == (None, False)
    assert ahead.is_front(45) and not right.is_front(45)


def test_steering_hold_direction_and_limits() -> None:
    assert steering_hold(0.0) == (0, 0.0)
    assert steering_hold(0.4) == (0, 0.0)
    direction, hold = steering_hold(30.0)
    assert direction == 1 and hold == pytest.approx(30.0 / CAMERA_DEG_PER_SECOND)
    direction, hold = steering_hold(-20.0)
    assert direction == -1 and hold == pytest.approx(20.0 / CAMERA_DEG_PER_SECOND)
    direction, hold = steering_hold(170.0)
    assert direction == 1 and hold == pytest.approx(0.6)  # clamped long turn
    direction, hold = steering_hold(-2.0)
    assert direction == -1 and hold == pytest.approx(0.06)  # min hold floor
    assert steering_hold(30.0, deg_per_second=0) == (0, 0.0)


def test_live_minimap_frame_finds_npc_dots_and_has_valid_schema() -> None:
    frame = cv2.imread(str(FIXTURES / "minimap_live.jpg"), cv2.IMREAD_COLOR)
    assert frame is not None and frame.shape == (HEIGHT, WIDTH, 3)
    npcs = detect_npc_dots(frame, "resizable")
    assert len(npcs) >= 5  # busy Lumbridge field in this capture
    assert any(d.distance <= DEFAULT_NEAR_RADIUS for d in npcs)
    assert all(d.distance < 82 for d in npcs)
    assert all(-180.0 <= d.bearing_deg <= 180.0 for d in npcs)
    chosen, in_front = choose_npc_dot(npcs)
    assert chosen is not None
    assert in_front == chosen.is_front(DEFAULT_FRONT_DEG)
    items = detect_item_dots(frame, "resizable")
    assert all(d.distance < 82 for d in items) and len(items) <= 10


def test_minimap_detection_validates_frame() -> None:
    with pytest.raises(ValueError):
        detect_npc_dots(np.zeros((100, 100), np.uint8))
    with pytest.raises(ValueError):
        detect_item_dots(np.zeros((100, 100, 1), np.uint8))


def test_player_anchor_uses_cyan_tile_marker_and_falls_back() -> None:
    frame = np.full((HEIGHT, WIDTH, 3), (60, 80, 60), np.uint8)
    # Cyan diamond outline (RuneLite tile marker) centred at (640, 350).
    pts = np.array([[640, 326], [664, 350], [640, 374], [616, 350]], np.int32)
    cv2.polylines(frame, [pts], True, (255, 255, 0), 3)
    ax, ay = player_anchor(frame)
    assert ax == pytest.approx(640.0, abs=3.0)
    assert ay == pytest.approx(350.0, abs=3.0)
    fallback = (WIDTH * 0.5 - 7.0, HEIGHT * 0.5 + 12.0)
    assert player_anchor(np.zeros((HEIGHT, WIDTH, 3), np.uint8)) == fallback
    assert player_anchor(None, WIDTH, HEIGHT) == fallback
    with pytest.raises(ValueError):
        player_anchor(None)


def test_project_dot_and_priority_candidates() -> None:
    ax, ay = 653.5, 333.5
    dot = MinimapDot(x=0, y=0, dx=10, dy=-4, area=12)
    assert project_dot(dot, ax, ay, DEFAULT_PROJECTION_SCALE) == (854, 254)
    assert project_dot(dot, ax, ay, 6.0) == (714, 310)
    dots = [
        MinimapDot(0, 0, 10, -4, 12),  # 10.8 px from centre
        MinimapDot(0, 0, -30, 5, 12),  # 30.4 px
        MinimapDot(0, 0, 20, 30, 12),  # 36.1 px
        MinimapDot(0, 0, -4, 2, 12),  # 4.5 px (closest -> highest score)
        MinimapDot(0, 0, 1, 1, 12),  # 1.4 px: noise around player marker
        MinimapDot(0, 0, 0, 70, 12),  # beyond 60 px near radius
    ]
    cands = project_npc_candidates(dots, WIDTH, HEIGHT, scale=6.0, near_radius=60.0)
    assert all(c.source == "minimap" for c in cands)
    assert len(cands) == 4
    assert (cands[0].x, cands[0].y) == project_dot(dots[3], ax, ay, 6.0)
    assert (cands[1].x, cands[1].y) == project_dot(dots[0], ax, ay, 6.0)
    assert cands[0].score >= cands[1].score >= cands[2].score >= cands[3].score
    # Exclusion zones remove the projected point.
    px, py = project_dot(dots[0], ax, ay, 6.0)
    excl = [(px - 5, py - 5, px + 5, py + 5)]
    remaining = project_npc_candidates(dots, WIDTH, HEIGHT, scale=6.0, exclude=excl)
    assert (px, py) not in {(c.x, c.y) for c in remaining}
    assert len(remaining) == 3
    # Reachability limit applies to the projected screen distance.
    close = project_npc_candidates(dots, WIDTH, HEIGHT, scale=6.0, max_distance=50.0)
    assert len(close) == 1
    assert (close[0].x, close[0].y) == project_dot(dots[3], ax, ay, 6.0)
    assert project_npc_candidates([], WIDTH, HEIGHT) == []


def test_projection_scales_per_axis_and_learning() -> None:
    ax, ay = 650.0, 340.0
    dot = MinimapDot(x=0, y=0, dx=10, dy=-6, area=12)
    assert project_dot(dot, ax, ay, 9.0, 4.0) == (740, 316)
    dots = [
        MinimapDot(0, 0, 12, 8, 12),
        MinimapDot(0, 0, -10, 4, 12),
    ]
    # A verified hit produced by dot (12, 8) with true scales (9.0, 4.5)
    # while the current model says (8.4, 5.6): the nearest projected dot is
    # identified and both axis scales are recovered.
    px, py = project_dot(dots[0], ax, ay, 9.0, 4.5)
    estimate = estimate_projection_scales(
        dots, px, py, ax, ay, scale_x=8.4, scale_y=5.6
    )
    assert estimate is not None
    kx, ky = estimate
    assert kx == pytest.approx(9.0, abs=0.2)
    assert ky == pytest.approx(4.5, abs=0.2)
    # With almost no dy the y scale is kept as-is.
    flat = MinimapDot(0, 0, 15, 1, 12)
    px, py = project_dot(flat, ax, ay, 9.0, 5.0)
    estimate = estimate_projection_scales([flat], px, py, ax, ay, 8.0, 5.0)
    assert estimate is not None
    assert estimate[0] == pytest.approx(9.0, abs=0.1)
    assert estimate[1] == pytest.approx(5.0, abs=0.1)
    # A far-away hit does not match any projectile dot.
    assert (
        estimate_projection_scales(dots, ax + 900, ay - 500, ax, ay, 8.0, 6.0) is None
    )


def test_estimate_projection_scale_from_a_verified_hit() -> None:
    ax, ay = 653.5, 333.5
    dots = [MinimapDot(0, 0, 10, 5, 12), MinimapDot(0, 0, -8, 12, 12)]
    x, y = ax + 6.8 * 10, ay + 6.8 * 5
    estimate = estimate_projection_scale(dots, x, y, ax, ay)
    assert estimate == pytest.approx(6.8, abs=0.02)
    # A few pixels of NPC wander still give a sane scale.
    wandered = estimate_projection_scale(dots, x + 6, y - 4, ax, ay)
    assert wandered is not None and 5.5 <= wandered <= 8.0
    # A hit nowhere along a dot's ray yields no estimate.
    assert estimate_projection_scale(dots, 100, 600, ax, ay) is None
    assert estimate_projection_scale([], x, y, ax, ay) is None
