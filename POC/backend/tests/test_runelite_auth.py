"""Offline tests for reusable RuneLite authentication state detection and flows."""
from __future__ import annotations

import threading

import numpy as np
import pytest

from backend.app.input import InputError
from backend.app.runelite_auth import (
    RuneLiteAuthError,
    auth_click_point,
    detect_auth_state,
    detect_canvas_width,
    login,
    logout,
    screen_features,
)
from backend.app.windows import Bounds

WIDTH, HEIGHT, CANVAS = 1038, 503, 765
WHITE = (230, 230, 230)
RED = (20, 20, 200)
YELLOW = (0, 180, 230)
CANVAS_BOUNDS = Bounds(44, 61, WIDTH, HEIGHT)


def _frame(state: str) -> np.ndarray:
    image = np.full((HEIGHT, WIDTH, 3), 75, np.uint8)
    image[:, CANVAS:] = (25, 25, 25)
    if state == "play_now":
        colour = WHITE
        key = ("play_button",)
    elif state in ("connecting", "disconnected"):
        colour = WHITE if state == "disconnected" else None
        key = ("play_button",) if state == "disconnected" else ()
        if state == "disconnected":
            pass
    elif state == "lobby":
        colour = RED
        key = ("lobby_button",)
    elif state in ("in_game", "logout_panel"):
        image[:HEIGHT, :CANVAS] = YELLOW
        colour = None
        key = ()
        if state == "logout_panel":
            # red logout button with a little white label area
            image[370:408, 600:710] = RED
            image[374:380, 606:650] = WHITE
    else:
        image[:] = (0, 0, 0)
        colour = None
        key = ()
    if colour is not None:
        from backend.app.runelite_auth import REGIONS

        fx0, fy0, fx1, fy1 = REGIONS[key[0]]
        x0, x1 = round(fx0 * CANVAS), round(fx1 * CANVAS)
        y0, y1 = round(fy0 * HEIGHT), round(fy1 * HEIGHT)
        image[y0:y1, x0:x1] = colour
    if state == "play_now":
        from backend.app.runelite_auth import REGIONS

        fx0, fy0, fx1, fy1 = REGIONS["welcome"]
        x0, x1 = round(fx0 * CANVAS), round(fx1 * CANVAS)
        y0, y1 = round(fy0 * HEIGHT), round(fy1 * HEIGHT)
        image[y0:y1, x0:x1] = YELLOW
    return image


class FakeWindows:
    def resolve(self, window_id, pid):
        if str(window_id) != "123" or pid != 456:
            raise AssertionError("unexpected target")
        return CANVAS_BOUNDS

    def title(self, window_id):
        return "RuneLite - Test"


class FakeInput:
    def __init__(self, on_click):
        self.lock = threading.RLock()
        self.dry_run = False
        self.armed = True
        self.backend = "desktop"
        self.calls: list[tuple] = []
        self.on_click = on_click

    def perform(self, operation, **kwargs):
        self.calls.append((operation, kwargs.get("desktop"), kwargs.get("backend_override")))
        if operation == "click":
            self.on_click(kwargs["desktop"])
        return {"ok": True, "sent": True, "dry_run": False}


class FakeServices:
    def __init__(self, states: list[str], on_click=None):
        self.queue = list(states)
        self.frame = _frame(self.queue[0])
        self.clicks: list[tuple[float, float]] = []
        self.windows = lambda: FakeWindows()
        self.input = FakeInput(self._click)
        self._on_click = on_click

    def _click(self, desktop):
        self.clicks.append((desktop[0], desktop[1]))
        if self._on_click is not None:
            self._on_click(self)

    def grab_client_area(self, _windows, _window_id, _pid):
        if len(self.queue) > 1:
            state = self.queue.pop(0)
        else:
            state = self.queue[0]
        self.frame = _frame(state)
        return self.frame, CANVAS_BOUNDS


def test_canvas_width_and_click_points():
    play = _frame("play_now")
    assert detect_canvas_width(play) == CANVAS
    bright = np.full((HEIGHT, WIDTH, 3), 180, np.uint8)
    assert detect_canvas_width(bright) == WIDTH
    assert detect_canvas_width(np.zeros((HEIGHT, WIDTH, 3), np.uint8)) == WIDTH
    assert auth_click_point("play_now", CANVAS, HEIGHT) == (382, 263)
    assert auth_click_point("disconnect_ok", CANVAS, HEIGHT) == (382, 301)
    assert auth_click_point("lobby_play", CANVAS, HEIGHT) == (382, 346)
    assert auth_click_point("minimap_x", CANVAS, HEIGHT) == (741, 16)
    assert auth_click_point("logout", CANVAS, HEIGHT) == (653, 389)
    with pytest.raises(KeyError):
        auth_click_point("missing", CANVAS, HEIGHT)


@pytest.mark.parametrize("state", ["play_now", "disconnected", "connecting", "lobby", "in_game", "logout_panel", "unknown"])
def test_detect_auth_states(state):
    frame = _frame(state)
    if state != "unknown":
        assert detect_canvas_width(frame) == CANVAS
    assert detect_auth_state(frame) == state
    features = screen_features(frame)
    assert features["canvas_width"] == (CANVAS if state != "unknown" else WIDTH)


