"""Clean-room illumination normalization transforms and adaptive threshold helpers.

All methods use only NumPy and OpenCV and operate on BGR uint8 images. No upstream code is
executed or copied. These are general-purpose color-constancy/contrast/illumination ideas applied
to the offline fixture study; no claim of production or game-client parity is made.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

import cv2
import numpy as np


def _to_uint8(values: np.ndarray) -> np.ndarray:
    return np.clip(np.rint(values), 0, 255).astype(np.uint8)


def raw(bgr: np.ndarray) -> np.ndarray:
    return bgr


def gray_world(bgr: np.ndarray) -> np.ndarray:
    """Gray-world channel balancing preserving mean luminance."""
    values = bgr.astype(np.float32)
    channel_means = values.reshape(-1, 3).mean(axis=0)
    gray = float(channel_means.mean())
    gains = gray / np.maximum(channel_means, 1.0)
    return _to_uint8(values * gains[None, None, :])


def shades_of_gray(bgr: np.ndarray, p: float = 6.0) -> np.ndarray:
    """Shades-of-gray (p=6 Minkowski norm) channel balancing preserving mean norm."""
    values = np.maximum(bgr.astype(np.float32), 0.0)
    norms = np.mean(values ** p, axis=(0, 1)) ** (1.0 / p)
    mean_norm = float(norms.mean())
    gains = mean_norm / np.maximum(norms, 1.0)
    return _to_uint8(values * gains[None, None, :])


def lab_l_percentile(bgr: np.ndarray, low_pct: float = 2.0, high_pct: float = 98.0) -> np.ndarray:
    """Stretch LAB lightness percentiles to full range while leaving a/b hue/chroma unchanged."""
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    lightness = lab[..., 0]
    low, high = np.percentile(lightness, [low_pct, high_pct])
    if high - low < 1e-3:
        return bgr.copy()
    lab[..., 0] = np.clip((lightness - low) / (high - low) * 255.0, 0.0, 255.0)
    return cv2.cvtColor(_to_uint8(lab), cv2.COLOR_LAB2BGR)


def lab_l_std(bgr: np.ndarray, target_mean: float = 128.0, target_std: float = 48.0) -> np.ndarray:
    """Standardize LAB lightness to a fixed mean/std while leaving a/b unchanged."""
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    lightness = lab[..., 0]
    mean = float(lightness.mean())
    std = float(lightness.std())
    if std < 1e-3:
        return bgr.copy()
    lab[..., 0] = np.clip((lightness - mean) / std * target_std + target_mean, 0.0, 255.0)
    return cv2.cvtColor(_to_uint8(lab), cv2.COLOR_LAB2BGR)


def clahe_l(bgr: np.ndarray, clip_limit: float = 2.0, tile_grid: int = 8) -> np.ndarray:
    """CLAHE on LAB lightness only."""
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
    clahe = cv2.createCLAHE(clipLimit=clip_limit, tileGridSize=(tile_grid, tile_grid))
    lab[..., 0] = clahe.apply(lab[..., 0])
    return cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)


def local_illumination(bgr: np.ndarray, sigma_scale: float = 0.12, floor: float = 8.0) -> np.ndarray:
    """Flatten low-frequency spatial illumination while preserving global channel means."""
    values = bgr.astype(np.float32)
    height, width = values.shape[:2]
    sigma = max(8.0, min(height, width) * sigma_scale)
    illumination = cv2.GaussianBlur(values, (0, 0), sigma)
    channel_means = values.reshape(-1, 3).mean(axis=0)
    corrected = values / np.maximum(illumination, floor) * channel_means[None, None, :]
    return _to_uint8(corrected)


def gray_world_l_percentile(bgr: np.ndarray) -> np.ndarray:
    return lab_l_percentile(gray_world(bgr))


def gray_world_local_illum(bgr: np.ndarray) -> np.ndarray:
    return local_illumination(gray_world(bgr))


def gray_world_l_std(bgr: np.ndarray) -> np.ndarray:
    return lab_l_std(gray_world(bgr))


TRANSFORMS: dict[str, Callable[[np.ndarray], np.ndarray]] = {
    "raw": raw,
    "gray_world": gray_world,
    "shades_of_gray": shades_of_gray,
    "lab_l_percentile": lab_l_percentile,
    "lab_l_std": lab_l_std,
    "clahe_l": clahe_l,
    "local_illum": local_illumination,
    "gray_world_l_percentile": gray_world_l_percentile,
    "gray_world_l_std": gray_world_l_std,
    "gray_world_local_illum": gray_world_local_illum,
}


def border_median_distance(distance: np.ndarray, border_fraction: float = 0.04) -> float:
    """Median distance-map value on a thin image border (background/illumination proxy)."""
    values = np.asarray(distance, dtype=np.float64)
    height, width = values.shape[:2]
    band_h = max(2, round(height * border_fraction))
    band_w = max(2, round(width * border_fraction))
    border = np.concatenate([
        values[:band_h, :].ravel(),
        values[-band_h:, :].ravel(),
        values[:, :band_w].ravel(),
        values[:, -band_w:].ravel(),
    ])
    return float(np.median(border))


def otsu_threshold(distance: np.ndarray) -> float:
    """Per-image Otsu threshold on the 0..100 distance map (no ground truth)."""
    scaled = np.clip(np.asarray(distance, dtype=np.float64) / 100.0 * 255.0, 0.0, 255.0)
    distance_u8 = np.rint(scaled).astype(np.uint8)
    threshold_u8, _ = cv2.threshold(distance_u8, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    return float(threshold_u8) / 255.0 * 100.0


def select_border_ratio(
    distance_masks: list[tuple[str, np.ndarray, np.ndarray]],
    *,
    border_fraction: float = 0.04,
    ratio_min: float = 0.05,
    ratio_max: float = 1.25,
    ratio_step: float = 0.05,
) -> dict[str, Any]:
    """Choose one threshold ratio relative to each image's border median distance.

    Uses only calibration-split fixtures. The resulting rule is adaptive per image because the
    border distance changes with capture illumination/background.
    """
    if not distance_masks:
        raise ValueError("select_border_ratio requires calibration masks")
    prepared: list[tuple[str, np.ndarray, np.ndarray, float, int]] = []
    for fixture_id, distance, gt_mask in distance_masks:
        gt = np.asarray(gt_mask, dtype=bool)
        if gt.ndim != 2 or distance.shape != gt.shape or not gt.any() or gt.all():
            raise ValueError(f"Invalid calibration fixture/mask for {fixture_id}")
        prepared.append((
            fixture_id,
            np.asarray(distance, dtype=np.float64),
            gt,
            border_median_distance(distance, border_fraction),
            int(gt.sum()),
        ))
    best: tuple[tuple[float, float, float], float, list[dict[str, Any]]] | None = None
    ratio = ratio_min
    while ratio <= ratio_max + 1e-9:
        per_fixture: list[dict[str, Any]] = []
        ious: list[float] = []
        f1s: list[float] = []
        for fixture_id, distance, gt, border_median, positives in prepared:
            threshold = float(ratio) * border_median
            pred = distance <= threshold + 1e-9
            tp = int(np.count_nonzero(pred & gt))
            fp = int(np.count_nonzero(pred & ~gt))
            fn = positives - tp
            union = tp + fp + fn
            iou = float(tp / union) if union > 0 else 1.0
            precision = float(tp / (tp + fp)) if (tp + fp) > 0 else (1.0 if fn == 0 else 0.0)
            recall = float(tp / positives) if positives > 0 else 0.0
            f1 = float(2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
            ious.append(iou)
            f1s.append(f1)
            per_fixture.append({
                "fixture_id": fixture_id,
                "iou": round(iou, 6),
                "f1": round(f1, 6),
                "precision": round(precision, 6),
                "recall": round(recall, 6),
                "threshold_pct": round(threshold, 6),
                "border_median_pct": round(border_median, 6),
            })
        mean_iou = float(np.mean(ious))
        mean_f1 = float(np.mean(f1s))
        score = (round(mean_iou, 10), round(mean_f1, 10), -float(ratio))
        if best is None or score > best[0]:
            best = (score, float(ratio), per_fixture)
        ratio += ratio_step
    if best is None:
        return {
            "ratio": 0.5,
            "selection_method": "fallback",
            "calibration_macro_iou": 0.0,
            "calibration_macro_f1": 0.0,
            "calibration_min_iou": 0.0,
            "calibration_max_iou": 0.0,
            "per_fixture": [],
        }
    _, best_ratio, per_fixture = best
    return {
        "ratio": round(best_ratio, 6),
        "selection_method": "max_calibration_macro_iou_ratio_grid",
        "border_fraction": border_fraction,
        "calibration_macro_iou": round(float(np.mean([item["iou"] for item in per_fixture])), 6),
        "calibration_macro_f1": round(float(np.mean([item["f1"] for item in per_fixture])), 6),
        "calibration_min_iou": round(float(np.min([item["iou"] for item in per_fixture])), 6),
        "calibration_max_iou": round(float(np.max([item["iou"] for item in per_fixture])), 6),
        "per_fixture": per_fixture,
    }
