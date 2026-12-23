"""Mouse input subsystem: primitives, safety gates, logging and experimental Win32 posting.

Controller primitives always take **physical desktop coordinates**. ``WindowInput`` converts
desktop coordinates to client coordinates before posting messages to the target window.

Safety model
------------
* ``InputManager`` defaults to dry-run. Actions only reach an OS backend when
  ``dry_run=False`` and ``armed=True``.
* Every operation releases held buttons on failure (``release_all``).
* ``perform`` never touches an unrelated window: the API layer validates window identity
  and, for foreground desktop input, checks that the target is the foreground window.
* A bounded in-memory log records every attempted/planned operation.
"""
from __future__ import annotations

import contextlib
import ctypes
import sys
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

BUTTONS = ("left", "right", "middle")


class InputError(RuntimeError):
    """Raised when an input operation cannot be performed safely."""


def foreground_window() -> int:
    if sys.platform != "win32":
        return 0
    return int(ctypes.windll.user32.GetForegroundWindow())


def _pyautogui():
    try:
        import pyautogui
    except Exception as exc:  # pragma: no cover - depends on environment
        raise InputError(f"PyAutoGUI is unavailable: {type(exc).__name__}") from exc
    pyautogui.FAILSAFE = True
    pyautogui.PAUSE = 0.02
    return pyautogui


class DesktopInput:
    """Foreground desktop input using PyAutoGUI."""

    backend = "desktop"

    def __init__(self) -> None:
        self._held: set[str] = set()
        self._gui = None

    def _g(self):
        if self._gui is None:
            self._gui = _pyautogui()
        return self._gui

    def position(self) -> tuple[float, float]:
        p = self._g().position()
        return float(p.x), float(p.y)

    def move(self, x: float, y: float, duration: float = 0.0) -> None:
        self._g().moveTo(round(x), round(y), duration=max(0.0, duration))

    def move_relative(self, dx: float, dy: float, duration: float = 0.0) -> None:
        self._g().moveRel(round(dx), round(dy), duration=max(0.0, duration))

    def hover(self, x: float, y: float, duration_ms: float = 200) -> None:
        self.move(x, y)
        time.sleep(max(0.0, duration_ms) / 1000.0)

    def click(self, button: str = "left") -> None:
        self._check_button(button)
        self._g().click(button=button)

    def double_click(self, button: str = "left") -> None:
        self._check_button(button)
        self._g().doubleClick(button=button)

    def button_down(self, button: str = "left") -> None:
        self._check_button(button)
        self._g().mouseDown(button=button)
        self._held.add(button)

    def button_up(self, button: str = "left") -> None:
        self._check_button(button)
        try:
            self._g().mouseUp(button=button)
        finally:
            self._held.discard(button)

    def scroll(self, amount: int, horizontal: bool = False) -> None:
        gui = self._g()
        if horizontal:
            gui.hscroll(int(amount))
        else:
            gui.scroll(int(amount))

    def drag(self, button: str, x: float, y: float, duration: float = 0.3) -> None:
        self._check_button(button)
        gui = self._g()
        gui.mouseDown(button=button)
        self._held.add(button)
        try:
            gui.moveTo(round(x), round(y), duration=max(0.0, duration))
        finally:
            self.button_up(button)

    def release_all(self) -> None:
        for button in list(self._held):
            with contextlib.suppress(Exception):
                self._g().mouseUp(button=button)
            self._held.discard(button)

    @staticmethod
    def _check_button(button: str) -> None:
        if button not in BUTTONS:
            raise InputError(f"Unsupported mouse button: {button}")