def test_login_flow_clicks_play_now_then_lobby_and_reaches_game():
    services = FakeServices(["play_now", "connecting", "lobby", "in_game"])
    sleeps: list[float] = []
    brought: list[int] = []
    result = login(services, "123", 456, sleep_fn=sleeps.append, clock_fn=lambda: 0.0,
                   bring_fn=lambda hwnd: brought.append(hwnd) or True)
    assert result["ok"] is True and result["final_state"] == "in_game"
    assert result["already_done"] is False
    assert result["steps"][:2] == ["initial:play_now", "clicked:play_now"]
    assert "clicked:click_here_to_play" in result["steps"]
    assert [c["purpose"] for c in result["clicks"]] == ["play_now", "click_here_to_play"]
    assert [(c["desktop"]["x"], c["desktop"]["y"]) for c in result["clicks"]] == [
        (426.0, 324.0), (426.0, 407.0)]
    assert brought == [123, 123, 123, 123]
    assert services.input.calls[0] == ("move", (426.0, 324.0), "desktop")
    assert services.input.calls[1] == ("click", (426.0, 324.0), None)
    assert sleeps == [0.25]


def test_login_recovers_from_disconnect_dialog():
    services = FakeServices(["disconnected", "play_now", "lobby", "in_game"])
    result = login(services, "123", 456, bring_fn=lambda hwnd: True)
    assert result["final_state"] == "in_game" and result["already_done"] is False
    assert [c["purpose"] for c in result["clicks"]] == [
        "dismiss_disconnect", "play_now", "click_here_to_play"]
    assert result["steps"][0] == "initial:disconnected"
    assert "reached:play_now" in result["steps"]


def test_login_idempotent_when_in_game_and_after_logout_panel():
    services = FakeServices(["in_game"])
    result = login(services, "123", 456, bring_fn=lambda hwnd: True)
    assert result["already_done"] is True and result["final_state"] == "in_game"
    assert services.input.calls == [] and result["clicks"] == []

    panel = FakeServices(["logout_panel", "in_game"])
    result = login(panel, "123", 456, bring_fn=lambda hwnd: True)
    assert result["already_done"] is True and result["final_state"] == "in_game"
    assert [c["purpose"] for c in result["clicks"]] == ["close_logout_panel"]


def test_login_retries_when_foreground_is_stolen_transiently():
    services = FakeServices(["play_now", "lobby", "in_game"])
    original = services.input.perform
    failed = {"move": False}

    def flaky(operation, **kwargs):
        if operation == "move" and not failed["move"]:
            failed["move"] = True
            raise InputError("Target window is not the foreground window; bring it to the front.")
        return original(operation, **kwargs)

    services.input.perform = flaky
    brought: list[int] = []
    result = login(services, "123", 456, bring_fn=lambda hwnd: brought.append(hwnd) or True)
    assert result["final_state"] == "in_game"
    assert len(brought) >= 3  # extra bring call after the rejected move
    assert [c["purpose"] for c in result["clicks"]] == ["play_now", "click_here_to_play"]


def test_login_requires_armed_real_input():
    services = FakeServices(["play_now"])
    services.input.dry_run = True
    with pytest.raises(InputError):
        login(services, "123", 456)
    services.input.dry_run = False
    services.input.armed = False
    with pytest.raises(InputError):
        login(services, "123", 456)
    with pytest.raises(InputError):
        logout(services, "123", 456)


def test_logout_waits_settle_then_clicks_x_and_logout_button():
    services = FakeServices(["in_game", "in_game", "logout_panel", "play_now"])
    sleeps: list[float] = []
    result = logout(services, "123", 456, settle_ms=5000, sleep_fn=sleeps.append,
                    clock_fn=lambda: 0.0, bring_fn=lambda hwnd: True)
    assert result["ok"] is True and result["final_state"] == "play_now"
    assert result["already_done"] is False
    assert sleeps[0] == 5.0
    assert [c["purpose"] for c in result["clicks"]] == ["open_logout_panel", "click_here_to_logout"]
    assert [(c["desktop"]["x"], c["desktop"]["y"]) for c in result["clicks"]] == [
        (785.0, 77.0), (697.0, 450.0)]
    assert result["steps"][:2] == ["initial:in_game", "settle_ms:5000"]


def test_logout_idempotent_when_logged_out_and_rejects_lobby():
    services = FakeServices(["play_now"])
    result = logout(services, "123", 456, bring_fn=lambda hwnd: True)
    assert result["already_done"] is True and result["final_state"] == "play_now"
    assert services.input.calls == []
    with pytest.raises(RuneLiteAuthError):
        logout(FakeServices(["lobby"]), "123", 456, bring_fn=lambda hwnd: True)
    with pytest.raises(RuneLiteAuthError):
        login(FakeServices(["unknown"]), "123", 456, bring_fn=lambda hwnd: True)
