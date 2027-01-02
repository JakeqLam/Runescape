"""Windows desktop helpers: find, capture and focus the game window.

Everything here uses :mod:`ctypes` so the bot needs no extra Windows
dependencies.  Captures use ``PrintWindow(..., PW_RENDERFULLCONTENT)`` first,
which works even when the client is covered by another window (and never
includes the mouse cursor or other windows).  A GDI ``BitBlt`` screen capture
is used as a fallback.

All functions are harmless to import on other platforms; only the Windows
specific calls raise :class:`RuntimeError`.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os
import time
from collections.abc import Sequence
from typing import Self

import numpy as np

IS_WINDOWS = os.name == "nt"

DEFAULT_TITLE_HINTS = ("RuneLite", "Old School RuneScape")
VK_F12 = 0x7B

_UINT = ctypes.c_uint

if IS_WINDOWS:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    _user32 = user32

    user32.IsWindowVisible.argtypes = [wt.HWND]
    user32.IsWindowVisible.restype = wt.BOOL
    user32.IsWindow.argtypes = [wt.HWND]
    user32.IsWindow.restype = wt.BOOL
    user32.IsIconic.argtypes = [wt.HWND]
    user32.IsIconic.restype = wt.BOOL
    user32.GetWindowTextLengthW.argtypes = [wt.HWND]
    user32.GetWindowTextLengthW.restype = ctypes.c_int
    user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
    user32.GetWindowTextW.restype = ctypes.c_int
    user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
    user32.GetClassNameW.restype = ctypes.c_int
    user32.GetClientRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
    user32.GetClientRect.restype = wt.BOOL
    user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
    user32.GetWindowRect.restype = wt.BOOL
    user32.ClientToScreen.argtypes = [wt.HWND, ctypes.POINTER(wt.POINT)]
    user32.ClientToScreen.restype = wt.BOOL
    user32.GetForegroundWindow.argtypes = []
    user32.GetForegroundWindow.restype = wt.HWND
    user32.SetForegroundWindow.argtypes = [wt.HWND]
    user32.SetForegroundWindow.restype = wt.BOOL
    user32.BringWindowToTop.argtypes = [wt.HWND]
    user32.BringWindowToTop.restype = wt.BOOL
    user32.SetFocus.argtypes = [wt.HWND]
    user32.SetFocus.restype = wt.HWND
    user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
    user32.ShowWindow.restype = wt.BOOL
    user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
    user32.GetWindowThreadProcessId.restype = wt.DWORD
    user32.AttachThreadInput.argtypes = [wt.DWORD, wt.DWORD, wt.BOOL]
    user32.AttachThreadInput.restype = wt.BOOL
    user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
    user32.GetAsyncKeyState.restype = ctypes.c_short
    user32.PrintWindow.argtypes = [wt.HWND, wt.HDC, _UINT]
    user32.PrintWindow.restype = wt.BOOL
    user32.GetDC.argtypes = [wt.HWND]
    user32.GetDC.restype = wt.HDC
    user32.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
    user32.ReleaseDC.restype = ctypes.c_int
    user32.GetSystemMetrics.argtypes = [ctypes.c_int]
    user32.GetSystemMetrics.restype = ctypes.c_int

    gdi32.CreateCompatibleDC.argtypes = [wt.HDC]
    gdi32.CreateCompatibleDC.restype = wt.HDC
    gdi32.CreateCompatibleBitmap.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int]
    gdi32.CreateCompatibleBitmap.restype = wt.HBITMAP
    gdi32.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
    gdi32.SelectObject.restype = wt.HGDIOBJ
    gdi32.DeleteObject.argtypes = [wt.HGDIOBJ]
    gdi32.DeleteObject.restype = wt.BOOL
    gdi32.DeleteDC.argtypes = [wt.HDC]
    gdi32.DeleteDC.restype = wt.BOOL
    gdi32.BitBlt.argtypes = [
        wt.HDC,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wt.HDC,
        ctypes.c_int,
        ctypes.c_int,
        wt.DWORD,
    ]
    gdi32.BitBlt.restype = wt.BOOL
    gdi32.GetDIBits.argtypes = [
        wt.HDC,
        wt.HBITMAP,
        _UINT,
        _UINT,
        ctypes.c_void_p,
        ctypes.c_void_p,
        _UINT,
    ]
    gdi32.GetDIBits.restype = ctypes.c_int

    kernel32.GetCurrentThreadId.argtypes = []
    kernel32.GetCurrentThreadId.restype = wt.DWORD

    _EnumWindowsProc = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    user32.EnumWindows.argtypes = [_EnumWindowsProc, wt.LPARAM]
    user32.EnumWindows.restype = wt.BOOL
    user32.EnumChildWindows.argtypes = [wt.HWND, _EnumWindowsProc, wt.LPARAM]
    user32.EnumChildWindows.restype = wt.BOOL

    class _BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [
            ("biSize", wt.DWORD),
            ("biWidth", wt.LONG),
            ("biHeight", wt.LONG),
            ("biPlanes", wt.WORD),
            ("biBitCount", wt.WORD),
            ("biCompression", wt.DWORD),
            ("biSizeImage", wt.DWORD),
            ("biXPelsPerMeter", wt.LONG),
            ("biYPelsPerMeter", wt.LONG),
            ("biClrUsed", wt.DWORD),
            ("biClrImportant", wt.DWORD),
        ]


def _require_windows() -> None:
    if not IS_WINDOWS:
        raise RuntimeError("this function is only available on Windows")


def enable_dpi_awareness() -> None:
    """Make sure window/client rectangles and captures use physical pixels."""
    if not IS_WINDOWS:
        return
    try:
        shcore = ctypes.WinDLL("shcore")
        shcore.SetProcessDpiAwareness.argtypes = [ctypes.c_int]
        shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE
    except (OSError, AttributeError):
        try:
            user32.SetProcessDPIAware()
        except (OSError, AttributeError):
            pass


def _process_is_dpi_aware() -> bool:
    """True when this process uses physical pixels (system/per-monitor aware)."""
    if not IS_WINDOWS:
        return False
    try:
        shcore = ctypes.WinDLL("shcore")
        shcore.GetProcessDpiAwareness.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_int),
        ]
        shcore.GetProcessDpiAwareness.restype = ctypes.c_long
        kernel32.GetCurrentProcess.argtypes = []
        kernel32.GetCurrentProcess.restype = wt.HANDLE
        awareness = ctypes.c_int(0)
        handle = kernel32.GetCurrentProcess()
        if shcore.GetProcessDpiAwareness(handle, ctypes.byref(awareness)) == 0:
            return int(awareness.value) != 0
    except (OSError, AttributeError):
        pass
    try:
        get_ctx = user32.GetThreadDpiAwarenessContext
        get_ctx.argtypes = []
        get_ctx.restype = ctypes.c_void_p
        get_aware = user32.GetAwarenessFromDpiAwarenessContext
        get_aware.argtypes = [ctypes.c_void_p]
        get_aware.restype = ctypes.c_int
        return int(get_aware(get_ctx())) != 0
    except (OSError, AttributeError):
        return False


class _MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wt.DWORD),
        ("rcMonitor", wt.RECT),
        ("rcWork", wt.RECT),
        ("dwFlags", wt.DWORD),
    ]


def monitor_rect(hwnd: int) -> tuple[int, int, int, int] | None:
    """Physical rectangle ``(left, top, width, height)`` of hwnd's monitor."""
    if not IS_WINDOWS or not hwnd:
        return None
    try:
        user32.MonitorFromWindow.argtypes = [wt.HWND, wt.DWORD]
        user32.MonitorFromWindow.restype = ctypes.c_void_p
        user32.GetMonitorInfoW.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(_MONITORINFO),
        ]
        user32.GetMonitorInfoW.restype = wt.BOOL
        monitor = user32.MonitorFromWindow(int(hwnd), 2)  # NEAREST
        if not monitor:
            return None
        info = _MONITORINFO()
        info.cbSize = ctypes.sizeof(_MONITORINFO)
        if not user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
            return None
        rect = info.rcMonitor
        return (
            int(rect.left),
            int(rect.top),
            int(rect.right - rect.left),
            int(rect.bottom - rect.top),
        )
    except (OSError, AttributeError):
        return None


