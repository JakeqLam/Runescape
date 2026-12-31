"""Small red on-screen dot showing where the bot is moving its virtual mouse.

Background input posts mouse messages without moving the real cursor, so this
click-through Tk overlay gives visual feedback on the game canvas.  Worker
threads only update thread-safe target coordinates (``update``); every Tk call
happens on the GUI main thread in ``poll`` (scheduled with ``after``).
"""

from __future__ import annotations

import ctypes
import threading
import time
import tkinter as tk
from typing import Any

from opencvbot import win32

TRANSPARENT_COLOR = "#010203"
DOT_COLOR = "#ff2b2b"
DOT_OUTLINE = "#ffd0d0"
DOT_SIZE = 9
TAIL_MS = 650
POLL_MS = 28


class MouseDotOverlay:
    """Thread-safe state bridge plus a click-through topmost red dot."""

    def __init__(
        self,
        root: tk.Misc,
        *,
        enabled: bool = True,
        size: int = DOT_SIZE,
        tail_s: float = TAIL_MS / 1000.0,
        poll_ms: int = POLL_MS,
    ) -> None:
        self.root = root
        self.enabled = bool(enabled and win32.IS_WINDOWS)
        self.size = max(5, int(size))
        self.tail_s = max(0.05, float(tail_s))
        self.poll_ms = max(10, int(poll_ms))
        self._lock = threading.Lock()
        self._target: tuple[int, int] | None = None
        self._visible_until = 0.0
        self._closed = False
        self._poll_id: str | None = None
        self._window: tk.Toplevel | None = None
        self._canvas: tk.Canvas | None = None
        self._shown = False

    # ---------------------------------------------------------- worker API
    def update(self, x: int, y: int) -> None:
        """Record the latest virtual mouse screen position (any thread)."""
        if not self.enabled or self._closed:
            return
        with self._lock:
            self._target = (x, y)
            self._visible_until = time.monotonic() + self.tail_s

    def clear(self) -> None:
        """Hide the dot immediately (safe from any thread)."""
        with self._lock:
            self._target = None
            self._visible_until = 0.0

    # ------------------------------------------------------------ GUI loop
    def start(self) -> None:
        if not self.enabled or self._closed or self._poll_id is not None:
            return
        try:
            self._poll_id = self.root.after(self.poll_ms, self._poll)
        except Exception:  # noqa: BLE001 - overlay must never block startup
            self._poll_id = None

    def close(self) -> None:
        self._closed = True
        self.clear()
        self._destroy_window()
        if self._poll_id is not None:
            try:
                self.root.after_cancel(self._poll_id)
            except Exception:  # noqa: BLE001, S110 - window may already be gone
                pass
            self._poll_id = None

    def _ensure_window(self) -> bool:
        if self._window is not None:
            try:
                if self._window.winfo_exists():
                    return True
            except tk.TclError:
                self._window = None
                self._canvas = None
        try:
            window = tk.Toplevel(self.root)
            window.overrideredirect(True)
            window.configure(bg=TRANSPARENT_COLOR)
            window.attributes("-topmost", True)
            try:
                window.attributes("-transparentcolor", TRANSPARENT_COLOR)
            except tk.TclError:
                pass
            try:
                window.wm_attributes("-disabled", True)
            except tk.TclError:
                pass
            size = self.size
            canvas = tk.Canvas(
                window,
                width=size,
                height=size,
                bg=TRANSPARENT_COLOR,
                highlightthickness=0,
                bd=0,
            )
            canvas.pack()
            canvas.create_oval(
                1,
                1,
                size - 1,
                size - 1,
                fill=DOT_COLOR,
                outline=DOT_OUTLINE,
                width=1,
            )
            self._make_click_through(window)
            window.withdraw()
            self._window = window
            self._canvas = canvas
            return True
        except Exception:  # noqa: BLE001 - no display / restricted desktop
            self._window = None
            self._canvas = None
            return False

    def _make_click_through(self, window: tk.Toplevel) -> None:
        if not win32.IS_WINDOWS:
            return
        try:
            user32 = ctypes.windll.user32
            GWL_EXSTYLE = -20
            WS_EX_TRANSPARENT = 0x00000020
            WS_EX_TOOLWINDOW = 0x00000080
            WS_EX_NOACTIVATE = 0x08000000
            hwnd = int(window.winfo_id())
            hwnd = int(user32.GetParent(hwnd) or hwnd)
            style = int(user32.GetWindowLongW(hwnd, GWL_EXSTYLE))
            user32.SetWindowLongW(
                hwnd,
                GWL_EXSTYLE,
                style | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
            )
        except Exception:  # noqa: BLE001, S110 - best-effort click-through
            pass

    def _destroy_window(self) -> None:
        window = self._window
        self._window = None
        self._canvas = None
        self._shown = False
        if window is not None:
            try:
                window.destroy()
            except tk.TclError:
                pass

    def _poll(self) -> None:
        self._poll_id = None
        if self._closed:
            return
        try:
            with self._lock:
                target = self._target
                active = target is not None and time.monotonic() <= self._visible_until
            if active and target is not None:
                if self._ensure_window() and self._window is not None:
                    size = self.size
                    x = int(target[0]) - size // 2
                    y = int(target[1]) - size // 2
                    self._window.geometry(f"{size}x{size}+{x}+{y}")
                    if not self._shown:
                        self._window.deiconify()
                        self._shown = True
                    try:
                        self._window.lift()
                    except tk.TclError:
                        pass
            elif self._shown and self._window is not None:
                try:
                    self._window.withdraw()
                except tk.TclError:
                    pass
                self._shown = False
        except Exception:  # noqa: BLE001 - overlay must never crash the UI loop
            self._destroy_window()
        if not self._closed:
            try:
                self._poll_id = self.root.after(self.poll_ms, self._poll)
            except Exception:  # noqa: BLE001 - root is closing
                self._poll_id = None

    def state(self) -> dict[str, Any]:
        """Read-only diagnostic state (used by tests)."""
        with self._lock:
            return {
                "target": self._target,
                "visible_until": self._visible_until,
                "closed": self._closed,
                "shown": self._shown,
            }
