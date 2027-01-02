"""Tests for background (posted-message) mouse input helpers."""

from __future__ import annotations

import itertools
import random

import pytest

from opencvbot import win32
from opencvbot.background import (
    MK_MBUTTON,
    WM_MBUTTONDOWN,
    WM_MBUTTONUP,
    WM_MOUSEMOVE,
    BackgroundMouse,
    _lparam,
)

pytestmark = pytest.mark.skipif(not win32.IS_WINDOWS, reason="Windows-only helpers")


def test_lparam_encodes_signed_16bit_coordinates() -> None:
    assert _lparam(300, 200) == ((200 << 16) | 300)
    assert _lparam(0, 0) == 0
    assert _lparam(1888, 1008) == ((1008 << 16) | 1888)


def test_background_mouse_rejects_invalid_window() -> None:
    with pytest.raises((RuntimeError, ValueError)):
        BackgroundMouse(0)


def test_background_mouse_attaches_to_running_client() -> None:
    hwnd = win32.find_game_window()
    if hwnd is None:
        pytest.skip("no RuneLite / OSRS window running")
    canvas = win32.find_game_canvas(hwnd)
    if canvas is None:
        pytest.skip("game window has no AWT canvas (minimised?)")
    mouse = BackgroundMouse(hwnd)
    assert mouse.canvas_hwnd == canvas[0]
    assert mouse.canvas_size[0] >= 640 and mouse.canvas_size[1] >= 480
    assert mouse.canvas_offset == (canvas[1], canvas[2])
    # Posting a move updates the virtual cursor inside the canvas bounds.
    assert mouse.move_to(900, 400, pause_chance=0.0) is True
    assert mouse._pos == (900, 400)


def test_background_mouse_click_respects_guard() -> None:
    hwnd = win32.find_game_window()
    if hwnd is None or win32.find_game_canvas(hwnd) is None:
        pytest.skip("no RuneLite canvas running")
    mouse = BackgroundMouse(hwnd, guard=lambda: False)
    assert mouse.hover(900, 400) is False
    assert mouse.click_current() is False
    assert mouse.drift() is False
    assert mouse.rotate_camera(1, 30.0) is False


def test_background_post_sends_screen_coordinates_without_double_subtracting(
    monkeypatch,
) -> None:
    import opencvbot.background as bg

    posted: list[tuple[int, int, int, int]] = []

    class FakeUser32:
        def PostMessageW(self, hwnd, message, wparam, lparam):
            posted.append((int(hwnd), int(message), int(wparam), int(lparam)))
            return 1

    monkeypatch.setattr(bg, "_user32", FakeUser32())
    mouse = BackgroundMouse.__new__(BackgroundMouse)
    mouse.canvas_hwnd = 99
    mouse.canvas_offset = (537, 268)
    mouse.canvas_size = (1268, 634)
    mouse._pos = (0, 0)
    assert mouse._post(0x0200, 0, 700, 400) is True
    # Raw screen pixels: RuneLite's AWT converts them with the canvas origin.
    assert posted == [(99, 0x0200, 0, _lparam(700, 400))]
    # Clamped to the canvas screen rectangle (not to 0-based local coords).
    assert mouse._post(0x0200, 0, 10, 10) is True
    assert posted[-1][3] == _lparam(537, 268)
    assert mouse._post(0x0200, 0, 99999, 99999) is True
    assert posted[-1][3] == _lparam(537 + 1268 - 1, 268 + 634 - 1)


