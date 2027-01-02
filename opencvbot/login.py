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

import numpy as np

from opencvbot import win32
from opencvbot.antiban import AntibanPolicy, HumanMouse
from opencvbot.background import BackgroundMouse
from opencvbot.layout import is_fixed_classic_canvas, is_fixed_classic_snapshot
from opencvbot.plugin_feed import FeedSnapshot, TargetFeed
from opencvbot.session import (
    AUTH_STATES,
    CLICK_RATIOS,
    REGIONS,
    analyze_window_frame,
    auth_click_point,
    detect_auth_state,
    detect_canvas_width,
    screen_features,
)
from opencvbot.session import canvas_geometry as shared_canvas_geometry
from opencvbot.session import canvas_view as shared_canvas_view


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
        on_move: Callable[[int, int], None] | None = None,
        on_move_complete: Callable[[float, str], None] | None = None,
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
        self.on_move = on_move
        self.on_move_complete = on_move_complete
        if guard is None:
            if self.background:
                guard = self._not_stopped
            else:
                guard = lambda: self._not_stopped() and win32.is_foreground(self.hwnd)
        self.guard = guard
        self.mouse = mouse
        if self.mouse is None:
            if self.background:
                inner_mouse: Any = BackgroundMouse(
                    self.hwnd,
                    guard=self.guard,
                    rng=self.rng,
                    speed=1.0,
                    on_move=on_move,
                    on_move_complete=on_move_complete,
                )
            else:
                inner_mouse = HumanMouse(
                    guard=self.guard,
                    rng=self.rng,
                    speed=1.0,
                    policy=self.policy,
                    on_move=on_move,
                    on_move_complete=on_move_complete,
                )
            # Clicks are computed in logical feed/canvas screen coordinates;
            # map them to physical pixels for the real input backend.
            from opencvbot.viewport import CanvasTransform, ScaledMouse

            self.mouse = ScaledMouse(inner_mouse, CanvasTransform(self.hwnd, self.feed))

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
        """Crop a captured client frame to the game canvas for UI classification."""
        return shared_canvas_view(frame, geometry, self.hwnd)

    def _observe(
        self,
    ) -> tuple[np.ndarray, tuple[int, int, int, int], str, FeedSnapshot | None]:
        frame = self._ensure_capture().grab()
        snapshot = self._read_feed()
        geometry, state = analyze_window_frame(frame, self.hwnd, snapshot)
        return frame, geometry, state.effective_state, snapshot

    def _canvas_geometry(
        self, frame: np.ndarray, snapshot: FeedSnapshot | None
    ) -> tuple[int, int, int, int]:
        """Return ``(origin_x, origin_y, width, height)`` for the game canvas."""
        return shared_canvas_geometry(self.hwnd, frame, snapshot)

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
        self._click_desktop_point(dx, dy, purpose, clicks, client=(ix, iy))

    def _click_desktop_point(
        self,
        dx: int,
        dy: int,
        purpose: str,
        clicks: list[dict[str, Any]],
        *,
        client: tuple[int, int] | None = None,
    ) -> None:
        clicked = False
        for _attempt in range(2):
            if not self._not_stopped():
                raise LoginError("login/logout aborted by stop request")
            if not self.background:
                self.focus_fn(self.hwnd)
            if not self.guard():
                continue
            if self.mouse.click(int(dx), int(dy)):
                clicked = True
                break
            if not self._not_stopped():
                raise LoginError("login/logout aborted by stop request")
        if not clicked:
            raise LoginError(
                f"Could not click {purpose!r} at ({dx},{dy}); input was aborted or refused."
            )
        record: dict[str, Any] = {
            "purpose": purpose,
            "desktop": {"x": int(dx), "y": int(dy)},
        }
        if client is not None:
            record["client"] = {"x": int(client[0]), "y": int(client[1])}
        clicks.append(record)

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
        visual frame through shared session-state resolution.
        """
        deadline = self.clock() + max(0.0, float(timeout_s))
        while True:
            if not self._not_stopped():
                return False
            try:
                _, _, state, _ = self._observe()
            except Exception:  # noqa: BLE001 - boolean check must not crash
                state = "unknown"
            if state in {"in_game", "logout_panel", "logout_panel_locked"}:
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
        if result.final_state not in {
            "in_game",
            "logout_panel",
            "logout_panel_locked",
        }:
            say(f"break: login did not reach in-game ({result.final_state})")
            return False
        say(f"break: logged in ({result.summary()})")
        return True

    def world_hop(
        self,
        *,
        timeout_s: float = 25.0,
        poll_s: float = 0.25,
        log: Callable[[str], None] | None = None,
    ) -> int:
        """Hop to a different safe world using the in-game world switcher.

        Requires the updated Target Lens feed's read-only ``world_ui`` widget
        coordinates (restart RuneLite after rebuilding the plugin jar).  Returns
        the new world id once the feed reports it; raises ``LoginError`` if the
        panel, a different safe world row, or the hop itself cannot be reached.
        """

        def say(message: str) -> None:
            if log is not None:
                log(message)

        clicks: list[dict[str, Any]] = []
        steps: list[str] = []
        if not self._not_stopped():
            raise LoginError("world hop aborted by stop request")
        _, geometry, state, snapshot = self._observe()
        steps.append(f"initial:{state}")
        if state == "play_now":
            raise LoginError("Cannot hop worlds while logged out.")
        if state not in {"in_game", "logout_panel", "logout_panel_locked"}:
            raise LoginError(f"Cannot hop worlds from screen state {state!r}.")
        frame = None
        for _attempt in range(20):
            if not self._not_stopped():
                raise LoginError("world hop aborted by stop request")
            snapshot = self._read_feed()
            if snapshot is not None and snapshot.world > 0:
                break
            self.sleep(max(0.01, poll_s))
        current_world = int(getattr(snapshot, "world", 0) or 0) if snapshot else 0
        if current_world <= 0:
            raise LoginError(
                "Target Lens feed has no current world id - restart RuneLite to "
                "load the updated Target Lens jar."
            )

        def _ui(snap: Any) -> Any:
            return getattr(snap, "world_ui", None) if snap is not None else None

        def _world_viewport(fresh: Any, ui: Any) -> tuple[int, int, int, int]:
            canvas_w = int(getattr(fresh, "canvas_w", 0) or 0)
            canvas_h = int(getattr(fresh, "canvas_h", 0) or 0)
            viewport = getattr(ui, "viewport", None) if ui is not None else None
            if viewport is not None and viewport[2] > 0 and viewport[3] > 0:
                vx, vy, vw, vh = (int(v) for v in viewport)
            else:
                vx, vy, vw, vh = 0, 0, canvas_w, canvas_h
            if canvas_w > 0 and canvas_h > 0:
                left = max(0, vx)
                top = max(0, vy)
                right = min(canvas_w, vx + vw)
                bottom = min(canvas_h, vy + vh)
                if right > left and bottom > top:
                    return left, top, right - left, bottom - top
                return 0, 0, canvas_w, canvas_h
            return vx, vy, vw, vh

        def _visible_candidate(
            fresh: Any,
        ) -> tuple[Any | None, Any | None]:
            ui = _ui(fresh)
            rows = list(getattr(ui, "rows", ()) or ()) if ui is not None else []
            if not rows:
                return None, fresh
            candidates = [
                int(value) for value in (getattr(fresh, "world_candidates", ()) or ())
            ]
            if not candidates:
                raise LoginError(
                    "Target Lens world list is not ready yet (no safe world "
                    "candidates) - try again shortly."
                )
            vx, vy, vw, vh = _world_viewport(fresh, ui)
            visible: dict[int, Any] = {}
            for row in rows:
                if not bool(getattr(row, "safe", True)):
                    continue
                world_id = int(row.world_id)
                if world_id == current_world:
                    continue
                rx, ry, rw, rh = (int(v) for v in row.bounds)
                cx = rx + rw / 2.0
                cy = ry + rh / 2.0
                if vx <= cx <= vx + vw and vy <= cy <= vy + vh:
                    visible[world_id] = row
            for candidate in candidates:
                row = visible.get(candidate)
                if row is not None:
                    return row, fresh
            return None, fresh

        # The widget bounds are exported in logical game-canvas coordinates.
        fresh = self._read_feed()
        ui = _ui(fresh)
        rows_open = bool(ui is not None and ui.rows)
        if not rows_open:
            if state == "in_game":
                origin_x, origin_y, canvas_w, canvas_h = geometry
                ix, iy = auth_click_point("logout_door", canvas_w, canvas_h)
                self._click_desktop_point(
                    origin_x + ix,
                    origin_y + iy,
                    "open_logout_panel",
                    clicks,
                    client=(ix, iy),
                )
                steps.append("clicked:open_logout_panel")
            ui_deadline = self.clock() + min(max(timeout_s, 5.0), 6.0)
            while True:
                if not self._not_stopped():
                    raise LoginError("world hop aborted by stop request")
                fresh = self._read_feed()
                ui = _ui(fresh)
                if ui is not None and (ui.rows or ui.switcher):
                    break
                if self.clock() >= ui_deadline:
                    raise LoginError(
                        "Target Lens feed has no world-switcher widget coordinates - "
                        "restart RuneLite to load the updated Target Lens jar."
                    )
                self.sleep(max(0.01, min(poll_s, 0.1)))

        ui = _ui(fresh)
        if ui is not None and not ui.rows and ui.switcher is not None:
            if not self._not_stopped():
                raise LoginError("world hop aborted by stop request")
            _, geometry, _, snapshot = self._observe()
            fresh_ui = _ui(self._read_feed()) or ui
            switcher = getattr(fresh_ui, "switcher", None) or ui.switcher
            sx, sy = self._widget_center_screen(switcher, geometry, snapshot)
            self._click_desktop_point(sx, sy, "open_world_switcher", clicks)
            steps.append(f"clicked:open_world_switcher:world={current_world}")
        elif ui is not None and ui.rows:
            steps.append("world_switcher:already_open")

        rows_deadline = self.clock() + min(max(timeout_s, 6.0), 8.0)
        while True:
            if not self._not_stopped():
                raise LoginError("world hop aborted by stop request")
            fresh = self._read_feed()
            fresh_ui = _ui(fresh)
            rows = list(getattr(fresh_ui, "rows", ()) or ()) if fresh_ui else []
            if rows:
                break
            if self.clock() >= rows_deadline:
                raise LoginError(
                    "World switcher list did not appear - no world rows exported."
                )
            self.sleep(max(0.01, min(poll_s, 0.1)))

        chosen_row = None
        chosen_snapshot: FeedSnapshot | None = None
        chosen_row, chosen_snapshot = _visible_candidate(fresh)
        scroll_deadline = self.clock() + max(12.0, min(timeout_s, 20.0))
        while chosen_row is None:
            if not self._not_stopped():
                raise LoginError("world hop aborted by stop request")
            fresh = self._read_feed()
            fresh_ui = _ui(fresh)
            if fresh is None or fresh_ui is None:
                if self.clock() >= scroll_deadline:
                    raise LoginError(
                        "World switcher list disappeared while choosing a world."
                    )
                self.sleep(max(0.01, min(poll_s, 0.08)))
                continue
            chosen_row, chosen_snapshot = _visible_candidate(fresh)
            if chosen_row is not None:
                break
            if self.clock() >= scroll_deadline:
                raise LoginError(
                    "World switcher list has no reachable safe free-to-play "
                    "world row (members-only, Total Level and wilderness worlds "
                    "are excluded)."
                )
            rows = list(getattr(fresh_ui, "rows", ()) or ())
            candidates = [
                int(value) for value in (getattr(fresh, "world_candidates", ()) or ())
            ]
            safe_by_id = {
                int(row.world_id): row
                for row in rows
                if bool(getattr(row, "safe", True))
                and int(row.world_id) != current_world
            }
            target_row = None
            for candidate in candidates:
                if candidate in safe_by_id:
                    target_row = safe_by_id[candidate]
                    break
            if target_row is None:
                self.sleep(max(0.01, min(poll_s, 0.08)))
                continue
            vx, vy, vw, vh = _world_viewport(fresh, fresh_ui)
            if vw <= 0 or vh <= 0:
                self.sleep(max(0.01, min(poll_s, 0.08)))
                continue
            _rx, ry, _rw, rh = (int(v) for v in target_row.bounds)
            target_y = ry + rh / 2.0
            viewport_top = float(vy)
            viewport_bottom = float(vy + vh)
            if viewport_bottom - 2 <= target_y <= viewport_bottom + 2:
                # Borderline row; scroll one notch toward center.
                direction = -1
            elif target_y > viewport_bottom:
                direction = -1
            elif target_y < viewport_top:
                direction = 1
            else:
                # Row is inside the viewport but was not accepted (e.g. feed
                # just refreshed); retry the visible scan shortly.
                self.sleep(max(0.01, min(poll_s, 0.08)))
                continue
            wheel_fn = getattr(self.mouse, "wheel", None)
            if not callable(wheel_fn):
                raise LoginError(
                    "Current mouse backend cannot scroll the world switcher list."
                )
            origin_x = (
                int(fresh.canvas_screen[0])
                if fresh.canvas_screen is not None
                else int(geometry[0])
            )
            origin_y = (
                int(fresh.canvas_screen[1])
                if fresh.canvas_screen is not None
                else int(geometry[1])
            )
            center_x = round(origin_x + vx + vw / 2.0)
            center_y = round(origin_y + vy + vh / 2.0)
            distance = abs(target_y - (vy + vh / 2.0))
            notches = 3 if distance > 160 else 1
            if (
                not wheel_fn(center_x, center_y, direction * 120 * notches)
                and not self._not_stopped()
            ):
                raise LoginError("world hop aborted by stop request")
            self.sleep(max(0.02, min(poll_s, 0.08)))

        if chosen_snapshot is None:
            raise LoginError("World switcher snapshot vanished before clicking.")
        rows_geometry = self._canvas_geometry(
            self._ensure_capture().grab(), chosen_snapshot
        )
        target_world = int(chosen_row.world_id)
        rx, ry = self._widget_center_screen(
            chosen_row.bounds, rows_geometry, chosen_snapshot
        )
        self._click_desktop_point(rx, ry, f"hop_to_world_{target_world}", clicks)
        steps.append(f"clicked:hop_to_world_{target_world}")
        say(f"world hop: clicking world {target_world} from world {current_world}")

        hop_deadline = self.clock() + max(10.0, timeout_s)
        last_confirm_at = -999.0
        while True:
            if not self._not_stopped():
                raise LoginError("world hop aborted by stop request")
            fresh = self._read_feed()
            if fresh is not None:
                fresh_world = int(getattr(fresh, "world", 0) or 0)
                if fresh_world and fresh_world != current_world:
                    if not fresh.logged_in:
                        # Switching worlds briefly enters HOPPING/LOADING; wait
                        # for the new world's in-game feed before resuming.
                        if self.clock() >= hop_deadline:
                            raise LoginError(
                                f"World hop reached world {fresh_world} but did not "
                                "return to the game in time."
                            )
                        self.sleep(max(0.01, poll_s))
                        continue
                    say(f"world hop: now on world {fresh_world}")
                    return fresh_world
            if self.clock() - last_confirm_at >= 0.6:
                try:
                    frame = self._ensure_capture().grab()
                except Exception:  # noqa: BLE001 - normal transition frame
                    frame = None
                if frame is not None:
                    confirm_point = self._find_world_switch_confirm(frame, fresh)
                    if confirm_point is not None:
                        self._click_desktop_point(
                            confirm_point[0],
                            confirm_point[1],
                            "confirm_switch_world",
                            clicks,
                        )
                        steps.append("clicked:confirm_switch_world")
                        say("world hop: confirming Switch world")
                        last_confirm_at = self.clock()
                        self.sleep(max(0.05, min(poll_s, 0.15)))
                        continue
            if self.clock() >= hop_deadline:
                raise LoginError(
                    f"World hop to {target_world} did not complete in time."
                )
            self.sleep(max(0.01, min(poll_s, 0.15)))

    def _find_world_switch_confirm(
        self, frame: Any, snapshot: FeedSnapshot | None
    ) -> tuple[int, int] | None:
        """Locate the blue ``Switch world`` option in the confirmation chatbox."""
        try:
            geometry = self._canvas_geometry(frame, snapshot)
            view = self._canvas_view(frame, geometry)
            if view is None or view.ndim != 3 or view.shape[0] < 80:
                return None
            height, width = int(view.shape[0]), int(view.shape[1])
            y0 = int(height * 0.55)
            x1 = int(width * 0.78)
            region = view[y0:height, 0:x1]
            if region.size == 0:
                return None
            b = region[:, :, 0].astype(np.int16)
            g = region[:, :, 1].astype(np.int16)
            r = region[:, :, 2].astype(np.int16)
            blue = (b >= 170) & (g <= 90) & (r <= 90)
            red = (r >= 110) & (g <= 80) & (b <= 80)
            row_counts = blue.sum(axis=1)
            bands: list[tuple[int, int]] = []
            start: int | None = None
            last = -10
            for index, count in enumerate(row_counts):
                if int(count) > 2:
                    if start is None:
                        start = index
                    last = index
                elif start is not None and index - last > 2:
                    bands.append((start, last))
                    start = None
            if start is not None:
                bands.append((start, last))
            for band_top, band_bottom in bands:
                band_h = band_bottom - band_top + 1
                if band_h > 24:
                    continue
                sub = blue[band_top : band_bottom + 1]
                xs = np.where(sub.any(axis=0))[0]
                if len(xs) == 0:
                    continue
                x_min, x_max = int(xs.min()), int(xs.max())
                if x_max - x_min + 1 < 28:
                    continue
                red_top = max(0, band_top - 3)
                red_bottom = min(region.shape[0], band_bottom + 4)
                red_sub = red[red_top:red_bottom]
                if int(red_sub.sum()) < 8:
                    continue
                cx = (x_min + x_max) / 2.0
                cy = float((band_top + band_bottom) / 2.0)
                origin_x, origin_y, canvas_w, canvas_h = geometry
                logical_x = int(origin_x) + round(cx * float(canvas_w) / width)
                logical_y = int(origin_y) + round((y0 + cy) * float(canvas_h) / height)
                return logical_x, logical_y
            return None
        except Exception:  # noqa: BLE001 - confirmation detection is best effort
            return None

    @staticmethod
    def _widget_center_screen(
        bounds: tuple[int, int, int, int],
        geometry: tuple[int, int, int, int],
        snapshot: FeedSnapshot | None,
    ) -> tuple[int, int]:
        x, y, width, height = (int(value) for value in bounds)
        if snapshot is not None and snapshot.canvas_screen is not None:
            origin_x, origin_y = (
                int(snapshot.canvas_screen[0]),
                int(snapshot.canvas_screen[1]),
            )
        else:
            origin_x, origin_y = int(geometry[0]), int(geometry[1])
        return (
            round(origin_x + x + width / 2.0),
            round(origin_y + y + height / 2.0),
        )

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
        if state in {"logout_panel", "logout_panel_locked"}:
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
        enable_timeout_s: float | None = None,
    ) -> LoginResult:
        """Log out through the logout panel -> Click here to logout.

        A combat-locked logout panel (red disabled button text) is still a
        logout panel.  Poll it until the button becomes enabled before clicking
        it; do not treat the disabled panel as in-game or re-click the door tab.
        """
        started = perf_counter()
        clicks: list[dict[str, Any]] = []
        steps: list[str] = []
        _, geometry, state, snapshot = self._observe()
        steps.append(f"initial:{state}")
        if state == "play_now":
            return self._result("logout", state, True, clicks, steps, started)
        if state == "in_game":
            wait_ms = max(0, int(settle_ms))
            if wait_ms:
                self.sleep(wait_ms / 1000.0)
                steps.append(f"settle_ms:{wait_ms}")
                _, geometry, state, snapshot = self._observe()
                steps.append(f"after_settle:{state}")
            if state == "in_game":
                clicked_panel = False
                last_error: LoginError | None = None
                fixed_classic = is_fixed_classic_snapshot(snapshot) or (
                    is_fixed_classic_canvas(geometry[2], geometry[3])
                )
                keys = [("logout_door", "open_logout_panel")]
                if not fixed_classic:
                    keys.append(("minimap_x", "open_logout_panel_x"))
                for key, purpose in keys:
                    if not self._not_stopped():
                        raise LoginError("login/logout aborted by stop request")
                    self._click(geometry, key, purpose, clicks)
                    steps.append(f"clicked:{purpose}")
                    try:
                        _, geometry, state, _ = self._wait_for(
                            {"logout_panel", "logout_panel_locked"},
                            timeout_s=min(timeout_s, 3.0),
                            poll_s=poll_s,
                        )
                        steps.append(f"reached:{state}")
                        clicked_panel = True
                        break
                    except LoginError as exc:
                        last_error = exc
                        if not self._not_stopped() or "stop request" in str(exc):
                            raise
                        _, geometry, state, _ = self._observe()
                        if state in {"logout_panel", "logout_panel_locked"}:
                            steps.append(f"reached:{state}")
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
            elif state not in {"logout_panel", "logout_panel_locked"}:
                raise LoginError(f"Cannot log out from screen state {state!r}.")
        elif state not in {"logout_panel", "logout_panel_locked"}:
            raise LoginError(f"Cannot log out from screen state {state!r}.")

        if state == "logout_panel_locked":
            if enable_timeout_s is None:
                enable_timeout_s = max(2.0, min(float(timeout_s), 12.0))
            _, geometry, state, _ = self._wait_for(
                {"logout_panel"},
                timeout_s=max(0.0, float(enable_timeout_s)),
                poll_s=poll_s,
            )
            steps.append("logout_panel_enabled")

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
    on_move: Callable[[int, int], None] | None = None,
    on_move_complete: Callable[[float, str], None] | None = None,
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
        on_move=on_move,
        on_move_complete=on_move_complete,
    ) as handler:
        return handler.take_break(
            seconds,
            sleep=sleep,
            log=log,
            settle_ms=settle_ms,
            timeout_s=timeout_s,
            poll_s=poll_s,
        )


def world_hop_window(
    hwnd: int,
    *,
    timeout_s: float = 25.0,
    poll_s: float = 0.25,
    log: Callable[[str], None] | None = None,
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
    on_move: Callable[[int, int], None] | None = None,
    on_move_complete: Callable[[float, str], None] | None = None,
) -> int:
    """One-shot world-switch helper using :class:`LoginHandler`."""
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
        on_move=on_move,
        on_move_complete=on_move_complete,
    ) as handler:
        try:
            return handler.world_hop(timeout_s=timeout_s, poll_s=poll_s, log=log)
        except Exception:
            # Best-effort: do not leave the logout panel open if the hop
            # failed after opening it (e.g. outdated plugin feed metadata).
            try:
                if handler._not_stopped():
                    _, _, state, _ = handler._observe()
                    if state in {"logout_panel", "logout_panel_locked"}:
                        handler.login(timeout_s=2.0, poll_s=0.1)
            except Exception:  # noqa: BLE001, S110 - preserve original error
                pass
            raise


def logout_after_death(
    hwnd: int,
    *,
    background: bool = False,
    feed: TargetFeed | Any | None = None,
    rng: random.Random | None = None,
    policy: AntibanPolicy | None = None,
    log: Callable[[str], None] | None = None,
    timeout_s: float = 6.0,
    attempts: int = 4,
    on_move: Callable[[int, int], None] | None = None,
    on_move_complete: Callable[[float, str], None] | None = None,
) -> bool:
    """Best-effort logout used by the death failsafe.

    Deliberately ignores the session stop event so a user Stop / F12 racing
    the death cannot leave the character logged in.  Retries briefly because
    the logout interface may be blocked during the death/respawn transition.
    """
    say = log if log is not None else (lambda _message: None)
    total_attempts = max(1, int(attempts))
    for attempt in range(total_attempts):
        try:
            with LoginHandler(
                hwnd,
                background=background,
                feed=feed,
                rng=rng,
                policy=policy,
                on_move=on_move,
                on_move_complete=on_move_complete,
            ) as handler:
                result = handler.logout(settle_ms=250, timeout_s=timeout_s, poll_s=0.2)
            if result.final_state == "play_now":
                say(f"death: logged out ({result.summary()})")
                return True
            say(
                f"death: logout attempt {attempt + 1}/{total_attempts} "
                f"ended in {result.final_state!r}"
            )
        except Exception as exc:  # noqa: BLE001 - always report and retry
            say(f"death: logout attempt {attempt + 1}/{total_attempts} failed: {exc}")
        if attempt + 1 < total_attempts:
            time.sleep(0.8)
    return False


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
    "logout_after_death",
    "logout_login_break",
    "logout_window",
    "screen_features",
    "world_hop_window",
]
