"""Tests for logical-canvas mapping under RuneLite Stretched Mode."""

from __future__ import annotations

import time

import numpy as np

from opencvbot import win32
from opencvbot.chat import chat_region, newest_lines_region
from opencvbot.plugin_feed import FeedSnapshot
from opencvbot.viewport import CanvasTransform, ScaledMouse, wrap_for_canvas


def _stretched_transform(monkeypatch) -> CanvasTransform:
    snapshot = FeedSnapshot(
        timestamp=time.time(),
        game_state="LOGGED_IN",
        canvas_w=765,
        canvas_h=503,
        canvas_screen=(308, 173),
        is_resized=False,
    )

    class FakeFeed:
        def read(self) -> FeedSnapshot:
            return snapshot

    monkeypatch.setattr(
        win32,
        "find_game_canvas",
        lambda _hwnd: (1234, 308, 173, 1092, 718),
    )
    monkeypatch.setattr(win32, "get_client_rect", lambda _hwnd: (304, 146, 1373, 791))
    return CanvasTransform(1, FakeFeed())


def test_canvas_transform_scales_logical_coordinates_to_stretched_canvas(monkeypatch):
    transform = _stretched_transform(monkeypatch)
    assert transform.scale() == (1092 / 765, 718 / 503)
    # Fixed-classic logical tile point (581, 301) is rendered at actual
    # screen (698, 356) when 765x503 is stretched into 1092x718.
    assert transform.logical_to_screen(581, 301) == (698, 356)
    assert transform.screen_to_logical(698, 356) == (581, 301)


def test_canvas_transform_is_identity_when_actual_equals_logical(monkeypatch):
    snapshot = FeedSnapshot(
        timestamp=time.time(),
        game_state="LOGGED_IN",
        canvas_w=807,
        canvas_h=717,
        canvas_screen=(841, 76),
        is_resized=True,
    )

    class FakeFeed:
        def read(self) -> FeedSnapshot:
            return snapshot

    monkeypatch.setattr(
        win32, "find_game_canvas", lambda _hwnd: (1234, 841, 76, 807, 717)
    )
    monkeypatch.setattr(win32, "get_client_rect", lambda _hwnd: (837, 49, 1088, 748))
    transform = CanvasTransform(1, FakeFeed())
    assert transform.logical_to_screen(1000, 400) == (1000, 400)
    assert transform.screen_to_logical(1000, 400) == (1000, 400)
    frame = np.full((748, 1088, 3), 7, dtype=np.uint8)
    assert transform.normalize_frame(frame) is frame


def test_normalize_frame_downscales_stretched_canvas_to_logical_layout(monkeypatch):
    transform = _stretched_transform(monkeypatch)
    frame = np.zeros((791, 1373, 3), dtype=np.uint8)
    # Actual canvas region: frame offset (4, 27), size 1092x718.
    frame[27 : 27 + 718, 4 : 4 + 1092] = (40, 80, 120)
    # RuneLite sidebar pixels outside the canvas must not leak into the game.
    frame[:, 1096:] = (15, 16, 17)
    normalized = transform.normalize_frame(frame)
    assert normalized is not None
    assert normalized.shape == frame.shape
    # Game now occupies the logical 765x503 area at the same frame offset.
    assert tuple(normalized[40, 40]) == (40, 80, 120)
    assert tuple(normalized[27 + 500, 4 + 760]) == (40, 80, 120)
    # Original stretched area beyond logical width and sidebar area is blank.
    assert int(normalized[100, 800].sum()) == 0
    assert int(normalized[100, 1100].sum()) == 0


def test_dpi_aware_process_normalizes_virtualized_runelite_geometry(monkeypatch):
    # RuneLite is DPI-unaware (feed coordinates are virtualized by 1.25) while
    # this process is per-monitor DPI aware (Win32 rectangles are physical).
    snapshot = FeedSnapshot(
        timestamp=time.time(),
        game_state="LOGGED_IN",
        canvas_w=765,
        canvas_h=503,
        canvas_screen=(735, 44),
        is_resized=False,
    )

    class FakeFeed:
        def read(self) -> FeedSnapshot:
            return snapshot

    monkeypatch.setattr(win32, "capture_raster_scale", lambda _hwnd: 0.8)
    monkeypatch.setattr(win32, "monitor_rect", lambda _hwnd: (0, 0, 1920, 1080))
    monkeypatch.setattr(
        win32, "find_game_canvas", lambda _hwnd: (1234, 919, 55, 956, 628)
    )
    monkeypatch.setattr(win32, "get_client_rect", lambda _hwnd: (914, 21, 1005, 855))
    transform = CanvasTransform(1, FakeFeed())
    assert transform.logical_client_rect((914, 21, 1005, 855)) == (
        731,
        17,
        804,
        684,
    )
    assert transform.logical_to_screen(735, 44) == (919, 55)
    frame = np.zeros((684, 804, 3), dtype=np.uint8)
    frame[27 : 27 + 503, 4 : 4 + 765] = (40, 80, 120)
    normalized = transform.normalize_frame(frame)
    assert normalized is not None and normalized.shape == (684, 804, 3)
    assert tuple(normalized[27 + 10, 4 + 10]) == (40, 80, 120)
    assert int(normalized[537, 14].sum()) == 0


