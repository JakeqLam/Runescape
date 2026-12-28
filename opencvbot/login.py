"""RuneLite login/logout screen handler for the OpenCV bot suite.

The Target Lens plugin only reports state and never clicks.  This module drives
the normal RuneLite login screen through the same humanised mouse backends the
bots use:

* ``Play Now`` -> lobby -> ``Click Here To Play`` -> in game
* disconnected dialog ``OK`` -> ``Play Now`` recovery
* in-game minimap ``X`` -> ``Click here to logout`` (optional settle delay)

The game-state feed from Target Lens is used as an additional hint when it is
fresh; visual frame classification remains the fallback and determines which
button to click.  It never launches RuneLite and never handles Jagex account
credentials.
"""

from __future__ import annotations

import random
import time
from collections.abc import Callable
from dataclasses import dataclass
from time import perf_counter
from typing import Any, Self

import cv2
import numpy as np

from opencvbot import win32
from opencvbot.antiban import AntibanPolicy, HumanMouse
from opencvbot.background import BackgroundMouse
from opencvbot.plugin_feed import FeedSnapshot, TargetFeed

#: UI click locations as fractions of the game canvas (left of the RuneLite sidebar).
CLICK_RATIOS = {
    "disconnect_ok": (0.500, 0.598),
    "play_now": (0.500, 0.523),
    "lobby_play": (0.500, 0.688),
    "logout_door": (0.842, 0.962),
    "minimap_x": (0.969, 0.032),
    "logout": (0.841, 0.863),
}

REGIONS = {
    "play_button": (0.36, 0.46, 0.64, 0.59),
    "lobby_button": (0.35, 0.60, 0.65, 0.77),
    "logout_button": (0.74, 0.80, 0.96, 0.93),
    "welcome": (0.27, 0.31, 0.70, 0.42),
}

AUTH_STATES = (
    "play_now",
    "disconnected",
    "connecting",
    "lobby",
    "in_game",
    "logout_panel",
    "login_choice",
    "unknown",
)


class LoginError(RuntimeError):
    """Raised when the RuneLite login/logout UI is not in an expected state."""


@dataclass(frozen=True)
class LoginResult:
    """Outcome of one login/logout flow."""

    action: str
    final_state: str
    already_done: bool
    clicks: tuple[dict[str, Any], ...] = ()
    steps: tuple[str, ...] = ()
    elapsed_ms: float = 0.0
    ok: bool = True

    def summary(self) -> str:
        return (
            f"{self.action}: {self.final_state} "
            f"(already_done={self.already_done}, clicks={len(self.clicks)}, "
            f"elapsed={self.elapsed_ms:.0f}ms)"
        )


def detect_canvas_width(image: np.ndarray) -> int:
    """Find the game canvas width, excluding the dark RuneLite sidebar on the right."""
    if not isinstance(image, np.ndarray) or image.ndim != 3 or image.shape[1] == 0:
        return 0
    width = int(image.shape[1])
    dark_columns = (image.max(axis=2) < 55).mean(axis=0)
    start = width
    while start > 0 and dark_columns[start - 1] >= 0.55:
        start -= 1
    if 0 < start < width and width - start >= max(80, int(width * 0.12)):
        return start
    return width


def _region_fractions(
    image: np.ndarray,
    canvas_width: int,
    region: tuple[float, float, float, float],
) -> dict[str, float]:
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
    return {
        "white": round(float(white), 4),
        "yellow": round(float(yellow), 4),
        "red": round(float(red), 4),
        "mean_v": round(float(val.mean()), 1),
    }