def monitor_dpi_scale(hwnd: int) -> float | None:
    """Physical pixels per logical pixel for the monitor hosting ``hwnd``."""
    if not IS_WINDOWS or not hwnd:
        return None
    try:
        user32.MonitorFromWindow.argtypes = [wt.HWND, wt.DWORD]
        user32.MonitorFromWindow.restype = ctypes.c_void_p
        monitor = user32.MonitorFromWindow(int(hwnd), 2)
        if not monitor:
            return None
        shcore = ctypes.WinDLL("shcore")
        shcore.GetDpiForMonitor.argtypes = [
            ctypes.c_void_p,
            ctypes.c_int,
            ctypes.POINTER(ctypes.c_uint),
            ctypes.POINTER(ctypes.c_uint),
        ]
        shcore.GetDpiForMonitor.restype = ctypes.c_long
        dpi_x = ctypes.c_uint(0)
        dpi_y = ctypes.c_uint(0)
        if (
            shcore.GetDpiForMonitor(
                monitor, 0, ctypes.byref(dpi_x), ctypes.byref(dpi_y)
            )
            == 0
            and dpi_x.value > 0
        ):
            return max(1.0, float(dpi_x.value) / 96.0)
    except (OSError, AttributeError):
        pass
    return None


def dpi_scale(hwnd: int | None = None) -> float:
    """Physical screen pixels per logical pixel for a window/monitor or system.

    RuneLite is normally DPI-unaware, so the Target Lens plugin reports
    virtualized screen coordinates while this process (after
    :func:`enable_dpi_awareness`) sees physical Win32 rectangles.  With
    ``hwnd`` this uses that window's monitor DPI (multi-monitor mixed scaling);
    without it falls back to the system DPI.  Returns ``1.0`` when the calling
    process is not DPI-aware.
    """
    if not IS_WINDOWS:
        return 1.0
    if not _process_is_dpi_aware():
        return 1.0
    if hwnd is not None:
        monitor_scale = monitor_dpi_scale(int(hwnd))
        if monitor_scale is not None:
            return monitor_scale
    try:
        get_dpi = user32.GetDpiForSystem
        get_dpi.restype = ctypes.c_uint
        dpi = int(get_dpi())
        if dpi > 0:
            return max(1.0, dpi / 96.0)
    except (OSError, AttributeError):
        pass
    try:
        user32.GetDC.argtypes = [wt.HWND]
        user32.GetDC.restype = ctypes.c_void_p
        gdi32.GetDeviceCaps.argtypes = [ctypes.c_void_p, ctypes.c_int]
        gdi32.GetDeviceCaps.restype = ctypes.c_int
        user32.ReleaseDC.argtypes = [wt.HWND, ctypes.c_void_p]
        dc = user32.GetDC(0)
        if dc:
            dpi = int(gdi32.GetDeviceCaps(dc, 88))  # LOGPIXELSX
            user32.ReleaseDC(0, dc)
            if dpi > 0:
                return max(1.0, dpi / 96.0)
    except (OSError, AttributeError):
        pass
    return 1.0


