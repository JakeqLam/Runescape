"""Metrics for pixel masks, box annotations, score maps, and timings."""
from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np


def _safe_div(numerator: float, denominator: float, *, empty: float = 0.0) -> float:
    return float(numerator / denominator) if denominator > 0 else float(empty)


def mask_metrics(pred_mask: np.ndarray, gt_mask: np.ndarray) -> dict[str, Any]:
    """Compute pixel-level confusion metrics for boolean masks.

    Empty-vs-empty masks are treated as a perfect match. If predictions are empty but
    ground truth is non-empty, precision is reported as 0.0 rather than undefined.
    """
    pred = np.asarray(pred_mask, dtype=bool)
    gt = np.asarray(gt_mask, dtype=bool)
    if pred.shape != gt.shape:
        raise ValueError(f"Mask shape mismatch: {pred.shape} != {gt.shape}")
    tp = int(np.count_nonzero(pred & gt))
    fp = int(np.count_nonzero(pred & ~gt))
    fn = int(np.count_nonzero(~pred & gt))
    tn = int(pred.size - tp - fp - fn)
    union = tp + fp + fn
    precision = _safe_div(tp, tp + fp, empty=1.0 if (tp + fn) == 0 else 0.0)
    recall = _safe_div(tp, tp + fn, empty=1.0 if (tp + fp) == 0 else 0.0)
    f1 = _safe_div(2.0 * precision * recall, precision + recall)
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "pixels": int(pred.size),
        "accuracy": round(_safe_div(tp + tn, pred.size, empty=1.0), 6),
        "precision": round(precision, 6),
        "recall": round(recall, 6),
        "f1": round(f1, 6),
        "iou": round(_safe_div(tp, union, empty=1.0), 6),
        "dice": round(_safe_div(2 * tp, 2 * tp + fp + fn, empty=1.0), 6),
    }


def _box(item: Any) -> list[float]:
    if isinstance(item, dict):
        raw = item.get("bbox", item.get("box"))
    else:
        raw = item
    if raw is None or len(raw) != 4:
        raise ValueError("Box entries need a 4-value bbox")
    x1, y1, x2, y2 = (float(v) for v in raw)
    if x2 < x1 or y2 < y1:
        raise ValueError(f"Invalid box coordinates: {raw}")
    return [x1, y1, x2, y2]


def _box_score(item: Any) -> float:
    if isinstance(item, dict):
        return float(item.get("score", item.get("confidence", 1.0)))
    return 1.0


def box_iou(a: Sequence[float], b: Sequence[float]) -> float:
    ax1, ay1, ax2, ay2 = (float(v) for v in a)
    bx1, by1, bx2, by2 = (float(v) for v in b)
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    iw, ih = max(0.0, ix2 - ix1), max(0.0, iy2 - iy1)
    inter = iw * ih
    area_a = max(0.0, ax2 - ax1) * max(0.0, ay2 - ay1)
    area_b = max(0.0, bx2 - bx1) * max(0.0, by2 - by1)
    return _safe_div(inter, area_a + area_b - inter)