class WindowInput:
    """Experimental window-targeted input via PostMessageW (client-coordinate messages).

    Messages are posted, not sent, and do not require the window to be foreground.
    WM_MOUSEMOVE / button messages carry client coordinates in lParam;
    WM_MOUSEWHEEL / WM_MOUSEHWHEEL carry screen coordinates in lParam.
    """

    backend = "window"

    def __init__(self, hwnd: int) -> None:
        if sys.platform != "win32":
            raise InputError("Window-targeted input is only available on Windows.")
        self.hwnd = int(hwnd)
        self._user32 = ctypes.windll.user32
        self._held: set[str] = set()
        self._last_desktop: tuple[float, float] | None = None
        if not self._user32.IsWindow(self.hwnd):
            raise InputError("Target window handle is invalid.")

    def _client_origin(self) -> tuple[int, int]:
        import ctypes.wintypes as wt

        point = wt.POINT(0, 0)
        if not self._user32.ClientToScreen(self.hwnd, ctypes.byref(point)):
            raise InputError("Unable to map client coordinates for the target window.")
        return int(point.x), int(point.y)

    def _client_rect(self) -> tuple[int, int]:
        import ctypes.wintypes as wt

        rect = wt.RECT()
        if not self._user32.GetClientRect(self.hwnd, ctypes.byref(rect)):
            raise InputError("Unable to read the target client rectangle.")
        return int(rect.right - rect.left), int(rect.bottom - rect.top)

    @staticmethod
    def _lparam(x: float, y: float) -> int:
        return (round(x) & 0xFFFF) | ((round(y) & 0xFFFF) << 16)

    def _post(self, message: int, wparam: int, lparam: int) -> None:
        if not self._user32.IsWindow(self.hwnd):
            raise InputError("Target window handle is no longer valid.")
        if not self._user32.PostMessageW(self.hwnd, message, wparam, lparam):
            raise InputError("PostMessageW failed for the target window.")

    def _client_xy(self, x: float, y: float) -> tuple[float, float]:
        ox, oy = self._client_origin()
        cx, cy = x - ox, y - oy
        w, h = self._client_rect()
        if not (0 <= cx < w and 0 <= cy < h):
            raise InputError("Point is outside the target client area.")
        return cx, cy

    def position(self) -> tuple[float, float]:
        import ctypes.wintypes as wt

        point = wt.POINT(0, 0)
        if not self._user32.GetCursorPos(ctypes.byref(point)):
            raise InputError("Unable to read cursor position.")
        return float(point.x), float(point.y)

    def move(self, x: float, y: float, duration: float = 0.0) -> None:
        cx, cy = self._client_xy(x, y)
        self._post(0x0200, 0, self._lparam(cx, cy))  # WM_MOUSEMOVE
        self._last_desktop = (x, y)
        if duration > 0:
            time.sleep(duration)

    def move_relative(self, dx: float, dy: float, duration: float = 0.0) -> None:
        px, py = self.position()
        self.move(px + dx, py + dy, duration)

    def hover(self, x: float, y: float, duration_ms: float = 200) -> None:
        self.move(x, y)
        time.sleep(max(0.0, duration_ms) / 1000.0)

    def _button_messages(self, button: str) -> tuple[int, int, int, int]:
        if button == "left":
            return 0x0201, 0x0202, 0x0001, 0x0000
        if button == "right":
            return 0x0204, 0x0205, 0x0002, 0x0000
        if button == "middle":
            return 0x0207, 0x0208, 0x0010, 0x0000
        raise InputError(f"Unsupported mouse button: {button}")

    def button_down(self, button: str = "left") -> None:
        down, _, mask, _ = self._button_messages(button)
        if self._last_desktop is None:
            raise InputError("Move or hover over a point before pressing a button.")
        cx, cy = self._client_xy(*self._last_desktop)
        self._post(down, mask, self._lparam(cx, cy))
        self._held.add(button)

    def button_up(self, button: str = "left") -> None:
        _, up, _, _ = self._button_messages(button)
        if self._last_desktop is None:
            raise InputError("No cursor position available for button release.")
        cx, cy = self._client_xy(*self._last_desktop)
        try:
            self._post(up, 0, self._lparam(cx, cy))
        finally:
            self._held.discard(button)

    def click(self, button: str = "left") -> None:
        self.button_down(button)
        self.button_up(button)

    def double_click(self, button: str = "left") -> None:
        self.click(button)
        self.click(button)

    def scroll(self, amount: int, horizontal: bool = False) -> None:
        if self._last_desktop is None:
            px, py = self.position()
        else:
            px, py = self._last_desktop
        delta = int(amount) * 120
        wparam = (delta & 0xFFFF) << 16
        message = 0x020E if horizontal else 0x020A  # WM_MOUSEHWHEEL / WM_MOUSEWHEEL
        # Wheel messages require SCREEN coordinates in lParam.
        self._post(message, wparam, self._lparam(px, py))

    def drag(self, button: str, x: float, y: float, duration: float = 0.3) -> None:
        if self._last_desktop is None:
            raise InputError("Move or hover over a point before dragging.")
        sx, sy = self._last_desktop
        self.button_down(button)
        try:
            steps = max(1, int(duration * 20))
            for i in range(1, steps + 1):
                t = i / steps
                self.move(sx + (x - sx) * t, sy + (y - sy) * t)
                time.sleep(max(0.0, duration) / steps)
        finally:
            self.button_up(button)

    def release_all(self) -> None:
        for button in list(self._held):
            with contextlib.suppress(Exception):
                self.button_up(button)
            self._held.discard(button)