def physical_to_virtual_point(
    hwnd: int, x: float, y: float, scale: float
) -> tuple[float, float]:
    """Map a physical screen point to a DPI-unaware window's frame space."""
    if scale <= 1.0:
        return float(x), float(y)
    rect = monitor_rect(int(hwnd))
    if rect is None:
        return float(x) / scale, float(y) / scale
    origin_x, origin_y = float(rect[0]), float(rect[1])
    return (
        origin_x + (float(x) - origin_x) / scale,
        origin_y + (float(y) - origin_y) / scale,
    )


def virtualize_rect(
    hwnd: int,
    rect: tuple[int, int, int, int],
    scale: float,
) -> tuple[int, int, int, int]:
    """Convert a physical ``(left, top, width, height)`` rect to frame space."""
    left, top, width, height = (int(value) for value in rect[:4])
    if scale <= 1.0:
        return left, top, width, height
    virt_x, virt_y = physical_to_virtual_point(hwnd, left, top, scale)
    return (
        round(virt_x),
        round(virt_y),
        max(1, round(width / scale)),
        max(1, round(height / scale)),
    )


def capture_space_rect(
    hwnd: int,
    rect: tuple[int, int, int, int],
) -> tuple[int, int, int, int]:
    """Win32 physical rect -> coordinates in the captured frame raster.

    When the target window is DPI-unaware on a scaled monitor, PrintWindow and
    captured frames use the window's virtualized (frame-space) coordinates.
    """
    scale = dpi_scale(int(hwnd))
    if scale > 1.0 and window_is_dpi_unaware(int(hwnd)):
        return virtualize_rect(int(hwnd), rect, scale)
    return tuple(int(value) for value in rect[:4])  # type: ignore[return-value]


