"""Phase 3C algorithms: fixed raw baselines vs illumination normalization and adaptive segmentation.

All fixed-threshold tolerances and adaptive border ratios are selected using only fixtures with
metadata.split == "calibration". Otsu thresholds use no labels/calibration. Development/heldout
fixtures never influence any selection.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from experiments.color_distance_v1.color_math import distance_map
from experiments.color_generalization_v1.calibration import (
    calibration_fixtures,
    select_global_tolerance,
)
from experiments.harness.config import ExperimentConfig
from experiments.harness.fixtures import Fixture, FixtureSet
from experiments.harness.types import AlgorithmResult

from .illumination import (
    TRANSFORMS,
    border_median_distance,
    otsu_threshold,
    select_border_ratio,
)


def _target_rgb(fixture: Fixture) -> tuple[float, float, float]:
    target = fixture.metadata.get("target_rgb")
    if not isinstance(target, (list, tuple)) or len(target) != 3:
        raise ValueError(f"Fixture {fixture.id} is missing metadata.target_rgb")
    return float(target[0]), float(target[1]), float(target[2])


@dataclass
class FixedTransformAlgorithm:
    transform_name: str
    metric: str
    tolerance_pct: float
    multipliers: tuple[float, float, float]
    description: str

    def run(self, image: np.ndarray, fixture: Fixture, params: dict[str, Any]) -> AlgorithmResult:
        transform = TRANSFORMS[self.transform_name]
        metric = str(params.get("metric", self.metric))
        multipliers = tuple(float(v) for v in params.get("multipliers", self.multipliers))
        tolerance = float(params.get("tolerance_pct", self.tolerance_pct))
        transformed = transform(image)
        distance = distance_map(transformed, _target_rgb(fixture), metric, multipliers)
        mask = distance <= tolerance + 1e-9
        return AlgorithmResult(
            mask=mask,
            score=100.0 - distance,
            metadata={
                "transform": self.transform_name,
                "metric": metric,
                "multipliers": list(multipliers),
                "tolerance_pct": tolerance,
                "threshold_pct": tolerance,
            },
        )


@dataclass
class OtsuAlgorithm:
    transform_name: str
    metric: str = "lab"
    multipliers: tuple[float, float, float] = (1.0, 1.0, 1.0)
    description: str = ""

    def run(self, image: np.ndarray, fixture: Fixture, params: dict[str, Any]) -> AlgorithmResult:
        transform = TRANSFORMS[self.transform_name]
        metric = str(params.get("metric", self.metric))
        multipliers = tuple(float(v) for v in params.get("multipliers", self.multipliers))
        transformed = transform(image)
        distance = distance_map(transformed, _target_rgb(fixture), metric, multipliers)
        threshold = otsu_threshold(distance)
        mask = distance <= threshold + 1e-9
        return AlgorithmResult(
            mask=mask,
            score=100.0 - distance,
            metadata={
                "transform": self.transform_name,
                "metric": metric,
                "multipliers": list(multipliers),
                "threshold_pct": round(threshold, 6),
                "threshold_source": "per_image_otsu",
            },
        )


@dataclass
class BorderAdaptiveAlgorithm:
    transform_name: str
    ratio: float
    metric: str = "lab"
    multipliers: tuple[float, float, float] = (1.0, 1.0, 1.0)
    border_fraction: float = 0.04
    description: str = ""
    extra_metadata: dict[str, Any] = field(default_factory=dict)

    def run(self, image: np.ndarray, fixture: Fixture, params: dict[str, Any]) -> AlgorithmResult:
        transform = TRANSFORMS[self.transform_name]
        metric = str(params.get("metric", self.metric))
        multipliers = tuple(float(v) for v in params.get("multipliers", self.multipliers))
        transformed = transform(image)
        distance = distance_map(transformed, _target_rgb(fixture), metric, multipliers)
        border_median = border_median_distance(distance, self.border_fraction)
        threshold = self.ratio * border_median
        mask = distance <= threshold + 1e-9
        return AlgorithmResult(
            mask=mask,
            score=100.0 - distance,
            metadata={
                "transform": self.transform_name,
                "metric": metric,
                "multipliers": list(multipliers),
                "ratio": self.ratio,
                "border_median_pct": round(border_median, 6),
                "threshold_pct": round(threshold, 6),
                "threshold_source": "border_ratio",
            },
        )


def _calibration_arrays(
    fixture_set: FixtureSet, split: str, mask_annotation: str
) -> list[tuple[str, np.ndarray, np.ndarray, tuple[float, float, float]]]:
    fixtures = calibration_fixtures(fixture_set, split)
    output = []
    for fixture in fixtures:
        image = fixture.load_image()
        mask = fixture.load_mask(mask_annotation)
        output.append((fixture.id, image, mask, _target_rgb(fixture)))
    return output


def build_algorithms(
    config: ExperimentConfig, fixture_set: FixtureSet
) -> tuple[dict[str, Any], dict[str, Any]]:
    calibration_cfg = config.raw.get("calibration", {})
    calibration_split = str(calibration_cfg.get("split", "calibration"))
    mask_annotation = str(calibration_cfg.get("mask_annotation", "target_mask"))
    calibrations = _calibration_arrays(fixture_set, calibration_split, mask_annotation)
    calibration_ids = [item[0] for item in calibrations]
    tolerance_cache: dict[tuple[str, str, tuple[float, ...]], dict[str, Any]] = {}
    ratio_cache: dict[tuple[str, str, tuple[float, ...]], dict[str, Any]] = {}

    def tolerance_for(transform_name: str, metric: str, multipliers: tuple[float, float, float]) -> dict[str, Any]:
        key = (transform_name, metric, multipliers)
        if key not in tolerance_cache:
            transform = TRANSFORMS[transform_name]
            distance_masks = [
                (fixture_id, distance_map(transform(image), target_rgb, metric, multipliers), mask)
                for fixture_id, image, mask, target_rgb in calibrations
            ]
            tolerance_cache[key] = select_global_tolerance(distance_masks)
        return tolerance_cache[key]

    def ratio_for(transform_name: str, metric: str, multipliers: tuple[float, float, float]) -> dict[str, Any]:
        key = (transform_name, metric, multipliers)
        if key not in ratio_cache:
            transform = TRANSFORMS[transform_name]
            distance_masks = [
                (fixture_id, distance_map(transform(image), target_rgb, metric, multipliers), mask)
                for fixture_id, image, mask, target_rgb in calibrations
            ]
            ratio_cache[key] = select_border_ratio(distance_masks)
        return ratio_cache[key]

    algorithms: dict[str, Any] = {}
    setup_algorithms: dict[str, Any] = {}
    for entry in config.algorithms:
        kind = str(entry.params.get("kind", "fixed"))
        transform_name = str(entry.params.get("transform", "raw"))
        if transform_name not in TRANSFORMS:
            raise ValueError(f"Unknown transform {transform_name!r} for {entry.id}")
        metric = str(entry.params.get("metric", "lab")).lower()
        multipliers = tuple(float(v) for v in entry.params.get("multipliers", [1.0, 1.0, 1.0]))
        description = str(entry.params.get("description", ""))
        if kind == "fixed":
            calibration = tolerance_for(transform_name, metric, multipliers)
            algorithms[entry.id] = FixedTransformAlgorithm(
                transform_name=transform_name,
                metric=metric,
                tolerance_pct=float(calibration["tolerance_pct"]),
                multipliers=multipliers,
                description=description,
            )
            setup_algorithms[entry.id] = {
                "kind": kind,
                "transform": transform_name,
                "metric": metric,
                "multipliers": list(multipliers),
                **calibration,
            }
        elif kind == "otsu":
            calibration = {
                "selection_method": "unsupervised_per_image_otsu",
                "calibration_macro_iou": None,
                "per_fixture": [],
            }
            algorithms[entry.id] = OtsuAlgorithm(
                transform_name=transform_name,
                metric=metric,
                multipliers=multipliers,
                description=description,
            )
            setup_algorithms[entry.id] = {
                "kind": kind,
                "transform": transform_name,
                "metric": metric,
                "multipliers": list(multipliers),
                **calibration,
            }
        elif kind == "border":
            calibration = ratio_for(transform_name, metric, multipliers)
            algorithms[entry.id] = BorderAdaptiveAlgorithm(
                transform_name=transform_name,
                ratio=float(calibration["ratio"]),
                metric=metric,
                multipliers=multipliers,
                description=description,
            )
            setup_algorithms[entry.id] = {
                "kind": kind,
                "transform": transform_name,
                "metric": metric,
                "multipliers": list(multipliers),
                **calibration,
            }
        else:
            raise ValueError(f"Unknown algorithm kind {kind!r} for {entry.id}")

    setup = {
        "calibration_split": calibration_split,
        "calibration_fixture_ids": calibration_ids,
        "calibration_mask_annotation": mask_annotation,
        "calibration_policy": (
            "Fixed tolerances and border threshold ratios are calibrated only on calibration-split "
            "fixtures (macro IoU maximization). Otsu uses per-image unsupervised thresholding with no "
            "labels. Development/held-out fixtures never contribute to selection."
        ),
        "algorithms": setup_algorithms,
        "implementation_note": (
            "Clean-room NumPy/OpenCV illumination normalization and adaptive threshold helpers; "
            "no upstream scripts were executed and no frozen production recognizer was changed."
        ),
    }
    return algorithms, setup
