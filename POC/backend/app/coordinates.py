"""Deterministic coordinate transforms between Vision Studio spaces.

Spaces
------
preview  : pixel inside the rendered preview element (CSS pixels of the <img> box,
           the element may letterbox the image inside its container).
image    : pixel inside the original captured frame (client-area screenshot, physical px).
roi      : pixel relative to a selected region of interest in image space.
client   : pixel relative to the target window's client area (physical px).
desktop  : absolute Windows desktop physical pixel (may be negative on multi-monitor).

The captured frame is the client-area screenshot, so when no cropping/scaling has occurred
image coordinates equal client coordinates; the helpers still apply the scale factor from
the captured bounds so resized captures are handled explicitly.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass


@dataclass(frozen=True)
class Size:
    width: int
    height: int


@dataclass(frozen=True)
class Point:
    x: float
    y: float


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
class Roi:
    x: int
    y: int
    width: int
    height: int


@dataclass(frozen=True)
class Letterbox:
    scale: float
    offset_x: float
    offset_y: float
    rendered_width: float
    rendered_height: float


def fit_contain(image: Size, container: Size) -> Letterbox:
    """Scale + offset used by object-fit: contain for an image in a preview box."""
    if image.width <= 0 or image.height <= 0:
        raise ValueError("Image size must be positive.")
    if container.width <= 0 or container.height <= 0:
        raise ValueError("Container size must be positive.")
    scale = min(container.width / image.width, container.height / image.height)
    rw = image.width * scale
    rh = image.height * scale
    return Letterbox(scale=scale, offset_x=(container.width - rw) / 2.0,
                     offset_y=(container.height - rh) / 2.0,
                     rendered_width=rw, rendered_height=rh)


def preview_to_image(point: Point, image: Size, container: Size, *, clamp: bool = False) -> Point | None:
    """Convert a preview pixel to an image pixel; returns None when outside the image."""
    box = fit_contain(image, container)
    ix = (point.x - box.offset_x) / box.scale
    iy = (point.y - box.offset_y) / box.scale
    if clamp:
        ix = max(0.0, min(float(image.width - 1), ix))
        iy = max(0.0, min(float(image.height - 1), iy))
        return Point(ix, iy)
    if not (0 <= ix <= image.width and 0 <= iy <= image.height):
        return None
    return Point(ix, iy)


def image_to_preview(point: Point, image: Size, container: Size) -> Point:
    box = fit_contain(image, container)
    return Point(box.offset_x + point.x * box.scale, box.offset_y + point.y * box.scale)


def image_to_roi(point: Point, roi: Roi) -> Point:
    return Point(point.x - roi.x, point.y - roi.y)


def roi_to_image(point: Point, roi: Roi) -> Point:
    return Point(point.x + roi.x, point.y + roi.y)


def image_to_client(point: Point, image: Size, bounds: Bounds) -> Point:
    """Image (captured frame) pixels -> target window client-area pixels."""
    sx = bounds.width / float(image.width)
    sy = bounds.height / float(image.height)
    return Point(point.x * sx, point.y * sy)


def client_to_image(point: Point, image: Size, bounds: Bounds) -> Point:
    sx = image.width / float(bounds.width)
    sy = image.height / float(bounds.height)
    return Point(point.x * sx, point.y * sy)


def client_to_desktop(point: Point, bounds: Bounds) -> Point:
    return Point(bounds.left + point.x, bounds.top + point.y)


def desktop_to_client(point: Point, bounds: Bounds) -> Point:
    return Point(point.x - bounds.left, point.y - bounds.top)


def inside_client(point: Point, bounds: Bounds) -> bool:
    return 0 <= point.x < bounds.width and 0 <= point.y < bounds.height


def resolve_spaces(
    point: Point,
    space: str,
    *,
    image: Size | None = None,
    container: Size | None = None,
    bounds: Bounds | None = None,
    roi: Roi | None = None,
) -> dict:
    """Resolve a point given in any named space into image/client/desktop/roi coordinates."""
    if space == "desktop":
        if bounds is None:
            raise ValueError("Window bounds are required for desktop coordinates.")
        desktop = point
        client = desktop_to_client(point, bounds)
    elif space == "client":
        if bounds is None:
            raise ValueError("Window bounds are required for client coordinates.")
        client = point
        desktop = client_to_desktop(point, bounds)
    elif space in ("image", "preview", "roi"):
        if image is None or bounds is None:
            raise ValueError("Image size and window bounds are required for image-space coordinates.")
        if space == "preview":
            if container is None:
                raise ValueError("Preview container size is required for preview coordinates.")
            img_pt = preview_to_image(point, image, container)
            if img_pt is None:
                raise ValueError("Preview point is outside the rendered image.")
        elif space == "roi":
            if roi is None:
                raise ValueError("ROI is required for roi coordinates.")
            img_pt = roi_to_image(point, roi)
        else:
            img_pt = point
        if not (0 <= img_pt.x < image.width and 0 <= img_pt.y < image.height):
            raise ValueError("Image point is outside the captured frame.")
        client = image_to_client(img_pt, image, bounds)
        desktop = client_to_desktop(client, bounds)
        if not inside_client(client, bounds):
            raise ValueError("Point is outside the target client area.")
        result = {
            "image": {"x": round(img_pt.x, 2), "y": round(img_pt.y, 2)},
            "client": {"x": round(client.x, 2), "y": round(client.y, 2)},
            "desktop": {"x": round(desktop.x, 2), "y": round(desktop.y, 2)},
        }
        if roi is not None:
            r = image_to_roi(img_pt, roi)
            result["roi"] = {"x": round(r.x, 2), "y": round(r.y, 2)}
        return result
    else:
        raise ValueError(f"Unknown coordinate space: {space}")
    if not inside_client(client, bounds):
        raise ValueError("Point is outside the target client area.")
    result = {
        "client": {"x": round(client.x, 2), "y": round(client.y, 2)},
        "desktop": {"x": round(desktop.x, 2), "y": round(desktop.y, 2)},
    }
    if image is not None:
        img_pt = client_to_image(client, image, bounds)
        result["image"] = {"x": round(img_pt.x, 2), "y": round(img_pt.y, 2)}
        if roi is not None:
            r = image_to_roi(img_pt, roi)
            result["roi"] = {"x": round(r.x, 2), "y": round(r.y, 2)}
    return result


def dpi_info(hwnd: int | None = None) -> dict:
    """Return DPI and scale for the process / window (best effort, Windows only)."""
    if sys.platform != "win32":
        return {"dpi": 96, "scale": 1.0, "aware": False}
    import ctypes

    try:
        user32 = ctypes.windll.user32
        dpi = 0
        if hwnd and hasattr(user32, "GetDpiForWindow"):
            dpi = int(user32.GetDpiForWindow(ctypes.c_void_p(int(hwnd))))
        if not dpi and hasattr(user32, "GetDpiForSystem"):
            dpi = int(user32.GetDpiForSystem())
        if not dpi:
            gdi32 = ctypes.windll.gdi32
            hdc = user32.GetDC(0)
            dpi = int(gdi32.GetDeviceCaps(hdc, 88)) or 96
            user32.ReleaseDC(0, hdc)
        return {"dpi": dpi, "scale": round(dpi / 96.0, 3), "aware": True}
    except (AttributeError, OSError, ValueError):
        return {"dpi": 96, "scale": 1.0, "aware": False}