def post_message_offset(hwnd: int) -> tuple[int, int]:
    """Offset to convert physical mouse pixels to posted-message lParam coords.

    Posted WM_MOUSEMOVE/button messages to a DPI-unaware window on a
    non-primary scaled monitor are interpreted in a space that scales around
    the desktop origin instead of the monitor origin.  Adding
    ``monitor_origin * (dpi_scale - 1)`` compensates, so all canvas areas can
    be reached in background mode on secondary monitors.
    """
    if not IS_WINDOWS or not hwnd:
        return 0, 0
    scale = dpi_scale(int(hwnd))
    if scale <= 1.0 or not window_is_dpi_unaware(int(hwnd)):
        return 0, 0
    rect = monitor_rect(int(hwnd))
    if rect is None:
        return 0, 0
    return (
        round(int(rect[0]) * (scale - 1.0)),
        round(int(rect[1]) * (scale - 1.0)),
    )


def get_window_title(hwnd: int) -> str:
    _require_windows()
    length = user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return ""
    buffer = ctypes.create_unicode_buffer(length + 2)
    user32.GetWindowTextW(hwnd, buffer, length + 2)
    return buffer.value


def get_window_class(hwnd: int) -> str:
    _require_windows()
    buffer = ctypes.create_unicode_buffer(256)
    length = user32.GetClassNameW(hwnd, buffer, 256)
    return buffer.value[:length] if length > 0 else ""


def list_windows() -> list[tuple[int, str]]:
    """Visible top-level windows as ``(hwnd, title)`` pairs (title non-empty)."""
    _require_windows()
    windows: list[tuple[int, str]] = []

    def callback(hwnd: int, _lparam: int) -> bool:
        if user32.IsWindowVisible(hwnd):
            title = get_window_title(hwnd)
            if title:
                windows.append((int(hwnd), title))
        return True

    user32.EnumWindows(_EnumWindowsProc(callback), 0)
    return windows


def _enumerate_windows() -> list[tuple[int, str, str]]:
    """All windows (visible or not) as ``(hwnd, title, class_name)``."""
    windows: list[tuple[int, str, str]] = []

    def callback(hwnd: int, _lparam: int) -> bool:
        title = get_window_title(hwnd)
        if title:
            windows.append((int(hwnd), title, get_window_class(hwnd)))
        return True

    user32.EnumWindows(_EnumWindowsProc(callback), 0)
    return windows


def _is_game_window(title: str, class_name: str, hint: str) -> bool:
    """Guard against browser tabs that merely mention the game in their title."""
    if hint.lower() not in title.lower():
        return False
    # Java AWT/Swing windows (RuneLite and the official client) use SunAwtFrame.
    if "sunawtframe" in class_name.lower():
        return True
    # Kept for callers/tests that only provide a title: an empty class name is
    # accepted when the title begins with the hint, but any other real window
    # class (e.g. Chrome_WidgetWin_1) is rejected even if the page title starts
    # with "RuneLite ...".
    return not class_name and title.lower().startswith(hint.lower())


def list_game_windows(
    title_hints: Sequence[str] = DEFAULT_TITLE_HINTS,
    include_hidden: bool = False,
) -> list[tuple[int, str, int, tuple[int, int, int, int]]]:
    """Return every visible game window as ``(hwnd, title, pid, client_rect)``.

    Hints are tried in order and duplicate HWNDs are ignored, so multiple
    RuneLite clients (each with its own window/PID) can be listed and bound
    explicitly instead of relying on whichever window happens to be first.
    """
    _require_windows()
    seen: set[int] = set()
    windows: list[tuple[int, str, int, tuple[int, int, int, int]]] = []
    for hint in title_hints:
        for hwnd, title, class_name in _enumerate_windows():
            if hwnd in seen:
                continue
            if not include_hidden and not user32.IsWindowVisible(hwnd):
                continue
            if not _is_game_window(title, class_name, hint):
                continue
            rect = get_client_rect(hwnd)
            if rect is None:
                continue
            seen.add(hwnd)
            windows.append((int(hwnd), title, int(get_window_pid(hwnd)), rect))
    return windows


