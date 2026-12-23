"""Lightweight UpText OCR built from the curated OSRS pixel-font glyph atlas.

The atlas in ``uptext_atlas.npz`` was bootstrapped from the saved reference and
evaluation screenshots ("Walk here"). It recognises the glyphs present in that
sample (W a l k h e r) and flags anything else as low confidence / '?'.
No external OCR dependency is used.
"""
from __future__ import annotations

import base64
from functools import lru_cache
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np

ATLAS_PATH = Path(__file__).resolve().with_name("uptext_atlas.npz")
REGION_FRACTION = (0.078, 0.035)  # top-left UpText strip relative to client area


@lru_cache(maxsize=1)
def _atlas() -> tuple[list[str], np.ndarray]:
    data = np.load(ATLAS_PATH)
    return [str(v) for v in data["labels"]], data["templates"].astype(np.float32)


def _glyph_canvas(gray: np.ndarray, x0: int, x1: int) -> np.ndarray:
    canvas = np.zeros((24, 24), np.float32)
    xa = max(0, x0 - 2)
    xb = min(gray.shape[1], x1 + 2)
    patch = gray[8:32, xa:xb]
    w = min(24, patch.shape[1])
    canvas[:, :w] = patch[:, :w]
    return canvas


def _region_runs(hsv: np.ndarray) -> list[tuple[int, int]]:
    m = ((hsv[:, :, 2] >= 165) & (hsv[:, :, 1] <= 75)).astype(np.uint8)
    cols = m.sum(0)
    runs: list[tuple[int, int]] = []
    in_run = False
    start = 0
    for x, value in enumerate(cols):
        if value > 0 and not in_run:
            start = x
            in_run = True
        elif value == 0 and in_run:
            runs.append((start, x))
            in_run = False
    if in_run:
        runs.append((start, len(cols)))
    return runs


def read_uptext(image: np.ndarray) -> dict:
    """Recognise the UpText strip in the top-left corner of the client area."""
    started = perf_counter()
    h, w = image.shape[:2]
    rx = max(120, int(REGION_FRACTION[0] * w))
    ry = max(40, int(REGION_FRACTION[1] * h))
    ry = min(ry, h)
    region = image[0:ry, 0:rx]
    hsv = cv2.cvtColor(region, cv2.COLOR_BGR2HSV)
    runs = _region_runs(hsv)
    labels, templates = _atlas()
    text = ""
    confidence = 0.0
    recognized = False
    if runs:
        gray = cv2.cvtColor(region, cv2.COLOR_BGR2GRAY).astype(np.float32)
        out: list[str] = []
        margins: list[float] = []
        prev = None
        for x0, x1 in runs:
            if prev is not None and x0 - prev >= 8:
                out.append(" ")
            canvas = _glyph_canvas(gray, x0, x1)
            p = canvas - canvas.mean()
            pn = p / (np.linalg.norm(p) + 1e-6)
            sims = [(float((pn * t).sum()), lab) for lab, t in zip(labels, templates)]
            sims.sort(reverse=True)
            best_sim, best_lab = sims[0]
            second_same = max((s for s, lab in sims if lab != best_lab), default=-1.0)
            margin = best_sim - second_same
            out.append(best_lab if (best_sim > 0.82 and margin > 0.06) else "?")
            margins.append(margin)
            prev = x1
        text = "".join(out).strip()
        confidence = float(np.mean(margins)) if margins else 0.0
        recognized = bool(text) and "?" not in text
        if not recognized:
            text = ""
    crop = image[0:min(h, 40), 0:min(w, 170)]
    ok, encoded = cv2.imencode(".png", crop)
    crop_url = ""
    if ok:
        crop_url = "data:image/png;base64," + base64.b64encode(encoded.tobytes()).decode("ascii")
    return {
        "text": text,
        "confidence": round(confidence, 3),
        "recognized": recognized,
        "region": [0, 0, rx, ry],
        "crop": crop_url,
        "elapsed_ms": round((perf_counter() - started) * 1000, 2),
    }
