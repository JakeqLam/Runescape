"""Annotated diagnostic image generation for offline mask experiments."""
from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from .types import AlgorithmResult

_HEADER = 24
_FOOTER = 22
_FONT = cv2.FONT_HERSHEY_SIMPLEX


def _short_label(text: str, limit: int = 28) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "+"


def _error_panel(
    image: np.ndarray,
    pred_mask: np.ndarray | None,
    gt_mask: np.ndarray,
    title: str,
) -> np.ndarray:
    h, w = image.shape[:2]
    panel = np.zeros((h + _HEADER, w, 3), dtype=np.uint8)
    base = (image.astype(np.float32) * 0.35).astype(np.uint8)
    if pred_mask is None:
        base[gt_mask] = (0, 170, 0)
    else:
        base[gt_mask & pred_mask] = (80, 220, 80)
        base[~gt_mask & pred_mask] = (60, 60, 255)
        base[gt_mask & ~pred_mask] = (255, 160, 40)
    panel[_HEADER:] = base
    cv2.putText(panel, _short_label(title), (4, 17), _FONT, 0.38, (240, 240, 240), 1, cv2.LINE_AA)
    return panel


def _legend(width: int) -> np.ndarray:
    bar = np.zeros((_FOOTER, width, 3), dtype=np.uint8)
    entries = [("TP", (80, 220, 80)), ("FP", (60, 60, 255)), ("FN", (255, 160, 40))]
    x = 6
    for label, color in entries:
        cv2.rectangle(bar, (x, 7), (x + 8, 15), color, -1)
        x += 11
        cv2.putText(bar, label, (x, 15), _FONT, 0.38, (230, 230, 230), 1, cv2.LINE_AA)
        x += 34
    cv2.putText(bar, "gray = original/tn; green = ground truth", (x + 4, 15),
                _FONT, 0.35, (200, 200, 200), 1, cv2.LINE_AA)
    return bar


def write_diagnostic_grid(
    *,
    fixture_id: str,
    image: np.ndarray,
    gt_mask: np.ndarray,
    results: Mapping[str, AlgorithmResult],
    metrics_by_algorithm: Mapping[str, dict[str, Any]],
    path: str | Path,
    columns: int = 4,
) -> Path:
    """Write a grid showing GT and per-algorithm TP/FP/FN masks; return the path."""
    if columns < 1:
        raise ValueError("columns must be >= 1")
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    gt_panel = _error_panel(image, None, gt_mask, f"{fixture_id} | GT")
    panels = [gt_panel]
    for algorithm_id, result in results.items():
        if result.mask is None:
            continue
        mask_metrics = metrics_by_algorithm.get(algorithm_id, {}).get("mask", {})
        iou = mask_metrics.get("iou")
        f1 = mask_metrics.get("f1")
        suffix = f" IoU={iou:.2f} F1={f1:.2f}" if iou is not None and f1 is not None else ""
        panels.append(_error_panel(image, result.mask, gt_mask, f"{algorithm_id}{suffix}"))
    rows = (len(panels) + columns - 1) // columns
    panel_h = panels[0].shape[0]
    panel_w = panels[0].shape[1]
    grid = np.zeros((rows * panel_h + _FOOTER, columns * panel_w, 3), dtype=np.uint8)
    for index, panel in enumerate(panels):
        row, col = divmod(index, columns)
        grid[row * panel_h:(row + 1) * panel_h, col * panel_w:(col + 1) * panel_w] = panel
    grid[-_FOOTER:] = _legend(grid.shape[1])
    if not cv2.imwrite(str(target), grid):
        raise RuntimeError(f"Failed to write diagnostic image: {target}")
    return target
