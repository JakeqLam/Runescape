"""Low-level mouse and keyboard injection via ``SendInput`` (ctypes only).

The bot uses absolute mouse moves (normalised to the primary monitor) so the
cursor lands exactly where the humanised path asks, independent of Windows
pointer acceleration.  Keyboard events use virtual-key codes, which Java AWT
(RuneLite) accepts for camera rotation keys.

Only call these while the game window is in the foreground; callers are
responsible for checking that (see :class:`opencvbot.antiban.HumanMouse`).
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os
import time

IS_WINDOWS = os.name == "nt"

#: Virtual-key codes used by the bot.
VK_LEFT = 0x25
VK_UP = 0x26
VK_RIGHT = 0x27
VK_DOWN = 0x28
VK_ESCAPE = 0x1B
VK_RETURN = 0x0D

_MOUSEEVENTF_MOVE = 0x0001
_MOUSEEVENTF_LEFTDOWN = 0x0002
_MOUSEEVENTF_LEFTUP = 0x0004
_MOUSEEVENTF_RIGHTDOWN = 0x0008
_MOUSEEVENTF_RIGHTUP = 0x0010
_MOUSEEVENTF_MIDDLEDOWN = 0x0020
_MOUSEEVENTF_MIDDLEUP = 0x0040
_MOUSEEVENTF_WHEEL = 0x0800
_MOUSEEVENTF_ABSOLUTE = 0x8000
_MOUSEEVENTF_VIRTUALDESK = 0x4000
_KEYEVENTF_KEYUP = 0x0002

_INPUT_MOUSE = 0
_INPUT_KEYBOARD = 1

_BUTTON_FLAGS = {
    "left": (_MOUSEEVENTF_LEFTDOWN, _MOUSEEVENTF_LEFTUP),
    "right": (_MOUSEEVENTF_RIGHTDOWN, _MOUSEEVENTF_RIGHTUP),
    "middle": (_MOUSEEVENTF_MIDDLEDOWN, _MOUSEEVENTF_MIDDLEUP),
}

if IS_WINDOWS:
    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _ULONG_PTR = ctypes.c_size_t

    class _MOUSEINPUT(ctypes.Structure):
        _fields_ = [
            ("dx", wt.LONG),
            ("dy", wt.LONG),
            ("mouseData", wt.DWORD),
            ("dwFlags", wt.DWORD),
            ("time", wt.DWORD),
            ("dwExtraInfo", _ULONG_PTR),
        ]

    class _KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", wt.WORD),
            ("wScan", wt.WORD),
            ("dwFlags", wt.DWORD),
            ("time", wt.DWORD),
            ("dwExtraInfo", _ULONG_PTR),
        ]

    class _HARDWAREINPUT(ctypes.Structure):
        _fields_ = [
            ("uMsg", wt.DWORD),
            ("wParamL", wt.WORD),
            ("wParamH", wt.WORD),
        ]

    class _INPUTUNION(ctypes.Union):
        _fields_ = [("mi", _MOUSEINPUT), ("ki", _KEYBDINPUT), ("hi", _HARDWAREINPUT)]

    class _INPUT(ctypes.Structure):
        _fields_ = [("type", wt.DWORD), ("u", _INPUTUNION)]

    _user32.SendInput.argtypes = [wt.UINT, ctypes.POINTER(_INPUT), ctypes.c_int]
    _user32.SendInput.restype = wt.UINT
    _user32.GetCursorPos.argtypes = [ctypes.POINTER(wt.POINT)]
    _user32.GetCursorPos.restype = wt.BOOL
    _user32.GetSystemMetrics.argtypes = [ctypes.c_int]
    _user32.GetSystemMetrics.restype = ctypes.c_int
    _user32.MapVirtualKeyW.argtypes = [wt.UINT, wt.UINT]
    _user32.MapVirtualKeyW.restype = wt.UINT


def _require_windows() -> None:
    if not IS_WINDOWS:
        raise RuntimeError("mouse/keyboard injection is only available on Windows")


def cursor_pos() -> tuple[int, int]:
    """Current cursor position in screen pixels."""
    _require_windows()
    point = wt.POINT()
    if not _user32.GetCursorPos(ctypes.byref(point)):
        raise OSError(ctypes.get_last_error(), "GetCursorPos failed")
    return int(point.x), int(point.y)


def screen_size() -> tuple[int, int]:
    """Primary monitor size in physical pixels."""
    _require_windows()
    return int(_user32.GetSystemMetrics(0)), int(_user32.GetSystemMetrics(1))


def _send_mouse(flags: int, dx: int = 0, dy: int = 0, data: int = 0) -> None:
    event = _INPUT(
        type=_INPUT_MOUSE,
        u=_INPUTUNION(
            mi=_MOUSEINPUT(
                dx=dx,
                dy=dy,
                mouseData=data,
                dwFlags=flags,
                time=0,
                dwExtraInfo=0,
            )
        ),
    )
    sent = _user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(_INPUT))
    if sent != 1:
        raise OSError(ctypes.get_last_error(), "SendInput (mouse) failed")


def _send_key(vk: int, up: bool) -> None:
    scan = _user32.MapVirtualKeyW(vk, 0)
    event = _INPUT(
        type=_INPUT_KEYBOARD,
        u=_INPUTUNION(
            ki=_KEYBDINPUT(
                wVk=vk,
                wScan=scan,
                dwFlags=_KEYEVENTF_KEYUP if up else 0,
                time=0,
                dwExtraInfo=0,
            )
        ),
    )
    sent = _user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(_INPUT))
    if sent != 1:
        raise OSError(ctypes.get_last_error(), "SendInput (keyboard) failed")


def virtual_screen_rect() -> tuple[int, int, int, int]:
    """Virtual desktop ``(left, top, width, height)`` in physical pixels."""
    _require_windows()
    return (
        int(_user32.GetSystemMetrics(76)),  # SM_XVIRTUALSCREEN
        int(_user32.GetSystemMetrics(77)),  # SM_YVIRTUALSCREEN
        int(_user32.GetSystemMetrics(78)),  # SM_CXVIRTUALSCREEN
        int(_user32.GetSystemMetrics(79)),  # SM_CYVIRTUALSCREEN
    )


def move_absolute(x: int, y: int) -> None:
    """Move the cursor to a physical desktop pixel on any monitor."""
    _require_windows()
    left, top, width, height = virtual_screen_rect()
    if width <= 0 or height <= 0:
        width, height = screen_size()
        left, top = 0, 0
    clamped_x = max(left, min(left + width - 1, int(x)))
    clamped_y = max(top, min(top + height - 1, int(y)))
    nx = round((clamped_x - left) * 65535 / max(1, width - 1))
    ny = round((clamped_y - top) * 65535 / max(1, height - 1))
    _send_mouse(
        _MOUSEEVENTF_MOVE | _MOUSEEVENTF_ABSOLUTE | _MOUSEEVENTF_VIRTUALDESK,
        nx,
        ny,
    )


def mouse_down(button: str = "left") -> None:
    _require_windows()
    _send_mouse(_BUTTON_FLAGS[button][0])


def wheel(delta: int) -> None:
    """Send a vertical mouse-wheel notch (positive = up, negative = down)."""
    _require_windows()
    value = int(delta)
    _send_mouse(_MOUSEEVENTF_WHEEL, data=value & 0xFFFFFFFF)


def mouse_up(button: str = "left") -> None:
    _require_windows()
    _send_mouse(_BUTTON_FLAGS[button][1])


def click(button: str = "left", hold: float = 0.06) -> None:
    """Press and release a mouse button at the current cursor position."""
    mouse_down(button)
    time.sleep(max(0.01, hold))
    mouse_up(button)


def key_down(vk: int) -> None:
    _require_windows()
    _send_key(vk, up=False)


def key_up(vk: int) -> None:
    _require_windows()
    _send_key(vk, up=True)


def press_key(vk: int, hold: float = 0.08) -> None:
    key_down(vk)
    time.sleep(max(0.01, hold))
    key_up(vk)
