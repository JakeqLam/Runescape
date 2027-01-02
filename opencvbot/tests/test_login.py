"""Offline tests for the RuneLite login/logout handler."""

from __future__ import annotations

import hashlib
import json
import threading
import time
from pathlib import Path

import cv2
import numpy as np
import pytest

from opencvbot import login as login_module
from opencvbot.login import (
    AUTH_STATES,
    CLICK_RATIOS,
    REGIONS,
    LoginError,
    LoginHandler,
    auth_click_point,
    detect_auth_state,
    detect_canvas_width,
    is_logged_in,
    login_window,
    logout_login_break,
    logout_window,
    screen_features,
)
from opencvbot.plugin_feed import FeedPlayer, FeedSnapshot

WIDTH, HEIGHT, CANVAS = 1038, 503, 765
WHITE = (230, 230, 230)
RED = (20, 20, 200)
YELLOW = (0, 180, 230)
ORIGIN = (44, 61)
FIXTURES = Path(__file__).parent / "fixtures"


def _frame(state: str) -> np.ndarray:
    image = np.full((HEIGHT, WIDTH, 3), 75, np.uint8)
    image[:, CANVAS:] = (25, 25, 25)
    if state in ("play_now", "disconnected"):
        colour = WHITE
        key = "play_button"
    elif state == "connecting":
        colour = None
        key = None
    elif state == "lobby":
        colour = RED
        key = "lobby_button"
    elif state in ("in_game", "logout_panel", "logout_panel_locked"):
        image[:HEIGHT, :CANVAS] = YELLOW
        colour = None
        key = None
        if state in ("logout_panel", "logout_panel_locked"):
            fx0, fy0, fx1, fy1 = REGIONS["logout_button"]
            x0, x1 = round(fx0 * CANVAS), round(fx1 * CANVAS)
            y0, y1 = round(fy0 * HEIGHT), round(fy1 * HEIGHT)
            image[y0:y1, x0:x1] = RED
            if state == "logout_panel":
                image[y0 + 12 : y0 + 24, x0 + 8 : x0 + 120] = WHITE
    else:
        image[:] = (0, 0, 0)
        colour = None
        key = None
    if colour is not None and key is not None:
        fx0, fy0, fx1, fy1 = REGIONS[key]
        x0, x1 = round(fx0 * CANVAS), round(fx1 * CANVAS)
        y0, y1 = round(fy0 * HEIGHT), round(fy1 * HEIGHT)
        image[y0:y1, x0:x1] = colour
    if state == "play_now":
        fx0, fy0, fx1, fy1 = REGIONS["welcome"]
        x0, x1 = round(fx0 * CANVAS), round(fx1 * CANVAS)
        y0, y1 = round(fy0 * HEIGHT), round(fy1 * HEIGHT)
        image[y0:y1, x0:x1] = YELLOW
    return image


def _snapshot(
    game_state: str = "LOGIN_SCREEN", *, logged_in: bool = False
) -> FeedSnapshot:
    return FeedSnapshot(
        timestamp=time.time(),
        game_state=game_state,
        canvas_w=CANVAS,
        canvas_h=HEIGHT,
        canvas_screen=ORIGIN,
        player=FeedPlayer(name="Test") if logged_in else None,
        read_at=time.monotonic(),
    )


class FakeCapture:
    def __init__(self, states: list[str]) -> None:
        self.queue = list(states)
        self.closed = False

    def grab(self) -> np.ndarray:
        state = self.queue.pop(0) if len(self.queue) > 1 else self.queue[0]
        return _frame(state)

    def close(self) -> None:
        self.closed = True


class FakeMouse:
    def __init__(self, *, success: bool = True) -> None:
        self.success = success
        self.clicks: list[tuple[int, int]] = []

    def click(self, x: int, y: int) -> bool:
        self.clicks.append((int(x), int(y)))
        return self.success


class FakeFeed:
    def __init__(self, snapshot: FeedSnapshot | None = None) -> None:
        self.snapshot = snapshot or _snapshot()

    def read(self) -> FeedSnapshot | None:
        return self.snapshot