def test_background_post_refreshes_moved_canvas_geometry(monkeypatch) -> None:
    import opencvbot.background as bg

    posted: list[tuple[int, int, int, int]] = []

    class FakeUser32:
        def PostMessageW(self, hwnd, message, wparam, lparam):
            posted.append((int(hwnd), int(message), int(wparam), int(lparam)))
            return 1

    monkeypatch.setattr(bg, "_user32", FakeUser32())
    monkeypatch.setattr(
        bg.win32, "get_client_rect", lambda _hwnd: (2500, 1200, 804, 503)
    )
    monkeypatch.setattr(bg.win32, "is_cursor_in_window", lambda _hwnd: False)
    mouse = BackgroundMouse.__new__(BackgroundMouse)
    mouse.hwnd = 123
    mouse.canvas_hwnd = 99
    mouse.canvas_offset = (12, 30)  # stale pre-move geometry
    mouse.canvas_size = (765, 503)
    mouse._pos = (0, 0)
    assert mouse._post(WM_MOUSEMOVE, 0, 2600, 1250) is True
    assert mouse.canvas_offset == (2500, 1200)
    assert mouse.canvas_size == (804, 503)
    # Coordinates are no longer clamped into the old (12,30)-(777,533) rect.
    assert posted[-1] == (99, WM_MOUSEMOVE, 0, _lparam(2600, 1250))
    assert mouse._post(WM_MOUSEMOVE, 0, 10, 10) is True
    assert posted[-1][3] == _lparam(2500, 1200)
    assert mouse._post(WM_MOUSEMOVE, 0, 99999, 99999) is True
    assert posted[-1][3] == _lparam(2500 + 804 - 1, 1200 + 503 - 1)


def test_background_post_applies_secondary_monitor_offset(monkeypatch) -> None:
    import opencvbot.background as bg

    posted: list[tuple[int, int, int, int]] = []

    class FakeUser32:
        def PostMessageW(self, hwnd, message, wparam, lparam):
            posted.append((int(hwnd), int(message), int(wparam), int(lparam)))
            return 1

    monkeypatch.setattr(bg, "_user32", FakeUser32())
    monkeypatch.setattr(
        bg.win32, "get_client_rect", lambda _hwnd: (-1819, 13, 956, 628)
    )
    monkeypatch.setattr(bg.win32, "post_message_offset", lambda _hwnd: (-480, -20))
    mouse = BackgroundMouse.__new__(BackgroundMouse)
    mouse.hwnd = 123
    mouse.canvas_hwnd = 99
    mouse.canvas_offset = (-1819, 13)
    mouse.canvas_size = (956, 628)
    mouse._pos = (0, 0)
    # Physical screen point of canvas-local (644, 484) -> posted with offset.
    assert mouse._post(WM_MOUSEMOVE, 0, -1014, 618) is True
    assert posted[-1] == (99, WM_MOUSEMOVE, 0, _lparam(-1494, 598))


def test_background_mouse_rotate_camera_posts_middle_drag() -> None:
    mouse = BackgroundMouse.__new__(BackgroundMouse)
    mouse.canvas_offset = (100, 50)
    mouse.canvas_size = (1000, 600)
    mouse.rng = random.Random(1)
    mouse.guard = lambda: True
    mouse._cursor_on_canvas = lambda: False
    mouse._pos = (500, 300)
    posts: list[tuple[int, int, int, int]] = []

    def fake_post(message: int, wparam: int, x: int, y: int) -> bool:
        posts.append((message, wparam, x, y))
        return True

    mouse._post = fake_post  # type: ignore[method-assign]

    # +30 deg at 0.25 deg/px = +120 px drag starting at the canvas centre.
    # First a button-less sync move fixes AWT's last mouse position.
    assert mouse.rotate_camera(1, 30.0) is True
    assert posts[0] == (WM_MOUSEMOVE, 0, 600, 350)
    assert posts[1] == (WM_MBUTTONDOWN, MK_MBUTTON, 600, 350)
    assert posts[-1] == (WM_MBUTTONUP, 0, 720, 350)
    moves = [p for p in posts[1:-1] if p[0] == WM_MOUSEMOVE]
    assert len(moves) >= 6  # eased drag: many small steps
    assert all(p[1] == MK_MBUTTON for p in moves)
    # Smoothstep positions are monotonic and end on the target; the tiny y arc
    # is at most a few pixels for hand-like feel.
    xs = [p[2] for p in posts if p[0] in (WM_MOUSEMOVE, WM_MBUTTONUP)]
    assert all(b >= a for a, b in itertools.pairwise(xs)) and xs[-1] == 720
    assert all(abs(p[3] - 350) <= 3 for p in moves)
    # Eased pacing at ~120 Hz: the first steps cover ~0 px, the middle ones
    # several px, and the positions stay monotonic until the final target.
    first_step = moves[0][2] - 600
    mid = len(moves) // 2
    middle_step = moves[mid][2] - moves[mid - 1][2]
    assert first_step <= 2 and middle_step >= 2

    # Left turn drags toward smaller x; positive angle is needed.
    posts.clear()
    assert mouse.rotate_camera(-1, 20.0) is True
    assert posts[-1] == (WM_MBUTTONUP, 0, 600 - 80, 350)
    posts.clear()
    assert mouse.rotate_camera(1, 0.0) is True and posts == []
    assert mouse.rotate_camera(0, 30.0) is True and posts == []

    # A drag is aborted (and the button released) if the real cursor enters
    # the game canvas, so posted drags and the real mouse never fight.
    mouse._cursor_on_canvas = lambda: True
    posts.clear()
    assert mouse.rotate_camera(1, 30.0) is False and posts == []
    mouse._cursor_on_canvas = lambda: False
    calls = {"n": 0}

    def flap() -> bool:
        calls["n"] += 1
        return calls["n"] <= 2  # guard passes at start, fails mid-drag

    mouse.guard = flap
    posts.clear()
    assert mouse.rotate_camera(1, 30.0) is False
    assert any(p[0] == WM_MBUTTONDOWN for p in posts)
    assert posts[-1][0] == WM_MBUTTONUP