@dataclass
class InputEvent:
    seq: int
    time: float
    backend: str
    operation: str
    target: dict | None
    params: dict = field(default_factory=dict)
    resolved: dict | None = None
    sent: bool = False
    dry_run: bool = True
    result: str = "planned"
    error: str | None = None

    def as_dict(self) -> dict:
        return {
            "seq": self.seq, "time": round(self.time, 3), "backend": self.backend,
            "operation": self.operation, "target": self.target, "params": self.params,
            "resolved": self.resolved, "sent": self.sent, "dry_run": self.dry_run,
            "result": self.result, "error": self.error,
        }


@dataclass(frozen=True)
class LoopDecision:
    """Typed decision returned by a click loop pick callback."""
    target: dict | None = None
    inactive_reason: str | None = None

    @classmethod
    def wait(cls) -> LoopDecision:
        return cls()

    @classmethod
    def click(cls, target: dict) -> LoopDecision:
        return cls(target=target)

    @classmethod
    def inactive(cls, reason: str) -> LoopDecision:
        return cls(inactive_reason=reason)


@dataclass(frozen=True)
class LoopStatus:
    running: bool
    clicks: int
    plans: int
    attempts: int
    last_target: dict | None
    last_error: str | None
    started_at: float | None
    inactive: bool
    inactive_reason: str | None
    config: dict

    def as_dict(self) -> dict:
        return {
            "running": self.running, "clicks": self.clicks, "plans": self.plans,
            "attempts": self.attempts, "last_target": self.last_target,
            "last_error": self.last_error, "started_at": self.started_at,
            "inactive": self.inactive, "inactive_reason": self.inactive_reason,
            "config": self.config,
        }