def _handler(
    states: list[str],
    *,
    snapshot: FeedSnapshot | None = None,
    mouse: FakeMouse | None = None,
    background: bool = False,
    guard=None,
    stop_event=None,
    sleeps: list[float] | None = None,
    focus_calls: list[int] | None = None,
):
    capture = FakeCapture(states)
    fake_mouse = mouse or FakeMouse()
    focus = focus_calls if focus_calls is not None else []
    sleep = sleeps.append if sleeps is not None else (lambda _s: None)
    handler = LoginHandler(
        123,
        mouse=fake_mouse,
        background=background,
        feed=FakeFeed(snapshot),
        capture=capture,
        guard=guard if guard is not None else (lambda: True),
        stop_event=stop_event,
        focus_fn=lambda hwnd: focus.append(hwnd) or True,
        clock=lambda: 0.0,
        sleep=sleep,
    )
    return handler, capture, fake_mouse, focus


def test_canvas_width_click_points_and_states() -> None:
    assert detect_canvas_width(_frame("play_now")) == CANVAS
    bright = np.full((HEIGHT, WIDTH, 3), 180, np.uint8)
    assert detect_canvas_width(bright) == WIDTH
    assert detect_canvas_width(np.zeros((HEIGHT, WIDTH, 3), np.uint8)) == WIDTH
    assert set(CLICK_RATIOS) == {
        "disconnect_ok",
        "play_now",
        "lobby_play",
        "logout_door",
        "minimap_x",
        "logout",
    }
    assert "login_choice" in AUTH_STATES
    assert auth_click_point("play_now", CANVAS, HEIGHT) == (382, 263)
    assert auth_click_point("disconnect_ok", CANVAS, HEIGHT) == (382, 301)
    assert auth_click_point("lobby_play", CANVAS, HEIGHT) == (382, 346)
    assert auth_click_point("logout_door", CANVAS, HEIGHT) == (644, 484)
    assert auth_click_point("minimap_x", CANVAS, HEIGHT) == (741, 16)
    assert auth_click_point("logout", CANVAS, HEIGHT) == (643, 434)
    with pytest.raises(KeyError):
        auth_click_point("missing", CANVAS, HEIGHT)
    for state in [s for s in AUTH_STATES if s != "login_choice"]:
        frame = _frame(state)
        assert detect_auth_state(frame) == state
        assert screen_features(frame)["canvas_width"] == (
            CANVAS if state != "unknown" else WIDTH
        )


def test_real_live_login_fixtures_classify_play_now_and_legacy_choice() -> None:
    play_now = cv2.imread(str(FIXTURES / "login_play_now_live.png"))
    login_choice = cv2.imread(str(FIXTURES / "login_choice_live.png"))
    assert play_now is not None and login_choice is not None
    assert detect_auth_state(play_now) == "play_now"
    assert detect_auth_state(play_now, 901) == "play_now"
    assert detect_auth_state(login_choice) == "login_choice"
    assert detect_auth_state(login_choice, 765) == "login_choice"

    class FixedCapture:
        def __init__(self, frame: np.ndarray) -> None:
            self.frame = frame

        def grab(self) -> np.ndarray:
            return self.frame

        def close(self) -> None:
            pass

    handler = LoginHandler(
        123,
        mouse=FakeMouse(),
        feed=FakeFeed(),
        capture=FixedCapture(login_choice),
        guard=lambda: True,
        clock=lambda: 0.0,
        sleep=lambda _s: None,
    )
    with pytest.raises(LoginError, match="legacy New User/Existing User"):
        handler.login()


