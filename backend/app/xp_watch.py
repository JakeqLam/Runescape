"""XP tracker watcher used by the click loop.

Watches the RuneLite XP tracker panel (reference: the user's saved "1,240" box).
The panel is located by template matching its stable left part (skill icon + frame);
if the panel with numeric digits is visible, XP is being gained, so the script should
sleep and become inactive.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np

TEMPLATE_PATH = Path(__file__).resolve().with_name("xp_template.png")
MATCH_THRESHOLD = 0.72
DIGIT_WHITE_MIN = 40


@lru_cache(maxsize=1)
def _template() -> np.ndarray:
    img = cv2.imread(str(TEMPLATE_PATH))
    if img is None:
        raise RuntimeError("Cannot load XP tracker template.")
    return img


def detect_xp(image: np.ndarray, threshold: float = MATCH_THRESHOLD) -> dict:
    """Locate the XP tracker panel and check whether numeric digits are shown."""
    started = perf_counter()
    tpl = _template()
    th, tw = tpl.shape[:2]
    if image.shape[0] < th or image.shape[1] < tw:
        return {"found": False, "xp_visible": False, "score": 0.0, "digits_pixels": 0,
                "bbox": None, "elapsed_ms": 0.0}
    res = cv2.matchTemplate(image, tpl, cv2.TM_CCOEFF_NORMED)
    _min_v, max_v, _min_l, max_l = cv2.minMaxLoc(res)
    found = float(max_v) >= threshold
    result = {"found": found, "xp_visible": False, "score": round(float(max_v), 3),
              "digits_pixels": 0, "bbox": None,
              "elapsed_ms": round((perf_counter() - started) * 1000, 2)}
    if not found:
        return result
    x, y = int(max_l[0]), int(max_l[1])
    result["bbox"] = [x, y, x + tw + 95, y + th]
    # Digit region to the right of the icon template: "1,240"-style white numbers.
    dx0 = x + tw
    dx1 = min(image.shape[1], x + tw + 95)
    dy0 = y + 18
    dy1 = min(image.shape[0], y + 56)
    if dx1 > dx0 and dy1 > dy0:
        hsv = cv2.cvtColor(image[dy0:dy1, dx0:dx1], cv2.COLOR_BGR2HSV)
        white = ((hsv[:, :, 2] > 190) & (hsv[:, :, 1] < 75)).astype(np.uint8)
        count = int(white.sum())
        result["digits_pixels"] = count
        result["xp_visible"] = count >= DIGIT_WHITE_MIN
    return result