def game_window_character(title: str) -> str | None:
    """Character label from a title like ``RuneLite - AzDestroy0r``.

    Returns ``None`` when the window has no character suffix (e.g. the login
    window simply titled ``RuneLite``).
    """
    text = str(title or "").strip()
    if " - " not in text:
        return None
    name = text.rsplit(" - ", 1)[1].strip()
    if not name or name.lower() in {"runelite", "old school runescape"}:
        return None
    # Jagex-account clients can show a placeholder label like "#Player1971"
    # in the window title while the Target Lens feed reports the real
    # character name.  Such a placeholder is not a usable character-name
    # filter (RuneScape display names cannot contain "#").
    if name.startswith("#"):
        return None
    return name


def find_game_window(
    title_hints: Sequence[str] = DEFAULT_TITLE_HINTS,
    include_hidden: bool = False,
    *,
    pid: int | None = None,
) -> int | None:
    """Return the HWND of the first game window whose title contains a hint.

    Hints are tried in order, so ``RuneLite`` wins over the generic client
    name when both happen to exist.  Windows without a client area are ignored,
    and windows that are not Java AWT frames (or whose title does not start
    with the hint) are skipped so e.g. a Chrome tab mentioning "RuneLite" in
    its title is never mistaken for the game.  When ``pid`` is given, only a
    game window owned by that process is returned.
    """
    windows = list_game_windows(title_hints, include_hidden=include_hidden)
    if pid is not None:
        wanted = int(pid)
        return next((item[0] for item in windows if item[2] == wanted), None)
    return windows[0][0] if windows else None


def get_client_rect(hwnd: int) -> tuple[int, int, int, int] | None:
    """``(left, top, width, height)`` of the client area in screen pixels."""
    _require_windows()
    if not user32.IsWindow(hwnd):
        return None
    rect = wt.RECT()
    if not user32.GetClientRect(hwnd, ctypes.byref(rect)):
        return None
    width, height = rect.right - rect.left, rect.bottom - rect.top
    if width <= 0 or height <= 0:
        return None
    point = wt.POINT(0, 0)
    if not user32.ClientToScreen(hwnd, ctypes.byref(point)):
        return None
    return int(point.x), int(point.y), int(width), int(height)


def get_window_rect(hwnd: int) -> tuple[int, int, int, int] | None:
    """``(left, top, width, height)`` of the full window in screen pixels."""
    _require_windows()
    if not user32.IsWindow(hwnd):
        return None
    rect = wt.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return None
    width, height = rect.right - rect.left, rect.bottom - rect.top
    if width <= 0 or height <= 0:
        return None
    return int(rect.left), int(rect.top), int(width), int(height)


def cursor_position() -> tuple[int, int]:
    """Screen coordinates of the real OS mouse cursor."""
    _require_windows()
    point = wt.POINT()
    if not user32.GetCursorPos(ctypes.byref(point)):
        return (-1, -1)
    return int(point.x), int(point.y)


def is_cursor_in_window(hwnd: int) -> bool:
    """True when the real cursor is over this window and it is on top there.

    Coordinates alone are not enough: a full-screen app covering the RuneLite
    rectangle does not send any real mouse events to RuneLite, so it must not
    pause background input.  ``WindowFromPoint`` tells which window is actually
    under the cursor; its root must be the RuneLite window.
    """
    rect = get_client_rect(hwnd)
    if rect is None:
        return False
    left, top, width, height = rect
    x, y = cursor_position()
    if not (left <= x < left + width and top <= y < top + height):
        return False
    try:
        probe = ctypes.windll.user32
        probe.WindowFromPoint.argtypes = [wt.POINT]
        probe.WindowFromPoint.restype = wt.HWND
        probe.GetAncestor.argtypes = [wt.HWND, wt.UINT]
        probe.GetAncestor.restype = wt.HWND
        under = probe.WindowFromPoint(wt.POINT(int(x), int(y)))
        if not under:
            return True
        root_under = probe.GetAncestor(under, 2)  # GA_ROOT
        root_self = probe.GetAncestor(hwnd, 2)
        return int(root_under) == int(root_self)
    except (AttributeError, OSError):
        return True


