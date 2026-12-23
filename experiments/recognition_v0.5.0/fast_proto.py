"""Fast recognition core prototype (matches the trained probe feature vector)."""
from __future__ import annotations

import time
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "assets" / "goblin"
GOOD_IDS = [f"goblin_{i:04d}" for i in range(1, 16) if f"goblin_{i:04d}" not in ("goblin_0011", "goblin_0014")]

_YS, _XS = np.indices((64, 64))
_CELL_BIN = (((_YS // 8) * 8 + (_XS // 8)) * 9)
_BLOCK_IDX = [(by, bx) for by in range(7) for bx in range(7)]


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


def hog_descriptor(gray: np.ndarray) -> np.ndarray:
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    mag, ang = cv2.cartToPolar(gx, gy, angleInDegrees=True)
    bins = np.minimum((ang.reshape(64, 64) % 180.0 / 20.0).astype(np.int32), 8)
    flat = (_CELL_BIN + bins).ravel()
    cells = np.bincount(flat, weights=mag.ravel(), minlength=64 * 9).astype(np.float32).reshape(8, 8, 9)
    blocks = []
    for by, bx in _BLOCK_IDX:
        b = cells[by:by + 2, bx:bx + 2].reshape(-1)
        blocks.append(b / (np.linalg.norm(b) + 1e-6))
    return np.concatenate(blocks).astype(np.float32)