def box_metrics(
    pred_boxes: Sequence[Any],
    gt_boxes: Sequence[Any],
    *,
    iou_threshold: float = 0.5,
) -> dict[str, Any]:
    """Greedy one-to-one box matching, sorted by descending prediction confidence."""
    predictions = [_box(item) for item in pred_boxes]
    scores = [_box_score(item) for item in pred_boxes]
    ground_truth = [_box(item) for item in gt_boxes]
    order = sorted(range(len(predictions)), key=lambda i: (-scores[i], i))
    matched_gt: set[int] = set()
    matched_ious: list[float] = []
    fp = 0
    for pred_index in order:
        best_iou = 0.0
        best_gt = -1
        for gt_index, gt in enumerate(ground_truth):
            if gt_index in matched_gt:
                continue
            value = box_iou(predictions[pred_index], gt)
            if value > best_iou:
                best_iou, best_gt = value, gt_index
        if best_gt >= 0 and best_iou >= iou_threshold:
            matched_gt.add(best_gt)
            matched_ious.append(best_iou)
        else:
            fp += 1
    tp = len(matched_ious)
    fn = len(ground_truth) - tp
    precision = _safe_div(tp, tp + fp, empty=1.0 if not ground_truth else 0.0)
    recall = _safe_div(tp, tp + fn, empty=1.0 if not predictions else 0.0)
    f1 = _safe_div(2.0 * precision * recall, precision + recall)
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "iou_threshold": iou_threshold,
        "precision": round(precision, 6),
        "recall": round(recall, 6),
        "f1": round(f1, 6),
        "mean_matched_iou": round(float(np.mean(matched_ious)), 6) if matched_ious else 0.0,
    }


def average_precision(score_map: np.ndarray, gt_mask: np.ndarray) -> float:
    """Pixel-wise average precision from a higher-is-positive score map."""
    scores = np.asarray(score_map, dtype=np.float64).ravel()
    labels = np.asarray(gt_mask, dtype=bool).ravel()
    if scores.shape != labels.shape:
        raise ValueError(f"Score/GT shape mismatch: {scores.shape} != {labels.shape}")
    if not np.isfinite(scores).all():
        raise ValueError("Score map contains NaN or infinite values")
    positives = int(labels.sum())
    if positives == 0:
        return 0.0
    if positives == labels.size:
        return 1.0
    order = np.argsort(-scores, kind="stable")
    sorted_scores = scores[order]
    sorted_labels = labels[order].astype(np.int64)
    # Evaluate at the last index of each distinct score value to avoid splitting ties.
    unique_ends = np.r_[np.where(np.diff(sorted_scores) != 0)[0], sorted_scores.size - 1]
    tp = np.cumsum(sorted_labels)[unique_ends]
    predicted = unique_ends + 1
    fp = predicted - tp
    precision = tp / np.maximum(tp + fp, 1)
    recall = tp / positives
    recall = np.concatenate(([0.0], recall))
    precision = np.concatenate(([0.0], precision))
    precision = np.maximum.accumulate(precision[::-1])[::-1]
    return float(np.sum((recall[1:] - recall[:-1]) * precision[1:]))


def timing_stats(samples_ms: Sequence[float]) -> dict[str, float | int]:
    values = np.asarray(samples_ms, dtype=np.float64)
    if values.size == 0:
        raise ValueError("timing_stats requires at least one sample")
    return {
        "count": int(values.size),
        "mean_ms": round(float(values.mean()), 4),
        "median_ms": round(float(np.median(values)), 4),
        "min_ms": round(float(values.min()), 4),
        "max_ms": round(float(values.max()), 4),
        "p95_ms": round(float(np.percentile(values, 95)), 4),
    }


def aggregate_metric_tables(
    per_fixture: dict[str, dict[str, dict[str, Any]]],
) -> dict[str, dict[str, Any]]:
    """Aggregate per-fixture algorithm metric dictionaries by arithmetic mean.

    ``per_fixture`` maps fixture id -> algorithm id -> metric dict. Only numeric scalar
    fields are averaged; non-numeric fields are ignored.
    """
    aggregates: dict[str, dict[str, Any]] = {}
    for fixture_values in per_fixture.values():
        for algorithm_id, metrics in fixture_values.items():
            target = aggregates.setdefault(algorithm_id, {"_values": {}})
            for key, value in metrics.items():
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    continue
                target["_values"].setdefault(key, []).append(float(value))
    output: dict[str, dict[str, Any]] = {}
    for algorithm_id, aggregate in aggregates.items():
        values = aggregate["_values"]
        output[algorithm_id] = {
            key: round(float(np.mean(samples)), 6)
            for key, samples in sorted(values.items())
        }
    return output
