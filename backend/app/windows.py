"""Read-only Win32 window discovery and client-area geometry."""
from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes as wt
from dataclasses import dataclass
from pathlib import Path


class CaptureError(RuntimeError):
    """A window cannot currently be captured."""


@dataclass(frozen=True)
class Bounds:
    left: int
    top: int
    width: int
    height: int

    def within(self, other: Bounds) -> bool:
        return (
            self.width > 0 and self.height > 0
            and self.left >= other.left and self.top >= other.top
            and self.left + self.width <= other.left + other.width
            and self.top + self.height <= other.top + other.height
        )


@dataclass(frozen=True)
class Window:
    id: str
    pid: int
    title: str
    minimized: bool
    bounds: Bounds | None


def cursor_position() -> tuple[int, int] | None:
    """Return the desktop cursor position in physical pixels (no input is sent)."""
    if sys.platform != "win32":
        return None
    point = wt.POINT()
    if not ctypes.windll.user32.GetCursorPos(ctypes.byref(point)):
        return None
    return int(point.x), int(point.y)


class WindowService:
    def __init__(self) -> None:
        if sys.platform != "win32":
            raise CaptureError("Desktop capture is available on Windows only.")
        self.user32 = ctypes.WinDLL("user32", use_last_error=True)
        u = self.user32
        # Keep client geometry and screen pixels in the same physical coordinates.
        if hasattr(u, "SetProcessDpiAwarenessContext"):
            u.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
            u.SetProcessDpiAwarenessContext.restype = wt.BOOL
            u.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        self.callback_type = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
        self._signature("EnumWindows", [self.callback_type, wt.LPARAM], wt.BOOL)
        for name in ("IsWindow", "IsWindowVisible", "IsIconic"):
            self._signature(name, [wt.HWND], wt.BOOL)
        self._signature("GetWindowTextLengthW", [wt.HWND], ctypes.c_int)
        self._signature("GetWindowTextW", [wt.HWND, wt.LPWSTR, ctypes.c_int], ctypes.c_int)
        self._signature("GetWindowThreadProcessId", [wt.HWND, ctypes.POINTER(wt.DWORD)], wt.DWORD)
        self._signature("GetClientRect", [wt.HWND, ctypes.POINTER(wt.RECT)], wt.BOOL)
        self._signature("ClientToScreen", [wt.HWND, ctypes.POINTER(wt.POINT)], wt.BOOL)
        self.kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self.kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
        self.kernel32.OpenProcess.restype = wt.HANDLE
        self.kernel32.QueryFullProcessImageNameW.argtypes = [
            wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD),
        ]
        self.kernel32.QueryFullProcessImageNameW.restype = wt.BOOL
        self.kernel32.CloseHandle.argtypes = [wt.HANDLE]
        self.kernel32.CloseHandle.restype = wt.BOOL

    def _signature(self, name: str, args: list, result: object) -> None:
        function = getattr(self.user32, name)
        function.argtypes = args
        function.restype = result

    def _title(self, hwnd: int) -> str:
        length = self.user32.GetWindowTextLengthW(hwnd)
        buffer = ctypes.create_unicode_buffer(length + 1)
        self.user32.GetWindowTextW(hwnd, buffer, len(buffer))
        return buffer.value.strip()

    def _pid(self, hwnd: int) -> int:
        pid = wt.DWORD()
        self.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return pid.value

    def title(self, window_id: str) -> str:
        """Return the current window title, or an empty string if unavailable."""
        try:
            return self._title(int(window_id))
        except (ValueError, OverflowError):
            return ""

    def process_name(self, pid: int) -> str | None:
        """Return the executable base name for a process, if Windows allows it."""
        handle = self.kernel32.OpenProcess(0x1000, False, pid)
        if not handle:
            return None
        try:
            buffer = ctypes.create_unicode_buffer(1024)
            size = wt.DWORD(len(buffer))
            if not self.kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
                return None
            return Path(buffer.value).stem or None
        finally:
            self.kernel32.CloseHandle(handle)

    def _bounds(self, hwnd: int) -> Bounds:
        rect, origin = wt.RECT(), wt.POINT(0, 0)
        if not self.user32.GetClientRect(hwnd, ctypes.byref(rect)):
            raise CaptureError("Unable to read client area.")
        if not self.user32.ClientToScreen(hwnd, ctypes.byref(origin)):
            raise CaptureError("Unable to map client area to screen coordinates.")
        return Bounds(origin.x, origin.y, rect.right - rect.left, rect.bottom - rect.top)

    def enumerate(self) -> list[Window]:
        windows: list[Window] = []
        u = self.user32

        @self.callback_type
        def visit(hwnd: int, _param: int) -> bool:
            if not u.IsWindowVisible(hwnd):
                return True
            title = self._title(hwnd)
            if not title:
                return True
            minimized = bool(u.IsIconic(hwnd))
            try:
                bounds = None if minimized else self._bounds(hwnd)
            except CaptureError:
                bounds = None
            windows.append(Window(str(hwnd), self._pid(hwnd), title, minimized, bounds))
            return True

        if not u.EnumWindows(visit, 0):
            raise CaptureError("Unable to enumerate desktop windows.")
        return sorted(windows, key=lambda window: window.title.casefold())

    def resolve(self, window_id: str, pid: int) -> Bounds:
        try:
            hwnd = int(window_id)
        except (ValueError, OverflowError) as exc:
            raise CaptureError("Invalid window identifier.") from exc
        u = self.user32
        if hwnd <= 0 or hwnd >= 2 ** (ctypes.sizeof(ctypes.c_void_p) * 8):
            raise CaptureError("Invalid window identifier.")
        if not u.IsWindow(hwnd) or self._pid(hwnd) != pid or not u.IsWindowVisible(hwnd):
            raise CaptureError("Selected window closed or changed. Refresh the window list.")
        if u.IsIconic(hwnd):
            raise CaptureError("Selected window is minimized. Restore it to continue.")
        return self._bounds(hwnd)
