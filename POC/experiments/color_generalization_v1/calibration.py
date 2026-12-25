"""Split-disciplined tolerance/ratio calibration for Phase 3 experiments.

Only fixtures whose metadata declares ``split == 'calibration'`` are accepted here.
No development or held-out fixture is consulted for any threshold/ratio selection.
"""
from __future__ import annotations

from typing import Any

import numpy as np

from experiments.harness.fixtures import FixtureSet


def calibration_fixtures(fixture_set: FixtureSet, split: str = "calibration") -> list[Any]:
    fixtures = [
        fixture for fixture in fixture_set
        if fixture.metadata.get("split") == split
    ]
    if not fixtures:
        raise ValueError(f"Fixture set has no fixtures in split {split!r}")
    if split == "calibration":
        # Explicit separation guard: refuse accidental use of dev/heldout fixtures in calibration.
        bad = [
            fixture.id for fixture in fixtures
            if fixture.metadata.get("split") != "calibration"
        ]
        if bad:
            raise ValueError(f"Non-calibration fixtures passed to calibration: {bad}")
    return fixtures


def _counts_for_threshold(
    pos_sorted: np.ndarray,
    neg_sorted: np.ndarray,
    threshold: float,
) -> tuple[int, int, int]:
    tp = int(np.searchsorted(pos_sorted, threshold, side="right"))
    fp = int(np.searchsorted(neg_sorted, threshold, side="right"))
    fn = int(pos_sorted.size - tp)
    return tp, fp, fn


def _iou_f1(tp: int, fp: int, fn: int) -> tuple[float, float, float, float]:
    union = tp + fp + fn
    iou = float(tp / union) if union > 0 else 1.0
    precision = float(tp / (tp + fp)) if (tp + fp) > 0 else (1.0 if fn == 0 else 0.0)
    recall = float(tp / (tp + fn)) if (tp + fn) > 0 else (1.0 if fp == 0 else 0.0)
    f1 = float(2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    return iou, f1, precision, recall


def select_global_tolerance(
    distance_masks: list[tuple[str, np.ndarray, np.ndarray]],
    *,
    grid_step: float = 0.25,
    fallback_threshold: float = 25.0,
) -> dict[str, Any]:
    """Select one 0..100 tolerance maximizing macro IoU only on calibration fixtures.

    ``distance_masks`` entries are ``(fixture_id, distance_map, gt_mask)``. Equal weight is
    given to each calibration fixture regardless of resolution/target area.
    """
    if not distance_masks:
        raise ValueError("select_global_tolerance requires calibration masks")
    stats: list[tuple[str, np.ndarray, np.ndarray, int]] = []
    for fixture_id, distance, gt_mask in distance_masks:
        gt = np.asarray(gt_mask, dtype=bool)
        if gt.ndim != 2 or distance.shape != gt.shape:
            raise ValueError(f"Calibration mask shape mismatch for {fixture_id}")
        if not gt.any() or gt.all():
            raise ValueError(f"Calibration fixture {fixture_id} needs target and background pixels")
        pos = np.sort(np.asarray(distance[gt], dtype=np.float64))
        neg = np.sort(np.asarray(distance[~gt], dtype=np.float64))
        stats.append((fixture_id, pos, neg, int(pos.size)))

    step = float(grid_step)
    if not (0.0 < step <= 100.0):
        raise ValueError("grid_step must be in (0, 100]")
    thresholds = np.arange(0.0, 100.0 + step * 0.5, step)
    best_iou = -1.0
    best_f1 = -1.0
    winning_thresholds: list[float] = []
    for raw_threshold in thresholds:
        threshold = float(min(100.0, max(0.0, raw_threshold)))
        ious: list[float] = []
        f1s: list[float] = []
        for fixture_id, pos, neg, _ in stats:
            tp, fp, fn = _counts_for_threshold(pos, neg, threshold)
            iou, f1, _, _ = _iou_f1(tp, fp, fn)
            ious.append(iou)
            f1s.append(f1)
        mean_iou = round(float(np.mean(ious)), 10)
        mean_f1 = round(float(np.mean(f1s)), 10)
        if mean_iou > best_iou + 1e-12 or (
            abs(mean_iou - best_iou) <= 1e-12 and mean_f1 > best_f1 + 1e-12
        ):
            best_iou = mean_iou
            best_f1 = mean_f1
            winning_thresholds = [threshold]
        elif abs(mean_iou - best_iou) <= 1e-12 and abs(mean_f1 - best_f1) <= 1e-12:
            winning_thresholds.append(threshold)
    if not winning_thresholds:
        return {
            "tolerance_pct": float(fallback_threshold),
            "selection_method": "fallback",
            "calibration_macro_iou": 0.0,
            "calibration_macro_f1": 0.0,
            "calibration_min_iou": 0.0,
            "calibration_max_iou": 0.0,
            "per_fixture": [],
        }
    # Pick the midpoint of the optimal threshold plateau for maximum margin.
    threshold = float((min(winning_thresholds) + max(winning_thresholds)) * 0.5)
    per_fixture = []
    for fixture_id, pos, neg, _ in stats:
        tp, fp, fn = _counts_for_threshold(pos, neg, threshold)
        iou, f1, precision, recall = _iou_f1(tp, fp, fn)
        per_fixture.append({
            "fixture_id": fixture_id,
            "iou": round(iou, 6),
            "f1": round(f1, 6),
            "precision": round(precision, 6),
            "recall": round(recall, 6),
            "tp": tp,
            "fp": fp,
            "fn": fn,
        })
    return {
        "tolerance_pct": round(float(threshold), 6),
        "selection_method": "max_calibration_macro_iou_grid",
        "calibration_macro_iou": round(float(np.mean([item["iou"] for item in per_fixture])), 6),
        "calibration_macro_f1": round(float(np.mean([item["f1"] for item in per_fixture])), 6),
        "calibration_min_iou": round(float(np.min([item["iou"] for item in per_fixture])), 6),
        "calibration_max_iou": round(float(np.max([item["iou"] for item in per_fixture])), 6),
        "per_fixture": per_fixture,
    }
