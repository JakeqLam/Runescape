"""Shared helpers for the v0.5.0/v0.5.1 recognition experiments."""
from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
WORK = OUT / "gt_work"
SCREENSHOTS = ROOT / "outputs" / "screenshots"
ASSETS = ROOT / "assets" / "goblin"
GOOD_IDS = [f"goblin_{i:04d}" for i in range(1, 16) if f"goblin_{i:04d}" not in ("goblin_0011", "goblin_0014")]
REF_SHOTS = ["8be332177e806c714044.png", "bffccb1db54f7bffefdb.png", "5618b55abf4ff971eb2d.png", "96c21d98043eb218cfe6.png"]


def quantize_hsv(hsv: np.ndarray) -> np.ndarray:
    a = hsv.reshape(-1, 3).astype(np.int32)
    h = np.clip(a[:, 0] * 18 // 180, 0, 17)
    s = np.clip(a[:, 1] * 8 // 256, 0, 7)
    v = np.clip(a[:, 2] * 8 // 256, 0, 7)
    return h * 64 + s * 8 + v


def build_lut() -> np.ndarray:
    fg, bg = [], []
    for aid in GOOD_IDS:
        img = cv2.imread(str(ASSETS / "original" / f"{aid}.png"))
        mask = cv2.imread(str(ASSETS / "masks" / f"{aid}.png"), 0) > 127
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        fg.append(quantize_hsv(hsv[mask]))
        bg.append(quantize_hsv(hsv[~mask]))
    hf = np.bincount(np.concatenate(fg), minlength=18 * 64).astype(np.float64)
    hf /= hf.sum()
    hb = np.bincount(np.concatenate(bg), minlength=18 * 64).astype(np.float64)
    hb /= hb.sum()
    out = np.where(hf > 0.0008, np.log((hf + 0.0002) / (hb + 0.0002)), 0.0)
    return out.astype(np.float32)


LUT = build_lut()


def fg_likelihood(img: np.ndarray) -> np.ndarray:
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    return LUT[quantize_hsv(hsv)].reshape(img.shape[:2])


def density_map(img: np.ndarray, thr: float = 3.0, tex: float = 8.0, window: int = 40) -> np.ndarray:
    like = fg_likelihood(img)
    m = (like > thr).astype(np.float32)
    if tex > 0:
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)
        mu = cv2.blur(gray, (5, 5))
        mu2 = cv2.blur(gray * gray, (5, 5))
        std = np.sqrt(np.maximum(mu2 - mu * mu, 0))
        m *= (std > tex).astype(np.float32)
    return cv2.blur(m, (window, window), borderType=cv2.BORDER_CONSTANT)


def hud_mask(shape: tuple[int, ...]) -> np.ndarray:
    """Client-relative HUD exclusion for the OSRS fixed-resizable layout.

    All coordinates are fractions of the captured client area, not desktop pixels.
    Regions: XP tracker sidebar, minimap/orbs, inventory panel, chat box, bottom hotbar.
    """
    h, w = shape[:2]
    m = np.ones((h, w), dtype=bool)
    m[:, int(0.893 * w):] = False                       # right sidebar
    m[:int(0.26 * h), int(0.72 * w):] = False           # minimap + orbs
    m[int(0.585 * h):, int(0.815 * w):] = False         # inventory panel
    m[int(0.75 * h):, :int(0.41 * w)] = False           # chat box
    m[int(0.955 * h):, int(0.555 * w):] = False         # bottom hotbar
    return m


def peaks_nms(dens: np.ndarray, k: int = 120, min_dist: int = 34, min_val: float = 0.05) -> list[tuple[int, int, float]]:
    b = dens.copy()
    out: list[tuple[int, int, float]] = []
    for _ in range(k):
        idx = int(np.argmax(b))
        y, x = np.unravel_index(idx, b.shape)
        v = float(b[y, x])
        if v < min_val:
            break
        out.append((int(x), int(y), v))
        b[max(0, y - min_dist):y + min_dist + 1, max(0, x - min_dist):x + min_dist + 1] = -1
    return out


def evaluate_peaks(img: np.ndarray, k: int = 120) -> list[dict]:
    dens = density_map(img)
    return [{"cx": x, "cy": y, "density": round(v, 4)} for x, y, v in peaks_nms(dens, k)]
