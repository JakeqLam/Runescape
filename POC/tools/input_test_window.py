"""Controlled local Win32 test window that records delivered mouse messages.

Run:
    uv run --locked python tools/input_test_window.py --log tools/input_events.jsonl

It logs WM_MOUSEMOVE, button, and wheel messages (client coordinates from wParam/lParam)
as JSON lines so compatibility of window-targeted messages can be measured without touching
any other application.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import sys
import time
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT), ("style", wintypes.UINT), ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON), ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR), ("hIconSm", wintypes.HICON),
    ]


class PAINTSTRUCT(ctypes.Structure):
    _fields_ = [("hdc", wintypes.HDC), ("fErase", wintypes.BOOL), ("rcPaint", wintypes.RECT),
                ("fRestore", wintypes.BOOL), ("fIncUpdate", wintypes.BOOL),
                ("rgbReserved", ctypes.c_byte * 32)]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--log", default="tools/input_events.jsonl")
    parser.add_argument("--x", type=int, default=200)
    parser.add_argument("--y", type=int, default=200)
    parser.add_argument("--width", type=int, default=420)
    parser.add_argument("--height", type=int, default=300)
    parser.add_argument("--title", default="Vision Studio Input Test")
    parser.add_argument("--topmost", action="store_true")
    args = parser.parse_args()

    user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.DefWindowProcW.restype = LRESULT
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.CreateWindowExW.argtypes = [
        wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
    ]
    user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
    user32.RegisterClassExW.restype = wintypes.ATOM
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]

    log = open(args.log, "a", encoding="utf-8")
    state = {"hwnd": 0, "moves": 0}

    def emit(kind: str, **extra) -> None:
        record = {"type": kind, "time": round(time.time(), 4), "hwnd": state["hwnd"], **extra}
        log.write(json.dumps(record) + "\n")
        log.flush()

    def client_point(lparam: int) -> tuple[int, int]:
        x = ctypes.c_short(lparam & 0xFFFF).value
        y = ctypes.c_short((lparam >> 16) & 0xFFFF).value
        return int(x), int(y)

    def wndproc(hwnd, msg, wparam, lparam):
        if msg == 0x0002:  # WM_DESTROY
            user32.PostQuitMessage(0)
            return 0
        if msg == 0x0200:  # WM_MOUSEMOVE
            state["moves"] += 1
            x, y = client_point(lparam)
            emit("move", x=x, y=y)
            return 0
        if msg in (0x0201, 0x0202, 0x0204, 0x0205, 0x0207, 0x0208):
            names = {0x0201: "lbutton_down", 0x0202: "lbutton_up", 0x0204: "rbutton_down",
                     0x0205: "rbutton_up", 0x0207: "mbutton_down", 0x0208: "mbutton_up"}
            x, y = client_point(lparam)
            emit(names[msg], x=x, y=y, wparam=int(wparam))
            return 0
        if msg in (0x020A, 0x020E):  # WM_MOUSEWHEEL / WM_MOUSEHWHEEL (screen coords in lParam)
            delta = ctypes.c_short((wparam >> 16) & 0xFFFF).value
            sx = ctypes.c_short(lparam & 0xFFFF).value
            sy = ctypes.c_short((lparam >> 16) & 0xFFFF).value
            emit("wheel" if msg == 0x020A else "hwheel", delta=int(delta), screen_x=int(sx), screen_y=int(sy))
            return 0
        if msg == 0x000F:  # WM_PAINT
            ps = PAINTSTRUCT()
            hdc = user32.BeginPaint(hwnd, ctypes.byref(ps))
            rect = wintypes.RECT()
            user32.GetClientRect(hwnd, ctypes.byref(rect))
            brush = gdi32.CreateSolidBrush(0x0038241B)
            user32.FillRect(hdc, ctypes.byref(rect), brush)
            gdi32.DeleteObject(brush)
            gdi32.SetBkMode(hdc, 1)
            gdi32.SetTextColor(hdc, 0x00DFF4BA)
            text = "Vision Studio Input Test\nMouse messages are logged, not forwarded."
            user32.DrawTextW(hdc, text, -1, ctypes.byref(rect), 0x00000004 | 0x00000001)
            user32.EndPaint(hwnd, ctypes.byref(ps))
            return 0
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    proc = WNDPROC(wndproc)
    hinst = kernel32.GetModuleHandleW(None)
    cls = WNDCLASSEXW()
    cls.cbSize = ctypes.sizeof(WNDCLASSEXW)
    cls.style = 0x0002 | 0x0001  # CS_HREDRAW | CS_VREDRAW
    cls.lpfnWndProc = proc
    cls.hInstance = hinst
    cls.hCursor = user32.LoadCursorW(None, ctypes.c_void_p(32512))
    cls.lpszClassName = "VisionStudioInputTest"
    if not user32.RegisterClassExW(ctypes.byref(cls)):
        raise OSError("RegisterClassExW failed")
    style = 0x00CF0000 | 0x10000000  # WS_OVERLAPPEDWINDOW | WS_VISIBLE
    if args.topmost:
        style |= 0x00000008  # WS_EX_TOPMOST handled separately
    hwnd = user32.CreateWindowExW(0x8 if args.topmost else 0, "VisionStudioInputTest", args.title,
                                  style, args.x, args.y, args.width, args.height, None, None, hinst, None)
    state["hwnd"] = int(hwnd)
    origin = wintypes.POINT(0, 0)
    user32.ClientToScreen(hwnd, ctypes.byref(origin))
    rect = wintypes.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(rect))
    user32.ShowWindow(hwnd, 5)
    user32.UpdateWindow(hwnd)
    emit("ready", client_x=int(origin.x), client_y=int(origin.y),
         width=int(rect.right - rect.left), height=int(rect.bottom - rect.top),
         title=args.title, pid=ctypes.windll.kernel32.GetCurrentProcessId())

    msg = wintypes.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))
    sys.exit(0)


if __name__ == "__main__":
    main()
