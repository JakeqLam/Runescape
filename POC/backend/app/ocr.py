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
ATTACK_TEMPLATES_PATH = Path(__file__).resolve().with_name("uptext_attack_templates.npz")
LOOT_TEMPLATES_PATH = Path(__file__).resolve().with_name("loot_templates.npz")
REGION_FRACTION = (0.078, 0.035)  # top-left UpText strip relative to client area
ATTACK_SEARCH_ROWS = 48
ATTACK_SEARCH_COLS = 300
ATTACK_MATCH_THRESHOLD = 0.72
ATTACK_REL_OFFSET_X = 47
ATTACK_OFFSET_TOLERANCE = 4
LOOT_MATCH_THRESHOLD = 0.72
LOOT_TAKE_OFFSET_TOLERANCE = 4
LOOT_ITEM_FRACTION_MIN = 0.05


@lru_cache(maxsize=1)
def _atlas() -> tuple[list[str], np.ndarray]:
    data = np.load(ATLAS_PATH)
    return [str(v) for v in data["labels"]], data["templates"].astype(np.float32)


@lru_cache(maxsize=1)
def _attack_templates() -> list[tuple[str, np.ndarray, np.ndarray, int]]:
    """Return binary UpText template pairs for the supported client UI scales.

    The original pair came from the 1038x503 client; the ``_hi`` pair was captured
    from the 1557x754 client, whose RuneLite UI font is rasterised ~1.45x larger.
    """
    data = np.load(ATTACK_TEMPLATES_PATH)
    pairs = [("standard",
              data["attack_white"].astype(np.float32),
              data["goblin_yellow"].astype(np.float32),
              ATTACK_REL_OFFSET_X)]
    if "attack_white_hi" in data and "goblin_yellow_hi" in data:
        pairs.append(("large",
                      data["attack_white_hi"].astype(np.float32),
                      data["goblin_yellow_hi"].astype(np.float32),
                      int(data["rel_x_hi"]) if "rel_x_hi" in data else ATTACK_REL_OFFSET_X))
    return pairs


def detect_attack_goblin(image: np.ndarray) -> dict:
    """Detect the coloured 'Attack Goblin' UpText using two binary glyph masks.

    White 'Attack' and yellow 'Goblin' have fixed shapes; matching both colour masks
    at the known relative offset is highly specific without needing full OCR.
    """
    started = perf_counter()
    h, w = image.shape[:2]
    rows = min(h, ATTACK_SEARCH_ROWS)
    cols = min(w, ATTACK_SEARCH_COLS)
    templates = _attack_templates()
    max_w = max(t[1].shape[1] for t in templates)
    max_h = max(t[1].shape[0] for t in templates)
    result = {"matched": False, "score": 0.0, "white_score": 0.0, "yellow_score": 0.0,
              "position": None, "template": None, "elapsed_ms": 0.0}
    if rows < max_h or cols < max_w:
        result["elapsed_ms"] = round((perf_counter() - started) * 1000, 2)
        return result
    region = image[0:rows, 0:cols]
    hsv = cv2.cvtColor(region, cv2.COLOR_BGR2HSV)
    hh = hsv[:, :, 0].astype(np.int16)
    ss = hsv[:, :, 1].astype(np.int16)
    vv = hsv[:, :, 2].astype(np.int16)
    white = ((vv >= 180) & (ss <= 60)).astype(np.float32)
    yellow = ((vv >= 170) & (ss >= 150) & (hh >= 20) & (hh <= 38)).astype(np.float32)
    best = {"score": 0.0, "white_score": 0.0, "yellow_score": 0.0,
            "position": None, "template": None}
    for name, attack_t, goblin_t, rel_x in templates:
        if rows < attack_t.shape[0] or cols < attack_t.shape[1] or cols < goblin_t.shape[1] + rel_x:
            continue
        rw = cv2.matchTemplate(white, attack_t, cv2.TM_CCOEFF_NORMED)
        ry = cv2.matchTemplate(yellow, goblin_t, cv2.TM_CCOEFF_NORMED)
        _wmin, wmax, _wl, wloc = cv2.minMaxLoc(rw)
        if wmax < ATTACK_MATCH_THRESHOLD:
            continue
        ex, ey = wloc[0] + rel_x, wloc[1]
        x0 = max(0, ex - ATTACK_OFFSET_TOLERANCE)
        x1 = min(ry.shape[1], ex + ATTACK_OFFSET_TOLERANCE + 1)
        y0 = max(0, ey - ATTACK_OFFSET_TOLERANCE)
        y1 = min(ry.shape[0], ey + ATTACK_OFFSET_TOLERANCE + 1)
        ymax = float(ry[y0:y1, x0:x1].max()) if x1 > x0 and y1 > y0 else 0.0
        if ymax >= ATTACK_MATCH_THRESHOLD:
            score = float(min(wmax, ymax))
            if score > best["score"]:
                best = {"score": score, "white_score": float(wmax), "yellow_score": float(ymax),
                        "position": [int(wloc[0]), int(wloc[1])], "template": name}
    if best["position"] is not None:
        result.update({
            "matched": True,
            "score": round(best["score"], 3),
            "white_score": round(best["white_score"], 3),
            "yellow_score": round(best["yellow_score"], 3),
            "position": best["position"],
            "template": best["template"],
        })
    result["elapsed_ms"] = round((perf_counter() - started) * 1000, 2)
    return result