def foreground_window() -> int:
    _require_windows()
    hwnd = user32.GetForegroundWindow()
    return int(hwnd) if hwnd else 0


def is_foreground(hwnd: int) -> bool:
    _require_windows()
    if not hwnd:
        return False
    return foreground_window() == int(hwnd)


def is_minimized(hwnd: int) -> bool:
    """True when ``hwnd`` exists and is minimised (iconic)."""
    _require_windows()
    return bool(user32.IsIconic(int(hwnd)))


def get_window_pid(hwnd: int) -> int:
    """Process id owning ``hwnd`` (0 when unknown)."""
    _require_windows()
    if not hwnd:
        return 0
    pid = wt.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value)


def list_child_windows(parent: int) -> list[tuple[int, str]]:
    """Child windows of ``parent`` as ``(hwnd, class_name)`` (Z order)."""
    _require_windows()
    children: list[tuple[int, str]] = []

    def callback(hwnd: int, _lparam: int) -> bool:
        children.append((int(hwnd), get_window_class(hwnd)))
        return True

    user32.EnumChildWindows(parent, _EnumWindowsProc(callback), 0)
    return children


def find_game_canvas(hwnd: int) -> tuple[int, int, int, int, int] | None:
    """Locate the AWT canvas that receives the game's mouse input.

    RuneLite hosts the game inside a heavyweight ``SunAwtCanvas`` child of the
    frame.  Returns ``(canvas_hwnd, left, top, width, height)`` where left/top
    are the canvas client origin in screen pixels.  When several canvases
    share the frame (RuneLite creates more than one), the bottom-most large
    visible one is the one that reacts to posted mouse messages.
    """
    _require_windows()
    best: tuple[int, int, int, int, int] | None = None
    for child, class_name in list_child_windows(hwnd):
        if "sunawtcanvas" not in class_name.lower() or not user32.IsWindowVisible(
            child
        ):
            continue
        rect = get_client_rect(child)
        if rect is None:
            continue
        left, top, width, height = rect
        if width < 640 or height < 480:
            continue
        best = (child, left, top, width, height)
    return best


def focus_window(hwnd: int) -> bool:
    """Try to bring ``hwnd`` to the foreground.  Returns True on success."""
    _require_windows()
    if is_foreground(hwnd):
        return True
    if not user32.IsWindow(hwnd):
        return False
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    else:
        user32.ShowWindow(hwnd, 5)  # SW_SHOW

    current_thread = kernel32.GetCurrentThreadId()
    foreground = foreground_window()
    fg_thread = user32.GetWindowThreadProcessId(foreground, None) if foreground else 0
    target_thread = user32.GetWindowThreadProcessId(hwnd, None)

    attached: list[int] = []
    for thread_id in {fg_thread, target_thread}:
        if (
            thread_id
            and thread_id != current_thread
            and user32.AttachThreadInput(current_thread, thread_id, True)
        ):
            attached.append(thread_id)
    try:
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
        user32.SetFocus(hwnd)
    finally:
        for thread_id in attached:
            user32.AttachThreadInput(current_thread, thread_id, False)

    for _ in range(10):
        if is_foreground(hwnd):
            return True
        time.sleep(0.02)
    return is_foreground(hwnd)


def is_key_down(vk: int = VK_F12) -> bool:
    """True while the given virtual key is held (default: F12 stop key)."""
    if not IS_WINDOWS:
        return False
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


