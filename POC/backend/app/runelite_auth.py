"""Reusable RuneLite authentication screen handler (login and logout flows).

The client UI is classified from the captured frame using normalized canvas regions;
clicks use the existing input layer (armed/validated) with canvas-relative coordinates
so the same flow works across window sizes. Real execution requires explicit arming:
the caller must configure ``services.input`` with ``dry_run=False`` and ``armed=True``.

Verified flow:
  Play Now -> lobby -> Click Here To Play -> (in game) -> minimap X -> Click here to logout.
"""
from __future__ import annotations

import time
from time import perf_counter
from typing import TYPE_CHECKING, Any

import cv2
import numpy as np

from .input import InputError, bring_window_to_front

if TYPE_CHECKING:
    from .services import AppServices

# UI click locations as fractions of the game canvas (left of the RuneLite sidebar).
CLICK_RATIOS = {
    "disconnect_ok": (0.500, 0.598),
    "play_now": (0.500, 0.523),
    "lobby_play": (0.500, 0.688),
    "minimap_x": (0.969, 0.032),
    "logout": (0.854, 0.773),
}

REGIONS = {
    "play_button": (0.36, 0.46, 0.64, 0.59),
    "lobby_button": (0.35, 0.60, 0.65, 0.77),
    "logout_button": (0.72, 0.72, 0.94, 0.82),
    "welcome": (0.27, 0.31, 0.70, 0.42),
}
AUTH_STATES = ("play_now", "disconnected", "connecting", "lobby", "in_game", "logout_panel", "unknown")


class RuneLiteAuthError(RuntimeError):
    """Raised when the RuneLite authentication UI is not in an expected state."""


def detect_canvas_width(image: np.ndarray) -> int:
    """Find the game canvas width, excluding the dark RuneLite sidebar on the right."""
    if image.ndim != 3 or image.shape[1] == 0:
        return 0
    width = int(image.shape[1])
    dark_columns = (image.max(axis=2) < 55).mean(axis=0)
    start = width
    while start > 0 and dark_columns[start - 1] >= 0.55:
        start -= 1
    if 0 < start < width and width - start >= max(80, int(width * 0.12)):
        return start
    return width


def _region_fractions(image: np.ndarray, canvas_width: int, region: tuple[float, float, float, float]) -> dict[str, float]:
    height = int(image.shape[0])
    fx0, fy0, fx1, fy1 = region
    x0 = max(0, min(canvas_width, round(fx0 * canvas_width)))
    x1 = max(x0, min(canvas_width, round(fx1 * canvas_width)))
    y0 = max(0, min(height, round(fy0 * height)))
    y1 = max(y0, min(height, round(fy1 * height)))
    patch = image[y0:y1, x0:x1]
    if patch.size == 0:
        return {"white": 0.0, "yellow": 0.0, "red": 0.0, "mean_v": 0.0}
    hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV)
    hue, sat, val = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
    white = ((sat < 50) & (val > 170)).mean()
    yellow = ((hue >= 18) & (hue <= 38) & (sat > 100) & (val > 120)).mean()
    red = (((hue <= 10) | (hue >= 170)) & (sat > 100) & (val > 50)).mean()
    return {"white": round(float(white), 4), "yellow": round(float(yellow), 4),
            "red": round(float(red), 4), "mean_v": round(float(val.mean()), 1)}


def screen_features(image: np.ndarray, canvas_width: int | None = None) -> dict[str, Any]:
    """Return compact colour-region features used by ``detect_auth_state``."""
    cw = int(canvas_width) if canvas_width is not None else detect_canvas_width(image)
    cw = max(1, min(cw, int(image.shape[1])))
    return {
        "canvas_width": cw,
        "mean_brightness": round(float(cv2.cvtColor(image[:, :cw], cv2.COLOR_BGR2HSV)[:, :, 2].mean()), 1),
        **{name: _region_fractions(image, cw, region) for name, region in REGIONS.items()},
    }


def detect_auth_state(image: np.ndarray, canvas_width: int | None = None) -> str:
    """Classify the current RuneLite authentication/game screen."""
    features = screen_features(image, canvas_width)
    play = features["play_button"]
    lobby = features["lobby_button"]
    logout = features["logout_button"]
    welcome = features["welcome"]
    if logout["red"] >= 0.20 and logout["white"] >= 0.015:
        return "logout_panel"
    if lobby["red"] >= 0.45:
        return "lobby"
    if play["white"] >= 0.015 and play["yellow"] < 0.05 and play["red"] < 0.05:
        return "play_now" if welcome["yellow"] >= 0.01 else "disconnected"
    if logout["red"] < 0.05 and (play["yellow"] >= 0.08 or lobby["yellow"] >= 0.08
                                 or welcome["yellow"] >= 0.08):
        return "in_game"
    if features["mean_brightness"] >= 60 and play["red"] < 0.05 and lobby["red"] < 0.05 and logout["red"] < 0.05:
        return "connecting"
    return "unknown"