@lru_cache(maxsize=1)
def _loot_templates() -> tuple[np.ndarray, np.ndarray, int]:
    data = np.load(LOOT_TEMPLATES_PATH)
    return (data["take_white"].astype(np.float32), data["bones_orange"].astype(np.float32),
            int(data["take_rel_x"]))


def detect_take_item(image: np.ndarray) -> dict:
    """Detect a ground-item UpText ``Take ...`` (white Take + orange item word).

    Tries the exact Bones template first for an item label; any orange/yellow word
    following the white Take template counts as a ground-item gate so other drops
    (e.g. Coins) can reuse the same gate when a candidate detector supplies a tile.
    """
    started = perf_counter()
    take_t, bones_t, rel_x = _loot_templates()
    rows = min(image.shape[0], ATTACK_SEARCH_ROWS)
    cols = min(image.shape[1], ATTACK_SEARCH_COLS)
    result = {"matched": False, "take_bones": False, "item": None, "score": 0.0,
              "take_score": 0.0, "item_score": 0.0, "orange_fraction": 0.0,
              "position": None, "elapsed_ms": 0.0}
    if rows < take_t.shape[0] or cols < take_t.shape[1] + bones_t.shape[1] + rel_x:
        result["elapsed_ms"] = round((perf_counter() - started) * 1000, 2)
        return result
    region = image[0:rows, 0:cols]
    hsv = cv2.cvtColor(region, cv2.COLOR_BGR2HSV)
    hh = hsv[:, :, 0].astype(np.int16)
    ss = hsv[:, :, 1].astype(np.int16)
    vv = hsv[:, :, 2].astype(np.int16)
    white = ((vv >= 180) & (ss <= 60)).astype(np.float32)
    orange = ((vv >= 140) & (ss >= 100) & (hh >= 5) & (hh <= 25)).astype(np.float32)
    colored = ((vv >= 140) & (ss >= 100) & (hh >= 5) & (hh <= 38)).astype(np.float32)
    rw = cv2.matchTemplate(white, take_t, cv2.TM_CCOEFF_NORMED)
    _wmin, take_max, _wl, loc = cv2.minMaxLoc(rw)
    take_score = float(take_max)
    if take_score < LOOT_MATCH_THRESHOLD:
        result.update({"take_score": round(take_score, 3),
                       "elapsed_ms": round((perf_counter() - started) * 1000, 2)})
        return result
    x, y = int(loc[0]), int(loc[1])
    word_x0 = max(0, x + rel_x - 2)
    word_x1 = min(cols, x + rel_x + bones_t.shape[1] + 2)
    word_y0 = max(0, y)
    word_y1 = min(rows, y + take_t.shape[0])
    word_colored = colored[word_y0:word_y1, word_x0:word_x1]
    fraction = float(word_colored.mean()) if word_colored.size else 0.0
    expected_x, expected_y = x + rel_x, y
    rx0 = max(0, expected_x - LOOT_TAKE_OFFSET_TOLERANCE)
    rx1 = min(cols, expected_x + LOOT_TAKE_OFFSET_TOLERANCE + 1)
    ry0 = max(0, expected_y - LOOT_TAKE_OFFSET_TOLERANCE)
    ry1 = min(rows, expected_y + LOOT_TAKE_OFFSET_TOLERANCE + 1)
    bones_match = False
    item_max = 0.0
    if rx1 > rx0 and ry1 > ry0 and cols >= expected_x + bones_t.shape[1]:
        sub_orange = orange[ry0:ry1, rx0:rx1]
        sub = orange[max(0, expected_y):min(rows, expected_y + bones_t.shape[0] + 4),
                     max(0, expected_x):min(cols, expected_x + bones_t.shape[1] + 4)]
        if sub.shape[0] >= bones_t.shape[0] and sub.shape[1] >= bones_t.shape[1]:
            ry = cv2.matchTemplate(sub, bones_t, cv2.TM_CCOEFF_NORMED)
            item_max = float(ry.max())
            bones_match = item_max >= LOOT_MATCH_THRESHOLD
        _ = sub_orange
    matched = fraction >= LOOT_ITEM_FRACTION_MIN or bones_match
    if matched:
        score = min(take_score, item_max) if bones_match else take_score
        result.update({
            "matched": True,
            "take_bones": bool(bones_match),
            "item": "Bones" if bones_match else "item",
            "score": round(float(score), 3),
            "take_score": round(take_score, 3),
            "item_score": round(item_max, 3),
            "orange_fraction": round(fraction, 3),
            "position": [x, y],
        })
    result["elapsed_ms"] = round((perf_counter() - started) * 1000, 2)
    return result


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
    attack = detect_attack_goblin(image)
    loot = detect_take_item(image)
    text = ""
    confidence = 0.0
    recognized = False
    if attack["matched"]:
        text = "Attack Goblin"
        confidence = float(attack["score"])
        recognized = True
    elif loot["matched"]:
        text = f"Take {loot['item']}" if loot["item"] == "Bones" else "Take item"
        confidence = float(loot["score"])
        recognized = True
    elif runs:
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
        "attack_goblin": bool(attack["matched"]),
        "attack_match": attack,
        "take_bones": bool(loot["take_bones"]),
        "take_item": bool(loot["matched"]),
        "loot_item": loot["item"],
        "loot_match": loot,
        "region": [0, 0, rx, ry],
        "crop": crop_url,
        "elapsed_ms": round((perf_counter() - started) * 1000, 2),
    }