def _dib_to_bgr(mem_dc: int, bitmap: int, width: int, height: int) -> np.ndarray:
    header = _BITMAPINFOHEADER()
    header.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
    header.biWidth = width
    header.biHeight = -height  # top-down rows
    header.biPlanes = 1
    header.biBitCount = 32
    header.biCompression = 0  # BI_RGB
    buffer = np.zeros((height, width, 4), dtype=np.uint8)
    lines = gdi32.GetDIBits(
        mem_dc,
        bitmap,
        0,
        height,
        buffer.ctypes.data_as(ctypes.c_void_p),
        ctypes.byref(header),
        0,  # DIB_RGB_COLORS
    )
    if lines != height:
        raise RuntimeError(f"GetDIBits returned {lines} of {height} scan lines")
    return np.ascontiguousarray(buffer[:, :, :3])


def capture_screen(left: int, top: int, width: int, height: int) -> np.ndarray:
    """GDI BitBlt of the visible desktop region, returned as BGR."""
    _require_windows()
    if width <= 0 or height <= 0:
        raise ValueError("width and height must be positive")
    screen_dc = user32.GetDC(0)
    if not screen_dc:
        raise RuntimeError("GetDC(0) failed")
    mem_dc = gdi32.CreateCompatibleDC(screen_dc)
    bitmap = gdi32.CreateCompatibleBitmap(screen_dc, width, height)
    try:
        old = gdi32.SelectObject(mem_dc, bitmap)
        ok = gdi32.BitBlt(mem_dc, 0, 0, width, height, screen_dc, left, top, 0x00CC0020)
        gdi32.SelectObject(mem_dc, old)
        if not ok:
            raise RuntimeError("BitBlt failed")
        return _dib_to_bgr(mem_dc, bitmap, width, height)
    finally:
        gdi32.DeleteObject(bitmap)
        gdi32.DeleteDC(mem_dc)
        user32.ReleaseDC(0, screen_dc)


def _client_crop_bounds(
    window_rect: tuple[int, int, int, int],
    client_rect: tuple[int, int, int, int],
) -> tuple[int, int, int, int] | None:
    """Client crop inside a full-window image, or None when malformed."""
    wleft, wtop, wwidth, wheight = window_rect
    cleft, ctop, cwidth, cheight = client_rect
    if wwidth <= 0 or wheight <= 0 or cwidth <= 0 or cheight <= 0:
        return None
    offset_x = cleft - wleft
    offset_y = ctop - wtop
    if (
        offset_x < 0
        or offset_y < 0
        or offset_x + cwidth > wwidth
        or offset_y + cheight > wheight
    ):
        return None
    return int(offset_x), int(offset_y), int(cwidth), int(cheight)


