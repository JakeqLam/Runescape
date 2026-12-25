"""Color-distance parity experiment algorithms and calibration."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from experiments.harness.config import ExperimentConfig
from experiments.harness.fixtures import Fixture, FixtureSet
from experiments.harness.types import AlgorithmResult

from .color_math import distance_map

METRIC_DESCRIPTIONS = {
    "rgb": "Euclidean RGB distance normalized by the weighted RGB cube diagonal.",
    "hsv": "Weighted HSV distance with saturation-gated hue and normalized 0-100 scale.",
    "hsl": "Weighted HSL distance with saturation-gated hue and normalized 0-100 scale.",
    "xyz": "D65-normalized XYZ Euclidean distance with channel multipliers.",
    "lab": "D65 CIELAB Euclidean distance with channel multipliers.",
    "lch": "CIELAB-derived LCh distance with chroma-gated hue and normalized scale.",
    "deltae": "Simba-style CIE94-like DeltaE approximation with channel multipliers.",
}


def select_tolerance(distance: np.ndarray, gt_mask: np.ndarray) -> dict[str, Any]:
    """Select a tolerance on a calibration fixture using only its ground truth."""
    positive = distance[gt_mask]
    negative = distance[~gt_mask]
    if positive.size == 0 or negative.size == 0:
        raise ValueError("Calibration fixture must contain both target and background pixels")
    pos_max = float(positive.max())
    neg_min = float(negative.min())
    pos_sorted = np.sort(positive)
    neg_sorted = np.sort(negative)
    total_pos = pos_sorted.size
    if pos_max < neg_min:
        threshold = (pos_max + neg_min) * 0.5
        method = "midpoint_between_max_target_and_min_background"
        tp = np.searchsorted(pos_sorted, threshold, side="right")
        fp = np.searchsorted(neg_sorted, threshold, side="right")
        fn = total_pos - tp
        iou = tp / max(1, tp + fp + fn)
        return {
            "tolerance_pct": round(float(threshold), 6),
            "selection_method": method,
            "target_max_distance_pct": round(pos_max, 6),
            "nearest_background_distance_pct": round(neg_min, 6),
            "calibration_iou": round(float(iou), 6),
            "margin_pct": round(neg_min - pos_max, 6),
        }
    # Fallback when target and background distributions overlap on the calibration frame:
    # maximize IoU on a fixed grid and tie-break by Youden's J-like separation.
    thresholds = np.linspace(0.0, 100.0, 401)
    best: tuple[float, float, float, float] | None = None
    for threshold in thresholds:
        tp = int(np.searchsorted(pos_sorted, threshold, side="right"))
        fp = int(np.searchsorted(neg_sorted, threshold, side="right"))
        fn = total_pos - tp
        iou = tp / max(1, tp + fp + fn)
        tpr = tp / total_pos
        fpr = fp / neg_sorted.size
        score = (iou, tpr - fpr, -float(threshold))
        if best is None or score > best[:3]:
            best = (iou, tpr - fpr, -float(threshold), float(threshold))
    assert best is not None
    return {
        "tolerance_pct": round(best[3], 6),
        "selection_method": "max_calibration_iou_grid",
        "target_max_distance_pct": round(pos_max, 6),
        "nearest_background_distance_pct": round(neg_min, 6),
        "calibration_iou": round(float(best[0]), 6),
        "margin_pct": round(neg_min - pos_max, 6),
    }


@dataclass
class ColorDistanceAlgorithm:
    metric: str
    tolerance_pct: float
    multipliers: tuple[float, float, float]
    description: str

    def run(self, image: np.ndarray, fixture: Fixture, params: dict[str, Any]) -> AlgorithmResult:
        target_rgb = fixture.metadata.get("target_rgb")
        if not isinstance(target_rgb, (list, tuple)) or len(target_rgb) != 3:
            raise ValueError(f"Fixture {fixture.id} is missing metadata.target_rgb")
        metric = str(params.get("metric", self.metric))
        multipliers = tuple(float(v) for v in params.get("multipliers", self.multipliers))
        tolerance = float(params.get("tolerance_pct", self.tolerance_pct))
        distance = distance_map(image, target_rgb, metric, multipliers)
        mask = distance <= tolerance + 1e-9
        return AlgorithmResult(
            mask=mask,
            score=100.0 - distance,
            metadata={
                "metric": metric,
                "tolerance_pct": tolerance,
                "multipliers": list(multipliers),
            },
        )


def build_algorithms(
    config: ExperimentConfig, fixture_set: FixtureSet
) -> tuple[dict[str, ColorDistanceAlgorithm], dict[str, Any]]:
    calibration_cfg = config.raw.get("calibration", {})
    calibration_fixture_id = str(calibration_cfg.get("fixture_id", "clean_patches"))
    mask_annotation = str(calibration_cfg.get("mask_annotation", "target_mask"))
    calibration_fixture = fixture_set.get(calibration_fixture_id)
    calibration_image = calibration_fixture.load_image()
    calibration_mask = calibration_fixture.load_mask(mask_annotation)
    target_rgb = calibration_fixture.metadata.get("target_rgb")
    if not isinstance(target_rgb, (list, tuple)) or len(target_rgb) != 3:
        raise ValueError("Calibration fixture needs metadata.target_rgb")

    algorithms: dict[str, ColorDistanceAlgorithm] = {}
    calibration_info: dict[str, Any] = {}
    for entry in config.algorithms:
        metric = str(entry.params.get("metric", entry.id)).lower()
        if metric not in METRIC_DESCRIPTIONS:
            raise ValueError(f"Unknown metric {metric!r} for algorithm {entry.id}")
        multipliers_raw = entry.params.get("multipliers", [1.0, 1.0, 1.0])
        multipliers = tuple(float(v) for v in multipliers_raw)
        distance = distance_map(calibration_image, target_rgb, metric, multipliers)
        calibration = select_tolerance(distance, calibration_mask)
        calibration_info[entry.id] = {
            "metric": metric,
            "multipliers": list(multipliers),
            **calibration,
        }
        algorithms[entry.id] = ColorDistanceAlgorithm(
            metric=metric,
            tolerance_pct=float(calibration["tolerance_pct"]),
            multipliers=multipliers,
            description=METRIC_DESCRIPTIONS[metric],
        )
    setup = {
        "calibration_fixture": calibration_fixture_id,
        "calibration_mask_annotation": mask_annotation,
        "calibration_note": (
            "Tolerances are selected once on clean_patches and reused unchanged on all "
            "evaluation fixtures. No other fixture contributes to threshold selection."
        ),
        "algorithms": calibration_info,
        "parity_note": (
            "Formulas follow the mathematical definitions documented in the upstream "
            "architecture study; upstream Simba code and scripts were not executed. "
            "This is clean-room mathematical parity, not runtime binary parity."
        ),
    }
    return algorithms, setup
