"""Phase 3B: seven Phase 2 color-distance metrics on the expanded fixture set.

Tolerance calibration uses *only* fixtures with metadata.split == "calibration"; development and
held-out fixtures never contribute to threshold selection.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from experiments.color_distance_v1.color_math import distance_map
from experiments.harness.config import ExperimentConfig
from experiments.harness.fixtures import Fixture, FixtureSet
from experiments.harness.types import AlgorithmResult

from .calibration import calibration_fixtures, select_global_tolerance

METRIC_DESCRIPTIONS = {
    "rgb": "Euclidean RGB distance normalized by the weighted RGB cube diagonal.",
    "hsv": "Weighted HSV distance with saturation-gated hue and normalized 0-100 scale.",
    "hsl": "Weighted HSL distance with saturation-gated hue and normalized 0-100 scale.",
    "xyz": "D65-normalized XYZ Euclidean distance with channel multipliers.",
    "lab": "D65 CIELAB Euclidean distance with channel multipliers.",
    "lch": "CIELAB-derived LCh distance with chroma-gated hue and normalized scale.",
    "deltae": "Simba-style CIE94-like DeltaE approximation with channel multipliers.",
}


@dataclass
class GlobalColorDistanceAlgorithm:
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
) -> tuple[dict[str, GlobalColorDistanceAlgorithm], dict[str, Any]]:
    calibration_cfg = config.raw.get("calibration", {})
    calibration_split = str(calibration_cfg.get("split", "calibration"))
    mask_annotation = str(calibration_cfg.get("mask_annotation", "target_mask"))
    cal_fixtures = calibration_fixtures(fixture_set, calibration_split)
    cal_arrays: list[tuple[str, np.ndarray, np.ndarray, list[int]]] = []
    for fixture in cal_fixtures:
        target_rgb = fixture.metadata.get("target_rgb")
        if not isinstance(target_rgb, (list, tuple)) or len(target_rgb) != 3:
            raise ValueError(f"Calibration fixture {fixture.id} missing target_rgb")
        image = fixture.load_image()
        mask = fixture.load_mask(mask_annotation)
        cal_arrays.append((fixture.id, image, mask, list(target_rgb)))

    algorithms: dict[str, GlobalColorDistanceAlgorithm] = {}
    calibration_info: dict[str, Any] = {}
    for entry in config.algorithms:
        metric = str(entry.params.get("metric", entry.id)).lower()
        if metric not in METRIC_DESCRIPTIONS:
            raise ValueError(f"Unknown metric {metric!r} for algorithm {entry.id}")
        multipliers = tuple(float(v) for v in entry.params.get("multipliers", [1.0, 1.0, 1.0]))
        distance_masks = [
            (fixture_id, distance_map(image, target_rgb, metric, multipliers), mask)
            for fixture_id, image, mask, target_rgb in cal_arrays
        ]
        calibration = select_global_tolerance(distance_masks)
        calibration_info[entry.id] = {
            "metric": metric,
            "multipliers": list(multipliers),
            **calibration,
        }
        algorithms[entry.id] = GlobalColorDistanceAlgorithm(
            metric=metric,
            tolerance_pct=float(calibration["tolerance_pct"]),
            multipliers=multipliers,
            description=METRIC_DESCRIPTIONS[metric],
        )

    setup = {
        "calibration_split": calibration_split,
        "calibration_fixture_ids": [fixture.id for fixture in cal_fixtures],
        "calibration_mask_annotation": mask_annotation,
        "calibration_policy": (
            "One global 0-100 tolerance per metric maximizes macro mask IoU across calibration-split "
            "fixtures only (equal weight per fixture), with macro F1 tie-breaking. Development and "
            "held-out fixtures never influence threshold selection."
        ),
        "algorithms": calibration_info,
        "parity_note": (
            "Formulas reuse the Phase 2 clean-room color_math implementation; upstream Simba was not "
            "executed. This is clean-room mathematical parity, not runtime binary parity."
        ),
    }
    return algorithms, setup