def screen_features(
    image: np.ndarray, canvas_width: int | None = None
) -> dict[str, Any]:
    """Return compact colour-region features used by :func:`detect_auth_state`."""
    cw = int(canvas_width) if canvas_width is not None else detect_canvas_width(image)
    cw = max(1, min(cw, int(image.shape[1])))
    return {
        "canvas_width": cw,
        "mean_brightness": round(
            float(cv2.cvtColor(image[:, :cw], cv2.COLOR_BGR2HSV)[:, :, 2].mean()), 1
        ),
        **{
            name: _region_fractions(image, cw, region)
            for name, region in REGIONS.items()
        },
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
        return (
            "play_now"
            if welcome["yellow"] >= 0.0003 or play["yellow"] >= 0.005
            else "disconnected"
        )
    if logout["red"] < 0.05 and (
        play["yellow"] >= 0.08 or lobby["yellow"] >= 0.08 or welcome["yellow"] >= 0.08
    ):
        return "in_game"
    if (
        features["mean_brightness"] >= 60
        and play["red"] < 0.05
        and lobby["red"] < 0.05
        and logout["red"] < 0.05
    ):
        # Legacy RuneLite login choice (New User / Existing User) is bright
        # with yellow header text but no white Play Now button.  It is not a
        # connecting state; Jagex-account auth or manual credentials are needed.
        if play["yellow"] >= 0.01 and play["white"] < 0.01 and lobby["white"] >= 0.05:
            return "login_choice"
        return "connecting"
    return "unknown"


def auth_click_point(
    key: str, canvas_width: int, canvas_height: int
) -> tuple[int, int]:
    """Return the canvas-local click point for a named authentication control."""
    if key not in CLICK_RATIOS:
        raise KeyError(f"Unknown auth click target: {key}")
    fx, fy = CLICK_RATIOS[key]
    return (
        max(0, min(canvas_width - 1, round(fx * canvas_width))),
        max(0, min(canvas_height - 1, round(fy * canvas_height))),
    )


def _effective_state(visual: str, snapshot: FeedSnapshot | None) -> str:
    """Combine visual classification with fresh Target Lens game-state hints.

    A direct visual state (including ``in_game``) always wins; the feed only
    fills in an ``unknown``/``connecting`` visual result.  This prevents a
    transient ``CONNECTION_LOST`` feed value from overriding an already-rendered
    in-game frame while the client is transitioning.
    """
    if visual in {"play_now", "disconnected", "lobby", "logout_panel", "in_game"}:
        return visual
    if snapshot is not None:
        if snapshot.logged_in:
            return "in_game"
        if snapshot.game_state == "CONNECTION_LOST":
            return "disconnected"
        if snapshot.game_state in {"LOGGING_IN", "LOADING", "HOPPING"}:
            return "connecting"
    return visual


class LoginHandler:
    """Detect and drive RuneLite login/logout screens with a humanised mouse."""

    def __init__(
        self,
        hwnd: int,
        *,
        mouse: Any | None = None,
        background: bool = False,
        feed: TargetFeed | Any | None = None,
        rng: random.Random | None = None,
        policy: AntibanPolicy | None = None,
        stop_event: Any | None = None,
        stop_fn: Callable[[], bool] | None = None,
        guard: Callable[[], bool] | None = None,
        focus_fn: Callable[[int], bool] = win32.focus_window,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        capture: Any | None = None,
    ) -> None:
        self.hwnd = int(hwnd)
        self.background = bool(background)
        self.feed = feed if feed is not None else TargetFeed(max_age=5.0)
        self.rng = rng or random.Random()
        self.policy = policy or AntibanPolicy()
        self.stop_event = stop_event
        self._stop_fn = stop_fn
        self.focus_fn = focus_fn
        self.clock = clock
        self.sleep = sleep
        self._capture = capture
        if guard is None:
            if self.background:
                guard = self._not_stopped
            else:
                guard = lambda: self._not_stopped() and win32.is_foreground(self.hwnd)
        self.guard = guard
        self.mouse = mouse
        if self.mouse is None:
            if self.background:
                self.mouse = BackgroundMouse(
                    self.hwnd, guard=self.guard, rng=self.rng, speed=1.0
                )
            else:
                self.mouse = HumanMouse(
                    guard=self.guard,
                    rng=self.rng,
                    speed=1.0,
                    policy=self.policy,
                )

    def _not_stopped(self) -> bool:
        if self.stop_event is not None and self.stop_event.is_set():
            return False
        return not (self._stop_fn is not None and self._stop_fn())

    def _ensure_capture(self) -> Any:
        if self._capture is None:
            self._capture = win32.WindowCapture(self.hwnd)
        return self._capture

    def close(self) -> None:
        if self._capture is not None:
            close = getattr(self._capture, "close", None)
            if callable(close):
                close()
        self._capture = None

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def _read_feed(self) -> FeedSnapshot | None:
        if self.feed is None:
            return None
        try:
            return self.feed.read()
        except Exception:  # noqa: BLE001 - optional telemetry must not break login
            return None

    def _canvas_view(
        self,
        frame: np.ndarray,
        geometry: tuple[int, int, int, int],
    ) -> np.ndarray:
        """Crop a captured client frame to the game canvas for UI classification.

        The frame includes the title bar, margins and RuneLite sidebar, so
        fraction regions (play button, welcome text, ...) must be sampled on
        the 765x503 game canvas itself, not on the larger client window.
        """
        origin_x, origin_y, width, height = geometry
        local_x, local_y = int(origin_x), int(origin_y)
        if win32.IS_WINDOWS:
            try:
                rect = win32.get_client_rect(self.hwnd)
            except Exception:  # noqa: BLE001 - offline tests / fake hwnd
                rect = None
            if rect is not None:
                local_x -= int(rect[0])
                local_y -= int(rect[1])
        frame_h, frame_w = int(frame.shape[0]), int(frame.shape[1])
        if (
            width > 0
            and height > 0
            and 0 <= local_x
            and 0 <= local_y
            and local_x + width <= frame_w
            and local_y + height <= frame_h
        ):
            return frame[local_y : local_y + height, local_x : local_x + width]
        return frame

    def _observe(
        self,
    ) -> tuple[np.ndarray, tuple[int, int, int, int], str, FeedSnapshot | None]:
        frame = self._ensure_capture().grab()
        snapshot = self._read_feed()
        geometry = self._canvas_geometry(frame, snapshot)
        view = self._canvas_view(frame, geometry)
        if view is frame:
            # Offline / fallback geometry: keep passing the detected canvas
            # width so synthetic fixtures wider than the 765 px game area work.
            visual = detect_auth_state(frame, geometry[2])
        else:
            visual = detect_auth_state(view, view.shape[1])
        return frame, geometry, _effective_state(visual, snapshot), snapshot

    def _canvas_geometry(
        self, frame: np.ndarray, snapshot: FeedSnapshot | None
    ) -> tuple[int, int, int, int]:
        """Return ``(origin_x, origin_y, width, height)`` for the game canvas.

        The real AWT canvas child is the authoritative physical-pixel geometry
        on Windows.  The Target Lens feed reports RuneLite's logical canvas size
        (which can differ from physical pixels when display/stretched scaling is
        active), so it is only a fallback when no live canvas child is found;
        the frame-width heuristic remains the offline fallback.
        """
        frame_h, frame_w = int(frame.shape[0]), int(frame.shape[1])
        if win32.IS_WINDOWS:
            try:
                canvas = win32.find_game_canvas(self.hwnd)
            except Exception:  # noqa: BLE001 - best-effort geometry lookup
                canvas = None
            if (
                canvas is not None
                and 0 < canvas[3] <= frame_w
                and 0 < canvas[4] <= frame_h
            ):
                return int(canvas[1]), int(canvas[2]), int(canvas[3]), int(canvas[4])
        if (
            snapshot is not None
            and snapshot.canvas_screen is not None
            and 0 < snapshot.canvas_w <= frame_w
            and 0 < snapshot.canvas_h <= frame_h
        ):
            return (
                int(snapshot.canvas_screen[0]),
                int(snapshot.canvas_screen[1]),
                int(snapshot.canvas_w),
                int(snapshot.canvas_h),
            )
        if win32.IS_WINDOWS:
            try:
                rect = win32.get_client_rect(self.hwnd)
            except Exception:  # noqa: BLE001 - best-effort geometry lookup
                rect = None
            if rect is not None:
                return (
                    int(rect[0]),
                    int(rect[1]),
                    detect_canvas_width(frame),
                    frame_h,
                )
        return 0, 0, detect_canvas_width(frame), frame_h

    def _wait_for(
        self,
        accepted: set[str],
        *,
        timeout_s: float,
        poll_s: float,
    ) -> tuple[np.ndarray, tuple[int, int, int, int], str, FeedSnapshot | None]:
        deadline = self.clock() + max(0.0, timeout_s)
        while True:
            if not self._not_stopped():
                raise LoginError("login/logout aborted by stop request")
            frame, geometry, state, snapshot = self._observe()
            if state in accepted:
                return frame, geometry, state, snapshot
            if self.clock() >= deadline:
                raise LoginError(
                    f"Timed out waiting for {sorted(accepted)}; last screen state was {state!r}."
                )
            self.sleep(max(0.01, poll_s))

    def _click(
        self,
        geometry: tuple[int, int, int, int],
        key: str,
        purpose: str,
        clicks: list[dict[str, Any]],
    ) -> None:
        origin_x, origin_y, canvas_width, canvas_height = geometry
        ix, iy = auth_click_point(key, canvas_width, canvas_height)
        dx, dy = origin_x + ix, origin_y + iy
        clicked = False
        for _attempt in range(2):
            if not self._not_stopped():
                raise LoginError("login/logout aborted by stop request")
            if not self.background:
                self.focus_fn(self.hwnd)
            if not self.guard():
                continue
            if self.mouse.click(dx, dy):
                clicked = True
                break
            if not self._not_stopped():
                raise LoginError("login/logout aborted by stop request")
        if not clicked:
            raise LoginError(
                f"Could not click {purpose!r} at ({dx},{dy}); input was aborted or refused."
            )
        clicks.append(
            {
                "purpose": purpose,
                "client": {"x": ix, "y": iy},
                "desktop": {"x": dx, "y": dy},
            }
        )

    def is_logged_in(
        self,
        *,
        timeout_s: float = 0.0,
        poll_s: float = 0.25,
    ) -> bool:
        """Return True when the character is confirmed in game (logged in).

        This is the reusable boolean check used by break handling and callers
        that need to know whether a login/logout transition is still needed.
        A fresh logged-in Target Lens feed can resolve an otherwise unknown
        visual frame through ``_effective_state``.
        """
        deadline = self.clock() + max(0.0, float(timeout_s))
        while True:
            if not self._not_stopped():
                return False
            try:
                _, _, state, _ = self._observe()
            except Exception:  # noqa: BLE001 - boolean check must not crash
                state = "unknown"
            if state in {"in_game", "logout_panel"}:
                return True
            if state in {"play_now", "lobby", "disconnected", "login_choice"}:
                return False
            if self.clock() >= deadline:
                return False
            self.sleep(max(0.01, poll_s))

    def take_break(
        self,
        seconds: float,
        *,
        sleep: Callable[[float], bool],
        log: Callable[[str], None] | None = None,
        settle_ms: int = 1000,
        timeout_s: float = 20.0,
        poll_s: float = 0.25,
    ) -> bool:
        """Log out, pause for ``seconds``, then log back in.

        Returns True only when the break completes and the character is back
        in game.  If stopped during the break the character stays logged out
        and False is returned so the caller stops cleanly.
        """

        def say(message: str) -> None:
            if log is not None:
                log(message)

        if self.is_logged_in(timeout_s=0.0):
            say("break: logging out")
            try:
                result = self.logout(
                    settle_ms=settle_ms,
                    timeout_s=timeout_s,
                    poll_s=poll_s,
                )
            except Exception as exc:  # noqa: BLE001 - abort instead of idling online
                say(f"break: logout failed: {exc}")
                return False
            if result.final_state != "play_now":
                say(
                    f"break: logout did not reach logged-out screen "
                    f"({result.final_state})"
                )
                return False
            say(f"break: logged out ({result.summary()})")
        else:
            say("break: already logged out")
        if not sleep(max(0.0, float(seconds))):
            say("break: interrupted before login")
            return False
        say("break: logging back in")
        try:
            result = self.login(timeout_s=timeout_s, poll_s=poll_s)
        except Exception as exc:  # noqa: BLE001 - report and stop the bot
            if not self._not_stopped():
                say("break: login aborted by stop request")
            else:
                say(f"break: login failed: {exc}")
            return False
        if result.final_state not in {"in_game", "logout_panel"}:
            say(f"break: login did not reach in-game ({result.final_state})")
            return False
        say(f"break: logged in ({result.summary()})")
        return True

    def login(
        self,
        *,
        timeout_s: float = 20.0,
        poll_s: float = 0.25,
    ) -> LoginResult:
        """Drive Play Now -> Click Here To Play until the character is in game."""
        started = perf_counter()
        clicks: list[dict[str, Any]] = []
        steps: list[str] = []
        _, geometry, state, _ = self._observe()
        steps.append(f"initial:{state}")
        if state == "login_choice":
            raise LoginError(
                "RuneLite is at the legacy New User/Existing User login screen; "
                "authenticate via the Jagex Accounts panel or log in manually first."
            )
        if state == "logout_panel":
            self._click(geometry, "minimap_x", "close_logout_panel", clicks)
            _, _, state, _ = self._wait_for(
                {"in_game"}, timeout_s=timeout_s, poll_s=poll_s
            )
            steps.append("closed_logout_panel")
            return self._result("login", state, True, clicks, steps, started)
        if state == "in_game":
            return self._result("login", state, True, clicks, steps, started)
        if state == "disconnected":
            self._click(geometry, "disconnect_ok", "dismiss_disconnect", clicks)
            steps.append("clicked:dismiss_disconnect")
            _, geometry, state, _ = self._wait_for(
                {"play_now"}, timeout_s=timeout_s, poll_s=poll_s
            )
            steps.append("reached:play_now")
        if state == "play_now":
            self._click(geometry, "play_now", "play_now", clicks)
            steps.append("clicked:play_now")
            _, geometry, state, _ = self._wait_for(
                {"lobby"}, timeout_s=timeout_s, poll_s=poll_s
            )
            steps.append("reached:lobby")
        elif state == "connecting":
            _, geometry, state, _ = self._wait_for(
                {"lobby"}, timeout_s=timeout_s, poll_s=poll_s
            )
            steps.append("reached:lobby")
        elif state != "lobby":
            raise LoginError(f"Cannot start login from screen state {state!r}.")

        self._click(geometry, "lobby_play", "click_here_to_play", clicks)
        steps.append("clicked:click_here_to_play")
        _, _, state, _ = self._wait_for(
            {"in_game", "logout_panel"}, timeout_s=timeout_s, poll_s=poll_s
        )
        steps.append(f"reached:{state}")
        return self._result("login", state, False, clicks, steps, started)

    def logout(
        self,
        *,
        settle_ms: int = 5000,
        timeout_s: float = 20.0,
        poll_s: float = 0.25,
    ) -> LoginResult:
        """Log out through minimap X -> Click here to logout."""
        started = perf_counter()
        clicks: list[dict[str, Any]] = []
        steps: list[str] = []
        _, geometry, state, _ = self._observe()
        steps.append(f"initial:{state}")
        if state == "play_now":
            return self._result("logout", state, True, clicks, steps, started)
        if state == "in_game":
            wait_ms = max(0, int(settle_ms))
            if wait_ms:
                self.sleep(wait_ms / 1000.0)
                steps.append(f"settle_ms:{wait_ms}")
                _, geometry, state, _ = self._observe()
                steps.append(f"after_settle:{state}")
            if state == "in_game":
                clicked_panel = False
                last_error: LoginError | None = None
                for key, purpose in (
                    ("logout_door", "open_logout_panel"),
                    ("minimap_x", "open_logout_panel_x"),
                ):
                    if not self._not_stopped():
                        raise LoginError("login/logout aborted by stop request")
                    self._click(geometry, key, purpose, clicks)
                    steps.append(f"clicked:{purpose}")
                    try:
                        _, geometry, state, _ = self._wait_for(
                            {"logout_panel"},
                            timeout_s=min(timeout_s, 1.5),
                            poll_s=poll_s,
                        )
                        steps.append("reached:logout_panel")
                        clicked_panel = True
                        break
                    except LoginError as exc:
                        last_error = exc
                        if not self._not_stopped() or "stop request" in str(exc):
                            raise
                        _, geometry, state, _ = self._observe()
                        if state == "logout_panel":
                            steps.append("reached:logout_panel")
                            clicked_panel = True
                            break
                        if state != "in_game":
                            raise LoginError(
                                f"Cannot log out from screen state {state!r}."
                            ) from exc
                if not clicked_panel:
                    raise last_error or LoginError("Could not open logout panel.")
            elif state == "play_now":
                return self._result("logout", state, True, clicks, steps, started)
            elif state != "logout_panel":
                raise LoginError(f"Cannot log out from screen state {state!r}.")
        elif state != "logout_panel":
            raise LoginError(f"Cannot log out from screen state {state!r}.")

        self._click(geometry, "logout", "click_here_to_logout", clicks)
        steps.append("clicked:click_here_to_logout")
        _, _, state, _ = self._wait_for(
            {"play_now"}, timeout_s=timeout_s, poll_s=poll_s
        )
        steps.append("reached:play_now")
        return self._result("logout", state, False, clicks, steps, started)

    @staticmethod
    def _result(
        action: str,
        final_state: str,
        already_done: bool,
        clicks: list[dict[str, Any]],
        steps: list[str],
        started: float,
    ) -> LoginResult:
        return LoginResult(
            action=action,
            final_state=final_state,
            already_done=already_done,
            clicks=tuple(clicks),
            steps=tuple(steps),
            elapsed_ms=round((perf_counter() - started) * 1000, 1),
        )


def login_window(
    hwnd: int,
    *,
    background: bool = False,
    mouse: Any | None = None,
    feed: TargetFeed | Any | None = None,
    rng: random.Random | None = None,
    policy: AntibanPolicy | None = None,
    stop_event: Any | None = None,
    stop_fn: Callable[[], bool] | None = None,
    guard: Callable[[], bool] | None = None,
    timeout_s: float = 20.0,
    poll_s: float = 0.25,
    capture: Any | None = None,
    focus_fn: Callable[[int], bool] = win32.focus_window,
) -> LoginResult:
    """One-shot login helper using :class:`LoginHandler`."""
    with LoginHandler(
        hwnd,
        background=background,
        mouse=mouse,
        feed=feed,
        rng=rng,
        policy=policy,
        stop_event=stop_event,
        stop_fn=stop_fn,
        guard=guard,
        capture=capture,
        focus_fn=focus_fn,
    ) as handler:
        return handler.login(timeout_s=timeout_s, poll_s=poll_s)


def logout_window(
    hwnd: int,
    *,
    settle_ms: int = 5000,
    background: bool = False,
    mouse: Any | None = None,
    feed: TargetFeed | Any | None = None,
    rng: random.Random | None = None,
    policy: AntibanPolicy | None = None,
    stop_event: Any | None = None,
    stop_fn: Callable[[], bool] | None = None,
    guard: Callable[[], bool] | None = None,
    timeout_s: float = 20.0,
    poll_s: float = 0.25,
    capture: Any | None = None,
    focus_fn: Callable[[int], bool] = win32.focus_window,
) -> LoginResult:
    """One-shot logout helper using :class:`LoginHandler`."""
    with LoginHandler(
        hwnd,
        background=background,
        mouse=mouse,
        feed=feed,
        rng=rng,
        policy=policy,
        stop_event=stop_event,
        stop_fn=stop_fn,
        guard=guard,
        capture=capture,
        focus_fn=focus_fn,
    ) as handler:
        return handler.logout(settle_ms=settle_ms, timeout_s=timeout_s, poll_s=poll_s)


def is_logged_in(
    hwnd: int,
    *,
    background: bool = False,
    mouse: Any | None = None,
    feed: TargetFeed | Any | None = None,
    rng: random.Random | None = None,
    policy: AntibanPolicy | None = None,
    stop_event: Any | None = None,
    stop_fn: Callable[[], bool] | None = None,
    guard: Callable[[], bool] | None = None,
    timeout_s: float = 0.0,
    poll_s: float = 0.25,
    capture: Any | None = None,
    focus_fn: Callable[[int], bool] = win32.focus_window,
) -> bool:
    """One-shot boolean check: True when the character is in game."""
    with LoginHandler(
        hwnd,
        background=background,
        mouse=mouse,
        feed=feed,
        rng=rng,
        policy=policy,
        stop_event=stop_event,
        stop_fn=stop_fn,
        guard=guard,
        capture=capture,
        focus_fn=focus_fn,
    ) as handler:
        return handler.is_logged_in(timeout_s=timeout_s, poll_s=poll_s)


def logout_login_break(
    hwnd: int,
    seconds: float,
    *,
    sleep: Callable[[float], bool],
    log: Callable[[str], None] | None = None,
    settle_ms: int = 1000,
    timeout_s: float = 20.0,
    poll_s: float = 0.25,
    background: bool = False,
    mouse: Any | None = None,
    feed: TargetFeed | Any | None = None,
    rng: random.Random | None = None,
    policy: AntibanPolicy | None = None,
    stop_event: Any | None = None,
    stop_fn: Callable[[], bool] | None = None,
    guard: Callable[[], bool] | None = None,
    capture: Any | None = None,
    focus_fn: Callable[[int], bool] = win32.focus_window,
) -> bool:
    """Reusable long-break helper: logout -> interruptible sleep -> login.

    ``sleep(seconds)`` must return False when the run is stopped so a stopped
    bot does not log back in.  Returns True when the character is back in game.
    """
    with LoginHandler(
        hwnd,
        background=background,
        mouse=mouse,
        feed=feed,
        rng=rng,
        policy=policy,
        stop_event=stop_event,
        stop_fn=stop_fn,
        guard=guard,
        capture=capture,
        focus_fn=focus_fn,
    ) as handler:
        return handler.take_break(
            seconds,
            sleep=sleep,
            log=log,
            settle_ms=settle_ms,
            timeout_s=timeout_s,
            poll_s=poll_s,
        )


__all__ = [
    "AUTH_STATES",
    "CLICK_RATIOS",
    "REGIONS",
    "LoginError",
    "LoginHandler",
    "LoginResult",
    "auth_click_point",
    "detect_auth_state",
    "detect_canvas_width",
    "is_logged_in",
    "login_window",
    "logout_login_break",
    "logout_window",
    "screen_features",
]