def auth_click_point(key: str, canvas_width: int, canvas_height: int) -> tuple[int, int]:
    """Return the canvas-local click point for a named authentication control."""
    if key not in CLICK_RATIOS:
        raise KeyError(f"Unknown auth click target: {key}")
    fx, fy = CLICK_RATIOS[key]
    return (max(0, min(canvas_width - 1, round(fx * canvas_width))),
            max(0, min(canvas_height - 1, round(fy * canvas_height))))


def _require_live_armed_input(services: AppServices) -> None:
    with services.input.lock:
        dry_run = bool(services.input.dry_run)
        armed = bool(services.input.armed)
    if dry_run or not armed:
        raise InputError("RuneLite authentication requires real input: set dry_run=false and arm input first.")


def _capture(services: AppServices, window_id: str, pid: int) -> tuple[Any, Any, int, str]:
    frame, bounds = services.grab_client_area(services.windows(), window_id, pid)
    canvas_width = detect_canvas_width(frame)
    state = detect_auth_state(frame, canvas_width)
    return frame, bounds, canvas_width, state


def _wait_for(services: AppServices, window_id: str, pid: int, accepted: set[str], *,
              timeout_s: float, poll_s: float, sleep_fn=time.sleep, clock_fn=time.monotonic):
    deadline = clock_fn() + max(0.0, timeout_s)
    while True:
        frame, bounds, canvas_width, state = _capture(services, window_id, pid)
        if state in accepted:
            return frame, bounds, canvas_width, state
        if clock_fn() >= deadline:
            raise RuneLiteAuthError(
                f"Timed out waiting for {sorted(accepted)}; last screen state was {state!r}.")
        sleep_fn(max(0.01, poll_s))


def _click_canvas(services: AppServices, info: dict, hwnd: int, frame: np.ndarray, bounds: Any,
                  canvas_width: int, key: str, purpose: str, clicks: list[dict],
                  bring_fn=bring_window_to_front) -> None:
    canvas_height = int(frame.shape[0])
    ix, iy = auth_click_point(key, canvas_width, canvas_height)
    desktop_x = float(bounds.left + ix)
    desktop_y = float(bounds.top + iy)
    resolved = {
        "client": {"x": float(ix), "y": float(iy)},
        "desktop": {"x": round(desktop_x, 2), "y": round(desktop_y, 2)},
        "image": {"x": float(ix), "y": float(iy)},
    }
    # Move the physical pointer to the control first: desktop backend needs it anyway,
    # and window-targeted clicks on RuneLite are only accepted while the cursor is inside.
    for operation, extra in (
        ("move", {"duration_ms": 0, "backend_override": "desktop"}),
        ("click", {"button": "left", "duration_ms": 0}),
    ):
        for attempt in range(2):
            bring_fn(hwnd)
            try:
                services.input.perform(operation, target=info, hwnd=hwnd,
                                       desktop=(desktop_x, desktop_y), resolved=resolved,
                                       allow_unfocused=False, **extra)
                break
            except InputError as exc:
                if "foreground" not in str(exc).lower() or attempt == 1:
                    raise
    clicks.append({"purpose": purpose, "client": {"x": ix, "y": iy},
                   "desktop": {"x": desktop_x, "y": desktop_y}})


def _result(window_id: str, pid: int, action: str, final_state: str, *,
            already_done: bool, clicks: list[dict], steps: list[str], started: float) -> dict:
    return {
        "ok": True, "action": action, "window_id": window_id, "pid": pid,
        "final_state": final_state, "already_done": already_done,
        "clicks": clicks, "steps": steps,
        "elapsed_ms": round((perf_counter() - started) * 1000, 1),
    }