class WindowCapture:
    """Grab BGR frames of a window's client area.

    ``PrintWindow`` with ``PW_RENDERFULLCONTENT`` captures the rendered client
    even when it is occluded; if that yields a black image (minimised window,
    unsupported renderer, ...) the grabber falls back to a screen BitBlt of
    the client rectangle.
    """

    def __init__(self, hwnd: int) -> None:
        _require_windows()
        if not user32.IsWindow(hwnd):
            raise ValueError(f"invalid window handle: {hwnd}")
        self.hwnd = int(hwnd)
        self._screen_dc = user32.GetDC(self.hwnd)
        if not self._screen_dc:
            raise RuntimeError("GetDC(hwnd) failed")
        self._mem_dc = gdi32.CreateCompatibleDC(self._screen_dc)
        self._bitmap = None
        self._width = 0
        self._height = 0

    def _ensure_bitmap(self, width: int, height: int) -> None:
        if self._bitmap is not None and (width, height) == (self._width, self._height):
            return
        if self._bitmap is not None:
            gdi32.DeleteObject(self._bitmap)
        self._bitmap = gdi32.CreateCompatibleBitmap(self._screen_dc, width, height)
        if not self._bitmap:
            raise RuntimeError("CreateCompatibleBitmap failed")
        self._width, self._height = width, height

    def _print_window(self, width: int, height: int) -> np.ndarray | None:
        self._ensure_bitmap(width, height)
        old = gdi32.SelectObject(self._mem_dc, self._bitmap)
        try:
            printed = user32.PrintWindow(
                self.hwnd, self._mem_dc, 2
            )  # PW_RENDERFULLCONTENT
        finally:
            gdi32.SelectObject(self._mem_dc, old)
        if not printed:
            return None
        frame = _dib_to_bgr(self._mem_dc, self._bitmap, width, height)
        if float(frame.mean()) <= 0.5:
            return None
        return frame

    def grab(self) -> np.ndarray:
        """Capture the client area as a ``(h, w, 3)`` uint8 BGR array.

        ``PrintWindow`` draws the whole native window (including any custom
        border) from the window origin, so capture the full window rectangle
        and crop the client area from it.  Capturing the full window into a
        client-sized bitmap shifted the image by the window border (e.g. 8 px)
        and clipped the opposite edge, breaking frame/frame mouse alignment.
        """
        rect = get_client_rect(self.hwnd)
        if rect is None:
            raise RuntimeError("game window is gone or minimised")
        left, top, width, height = rect
        window = get_window_rect(self.hwnd)
        scale = capture_raster_scale(self.hwnd)
        if window is not None:
            if scale != 1.0:

                def _raster(
                    values: tuple[int, int, int, int],
                ) -> tuple[int, int, int, int]:
                    x, y, w, h = values
                    return (
                        round(x * scale),
                        round(y * scale),
                        max(1, round(w * scale)),
                        max(1, round(h * scale)),
                    )

                window_r = _raster(window)
                rect_r = _raster(rect)
            else:
                window_r = window
                rect_r = rect
            crop = _client_crop_bounds(window_r, rect_r)
            if crop is not None:
                offset_x, offset_y, crop_w, crop_h = crop
                wwidth, wheight = window_r[2], window_r[3]
                full = self._print_window(wwidth, wheight)
                if full is not None:
                    return np.ascontiguousarray(
                        full[
                            offset_y : offset_y + crop_h,
                            offset_x : offset_x + crop_w,
                        ]
                    )
        # Fallback: client-sized capture (some window managers do not render
        # the border through PrintWindow), then screen BitBlt.
        if scale != 1.0:
            rwidth = max(1, round(width * scale))
            rheight = max(1, round(height * scale))
        else:
            rwidth, rheight = width, height
        frame = self._print_window(rwidth, rheight)
        if frame is not None:
            return frame
        return capture_screen(left, top, width, height)

    def close(self) -> None:
        if getattr(self, "_bitmap", None) is not None:
            gdi32.DeleteObject(self._bitmap)
            self._bitmap = None
        if getattr(self, "_mem_dc", None):
            gdi32.DeleteDC(self._mem_dc)
            self._mem_dc = None
        if getattr(self, "_screen_dc", None):
            user32.ReleaseDC(self.hwnd, self._screen_dc)
            self._screen_dc = None

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def __del__(self) -> None:
        if hasattr(self, "_mem_dc"):
            self.close()


def window_is_dpi_unaware(hwnd: int) -> bool:
    """True when ``hwnd`` belongs to a DPI-unaware window/process."""
    if not IS_WINDOWS or not hwnd:
        return False
    try:
        get_context = user32.GetWindowDpiAwarenessContext
        get_context.argtypes = [wt.HWND]
        get_context.restype = ctypes.c_void_p
        get_awareness = user32.GetAwarenessFromDpiAwarenessContext
        get_awareness.argtypes = [ctypes.c_void_p]
        get_awareness.restype = ctypes.c_int
        context = get_context(int(hwnd))
        if not context:
            return False
        return int(get_awareness(ctypes.c_void_p(context))) == 0
    except (OSError, AttributeError):
        return False


def capture_raster_scale(hwnd: int) -> float:
    """Scale from physical screen pixels to pixels ``PrintWindow`` renders.

    When this process is DPI-aware but the target window is DPI-unaware
    (RuneLite is normally DPI-unaware), ``PrintWindow`` renders the window at
    its virtualized logical size into the top-left of the bitmap instead of
    stretching it to physical pixels.  Callers must allocate/crop the capture
    using this scale so the raster matches the app's own logical coordinate
    space.  Returns ``1.0`` when no adjustment is needed.
    """
    scale = dpi_scale(int(hwnd))
    if scale > 1.0 and window_is_dpi_unaware(hwnd):
        return 1.0 / scale
    return 1.0


def capture_window(hwnd: int) -> np.ndarray:
    """One-shot capture of a window's client area."""
    with WindowCapture(hwnd) as capture:
        return capture.grab()