class InputManager:
    """Holds the arming/dry-run state, controller instances and an event log."""

    def __init__(self, log_size: int = 200) -> None:
        self.lock = threading.RLock()
        self.armed = False
        self.dry_run = True
        self.backend = "desktop"
        self._controllers: dict[tuple[str, int], Any] = {}
        self._desktop: DesktopInput | None = None
        self.log: deque[InputEvent] = deque(maxlen=log_size)
        self._seq = 0

    def configure(self, *, armed: bool | None = None, dry_run: bool | None = None,
                  backend: str | None = None) -> dict:
        with self.lock:
            if backend is not None:
                if backend not in ("desktop", "window"):
                    raise InputError("backend must be 'desktop' or 'window'")
                if backend == "window" and sys.platform != "win32":
                    raise InputError("Window-targeted input requires Windows.")
                self.backend = backend
            if dry_run is not None:
                self.dry_run = bool(dry_run)
            if armed is not None:
                if armed and self.dry_run:
                    raise InputError("Disable dry-run mode before arming real input.")
                self.armed = bool(armed)
                if not self.armed:
                    self.release_all()
        return self.state()

    def state(self) -> dict:
        with self.lock:
            return {"armed": self.armed, "dry_run": self.dry_run, "backend": self.backend,
                    "log": [e.as_dict() for e in list(self.log)[-40:]]}

    def _controller(self, backend: str, hwnd: int | None) -> Any:
        if backend == "desktop":
            if self._desktop is None:
                self._desktop = DesktopInput()
            return self._desktop
        if hwnd is None:
            raise InputError("Window-targeted input requires a target window.")
        key = ("window", int(hwnd))
        if key not in self._controllers:
            self._controllers[key] = WindowInput(int(hwnd))
        return self._controllers[key]

    def _record(self, backend: str, operation: str, target: dict | None, params: dict,
                resolved: dict | None, sent: bool, result: str, error: str | None = None) -> InputEvent:
        with self.lock:
            self._seq += 1
            event = InputEvent(seq=self._seq, time=time.time(), backend=backend, operation=operation,
                               target=target, params=params, resolved=resolved, sent=sent,
                               dry_run=self.dry_run, result=result, error=error)
            self.log.append(event)
            return event

    def release_all(self) -> None:
        with self.lock:
            controllers = list(self._controllers.values())
            if self._desktop is not None:
                controllers.append(self._desktop)
        for controller in controllers:
            with contextlib.suppress(Exception):
                controller.release_all()

    def position(self) -> dict:
        """Return the current cursor position (or simulated position in dry-run)."""
        with self.lock:
            dry_run = self.dry_run
        if dry_run:
            pos = (0.0, 0.0)
            try:
                import ctypes
                import ctypes.wintypes as wt

                if sys.platform == "win32":
                    point = wt.POINT()
                    if ctypes.windll.user32.GetCursorPos(ctypes.byref(point)):
                        pos = (float(point.x), float(point.y))
            except (AttributeError, OSError, ValueError):
                pass
            return {"ok": True, "sent": False, "dry_run": True,
                    "position": {"x": pos[0], "y": pos[1]}}
        controller = self._controller("desktop", None)
        x, y = controller.position()
        return {"ok": True, "sent": False, "dry_run": False, "position": {"x": x, "y": y}}

    def perform(self, operation: str, *, target: dict, hwnd: int | None,
                desktop: tuple[float, float] | None = None,
                start: tuple[float, float] | None = None,
                relative: tuple[float, float] | None = None,
                button: str = "left", amount: int = 0, horizontal: bool = False,
                duration_ms: float = 0.0, resolved: dict | None = None,
                allow_unfocused: bool = False) -> dict:
        """Execute or plan one primitive operation.

        ``target`` describes the validated window (id/hwnd/title); ``desktop`` is the
        resolved physical desktop point for point operations.
        """
        if button not in BUTTONS:
            raise InputError(f"Unsupported mouse button: {button}")
        with self.lock:
            backend = self.backend
            dry_run = self.dry_run
            armed = self.armed
        params = {"button": button, "amount": amount, "horizontal": horizontal,
                  "duration_ms": duration_ms}
        if desktop is not None:
            params["desktop"] = {"x": round(desktop[0], 2), "y": round(desktop[1], 2)}
        if start is not None:
            params["start"] = {"x": round(start[0], 2), "y": round(start[1], 2)}
        if relative is not None:
            params["relative"] = {"dx": round(relative[0], 2), "dy": round(relative[1], 2)}

        if not dry_run and not armed:
            event = self._record(backend, operation, target, params, resolved, False, "rejected",
                                 "Input is not armed. Enable arming after leaving dry-run mode.")
            raise InputError("Input is not armed. Enable arming after leaving dry-run mode.")
        if (backend == "desktop" and not dry_run and not allow_unfocused
                and (hwnd is None or foreground_window() != int(hwnd))):
                event = self._record(backend, operation, target, params, resolved, False, "rejected",
                                     "Target window is not the foreground window.")
                raise InputError("Target window is not the foreground window; bring it to the "
                                 "front or use the window-targeted backend.")

        if dry_run:
            event = self._record(backend, operation, target, params, resolved, False, "planned")
            return {"ok": True, "sent": False, "dry_run": True, "event": event.as_dict()}

        controller = None
        try:
            controller = self._controller(backend, hwnd)
            self._dispatch(controller, operation, desktop, start, relative, button, amount, horizontal, duration_ms)
            event = self._record(backend, operation, target, params, resolved, True, "sent")
            return {"ok": True, "sent": True, "dry_run": False, "event": event.as_dict()}
        except Exception as exc:
            if controller is not None:
                with contextlib.suppress(Exception):
                    controller.release_all()
            error = str(exc) if isinstance(exc, InputError) else f"{type(exc).__name__}: {exc}"
            event = self._record(backend, operation, target, params, resolved, False, "error", error)
            if isinstance(exc, InputError):
                raise
            raise InputError(error) from exc

    @staticmethod
    def _dispatch(controller: Any, operation: str, desktop: tuple[float, float] | None,
                  start: tuple[float, float] | None, relative: tuple[float, float] | None,
                  button: str, amount: int, horizontal: bool, duration_ms: float) -> None:
        duration = max(0.0, duration_ms) / 1000.0
        if operation == "position":
            controller.position()
            return
        if operation in ("move", "hover") and desktop is not None:
            if operation == "hover":
                controller.hover(desktop[0], desktop[1], duration_ms)
            else:
                controller.move(desktop[0], desktop[1], duration)
            return
        if operation == "click" and desktop is not None:
            controller.move(desktop[0], desktop[1])
            controller.click(button)
            return
        if operation == "double_click" and desktop is not None:
            controller.move(desktop[0], desktop[1])
            controller.double_click(button)
            return
        if operation == "button_down" and desktop is not None:
            controller.move(desktop[0], desktop[1])
            controller.button_down(button)
            return
        if operation == "button_up":
            if desktop is not None:
                controller.move(desktop[0], desktop[1])
            controller.button_up(button)
            return
        if operation == "scroll" and desktop is not None:
            controller.move(desktop[0], desktop[1])
            controller.scroll(amount, horizontal)
            return
        if operation == "drag" and desktop is not None and start is not None:
            controller.move(start[0], start[1])
            controller.drag(button, desktop[0], desktop[1], duration)
            return
        if operation == "release_all":
            controller.release_all()
            return
        if operation == "move_relative" and relative is not None:
            controller.move_relative(relative[0], relative[1], duration)
            return
        raise InputError(f"Unsupported or incomplete operation: {operation}")


