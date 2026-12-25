"""Lightweight ground-item (bones) detector for post-kill looting."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np

from .runelite_auth import detect_canvas_width

TEMPLATE_PATH = Path(__file__).resolve().with_name("loot_templates.npz")
BONE_THRESHOLD = 0.70
MAX_CANDIDATES = 5


@lru_cache(maxsize=1)
def _bone_template() -> np.ndarray:
    return np.load(TEMPLATE_PATH)["bone_shape"].astype(np.float32)


def detect_bones(image: np.ndarray, *, threshold: float = BONE_THRESHOLD,
                 max_candidates: int = MAX_CANDIDATES,
                 canvas_width: int | None = None) -> list[dict]:
    """Find white bones sprites in the game canvas (candidates still require UpText gate)."""
    started = perf_counter()
    if image is None or image.ndim != 3 or image.size == 0:
        return []
    height, width = image.shape[:2]
    template = _bone_template()
    th, tw = template.shape[:2]
    cw = int(canvas_width) if canvas_width is not None else detect_canvas_width(image)
    if cw <= tw or height <= th:
        return []
    # If the detected sidebar split is implausible, search the whole frame.
    if width - cw < 80:
        cw = width
    region = image[:, :min(cw, width)]
    hsv = cv2.cvtColor(region, cv2.COLOR_BGR2HSV)
    mask = ((hsv[:, :, 2] > 130) & (hsv[:, :, 1] < 80)).astype(np.float32)
    if mask.shape[0] < th or mask.shape[1] < tw or float(mask.sum()) <= 0:
        return []
    scores = cv2.matchTemplate(mask, template, cv2.TM_CCOEFF_NORMED)
    dil = cv2.dilate(scores, np.ones((21, 21), np.uint8))
    ys, xs = np.where((scores >= dil - 1e-6) & (scores >= threshold))
    candidates: list[dict] = []
    for y, x in zip(ys.tolist(), xs.tolist()):
        candidates.append({
            "bbox": [int(x), int(y), int(x + tw), int(y + th)],
            "center": [round(float(x + tw / 2.0), 1), round(float(y + th / 2.0), 1)],
            "score": round(float(scores[y, x]), 3),
        })
    candidates.sort(key=lambda item: -item["score"])
    # Suppress near-duplicate peaks.
    out: list[dict] = []
    for item in candidates:
        cx, cy = item["center"]
        if any((cx - other["center"][0]) ** 2 + (cy - other["center"][1]) ** 2 <= 18 ** 2 for other in out):
            continue
        out.append(item)
        if len(out) >= max(4, int(max_candidates)):
            break
    for item in out:
        item["elapsed_ms"] = round((perf_counter() - started) * 1000, 2)
    return out


__all__ = ["BONE_THRESHOLD", "MAX_CANDIDATES", "TEMPLATE_PATH", "detect_bones"]
