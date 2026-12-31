"""Logical-canvas coordinate mapping for RuneLite's Stretched Mode.

The Target Lens plugin reports canvas coordinates in the game's *logical*
canvas space (Fixed - Classic is 765x503; resizable is whatever size the
client reports).  Normally the AWT canvas is exactly that size, so logical
screen coordinates are real screen pixels.

RuneLite's **Stretched Mode** plugin (and display scaling) can render the same
logical canvas into a larger AWT canvas component, e.g. 765x503 logical drawn
into an actual 1092x718 ``SunAwtCanvas``.  The plugin keeps exporting
765x503 coordinates while the rendered game (and its hover tooltip bitmap) is
scaled up.  This module supplies:

* :class:`CanvasTransform` - maps logical screen coordinates to real screen
  pixels and converts raw captured client frames back into the logical canvas
  layout (downscaling the stretched canvas to ``canvas.w x canvas.h`` at the
  same frame offset), so the rest of the bot's vision, HUD exclusion and
  tooltip-matching code keeps working in logical coordinates.
* :class:`ScaledMouse` - wraps a real mouse implementation so calls using
  logical screen pixels land on the correct stretched canvas pixels.
* :class:`NormalizedCapture` - wraps a frame grabber and returns logical-space
  frames.
"""

from __future__ import annotations

import time
from typing import Any

import cv2
import numpy as np

from opencvbot import win32

#: How long to cache the window/canvas geometry before re-querying Win32.
_GEOMETRY_TTL = 0.12