def login(services: AppServices, window_id: str, pid: int, *, timeout_s: float = 20.0,
          poll_s: float = 0.25, sleep_fn=time.sleep, clock_fn=time.monotonic,
          bring_fn=bring_window_to_front) -> dict:
    """Drive Play Now -> Click Here To Play until the character is in game.

    Requires armed, real input on ``services.input``. Returns a structured result with
    the clicked points, steps and final state. Idempotent when already in game.
    """
    started = perf_counter()
    _require_live_armed_input(services)
    info, _bounds = _resolve_target(services, window_id, pid)
    hwnd = int(window_id)
    clicks: list[dict] = []
    steps: list[str] = []

    frame, bounds, canvas_width, state = _capture(services, window_id, pid)
    steps.append(f"initial:{state}")
    if state == "logout_panel":
        _click_canvas(services, info, hwnd, frame, bounds, canvas_width, "minimap_x",
                      "close_logout_panel", clicks, bring_fn=bring_fn)
        frame, bounds, canvas_width, state = _wait_for(
            services, window_id, pid, {"in_game"}, timeout_s=timeout_s, poll_s=poll_s,
            sleep_fn=sleep_fn, clock_fn=clock_fn)
        steps.append("closed_logout_panel")
        return _result(window_id, pid, "login", state, already_done=True, clicks=clicks,
                       steps=steps, started=started)
    if state == "in_game":
        return _result(window_id, pid, "login", state, already_done=True, clicks=clicks,
                       steps=steps, started=started)
    if state == "disconnected":
        _click_canvas(services, info, hwnd, frame, bounds, canvas_width, "disconnect_ok",
                      "dismiss_disconnect", clicks, bring_fn=bring_fn)
        steps.append("clicked:dismiss_disconnect")
        frame, bounds, canvas_width, state = _wait_for(
            services, window_id, pid, {"play_now"}, timeout_s=timeout_s, poll_s=poll_s,
            sleep_fn=sleep_fn, clock_fn=clock_fn)
        steps.append("reached:play_now")
    if state == "play_now":
        _click_canvas(services, info, hwnd, frame, bounds, canvas_width, "play_now",
                      "play_now", clicks, bring_fn=bring_fn)
        steps.append("clicked:play_now")
        frame, bounds, canvas_width, state = _wait_for(
            services, window_id, pid, {"lobby"}, timeout_s=timeout_s, poll_s=poll_s,
            sleep_fn=sleep_fn, clock_fn=clock_fn)
        steps.append("reached:lobby")
    elif state == "connecting":
        frame, bounds, canvas_width, state = _wait_for(
            services, window_id, pid, {"lobby"}, timeout_s=timeout_s, poll_s=poll_s,
            sleep_fn=sleep_fn, clock_fn=clock_fn)
        steps.append("reached:lobby")
    elif state != "lobby":
        raise RuneLiteAuthError(f"Cannot start login from screen state {state!r}.")

    _click_canvas(services, info, hwnd, frame, bounds, canvas_width, "lobby_play",
                  "click_here_to_play", clicks, bring_fn=bring_fn)
    steps.append("clicked:click_here_to_play")
    frame, bounds, canvas_width, state = _wait_for(
        services, window_id, pid, {"in_game", "logout_panel"}, timeout_s=timeout_s,
        poll_s=poll_s, sleep_fn=sleep_fn, clock_fn=clock_fn)
    steps.append(f"reached:{state}")
    return _result(window_id, pid, "login", state, already_done=False, clicks=clicks,
                   steps=steps, started=started)


def logout(services: AppServices, window_id: str, pid: int, *, settle_ms: int = 5000,
           timeout_s: float = 20.0, poll_s: float = 0.25, sleep_fn=time.sleep,
           clock_fn=time.monotonic, bring_fn=bring_window_to_front) -> dict:
    """Log out through minimap X -> Click here to logout.

    ``settle_ms`` defaults to 5000 ms so the caller can log in, wait 5 seconds, then log
    out. Requires armed, real input; idempotent when already at Play Now.
    """
    started = perf_counter()
    _require_live_armed_input(services)
    info, _bounds = _resolve_target(services, window_id, pid)
    hwnd = int(window_id)
    clicks: list[dict] = []
    steps: list[str] = []

    frame, bounds, canvas_width, state = _capture(services, window_id, pid)
    steps.append(f"initial:{state}")
    if state == "play_now":
        return _result(window_id, pid, "logout", state, already_done=True, clicks=clicks,
                       steps=steps, started=started)
    if state == "in_game":
        wait_ms = max(0, int(settle_ms))
        if wait_ms:
            sleep_fn(wait_ms / 1000.0)
            steps.append(f"settle_ms:{wait_ms}")
            frame, bounds, canvas_width, state = _capture(services, window_id, pid)
            steps.append(f"after_settle:{state}")
        if state == "in_game":
            _click_canvas(services, info, hwnd, frame, bounds, canvas_width, "minimap_x",
                          "open_logout_panel", clicks, bring_fn=bring_fn)
            steps.append("clicked:minimap_x")
            frame, bounds, canvas_width, state = _wait_for(
                services, window_id, pid, {"logout_panel"}, timeout_s=timeout_s,
                poll_s=poll_s, sleep_fn=sleep_fn, clock_fn=clock_fn)
            steps.append("reached:logout_panel")
        elif state == "play_now":
            return _result(window_id, pid, "logout", state, already_done=True, clicks=clicks,
                           steps=steps, started=started)
        elif state != "logout_panel":
            raise RuneLiteAuthError(f"Cannot log out from screen state {state!r}.")
    elif state == "logout_panel":
        pass
    else:
        raise RuneLiteAuthError(f"Cannot log out from screen state {state!r}.")

    _click_canvas(services, info, hwnd, frame, bounds, canvas_width, "logout",
                  "click_here_to_logout", clicks, bring_fn=bring_fn)
    steps.append("clicked:click_here_to_logout")
    frame, bounds, canvas_width, state = _wait_for(
        services, window_id, pid, {"play_now"}, timeout_s=timeout_s, poll_s=poll_s,
        sleep_fn=sleep_fn, clock_fn=clock_fn)
    steps.append("reached:play_now")
    return _result(window_id, pid, "logout", state, already_done=False, clicks=clicks,
                   steps=steps, started=started)


def _resolve_target(services: AppServices, window_id: str, pid: int) -> tuple[dict, Any]:
    from .interaction import resolve_target

    return resolve_target(services.windows(), window_id, pid)


__all__ = [
    "AUTH_STATES",
    "CLICK_RATIOS",
    "RuneLiteAuthError",
    "auth_click_point",
    "detect_auth_state",
    "detect_canvas_width",
    "login",
    "logout",
    "screen_features",
]