def test_background_mouse_tilt_camera_posts_vertical_drag() -> None:
    mouse = BackgroundMouse.__new__(BackgroundMouse)
    mouse.canvas_offset = (100, 50)
    mouse.canvas_size = (1000, 600)
    mouse.rng = random.Random(2)
    mouse.guard = lambda: True
    mouse._cursor_on_canvas = lambda: False
    mouse._pos = (500, 300)
    posts: list[tuple[int, int, int, int]] = []

    def fake_post(message: int, wparam: int, x: int, y: int) -> bool:
        posts.append((message, wparam, x, y))
        return True

    mouse._post = fake_post  # type: ignore[method-assign]

    # +1 drags down (more top-down) starting high and slightly jittered in x;
    # -1 starts low and drags up; x stays within the central band (no yaw).
    assert mouse.tilt_camera(1, 120.0) is True
    down_x = posts[0][2]
    down_start_y = posts[0][3]
    assert 560 <= down_x <= 660
    assert 158 <= down_start_y <= 212
    assert posts[0] == (WM_MOUSEMOVE, 0, down_x, down_start_y)
    assert posts[1] == (WM_MBUTTONDOWN, MK_MBUTTON, down_x, down_start_y)
    assert posts[-1] == (WM_MBUTTONUP, 0, down_x, down_start_y + 120)
    moves = [p for p in posts[1:-1] if p[0] == WM_MOUSEMOVE]
    assert len(moves) >= 10
    assert all(p[2] == down_x for p in moves)
    ys = [p[3] for p in posts if p[0] in (WM_MOUSEMOVE, WM_MBUTTONUP)]
    assert all(b >= a for a, b in itertools.pairwise(ys))
    assert ys[-1] == down_start_y + 120
    assert moves[0][3] - down_start_y <= 2

    posts.clear()
    assert mouse.tilt_camera(-1, 40.0) is True
    up_x = posts[0][2]
    up_start_y = posts[0][3]
    assert 560 <= up_x <= 660
    assert 488 <= up_start_y <= 536
    assert posts[0] == (WM_MOUSEMOVE, 0, up_x, up_start_y)
    assert posts[-1] == (WM_MBUTTONUP, 0, up_x, up_start_y - 40)
    posts.clear()
    assert mouse.tilt_camera(0, 100.0) is True and posts == []
    assert mouse.tilt_camera(1, 0.0) is True and posts == []

    # Guard / real-cursor-over-canvas blocks posted tilts.
    mouse.guard = lambda: False
    assert mouse.tilt_camera(1, 100.0) is False and posts == []
    mouse.guard = lambda: True
    mouse._cursor_on_canvas = lambda: True
    assert mouse.tilt_camera(1, 100.0) is False and posts == []
    mouse._cursor_on_canvas = lambda: False
    calls = {"n": 0}

    def flap() -> bool:
        calls["n"] += 1
        return calls["n"] <= 2

    mouse.guard = flap
    posts.clear()
    assert mouse.tilt_camera(1, 100.0) is False
    assert any(p[0] == WM_MBUTTONDOWN for p in posts)
    assert posts[-1][0] == WM_MBUTTONUP