class CanvasTransform:
    """Translate between logical Target Lens canvas pixels and real pixels."""

    def __init__(self, hwnd: int, feed: Any | None = None) -> None:
        self.hwnd = int(hwnd)
        self.feed = feed
        self._logical_size: tuple[int, int] = (0, 0)
        self._canvas_screen: tuple[int, int] | None = None
        self._actual: tuple[int, int, int, int] | None = None
        self._client: tuple[int, int, int, int] | None = None
        self._dpi_scale = 1.0
        self._refreshed = 0.0

    def observe(self, snapshot: Any | None) -> None:
        """Update logical canvas geometry from a Target Lens snapshot."""
        if snapshot is None:
            return
        width = int(getattr(snapshot, "canvas_w", 0) or 0)
        height = int(getattr(snapshot, "canvas_h", 0) or 0)
        if width > 0 and height > 0:
            self._logical_size = (width, height)
        canvas_screen = getattr(snapshot, "canvas_screen", None)
        if canvas_screen is not None:
            self._canvas_screen = (int(canvas_screen[0]), int(canvas_screen[1]))

    def _refresh(self, *, force: bool = False) -> None:
        now = time.monotonic()
        if (
            not force
            and self._actual is not None
            and now - self._refreshed < _GEOMETRY_TTL
        ):
            return
        if self.feed is not None:
            try:
                snapshot = self.feed.read()
            except Exception:  # noqa: BLE001 - geometry must never crash input
                snapshot = None
            self.observe(snapshot)
        try:
            canvas = win32.find_game_canvas(self.hwnd)
        except Exception:  # noqa: BLE001
            canvas = None
        if canvas is not None:
            _, left, top, width, height = canvas
            if width > 0 and height > 0:
                self._actual = (int(left), int(top), int(width), int(height))
        try:
            client = win32.get_client_rect(self.hwnd)
        except Exception:  # noqa: BLE001
            client = None
        if client is not None:
            self._client = tuple(int(value) for value in client)  # type: ignore[assignment]
        self._dpi_scale = self._effective_dpi_scale()
        self._refreshed = time.monotonic()

    def _effective_dpi_scale(self) -> float:
        """DPI scale separating physical Win32 coords from the capture raster.

        The process may be DPI-aware (physical Win32 rectangles) while the
        RuneLite JVM is DPI-unaware on a scaled monitor (feed/capture
        coordinates are virtualized).  ``capture_raster_scale(hwnd)`` mirrors
        exactly what :class:`opencvbot.win32.WindowCapture` uses for the
        window's monitor, so identity is kept for tests and unscaled setups.
        """
        if self._actual is None:
            return 1.0
        try:
            raster = win32.capture_raster_scale(self.hwnd)
        except Exception:  # noqa: BLE001 - fake hwnd in offline tests
            return 1.0
        if 0.0 < raster < 1.0:
            return 1.0 / raster
        return 1.0

    def logical_client_rect(
        self, rect: tuple[int, int, int, int]
    ) -> tuple[int, int, int, int]:
        """Convert a physical Win32 client rect to feed/logical screen pixels."""
        self._refresh()
        scale = self._dpi_scale if self._dpi_scale > 0 else 1.0
        left, top, width, height = (int(value) for value in rect[:4])
        if scale == 1.0:
            return left, top, width, height
        return win32.virtualize_rect(self.hwnd, (left, top, width, height), scale)

    def _logical_origin(self) -> tuple[int, int]:
        if self._canvas_screen is not None:
            return self._canvas_screen
        if self._actual is not None:
            scale = self._dpi_scale if self._dpi_scale > 0 else 1.0
            if scale > 1.0:
                vx, vy = win32.physical_to_virtual_point(
                    self.hwnd, self._actual[0], self._actual[1], scale
                )
                return (round(vx), round(vy))
            return (self._actual[0], self._actual[1])
        return (0, 0)

    def scale(self) -> tuple[float, float]:
        """Actual canvas pixels per logical canvas pixel."""
        self._refresh()
        if (
            self._actual is None
            or self._logical_size[0] <= 0
            or self._logical_size[1] <= 0
        ):
            return (1.0, 1.0)
        _al, _at, actual_w, actual_h = self._actual
        logical_w, logical_h = self._logical_size
        return (actual_w / logical_w, actual_h / logical_h)

    def logical_to_screen(self, x: float, y: float) -> tuple[int, int]:
        """Map logical screen pixel (feed coordinates) to real screen pixels."""
        self._refresh()
        if (
            self._actual is None
            or self._logical_size[0] <= 0
            or self._logical_size[1] <= 0
        ):
            return round(x), round(y)
        left, top, actual_w, actual_h = self._actual
        logical_w, logical_h = self._logical_size
        origin_x, origin_y = self._logical_origin()
        return (
            round(left + (float(x) - origin_x) * actual_w / logical_w),
            round(top + (float(y) - origin_y) * actual_h / logical_h),
        )

    def screen_to_logical(self, x: float, y: float) -> tuple[int, int]:
        """Map real screen pixels back to logical screen pixels (feed space)."""
        self._refresh()
        if (
            self._actual is None
            or self._logical_size[0] <= 0
            or self._logical_size[1] <= 0
        ):
            return round(x), round(y)
        left, top, actual_w, actual_h = self._actual
        logical_w, logical_h = self._logical_size
        origin_x, origin_y = self._logical_origin()
        return (
            round(origin_x + (float(x) - left) * logical_w / actual_w),
            round(origin_y + (float(y) - top) * logical_h / actual_h),
        )

    def normalize_frame(self, frame: np.ndarray | None) -> np.ndarray | None:
        """Downscale a raw client capture into the logical canvas layout.

        In normal resizable/fixed mode the AWT canvas already equals the
        logical canvas, so the original frame is returned untouched.  Under
        Stretched Mode the actual canvas region is resized back to
        ``canvas.w x canvas.h`` and pasted at the canvas position inside the
        client frame; the rest of the frame is blanked so RuneLite sidebar
        pixels cannot be mistaken for game content.
        """
        if frame is None:
            return None
        self._refresh()
        if (
            self._actual is None
            or self._client is None
            or self._logical_size[0] <= 0
            or self._logical_size[1] <= 0
        ):
            return frame
        actual_left, actual_top, actual_w, actual_h = self._actual
        logical_w, logical_h = self._logical_size
        client_left, client_top, client_w, client_h = self._client
        origin_x, origin_y = self._logical_origin()
        scale = self._dpi_scale if self._dpi_scale > 0 else 1.0
        if scale != 1.0:
            # This process is DPI-aware while RuneLite is DPI-unaware.  Win32
            # reports physical rectangles, but the window renders (and
            # PrintWindow captures) at its virtualized logical resolution.
            # Convert both rectangles into that frame-raster space, scaling
            # relative to the monitor origin so negative secondary-monitor
            # coordinates map correctly too.
            actual_left_f, actual_top_f = win32.physical_to_virtual_point(
                self.hwnd, actual_left, actual_top, scale
            )
            client_left_f, client_top_f = win32.physical_to_virtual_point(
                self.hwnd, client_left, client_top, scale
            )
            actual_left_r = round(actual_left_f)
            actual_top_r = round(actual_top_f)
            actual_w_r = max(1, round(actual_w / scale))
            actual_h_r = max(1, round(actual_h / scale))
            if abs(actual_w_r - logical_w) <= 2 and abs(actual_h_r - logical_h) <= 2:
                # Not Stretched Mode: the canvas is already logical-sized in
                # the capture raster, so snap away physical rounding noise.
                actual_left_r = round(origin_x)
                actual_top_r = round(origin_y)
                actual_w_r = logical_w
                actual_h_r = logical_h
            client_left_r = round(client_left_f)
            client_top_r = round(client_top_f)
            client_w_r = max(1, round(client_w / scale))
            client_h_r = max(1, round(client_h / scale))
        else:
            actual_left_r, actual_top_r = actual_left, actual_top
            actual_w_r, actual_h_r = actual_w, actual_h
            client_left_r, client_top_r = client_left, client_top
            client_w_r, client_h_r = client_w, client_h
        src_x = actual_left_r - client_left_r
        src_y = actual_top_r - client_top_r
        dst_x = round(origin_x - client_left_r)
        dst_y = round(origin_y - client_top_r)
        frame_h, frame_w = frame.shape[:2]
        out_w = max(1, client_w_r)
        out_h = max(1, client_h_r)
        if (src_x, src_y, actual_w_r, actual_h_r) == (
            dst_x,
            dst_y,
            logical_w,
            logical_h,
        ) and (frame_w, frame_h) == (out_w, out_h):
            return frame
        if (
            src_x < 0
            or src_y < 0
            or src_x + actual_w_r > frame_w
            or src_y + actual_h_r > frame_h
            or dst_x < 0
            or dst_y < 0
            or dst_x + logical_w > out_w
            or dst_y + logical_h > out_h
        ):
            # Geometry does not fit the captured client frame (e.g. capture
            # fallback from a partially off-screen window): keep the raw frame
            # rather than producing a misaligned crop.
            return frame
        region = frame[src_y : src_y + actual_h_r, src_x : src_x + actual_w_r]
        interpolation = (
            cv2.INTER_AREA
            if actual_w_r >= logical_w and actual_h_r >= logical_h
            else cv2.INTER_LINEAR
        )
        scaled = cv2.resize(
            region, (int(logical_w), int(logical_h)), interpolation=interpolation
        )
        out = np.zeros((out_h, out_w, 3), dtype=frame.dtype)
        out[dst_y : dst_y + logical_h, dst_x : dst_x + logical_w] = scaled
        return out