def test_shared_session_state_mapping_and_feed_override():
    from opencvbot.session import (
        GameClient,
        classify_session_state,
        detect_session_state,
        select_game_client,
    )

    for state in (
        "play_now",
        "disconnected",
        "lobby",
        "in_game",
        "logout_panel",
        "logout_panel_locked",
    ):
        result = detect_session_state(_frame(state))
        assert result.effective_state == state
        assert result.visual_state == state
        assert result.logged_in is (
            state in {"in_game", "logout_panel", "logout_panel_locked"}
        )
        assert result.confidence > 0.0
        assert result.guidance
    unknown = detect_session_state(_frame("unknown"))
    assert unknown.logged_in is None
    assert "indeterminate_state_abstained" in unknown.diagnostics
    snapshot_lost = _snapshot("CONNECTION_LOST")
    lost = classify_session_state("connecting", snapshot=snapshot_lost)
    assert lost.effective_state == "disconnected"
    assert lost.feed_used is True
    snapshot_in = _snapshot("LOGGED_IN", logged_in=True)
    logged_in = classify_session_state("unknown", snapshot=snapshot_in)
    assert logged_in.effective_state == "in_game" and logged_in.logged_in is True
    # Direct visual state wins over transient feed state.
    direct = classify_session_state("play_now", snapshot=snapshot_in)
    assert direct.effective_state == "play_now" and direct.feed_used is False

    clients = [
        GameClient(1, "RuneLite - Alice", 1001, (0, 0, 800, 600), "Alice"),
        GameClient(2, "RuneLite - Bob", 1002, (900, 0, 800, 600), "Bob"),
    ]
    assert select_game_client(clients, pid=1002).hwnd == 2
    assert select_game_client(clients, hwnd=1).pid == 1001
    assert select_game_client(clients, title_hint="alice").hwnd == 1
    assert select_game_client(clients, pid=9999) is None