def test_dpi_aware_secondary_monitor_negative_coordinates(monkeypatch):
    # Left-hand monitor at 125%: virtualized coordinates stay anchored to the
    # monitor's negative origin, not the desktop (0, 0).
    snapshot = FeedSnapshot(
        timestamp=time.time(),
        game_state="LOGGED_IN",
        canvas_w=765,
        canvas_h=503,
        canvas_screen=(-1839, -5),
        is_resized=False,
    )

    class FakeFeed:
        def read(self) -> FeedSnapshot:
            return snapshot

    monkeypatch.setattr(win32, "capture_raster_scale", lambda _hwnd: 0.8)
    monkeypatch.setattr(win32, "monitor_rect", lambda _hwnd: (-1920, -78, 1920, 1080))
    monkeypatch.setattr(
        win32, "find_game_canvas", lambda _hwnd: (1234, -1819, 13, 956, 628)
    )
    monkeypatch.setattr(win32, "get_client_rect", lambda _hwnd: (-1824, -20, 1005, 855))
    transform = CanvasTransform(1, FakeFeed())
    assert transform.logical_client_rect((-1824, -20, 1005, 855)) == (
        -1843,
        -32,
        804,
        684,
    )
    assert transform.logical_to_screen(-1195, 479) == (-1014, 617)
    assert transform.screen_to_logical(-1014, 617) == (-1195, 479)
    frame = np.zeros((684, 804, 3), dtype=np.uint8)
    frame[27:530, 4:769] = (40, 80, 120)
    normalized = transform.normalize_frame(frame)
    assert normalized is not None and normalized.shape == (684, 804, 3)
    assert tuple(normalized[37, 14]) == (40, 80, 120)


class _RecordingMouse:
    def __init__(self) -> None:
        self.calls: list[tuple[str, int, int]] = []
        self._pos = (698, 356)

    def move_to(self, x: int, y: int, **_kw: object) -> bool:
        self.calls.append(("move_to", x, y))
        return True

    def hover(self, x: int, y: int, **_kw: object) -> bool:
        self.calls.append(("hover", x, y))
        return True

    def click(self, x: int, y: int, **_kw: object) -> bool:
        self.calls.append(("click", x, y))
        return True

    def click_fast(self, x: int, y: int, **_kw: object) -> bool:
        self.calls.append(("click_fast", x, y))
        return True

    def click_current(self, *_a: object, **_kw: object) -> bool:
        return True

    def rotate_camera(self, direction: int, degrees: float) -> bool:
        return True


def test_scaled_mouse_maps_logical_coordinates_to_stretched_screen(monkeypatch):
    transform = _stretched_transform(monkeypatch)
    inner = _RecordingMouse()
    mouse = ScaledMouse(inner, transform)
    assert mouse.hover(581, 301) is True
    assert mouse.click(581, 301) is True
    assert mouse.click_fast(581, 301) is True
    assert mouse.move_to(581, 301) is True
    assert inner.calls == [
        ("hover", 698, 356),
        ("click", 698, 356),
        ("click_fast", 698, 356),
        ("move_to", 698, 356),
    ]
    # Cursor position exposed to the bot stays in logical canvas pixels.
    assert mouse._pos == (581, 301)
    # Camera/drag methods are delegated untouched.
    assert mouse.rotate_camera(1, 10.0) is True


def test_wrap_for_canvas_wires_scanner_grab_and_mouse(monkeypatch):
    transform = _stretched_transform(monkeypatch)

    class DummyCapture:
        def grab(self) -> np.ndarray:
            return np.zeros((791, 1373, 3), dtype=np.uint8)

    class DummyScanner:
        def __init__(self) -> None:
            self.grab = lambda: None
            self.mouse = None

    scanner = DummyScanner()
    inner_mouse = _RecordingMouse()
    _transform, _capture, mouse = wrap_for_canvas(
        1,
        capture=DummyCapture(),
        mouse=inner_mouse,
        feed=transform.feed,
        scanner=scanner,
    )
    assert scanner.mouse is mouse
    assert scanner.grab() is not None


def test_focus_ok_pauses_with_clear_log_when_window_minimized(monkeypatch):
    import opencvbot.bot as bot_module
    from opencvbot.bot import GoblinBot

    monkeypatch.setattr(bot_module.win32, "is_minimized", lambda _hwnd: True)
    bot = object.__new__(GoblinBot)
    bot.hwnd = 1
    bot.require_foreground = False
    bot._last_focus_log = 0.0
    logs: list[str] = []
    bot.log = logs.append
    assert bot._focus_ok() is False
    assert any("minimized" in line for line in logs)


def test_chat_regions_canvas_aware_in_fixed_layout():
    # Normalized Fixed - Classic canvas sits at (4, 27) inside the client frame.
    assert chat_region(
        1373, 791, "fixed", canvas_offset=(4, 27), canvas_size=(765, 503)
    ) == (4, 359, 540, 530)
    x1, y1, x2, y2 = newest_lines_region(
        1373, 791, "fixed", canvas_offset=(4, 27), canvas_size=(765, 503)
    )
    assert (x1, x2) == (4, 524)
    assert 450 < y1 < y2 <= 530