class NormalizedCapture:
    """Frame grabber wrapper that returns logical-canvas frames."""

    def __init__(self, inner: Any, transform: CanvasTransform) -> None:
        self._inner = inner
        self._transform = transform

    def grab(self) -> np.ndarray:
        return self._transform.normalize_frame(self._inner.grab())

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)


class ScaledMouse:
    """Mouse proxy accepting logical screen pixels for a stretched canvas."""

    def __init__(self, inner: Any, transform: CanvasTransform) -> None:
        self._inner = inner
        self._transform = transform

    @property
    def _pos(self) -> tuple[int, int] | None:
        pos = getattr(self._inner, "_pos", None)
        if pos is None:
            try:
                pos = win32.cursor_position()
            except Exception:  # noqa: BLE001
                return None
        if pos is None:
            return None
        return self._transform.screen_to_logical(pos[0], pos[1])

    def move_to(self, x: int, y: int, **kwargs: Any) -> bool:
        ax, ay = self._transform.logical_to_screen(x, y)
        return bool(self._inner.move_to(ax, ay, **kwargs))

    def hover(self, x: int, y: int, *, speed: float | None = None) -> bool:
        ax, ay = self._transform.logical_to_screen(x, y)
        return bool(self._inner.hover(ax, ay, speed=speed))

    def click(self, x: int, y: int, **kwargs: Any) -> bool:
        ax, ay = self._transform.logical_to_screen(x, y)
        return bool(self._inner.click(ax, ay, **kwargs))

    def click_fast(self, x: int, y: int, **kwargs: Any) -> bool:
        ax, ay = self._transform.logical_to_screen(x, y)
        return bool(self._inner.click_fast(ax, ay, **kwargs))

    def wheel(self, x: int, y: int, delta: int, **kwargs: Any) -> bool:
        ax, ay = self._transform.logical_to_screen(x, y)
        inner = getattr(self._inner, "wheel", None)
        if inner is None:
            return False
        return bool(inner(ax, ay, delta, **kwargs))

    def click_current(self, *args: Any, **kwargs: Any) -> bool:
        return bool(self._inner.click_current(*args, **kwargs))

    def drift(self, *args: Any, **kwargs: Any) -> bool:
        return bool(self._inner.drift(*args, **kwargs))

    def middle_drag(self, x: int, y: int, dx: int, dy: int) -> bool:
        ax, ay = self._transform.logical_to_screen(x, y)
        scale_x, scale_y = self._transform.scale()
        return bool(
            self._inner.middle_drag(ax, ay, round(dx * scale_x), round(dy * scale_y))
        )

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)


def wrap_for_canvas(
    hwnd: int,
    *,
    capture: Any,
    mouse: Any,
    feed: Any | None = None,
    scanner: Any | None = None,
) -> tuple[CanvasTransform, Any, Any]:
    """Wrap a capture/mouse pair with logical-canvas coordinate mapping."""
    transform = CanvasTransform(hwnd, feed)
    normalized_capture = (
        NormalizedCapture(capture, transform) if capture is not None else capture
    )
    scaled_mouse = ScaledMouse(mouse, transform) if mouse is not None else mouse
    if scanner is not None:
        if hasattr(scanner, "grab"):
            scanner.grab = normalized_capture.grab  # type: ignore[union-attr]
        if hasattr(scanner, "mouse"):
            scanner.mouse = scaled_mouse  # type: ignore[union-attr]
    return transform, normalized_capture, scaled_mouse