class ClickLoopRunner:
    """Rate-limited loop that clicks the target supplied by ``pick_fn``.

    The runner itself contains no vision code: callers inject ``pick_fn`` (returns a click
    target dict or None) and ``click_fn``. This keeps OS input decoupled from recognition.
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.running = False
        self.clicks = 0
        self.plans = 0
        self.attempts = 0
        self.last_target: dict | None = None
        self.last_error: str | None = None
        self.started_at: float | None = None
        self.inactive: bool = False
        self.inactive_reason: str | None = None
        self.config: dict = {}

    def start(self, *, cooldown_ms: int, max_clicks: int | None, pick_fn: Callable[[], LoopDecision],
              click_fn: Callable[[dict], dict], poll_ms: int = 150, start_delay_ms: int = 0) -> dict:
        with self._lock:
            if self.running:
                raise InputError("Click loop is already running.")
            self._stop.clear()
            self.running = True
            self.clicks = 0
            self.plans = 0
            self.attempts = 0
            self.last_target = None
            self.last_error = None
            self.started_at = time.time()
            self.inactive = False
            self.inactive_reason = None
            self.config = {"cooldown_ms": int(cooldown_ms), "max_clicks": max_clicks,
                           "start_delay_ms": int(start_delay_ms)}
            self._thread = threading.Thread(
                target=self._run, args=(max(0, int(cooldown_ms)) / 1000.0, max_clicks,
                                        pick_fn, click_fn, max(10, int(poll_ms)) / 1000.0,
                                        max(0, int(start_delay_ms)) / 1000.0),
                name="goblin-click-loop", daemon=True)
            self._thread.start()
        return self.status().as_dict()

    def _run(self, cooldown_s: float, max_clicks: int | None, pick_fn, click_fn, poll_s: float,
             start_delay_s: float = 0.0) -> None:
        try:
            if start_delay_s > 0 and self._stop.wait(start_delay_s):
                return
            while not self._stop.is_set():
                if self.inactive:
                    self._stop.wait(poll_s)
                    continue
                decision = LoopDecision.wait()
                try:
                    decision = pick_fn()
                except Exception as exc:  # noqa: BLE001
                    self.last_error = f"{type(exc).__name__}: {exc}"
                if decision.inactive_reason:
                    with self._lock:
                        self.inactive = True
                        self.inactive_reason = decision.inactive_reason
                    self._stop.wait(poll_s)
                    continue
                target = decision.target
                if not target:
                    self._stop.wait(poll_s)
                    continue
                if self._stop.is_set():
                    break
                self.last_target = target
                try:
                    result = click_fn(target)
                    with self._lock:
                        self.attempts += 1
                        if result.get("sent"):
                            self.clicks += 1
                        else:
                            self.plans += 1
                    self.last_error = None
                except Exception as exc:  # noqa: BLE001
                    self.last_error = str(exc)
                    with self._lock:
                        self.attempts += 1
                if max_clicks is not None and self.attempts >= max_clicks:
                    break
                self._stop.wait(cooldown_s)
        finally:
            with self._lock:
                self.running = False

    def stop(self, timeout: float = 2.0) -> dict:
        self._stop.set()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=timeout)
        with self._lock:
            self.running = False
        return self.status().as_dict()

    def status(self) -> LoopStatus:
        with self._lock:
            return LoopStatus(
                running=self.running, clicks=self.clicks, plans=self.plans,
                attempts=self.attempts, last_target=self.last_target,
                last_error=self.last_error, started_at=self.started_at,
                inactive=self.inactive, inactive_reason=self.inactive_reason,
                config=dict(self.config))
