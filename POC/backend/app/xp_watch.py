"""XP tracker watcher used by the click loop.

Detects the RuneLite XP tracker panel without depending on the skill icon, so any
trained skill (e.g. Strength fist, Hitpoints heart) triggers the same safe response.
The reference panel template supplies the panel background colour; a candidate panel
is validated by its uniform background, the dark/gold progress bar underneath and
white numeric digits in the value area. When XP numbers are visible, the click loop
becomes inactive (sleeps without clicking).
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np

TEMPLATE_PATH = Path(__file__).resolve().with_name("xp_template.png")
DIGIT_WHITE_MIN = 40
PANEL_MIN_WIDTH = 200
PANEL_MAX_WIDTH = 320
PANEL_MIN_HEIGHT = 35
PANEL_MAX_HEIGHT = 75
PANEL_ASPECT_MIN = 2.8
PANEL_ASPECT_MAX = 7.5
BG_TOLERANCE = 14
BAR_DARK_MAX = 40
BAR_GOLD_MIN_R = 110
BAR_GOLD_MIN_G = 80
BAR_GOLD_MAX_B = 60
BAR_OK_MIN = 0.75
BAR_DARK_MIN = 0.15


@lru_cache(maxsize=1)
def _panel_bg() -> np.ndarray:
    template = cv2.imread(str(TEMPLATE_PATH))
    if template is None:
        raise RuntimeError("Cannot load XP tracker template.")
    return np.median(template[5:55, 110:165].reshape(-1, 3), axis=0).astype(np.int16)


def _validate_candidate(img: np.ndarray, mask: np.ndarray, x: int, y: int, w: int, h: int) -> dict | None:
    height, width = img.shape[:2]
    if x + w > width or y + h + 15 > height:
        return None
    fill = float((mask[y:y + h, x:x + w] > 0).mean())
    if fill < 0.45:
        return None
    bar = img[y + h + 1:y + h + 9, x:x + w]
    b = bar[:, :, 0].astype(np.int16)
    g = bar[:, :, 1].astype(np.int16)
    r = bar[:, :, 2].astype(np.int16)
    dark = np.maximum(np.maximum(b, g), r) < BAR_DARK_MAX
    gold = (r > BAR_GOLD_MIN_R) & (g > BAR_GOLD_MIN_G) & (b < BAR_GOLD_MAX_B)
    bar_ok = float((dark | gold).mean())
    dark_frac = float(dark.mean())
    if bar_ok < BAR_OK_MIN or dark_frac < BAR_DARK_MIN:
        return None
    dy0 = y + 14
    dy1 = min(height, y + min(h, 56))
    dx0 = x + int(w * 0.55)
    dx1 = x + w
    digits = img[dy0:dy1, dx0:dx1]
    if digits.size == 0:
        return None
    hsv = cv2.cvtColor(digits, cv2.COLOR_BGR2HSV)
    white = int(((hsv[:, :, 2] > 190) & (hsv[:, :, 1] < 75)).sum())
    return {
        "found": True,
        "xp_visible": white >= DIGIT_WHITE_MIN,
        "score": round(bar_ok, 3),
        "digits_pixels": white,
        "bbox": [x, y, x + w, y + h],
    }


def detect_xp(image: np.ndarray) -> dict:
    """Find the XP tracker panel and check whether numeric XP digits are shown."""
    started = perf_counter()
    bg = _panel_bg()
    diff = np.abs(image.astype(np.int16) - bg).max(axis=2)
    mask = (diff <= BG_TOLERANCE).astype(np.uint8) * 255
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((1, 35), np.uint8))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((33, 1), np.uint8))
    n, _labels, stats, _centroids = cv2.connectedComponentsWithStats(mask, 8)
    result = {"found": False, "xp_visible": False, "score": 0.0, "digits_pixels": 0,
              "bbox": None, "elapsed_ms": 0.0}
    for i in range(1, n):
        x, y, w, h = (int(v) for v in stats[i][:4])
        if not (PANEL_MIN_WIDTH <= w <= PANEL_MAX_WIDTH and PANEL_MIN_HEIGHT <= h <= PANEL_MAX_HEIGHT):
            continue
        if not (PANEL_ASPECT_MIN <= w / h <= PANEL_ASPECT_MAX):
            continue
        found = _validate_candidate(image, mask, x, y, w, h)
        if found is not None:
            result.update(found)
            result["elapsed_ms"] = round((perf_counter() - started) * 1000, 2)
            if result["xp_visible"] or result["digits_pixels"] > 0:
                return result
    result["elapsed_ms"] = round((perf_counter() - started) * 1000, 2)
    return result
