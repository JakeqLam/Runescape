"""Read the RuneLite XP tracker "Gained: N" total from the right sidebar.

Uses compact binary digit templates extracted from the RuneLite pixel font. The parser
locates the first bright text band in the sidebar header, isolates the rightmost token
(digits, ignoring punctuation) and matches normalized glyphs to digits 0-9.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np

from .runelite_auth import detect_canvas_width

TEMPLATE_PATH = Path(__file__).resolve().with_name("xp_digit_templates.npz")
TEMPLATE_HEIGHT = 8
TEMPLATE_WIDTH = 6
MAX_GLYPH_DISTANCE = 0.30


@lru_cache(maxsize=1)
def _templates() -> tuple[list[str], np.ndarray]:
    data = np.load(TEMPLATE_PATH)
    return [str(v) for v in data["labels"]], data["templates"].astype(np.uint8)


def _normalize_glyph(glyph: np.ndarray) -> np.ndarray:
    height, width = glyph.shape[:2]
    canvas = np.zeros((TEMPLATE_HEIGHT, TEMPLATE_WIDTH), np.uint8)
    if height <= 0 or width <= 0:
        return canvas
    if height != TEMPLATE_HEIGHT:
        new_width = max(1, round(width * TEMPLATE_HEIGHT / height))
        resized = cv2.resize(glyph.astype(np.float32), (new_width, TEMPLATE_HEIGHT),
                             interpolation=cv2.INTER_NEAREST)
        glyph = (resized > 0.5).astype(np.uint8)
    hh = min(TEMPLATE_HEIGHT, glyph.shape[0])
    ww = min(TEMPLATE_WIDTH, glyph.shape[1])
    canvas[:hh, :ww] = glyph[:hh, :ww]
    return canvas


def _match_glyph(glyph: np.ndarray) -> tuple[str, float]:
    labels, templates = _templates()
    norm = _normalize_glyph(glyph)
    distances = [float(np.abs(norm.astype(np.int16) - template.astype(np.int16)).mean())
                 for template in templates]
    index = int(np.argmin(distances))
    return labels[index], distances[index]


def _bright_mask(region: np.ndarray) -> np.ndarray:
    hsv = cv2.cvtColor(region, cv2.COLOR_BGR2HSV)
    return ((hsv[:, :, 2] > 110) & (hsv[:, :, 1] < 90)).astype(np.uint8)


def read_xp_gained(image: np.ndarray, canvas_width: int | None = None) -> dict:
    """Return the XP tracker's top-panel ``Gained: N`` value if present."""
    started = perf_counter()
    result = {"found": False, "value": None, "text": "", "confidence": 0.0,
              "digits": 0, "bbox": None, "elapsed_ms": 0.0}
    if image is None or image.ndim != 3 or image.size == 0:
        return result
    height, width = image.shape[:2]
    cw = int(canvas_width) if canvas_width is not None else detect_canvas_width(image)
    if cw <= 0 or width - cw < 100:
        result["elapsed_ms"] = round((perf_counter() - started) * 1000, 2)
        return result
    sidebar_width = width - cw
    x0 = cw + round(sidebar_width * 0.16)
    x1 = width - round(sidebar_width * 0.10)
    y1 = min(height, round(height * 0.20))
    if x1 <= x0 or y1 <= 0:
        result["elapsed_ms"] = round((perf_counter() - started) * 1000, 2)
        return result
    region = image[0:y1, x0:x1]
    mask = _bright_mask(region)
    row_counts = mask.sum(axis=1)
    bands: list[tuple[int, int]] = []
    band_start = None
    for y, count in enumerate(row_counts):
        if count >= 1 and band_start is None:
            band_start = y
        elif count < 1 and band_start is not None:
            bands.append((band_start, y))
            band_start = None
    if band_start is not None:
        bands.append((band_start, y1))

    for by0, by1 in bands:
        band_height = by1 - by0
        if band_height < 4 or band_height > 40:
            continue
        band_mask = mask[by0:by1, :]
        count, _labels, stats, _centroids = cv2.connectedComponentsWithStats(band_mask, 8)
        comps = []
        for index in range(1, count):
            x, y, w, h, area = (int(v) for v in stats[index][:5])
            if area < 2:
                continue
            comps.append({"x": x + x0, "y": y + by0, "w": w, "h": h, "area": area,
                          "glyph": band_mask[y:y + h, x:x + w]})
        if not comps:
            continue
        comps.sort(key=lambda item: item["x"])
        token = [comps[-1]]
        token_left = comps[-1]["x"]
        gap_limit = max(4, round(band_height * 0.5))
        for comp in reversed(comps[:-1]):
            gap = token_left - (comp["x"] + comp["w"])
            if gap > gap_limit:
                break
            token.append(comp)
            token_left = comp["x"]
        token.reverse()
        min_glyph_height = max(4, round(band_height * 0.45))
        glyphs = [comp for comp in token if comp["h"] >= min_glyph_height]
        if not glyphs:
            continue
        labels = []
        distances = []
        for comp in glyphs:
            label, distance = _match_glyph(comp["glyph"])
            if distance > MAX_GLYPH_DISTANCE:
                break
            labels.append(label)
            distances.append(distance)
        if len(labels) != len(glyphs):
            continue
        text = "".join(labels)
        first, last = glyphs[0], glyphs[-1]
        result.update({
            "found": True,
            "value": int(text),
            "text": text,
            "digits": len(glyphs),
            "confidence": round(1.0 - float(np.mean(distances)), 3),
            "bbox": [int(first["x"]), int(by0), int(last["x"] + last["w"]), int(by1)],
        })
        break
    result["elapsed_ms"] = round((perf_counter() - started) * 1000, 2)
    return result


__all__ = ["MAX_GLYPH_DISTANCE", "TEMPLATE_PATH", "read_xp_gained"]
