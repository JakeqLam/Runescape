"""Shared client-area capture used by preview and lossless asset capture."""
from __future__ import annotations

from dataclasses import asdict

import cv2
import numpy as np

from .windows import Bounds, CaptureError, WindowService

MAX_CAPTURE_PIXELS = 16_000_000


def grab_client_area(service: WindowService, window_id: str, pid: int) -> tuple[np.ndarray, Bounds]:
    """Validate a window and grab its visible client-area pixels with MSS."""
    bounds = service.resolve(window_id, pid)
    if bounds.width * bounds.height > MAX_CAPTURE_PIXELS:
        raise CaptureError("Client area exceeds the 16 megapixel preview limit.")
    # MSS captures visible desktop pixels, not occluded window contents.
    import mss

    with mss.MSS() as screen:
        virtual = screen.monitors[0]
        desktop = Bounds(virtual["left"], virtual["top"], virtual["width"], virtual["height"])
        if not bounds.within(desktop):
            raise CaptureError("Client area is outside the visible desktop. Reposition the window.")
        frame = np.asarray(screen.grab(asdict(bounds)))
    return cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR), bounds
