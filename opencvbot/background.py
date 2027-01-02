"""Background mouse input via posted window messages (no real cursor movement).

RuneLite renders the game in a heavyweight Java AWT canvas
(``SunAwtCanvas``).  Posting ``WM_MOUSEMOVE`` / ``WM_LBUTTONDOWN`` /
``WM_LBUTTONUP`` messages to that canvas drives hover text and clicks without
moving the operating-system cursor, so the physical mouse stays free for other
work and the game does not need to be the foreground window.

``BackgroundMouse`` exposes the same small interface as
:class:`opencvbot.antiban.HumanMouse` (``move_to``, ``hover``,
``click_current``, ``click``, ``drift``) and still moves along WindMouse paths
with human-ish timing - the waypoints are simply delivered as posted mouse
messages instead of ``SendInput``.

Experimental: this relies on RuneLite's AWT event handling and can be upset by
moving the real cursor over the game window.  It is not a lower-risk form of
automation; see the README.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import math
import random
import time

from opencvbot import win32
from opencvbot.antiban import Guard, human_path
from opencvbot.camera import tilt_start_fraction

WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_RBUTTONDOWN = 0x0204
WM_RBUTTONUP = 0x0205
WM_MBUTTONDOWN = 0x0207
WM_MBUTTONUP = 0x0208
WM_MOUSEWHEEL = 0x020A
MK_LBUTTON = 0x0001
MK_RBUTTON = 0x0002
MK_MBUTTON = 0x0010

#: Camera rotation per dragged pixel, measured live in RuneLite resizable mode:
#: a 120 px posted middle-button drag turned the view ~30 deg (same direction
#: as dragging right = turning right, like the RIGHT arrow key).
CAMERA_DRAG_DEG_PER_PX = 0.25

_BUTTONS = {
    "left": (WM_LBUTTONDOWN, WM_LBUTTONUP, MK_LBUTTON),
    "right": (WM_RBUTTONDOWN, WM_RBUTTONUP, MK_RBUTTON),
}

if win32.IS_WINDOWS:
    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
    _user32.PostMessageW.restype = wt.BOOL
    try:
        # 1 ms system timer so the sub-15 ms pacing of posted mouse events is
        # accurate instead of being quantised up to the 15.6 ms tick, which
        # made hover paths and camera drags arrive in jerky bursts.
        ctypes.WinDLL("winmm").timeBeginPeriod(1)
    except (OSError, AttributeError):
        pass


def _lparam(x: int, y: int) -> int:
    return ((int(y) & 0xFFFF) << 16) | (int(x) & 0xFFFF)


def _wait_until(deadline: float) -> None:
    """High-resolution wait until ``time.perf_counter() >= deadline``.

    ``time.sleep`` is only accurate to ~1-2 ms here; for the last ~2 ms spin
    briefly so posted events keep an even ~8 ms rhythm.
    """
    while True:
        remaining = deadline - time.perf_counter()
        if remaining <= 0.0:
            return
        if remaining > 0.0025:
            time.sleep(remaining - 0.0018)
        else:
            while time.perf_counter() < deadline:
                pass
            return


class BackgroundMouse:
    """Deliver mouse movement/clicks to the game canvas with ``PostMessage``.

    Coordinates passed to the methods are screen pixels, the same coordinate
    space as :class:`~opencvbot.antiban.HumanMouse` and the frame captures
    (plus the client origin).  Posted messages carry screen pixels: RuneLite's
    AWT canvas converts them to canvas coordinates itself (it subtracts the
    canvas origin).  Earlier versions pre-subtracted the canvas offset, which
    shifted every background hover/click ~540x270 px up-left.
    """

    def __init__(
        self,
        hwnd: int,
        guard: Guard | None = None,
        rng: random.Random | None = None,
        speed: float = 1.0,
        guard_interval: float = 0.05,
        on_move=None,
        on_move_complete=None,
    ) -> None:
        win32._require_windows()
        self.hwnd = int(hwnd)
        canvas = win32.find_game_canvas(self.hwnd)
        if canvas is None:
            raise RuntimeError("no SunAwtCanvas child found in the game window")
        self.canvas_hwnd, canvas_left, canvas_top, canvas_w, canvas_h = canvas
        #: Screen position of the canvas client origin; coordinates passed to
        #: this class are screen pixels (same as :class:`HumanMouse`).
        self.canvas_offset = (canvas_left, canvas_top)
        self.canvas_size = (canvas_w, canvas_h)
        self.guard: Guard = guard or (lambda: True)
        self.rng = rng or random.Random()
        self.speed = float(speed)
        self._guard_interval = max(0.0, float(guard_interval))
        self.on_move = on_move
        self.on_move_complete = on_move_complete
        self._pos = (
            self.canvas_offset[0] + self.canvas_size[0] // 2,
            self.canvas_offset[1] + self.canvas_size[1] // 2,
        )
        self._down = False

    def _notify_position(self, x: float, y: float) -> None:
        callback = getattr(self, "on_move", None)
        if callback is None:
            return
        try:
            callback(round(x), round(y))
        except Exception:  # noqa: BLE001, S110 - feedback must not break input
            pass

    def _notify_complete(self, distance: float, kind: str) -> None:
        callback = getattr(self, "on_move_complete", None)
        if callback is None:
            return
        try:
            callback(float(distance), str(kind))
        except Exception:  # noqa: BLE001, S110 - feedback must not break input
            pass

    # ------------------------------------------------------------------ helpers
    def refresh_geometry(self) -> bool:
        """Refresh the cached canvas HWND/origin/size from the live window.

        The game window can be moved, resized or switched between RuneLite's
        fixed and resizable layouts while a bot is running; keeping the canvas
        rectangle cached from construction would clamp posted mouse messages to
        the old screen position (hover verification then fails silently).
        """
        canvas_hwnd = getattr(self, "canvas_hwnd", 0)
        hwnd = getattr(self, "hwnd", 0)
        rect = None
        if canvas_hwnd:
            try:
                rect = win32.get_client_rect(int(canvas_hwnd))
            except Exception:  # noqa: BLE001 - window may have been recreated
                rect = None
        if rect is not None:
            left, top, width, height = rect
            if width > 0 and height > 0:
                self.canvas_offset = (int(left), int(top))
                self.canvas_size = (int(width), int(height))
                return True
        if hwnd:
            try:
                canvas = win32.find_game_canvas(int(hwnd))
            except Exception:  # noqa: BLE001 - optional live geometry
                canvas = None
            if canvas is not None:
                self.canvas_hwnd, left, top, width, height = canvas
                self.canvas_offset = (int(left), int(top))
                self.canvas_size = (int(width), int(height))
                return True
        return False

    def _post(self, message: int, wparam: int, x: int, y: int) -> bool:
        """Post a mouse message at screen pixel ``(x, y)``.

        RuneLite/AWT interprets the coordinates of posted mouse messages as
        desktop (screen) pixels and subtracts the canvas origin itself.  The
        old code pre-subtracted ``canvas_offset`` before posting, so every
        background hover / click landed ~``canvas_offset`` (about 540x270 px at
        1307x667) up and left of the intended point - which is why tooltips
        almost never matched the monster that was actually on screen.  Post
        the raw screen coordinates (clamped to the canvas rectangle) instead.
        The canvas rectangle is refreshed before every post so moving/resizing
        the client mid-run does not leave stale clamp bounds.
        """
        self.refresh_geometry()
        left, top = self.canvas_offset
        width, height = self.canvas_size
        sx = max(left, min(left + width - 1, x))
        sy = max(top, min(top + height - 1, y))
        # DPI-unaware windows on non-primary scaled monitors need their posted
        # lParam coordinates compensated for the monitor origin; on primary
        # monitors and non-DPI setups this offset is (0, 0).
        offset_x, offset_y = win32.post_message_offset(self.canvas_hwnd)
        posted_x, posted_y = sx + offset_x, sy + offset_y
        ok = bool(
            _user32.PostMessageW(
                self.canvas_hwnd, message, wparam, _lparam(posted_x, posted_y)
            )
        )
        if ok:
            self._pos = (x, y)
        return ok

    # ------------------------------------------------------------------ movement
    def move_to(
        self,
        x: int,
        y: int,
        *,
        speed: float | None = None,
        pause_chance: float = 0.12,
        kind: str = "move",
    ) -> bool:
        """Send a human trajectory to frame position ``(x, y)`` via posted moves.

        Waypoint pacing uses an absolute schedule (performance-counter deadline
        per human_path step) rather than per-step ``time.sleep`` so the posted
        events arrive evenly even at 8-12 ms spacing.
        """
        if not self.guard():
            return False
        start = self._pos
        distance = math.hypot(x - start[0], y - start[1])
        if distance < 1.5:
            return True
        effective_speed = self.speed if speed is None else float(speed)
        if distance > 350:
            effective_speed *= 1.12
        elif distance < 60:
            effective_speed *= 0.8
        pause_at: int | None = None
        pause_for = 0.0
        if distance > 140 and self.rng.random() < pause_chance:
            pause_at = self.rng.randint(2, 7)
            pause_for = self.rng.uniform(0.035, 0.14)
        last_guard = 0.0
        start_time = time.perf_counter()
        elapsed = 0.0
        for index, (px, py, sleep_for) in enumerate(
            human_path(start, (x, y), self.rng, speed=effective_speed)
        ):
            now = time.perf_counter()
            if not self._guard_interval or now - last_guard >= self._guard_interval:
                if not self.guard():
                    return False
                last_guard = now
            self._post(WM_MOUSEMOVE, 0, px, py)
            self._notify_position(px, py)
            elapsed += max(0.0, float(sleep_for))
            if pause_at is not None and index == pause_at and pause_for > 0:
                elapsed += pause_for
            _wait_until(start_time + elapsed)
        self._post(WM_MOUSEMOVE, 0, x, y)
        self._notify_position(x, y)
        self._notify_complete(distance, kind)
        return True

    def hover(self, x: int, y: int, *, speed: float | None = None) -> bool:
        return self.move_to(x, y, speed=speed, pause_chance=0.0, kind="move")

    def wheel(self, x: int, y: int, delta: int, *, speed: float | None = None) -> bool:
        """Move onto ``(x, y)`` and post a mouse-wheel notch."""
        if not self.guard():
            return False
        if not self.move_to(x, y, speed=speed, pause_chance=0.0):
            return False
        if not self.guard():
            return False
        wparam = (int(delta) & 0xFFFF) << 16
        ok = self._post(WM_MOUSEWHEEL, wparam, int(x), int(y))
        if ok:
            self._notify_position(x, y)
        return bool(ok)

    def drift(self, radius: int = 12) -> bool:
        if not self.guard():
            return False
        cx, cy = self._pos
        return self.move_to(
            cx + self.rng.randint(-radius, radius),
            cy + self.rng.randint(-radius, radius),
            speed=0.55,
            pause_chance=0.0,
            kind="drift",
        )

    def _cursor_on_canvas(self) -> bool:
        """True when the real cursor is actually over the game window.

        Uses the topmost-aware check: another app covering the RuneLite rect
        does not receive or mix real mouse events with the posted ones, so it
        must not block camera drags (that bug made rotations silently fail
        whenever the cursor sat over a covered RuneLite rectangle).
        """
        self.refresh_geometry()
        return bool(win32.is_cursor_in_window(self.canvas_hwnd))

    def _perform_middle_drag(
        self,
        dx: int,
        dy: int,
        *,
        arc: float = 0.0,
        start_frac: tuple[float, float] = (0.5, 0.5),
    ) -> bool:
        """Post an eased middle-button drag by ``(dx, dy)`` from the canvas.

        A button-less sync move is posted to the drag origin first: without it
        AWT keeps the previous drag endpoint as its last mouse position, so
        starting the next drag back at the centre adds a phantom jump delta
        (repeated turns then partially cancel or flip direction).
        """
        self.refresh_geometry()
        cx = self.canvas_offset[0] + round(self.canvas_size[0] * start_frac[0])
        cy = self.canvas_offset[1] + round(self.canvas_size[1] * start_frac[1])
        distance = max(abs(dx), abs(dy))
        duration = self.rng.uniform(0.16, 0.24) + distance * self.rng.uniform(
            0.0030, 0.0042
        )
        # Sample the eased path at ~120 Hz and pace by absolute deadlines:
        # the client renders at 50 Hz, so every rendered frame gets a small,
        # even step of the smoothstep curve instead of a few large jumps.
        steps = max(10, min(120, round(duration / 0.008)))
        if not self._post(WM_MOUSEMOVE, 0, cx, cy):
            return False
        self._notify_position(cx, cy)
        time.sleep(self.rng.uniform(0.02, 0.04))
        if not self.guard() or self._cursor_on_canvas():
            return False
        if not self._post(WM_MBUTTONDOWN, MK_MBUTTON, cx, cy):
            return False
        start = time.perf_counter()
        last_x, last_y = cx, cy
        aborted = False
        for step in range(1, steps + 1):
            t = step / steps
            pos = t * t * (3.0 - 2.0 * t)  # 0..1 smoothstep position
            wobble = math.sin(math.pi * t) * arc
            if dx:
                last_x = cx + round(dx * pos)
                last_y = cy + round(dy * pos + wobble)
            else:
                last_x = cx + round(dx * pos + wobble)
                last_y = cy + round(dy * pos)
            _wait_until(start + duration * t - 0.001)
            if not self.guard() or self._cursor_on_canvas():
                aborted = True
                break
            self._post(WM_MOUSEMOVE, MK_MBUTTON, last_x, last_y)
            self._notify_position(last_x, last_y)
        if aborted:
            self._post(WM_MBUTTONUP, 0, last_x, last_y)
            return False
        _wait_until(start + duration + self.rng.uniform(0.015, 0.04))
        self._post(WM_MBUTTONUP, 0, cx + dx, cy + dy)
        self._notify_position(cx + dx, cy + dy)
        return True

    def rotate_camera(
        self,
        direction: int,
        degrees: float,
        *,
        deg_per_px: float = CAMERA_DRAG_DEG_PER_PX,
    ) -> bool:
        """Rotate the camera by posting a horizontal middle-button drag.

        Works without focus (background mode), unlike arrow keys which the
        game ignores for unfocused windows.  ``direction`` +1 turns right
        (same way as the RIGHT arrow key), -1 left; a positive horizontal drag
        turns right in the live client (~0.25 deg per pixel).
        """
        if not self.guard() or self._cursor_on_canvas():
            return False
        if direction == 0 or degrees <= 0 or deg_per_px <= 0:
            return True
        dx = round(direction * float(degrees) / float(deg_per_px))
        if dx == 0:
            return True
        return self._perform_middle_drag(dx, 0, arc=self.rng.uniform(-2.5, 2.5))

    def tilt_camera(self, direction: int = 1, pixels: float = 110.0) -> bool:
        """Tilt the camera by posting a vertical middle-button drag.

        ``direction`` +1 drags down (raises the pitch toward a top-down view,
        clamping at the game's max pitch), -1 drags up (lower, more horizon).
        No horizontal wobble is added so the yaw stays unchanged.
        """
        if not self.guard() or self._cursor_on_canvas():
            return False
        if direction == 0 or pixels <= 0:
            return True
        dy = round(float(direction) * float(pixels))
        if dy == 0:
            return True
        # Start high for a downward drag and low for an upward drag so long
        # tilts stay inside the canvas instead of clamping at its edge; the
        # interior grab point is jittered like a real hand.
        start_frac = tilt_start_fraction(self.rng, dy)
        return self._perform_middle_drag(0, dy, arc=0.0, start_frac=start_frac)

    # ------------------------------------------------------------------ clicking
    def click_current(
        self,
        button: str = "left",
        dwell: tuple[float, float] = (0.05, 0.14),
        hold: tuple[float, float] | None = None,
    ) -> bool:
        """Post a button down/up pair at the current virtual position."""
        if not self.guard():
            return False
        _wait_until(time.perf_counter() + self.rng.uniform(*dwell))
        if not self.guard():
            return False
        down, up, flag = _BUTTONS[button]
        x, y = self._pos
        self._post(WM_MOUSEMOVE, 0, x, y)
        self._post(down, flag, x, y)
        _wait_until(
            time.perf_counter()
            + self.rng.uniform(*(hold if hold is not None else (0.045, 0.105)))
        )
        self._post(up, 0, x, y)
        return True

    def click_fast(
        self,
        x: int,
        y: int,
        *,
        button: str = "left",
        hold: tuple[float, float] = (0.03, 0.06),
    ) -> bool:
        """Post a near-instant click at screen ``(x, y)``.

        Used to pick an entry from the OSRS context menu: the menu is closed
        by the client soon after the right button is released, so a human
        trajectory from the item to the menu row is too slow.
        """
        if not self.guard():
            return False
        down, up, flag = _BUTTONS[button]
        start = self._pos
        self._post(WM_MOUSEMOVE, 0, x, y)
        self._notify_position(x, y)
        self._notify_complete(math.hypot(x - start[0], y - start[1]), "move")
        self._post(down, flag, x, y)
        _wait_until(time.perf_counter() + self.rng.uniform(*hold))
        self._post(up, 0, x, y)
        return True

    def click(
        self,
        x: int,
        y: int,
        *,
        button: str = "left",
        speed: float | None = None,
        drift: bool = True,
    ) -> bool:
        if not self.move_to(x, y, speed=speed):
            return False
        if not self.guard():
            return False
        _wait_until(time.perf_counter() + self.rng.uniform(0.035, 0.11))
        if not self.click_current(button, dwell=(0.0, 0.0)):
            return False
        if drift and self.rng.random() < 0.4 and self.guard():
            _wait_until(time.perf_counter() + self.rng.uniform(0.05, 0.15))
            cx, cy = self._pos
            nx = cx + self.rng.randint(-6, 6)
            ny = cy + self.rng.randint(-4, 4)
            self._post(WM_MOUSEMOVE, 0, nx, ny)
            self._notify_position(nx, ny)
            self._notify_complete(math.hypot(nx - cx, ny - cy), "drift")
        return True