def test_live_fixture_metadata_hashes_and_expected_states() -> None:
    metadata = json.loads(
        (FIXTURES / "login_observations.json").read_text(encoding="utf-8")
    )
    assert metadata["schema_version"] == 1
    assert len(metadata["fixtures"]) == 2
    for item in metadata["fixtures"]:
        path = FIXTURES / item["file"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == item["sha256"]
        frame = cv2.imread(str(path))
        assert frame is not None
        assert frame.shape[1] == item["width"] and frame.shape[0] == item["height"]
        assert (
            detect_auth_state(frame, item["canvas_rect"][2]) == item["expected_state"]
        )


def test_canvas_geometry_prefers_real_canvas_child_over_frame_width(
    monkeypatch,
) -> None:
    play_now = cv2.imread(str(FIXTURES / "login_play_now_live.png"))
    assert play_now is not None
    monkeypatch.setattr(login_module.win32, "IS_WINDOWS", True)
    monkeypatch.setattr(
        login_module.win32,
        "find_game_canvas",
        lambda _hwnd: (1, 6, 31, 901, 578),
    )
    mouse = FakeMouse()
    handler = LoginHandler(
        123,
        mouse=mouse,
        feed=FakeFeed(),
        capture=FakeCapture(["play_now"]),
        guard=lambda: True,
        focus_fn=lambda _hwnd: True,
        clock=lambda: 0.0,
        sleep=lambda _s: None,
    )
    geometry = handler._canvas_geometry(play_now, None)
    assert geometry == (6, 31, 901, 578)
    # A fresh feed reports RuneLite's logical canvas size; the real AWT child wins.
    assert handler._canvas_geometry(play_now, _snapshot()) == (6, 31, 901, 578)
    clicks: list[dict] = []
    handler._click(geometry, "play_now", "play_now", clicks)
    # Real canvas 901x578: play_now ratio (0.5, 0.523) -> (450, 302), origin (6, 31).
    assert mouse.clicks == [(456, 333)]


def test_observe_crops_canvas_inside_classic_fixed_client_frame(
    monkeypatch,
) -> None:
    # Classic fixed mode: 765x503 canvas at (4,27) inside a 1046x534 client
    # frame with the RuneLite sidebar on the right.  Yellow pixels above the
    # canvas welcome band would trick full-frame classification into play_now.
    canvas = _frame("disconnected")[:503, :765].copy()
    canvas[140:150, 300:320] = YELLOW
    full = np.full((534, 1046, 3), 75, np.uint8)
    full[:, 765:] = (25, 25, 25)
    full[27:530, 4:769] = canvas
    assert detect_auth_state(full, 765) == "play_now"  # uncropped regression

    class FixedFullCapture:
        def grab(self) -> np.ndarray:
            return full

        def close(self) -> None:
            pass

    monkeypatch.setattr(login_module.win32, "IS_WINDOWS", True)
    monkeypatch.setattr(
        login_module.win32,
        "find_game_canvas",
        lambda _hwnd: (1, 145, 232, 765, 503),
    )
    monkeypatch.setattr(
        login_module.win32,
        "get_client_rect",
        lambda _hwnd: (141, 205, 1046, 534),
    )
    handler = LoginHandler(
        123,
        mouse=FakeMouse(),
        feed=FakeFeed(),
        capture=FixedFullCapture(),
        guard=lambda: True,
        clock=lambda: 0.0,
        sleep=lambda _s: None,
    )
    frame, geometry, state, _snapshot_value = handler._observe()
    assert frame.shape == (534, 1046, 3)
    assert geometry == (145, 232, 765, 503)
    assert state == "disconnected"


def test_logout_panel_fixed_classic_layout_is_classified() -> None:
    # Real fixed-classic logout panel: red button at x .748-.929,
    # y .827-.889 with white "Click here to logout" text inside the button.
    canvas = np.full((HEIGHT, CANVAS, 3), YELLOW, np.uint8)
    canvas[416:448, 572:712] = RED
    canvas[427:439, 592:691] = WHITE
    assert detect_auth_state(canvas, CANVAS) == "logout_panel"
    normal = np.full((HEIGHT, CANVAS, 3), YELLOW, np.uint8)
    assert detect_auth_state(normal, CANVAS) != "logout_panel"


def test_real_disabled_logout_panel_capture_is_locked_and_not_in_game() -> None:
    from opencvbot.session import detect_session_state

    frame = cv2.imread(str(FIXTURES / "logout_panel_disabled_live.png"))
    assert frame is not None and frame.shape[:2] == (HEIGHT, CANVAS)
    features = screen_features(frame, CANVAS)
    assert features["logout_button"]["red"] >= 0.20
    assert features["logout_button"]["white"] < 0.015
    assert features["logout_button_fixed"]["red"] >= 0.20
    assert detect_auth_state(frame, CANVAS) == "logout_panel_locked"

    snapshot = _snapshot("LOGGED_IN", logged_in=True)
    state = detect_session_state(frame, snapshot=snapshot)
    assert state.visual_state == "logout_panel_locked"
    assert state.effective_state == "logout_panel_locked"
    assert state.logged_in is True
    assert state.feed_used is False

    enabled = cv2.imread(str(FIXTURES / "logout_panel_enabled_live.png"))
    assert enabled is not None and enabled.shape[:2] == (HEIGHT, CANVAS)
    assert detect_auth_state(enabled, CANVAS) == "logout_panel"


def test_dpi_aware_geometry_maps_physical_canvas_to_logical_frame(monkeypatch) -> None:
    monkeypatch.setattr(login_module.win32, "IS_WINDOWS", True)
    monkeypatch.setattr(login_module.win32, "dpi_scale", lambda _hwnd=None: 1.25)
    monkeypatch.setattr(login_module.win32, "window_is_dpi_unaware", lambda _hwnd: True)
    monkeypatch.setattr(
        login_module.win32, "monitor_rect", lambda _hwnd: (-1920, -78, 1920, 1080)
    )
    monkeypatch.setattr(
        login_module.win32, "find_game_canvas", lambda _hwnd: (1, -1819, 13, 956, 628)
    )
    monkeypatch.setattr(
        login_module.win32, "get_client_rect", lambda _hwnd: (-1824, -20, 1005, 855)
    )
    frame = np.full((684, 804, 3), 75, np.uint8)
    frame[27:530, 4:769] = YELLOW
    handler = LoginHandler(
        123,
        mouse=FakeMouse(),
        feed=FakeFeed(),
        capture=FakeCapture(["in_game"]),
        guard=lambda: True,
    )
    snap = FeedSnapshot(
        timestamp=time.time(),
        game_state="LOGGED_IN",
        canvas_w=765,
        canvas_h=503,
        canvas_screen=(-1839, -5),
        player=FeedPlayer(name="Test"),
    )
    geometry = handler._canvas_geometry(frame, snap)
    assert geometry == (-1839, -5, 765, 503)
    view = login_module.shared_canvas_view(frame, geometry, 123)
    assert view.shape[:2] == (503, 765)
    assert detect_auth_state(view, geometry[2]) == "in_game"


def test_login_flow_clicks_play_now_then_lobby_and_reaches_game() -> None:
    sleeps: list[float] = []
    focus: list[int] = []
    handler, capture, mouse, _ = _handler(
        ["play_now", "connecting", "lobby", "in_game"],
        sleeps=sleeps,
        focus_calls=focus,
    )
    result = handler.login()
    assert result.ok and result.final_state == "in_game"
    assert result.already_done is False
    assert result.steps[:2] == ("initial:play_now", "clicked:play_now")
    assert "clicked:click_here_to_play" in result.steps
    assert [c["purpose"] for c in result.clicks] == [
        "play_now",
        "click_here_to_play",
    ]
    assert mouse.clicks == [(426, 324), (426, 407)]
    assert sleeps == [0.25]
    assert focus == [123, 123]
    assert capture.closed is False


def test_login_recovers_from_disconnect_dialog() -> None:
    handler, _capture, mouse, _ = _handler(
        ["disconnected", "play_now", "lobby", "in_game"]
    )
    result = handler.login()
    assert result.final_state == "in_game" and result.already_done is False
    assert [c["purpose"] for c in result.clicks] == [
        "dismiss_disconnect",
        "play_now",
        "click_here_to_play",
    ]
    assert result.steps[0] == "initial:disconnected"
    assert "reached:play_now" in result.steps
    assert mouse.clicks[0] == (426, 362)


def test_login_idempotent_when_in_game_and_closes_logout_panel() -> None:
    handler, _capture, mouse, _ = _handler(["in_game"])
    result = handler.login()
    assert result.already_done is True and result.final_state == "in_game"
    assert mouse.clicks == [] and result.clicks == ()

    handler, _capture, mouse, _ = _handler(["logout_panel", "in_game"])
    result = handler.login()
    assert result.already_done is True and result.final_state == "in_game"
    assert [c["purpose"] for c in result.clicks] == ["close_logout_panel"]
    assert mouse.clicks == [(785, 77)]


def test_logout_waits_settle_then_clicks_x_and_logout_button() -> None:
    sleeps: list[float] = []
    handler, _capture, mouse, _ = _handler(
        ["in_game", "in_game", "logout_panel", "play_now"], sleeps=sleeps
    )
    result = handler.logout(settle_ms=5000)
    assert result.final_state == "play_now"
    assert result.already_done is False
    assert sleeps[0] == 5.0
    assert [c["purpose"] for c in result.clicks] == [
        "open_logout_panel",
        "click_here_to_logout",
    ]
    assert mouse.clicks == [(688, 545), (687, 495)]
    assert result.steps[:2] == ("initial:in_game", "settle_ms:5000")


def test_logout_idempotent_when_logged_out_and_rejects_lobby() -> None:
    handler, _capture, mouse, _ = _handler(["play_now"])
    result = handler.logout()
    assert result.already_done is True and result.final_state == "play_now"
    assert mouse.clicks == []
    handler, _capture, _mouse, _ = _handler(["lobby"])
    with pytest.raises(LoginError):
        handler.logout()


def test_logout_waits_for_locked_panel_to_enable_without_reclicking_door() -> None:
    handler, _capture, mouse, _ = _handler(
        [
            "in_game",
            "logout_panel_locked",
            "logout_panel_locked",
            "logout_panel",
            "play_now",
        ]
    )
    result = handler.logout(settle_ms=0)
    assert result.final_state == "play_now"
    assert [c["purpose"] for c in result.clicks] == [
        "open_logout_panel",
        "click_here_to_logout",
    ]
    assert mouse.clicks == [(688, 545), (687, 495)]
    assert "reached:logout_panel_locked" in result.steps
    assert "logout_panel_enabled" in result.steps


def test_logout_from_already_open_locked_panel_skips_door_click() -> None:
    handler, _capture, mouse, _ = _handler(
        ["logout_panel_locked", "logout_panel", "play_now"]
    )
    result = handler.logout(settle_ms=0)
    assert result.final_state == "play_now"
    assert [c["purpose"] for c in result.clicks] == ["click_here_to_logout"]
    assert mouse.clicks == [(687, 495)]


def test_logout_times_out_when_panel_stays_locked() -> None:
    clock = {"now": 0.0}

    def sleep(seconds: float) -> None:
        clock["now"] += float(seconds)

    handler = LoginHandler(
        123,
        mouse=FakeMouse(),
        feed=FakeFeed(),
        capture=FakeCapture(["logout_panel_locked"]),
        guard=lambda: True,
        clock=lambda: clock["now"],
        sleep=sleep,
    )
    with pytest.raises(LoginError, match="logout_panel_locked"):
        handler.logout(settle_ms=0, enable_timeout_s=2.0, poll_s=0.5)


def test_fixed_classic_logout_does_not_fall_back_to_minimap_x() -> None:
    clock = {"now": 0.0}

    def sleep(seconds: float) -> None:
        clock["now"] += float(seconds)

    mouse = FakeMouse()
    handler = LoginHandler(
        123,
        mouse=mouse,
        feed=FakeFeed(),
        capture=FakeCapture(["in_game"]),
        guard=lambda: True,
        clock=lambda: clock["now"],
        sleep=sleep,
    )
    with pytest.raises(LoginError, match="Timed out waiting"):
        handler.logout(settle_ms=0, timeout_s=2.0, poll_s=0.5)
    assert mouse.clicks == [(688, 545)]


def test_feed_hints_override_unknown_visual_state_and_visual_panel_wins() -> None:
    # Visual frame is unknown, but a fresh logged-in feed identifies the game.
    handler, _capture, mouse, _ = _handler(
        ["unknown"], snapshot=_snapshot("LOGGED_IN", logged_in=True)
    )
    result = handler.login()
    assert result.already_done is True and result.final_state == "in_game"
    assert mouse.clicks == []

    # A logout panel is still visually detectable even when the feed says logged in.
    handler, _capture, mouse, _ = _handler(
        ["logout_panel", "unknown"],
        snapshot=_snapshot("LOGGED_IN", logged_in=True),
    )
    result = handler.login()
    assert result.already_done is True
    assert [c["purpose"] for c in result.clicks] == ["close_logout_panel"]

    # CONNECTION_LOST feed recovers a disconnected screen even if the frame is unknown.
    handler, _capture, mouse, _ = _handler(
        ["unknown", "play_now", "lobby", "in_game"],
        snapshot=_snapshot("CONNECTION_LOST"),
    )
    result = handler.login()
    assert result.final_state == "in_game"
    assert [c["purpose"] for c in result.clicks] == [
        "dismiss_disconnect",
        "play_now",
        "click_here_to_play",
    ]


def test_unknown_state_stop_request_and_failed_click_raise_login_error() -> None:
    handler, _capture, _mouse, _ = _handler(["unknown"])
    with pytest.raises(LoginError, match="Cannot start login"):
        handler.login()

    stop = threading.Event()
    stop.set()
    handler, _capture, _mouse, _ = _handler(["play_now"], stop_event=stop)
    with pytest.raises(LoginError, match="stop request"):
        handler.login()

    handler, _capture, _mouse, _ = _handler(
        ["play_now"], mouse=FakeMouse(success=False)
    )
    with pytest.raises(LoginError, match="Could not click"):
        handler.login()

    handler, _capture, _mouse, _ = _handler(["play_now"], guard=lambda: False)
    with pytest.raises(LoginError, match="Could not click"):
        handler.login()


def test_wait_timeout_reports_last_state() -> None:
    clock = {"now": 0.0}

    def sleep(seconds: float) -> None:
        clock["now"] += seconds

    handler = LoginHandler(
        123,
        mouse=FakeMouse(),
        feed=FakeFeed(),
        capture=FakeCapture(["connecting"]),
        guard=lambda: True,
        clock=lambda: clock["now"],
        sleep=sleep,
    )
    with pytest.raises(LoginError, match="Timed out waiting.*connecting"):
        handler.login(timeout_s=0.5, poll_s=0.25)


def test_background_mode_does_not_focus_and_helpers_close_capture() -> None:
    focus: list[int] = []
    handler, _capture, mouse, _ = _handler(
        ["play_now", "lobby", "in_game"], background=True, focus_calls=focus
    )
    result = handler.login()
    assert result.final_state == "in_game"
    assert focus == []
    assert len(mouse.clicks) == 2

    capture = FakeCapture(["in_game"])
    mouse = FakeMouse()
    result = login_window(
        123,
        mouse=mouse,
        capture=capture,
        feed=FakeFeed(),
        guard=lambda: True,
    )
    assert result.final_state == "in_game" and capture.closed is True
    capture = FakeCapture(["play_now"])
    result = logout_window(
        123,
        mouse=mouse,
        capture=capture,
        feed=FakeFeed(),
        guard=lambda: True,
    )
    assert result.final_state == "play_now" and capture.closed is True


def test_is_logged_in_boolean_and_helper() -> None:
    for state, expected in (
        ("in_game", True),
        ("logout_panel", True),
        ("logout_panel_locked", True),
        ("play_now", False),
        ("lobby", False),
        ("disconnected", False),
        ("login_choice", False),
    ):
        handler, _capture, _mouse, _ = _handler([state])
        assert handler.is_logged_in() is expected

    capture = FakeCapture(["in_game"])
    assert (
        is_logged_in(
            123,
            mouse=FakeMouse(),
            capture=capture,
            feed=FakeFeed(),
            guard=lambda: True,
        )
        is True
    )
    assert capture.closed is True

    # A fresh logged-in feed resolves an otherwise unknown/blank frame.
    handler, _capture, _mouse, _ = _handler(
        ["unknown"], snapshot=_snapshot("LOGGED_IN", logged_in=True)
    )
    assert handler.is_logged_in() is True

    # Stop callback aborts the boolean check without raising.
    handler, _capture, _mouse, _ = _handler(["in_game"])
    handler._stop_fn = lambda: True
    assert handler.is_logged_in() is False


def test_take_break_logs_out_waits_then_logs_back_in() -> None:
    handler, _capture, mouse, _ = _handler(
        [
            "in_game",
            "in_game",
            "logout_panel",
            "play_now",
            "play_now",
            "lobby",
            "in_game",
        ]
    )
    slept: list[float] = []
    logs: list[str] = []
    ok = handler.take_break(
        120.0,
        sleep=lambda seconds: slept.append(seconds) or True,
        log=logs.append,
        settle_ms=0,
    )
    assert ok is True
    assert slept == [120.0]
    assert mouse.clicks == [(688, 545), (687, 495), (426, 324), (426, 407)]
    assert any(line.startswith("break: logged out") for line in logs)
    assert any(line.startswith("break: logged in") for line in logs)


def test_take_break_stops_logged_out_when_interrupted_or_login_fails() -> None:
    # Stop during the break: logout happened, sleep returned False, no login.
    handler, _capture, mouse, _ = _handler(
        ["in_game", "in_game", "logout_panel", "play_now"]
    )
    logs: list[str] = []
    ok = handler.take_break(
        60.0,
        sleep=lambda _seconds: False,
        log=logs.append,
        settle_ms=0,
    )
    assert ok is False
    assert mouse.clicks == [(688, 545), (687, 495)]
    assert any("interrupted before login" in line for line in logs)

    # Pulled/expired session lands on the legacy login choice: fail safely.
    handler, _capture, mouse, _ = _handler(
        ["in_game", "in_game", "logout_panel", "play_now", "login_choice"]
    )
    logs = []
    ok = handler.take_break(
        60.0,
        sleep=lambda _seconds: True,
        log=logs.append,
        settle_ms=0,
    )
    assert ok is False
    assert len(mouse.clicks) == 2
    assert any("login failed" in line for line in logs)

    # Logout failure must abort before sleeping (never idle online).
    handler, _capture, _mouse, _ = _handler(["in_game"], mouse=FakeMouse(success=False))
    slept = []
    logs = []
    ok = handler.take_break(
        60.0,
        sleep=lambda seconds: slept.append(seconds) or True,
        log=logs.append,
        settle_ms=0,
    )
    assert ok is False
    assert slept == []
    assert any("logout failed" in line for line in logs)


def test_logout_login_break_helper_uses_full_cycle_and_closes_capture() -> None:
    capture = FakeCapture(
        [
            "in_game",
            "in_game",
            "logout_panel",
            "play_now",
            "play_now",
            "lobby",
            "in_game",
        ]
    )
    slept: list[float] = []
    ok = logout_login_break(
        123,
        30.0,
        sleep=lambda seconds: slept.append(seconds) or True,
        mouse=FakeMouse(),
        feed=FakeFeed(),
        capture=capture,
        guard=lambda: True,
        settle_ms=0,
    )
    assert ok is True
    assert slept == [30.0]
    assert capture.closed is True


def test_world_hop_clicks_logout_switcher_and_safe_world_row() -> None:
    from dataclasses import replace

    from opencvbot.plugin_feed import FeedWorldRow, FeedWorldUi

    class HopFeed:
        def __init__(self) -> None:
            self.snapshot = FeedSnapshot(
                timestamp=time.time(),
                game_state="LOGGED_IN",
                canvas_w=CANVAS,
                canvas_h=HEIGHT,
                canvas_screen=ORIGIN,
                player=FeedPlayer(name="Test"),
                world=301,
                world_candidates=(303, 302),
                world_ui=FeedWorldUi(switcher=(100, 100, 40, 20), rows=()),
                world_supported=True,
                read_at=time.monotonic(),
            )

        def read(self):
            return self.snapshot

    class HopMouse(FakeMouse):
        def __init__(self, feed: HopFeed) -> None:
            super().__init__()
            self.feed = feed

        def click(self, x: int, y: int) -> bool:
            ok = super().click(x, y)
            if len(self.clicks) == 2:
                self.feed.snapshot = replace(
                    self.feed.snapshot,
                    world_ui=FeedWorldUi(
                        switcher=(100, 100, 40, 20),
                        rows=(
                            FeedWorldRow(301, (1, 1, 50, 18), True),
                            FeedWorldRow(320, (1, 21, 50, 18), False),
                            FeedWorldRow(303, (1, 61, 50, 18), True),
                            FeedWorldRow(302, (120, 200, 80, 20), True),
                        ),
                    ),
                )
            elif len(self.clicks) == 3:
                self.feed.snapshot = replace(self.feed.snapshot, world=303)
            return ok

    feed = HopFeed()
    mouse = HopMouse(feed)
    logs: list[str] = []
    handler = LoginHandler(
        123,
        mouse=mouse,
        background=True,
        feed=feed,
        capture=FakeCapture(["in_game", "logout_panel"]),
        guard=lambda: True,
        clock=time.monotonic,
        sleep=lambda _s: None,
    )
    assert handler.world_hop(log=logs.append) == 303
    # 1) open logout panel via door; 2) world switcher button centre;
    # 3) row 303 (first candidate, preferred over 302; 320 unsafe skipped).
    assert mouse.clicks == [(688, 545), (164, 171), (70, 131)]
    assert any("world hop: clicking world 303" in line for line in logs)
    assert any("now on world 303" in line for line in logs)


def test_world_switch_confirmation_detects_blue_option_with_red_cancel() -> None:
    from opencvbot.plugin_feed import FeedSnapshot

    frame = np.zeros((503, 765, 3), dtype=np.uint8)
    frame[430:455, 180:240] = (0, 0, 180)  # red Cancel option
    frame[438:452, 360:442] = (255, 0, 0)  # blue Switch world option
    snapshot = FeedSnapshot(
        timestamp=time.time(),
        game_state="LOGGED_IN",
        canvas_w=765,
        canvas_h=503,
        canvas_screen=(0, 0),
        player=FeedPlayer(name="Test"),
        read_at=time.monotonic(),
    )
    handler, _capture, _mouse, _ = _handler(["in_game"], snapshot=snapshot)
    point = handler._find_world_switch_confirm(frame, snapshot)
    assert point is not None
    assert 390 <= point[0] <= 410 and 440 <= point[1] <= 450
    # No blue option -> no click (ordinary chat frame).
    clean = np.zeros_like(frame)
    assert handler._find_world_switch_confirm(clean, snapshot) is None
