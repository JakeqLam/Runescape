"""Phase 3A/3B/3C structural and calibration validity tests (offline only)."""
from __future__ import annotations

import ast
import json
from pathlib import Path

import cv2
import numpy as np

from experiments.color_generalization_v1.algorithms import (
    build_algorithms as build_generalization,
)
from experiments.color_generalization_v1.analysis import distribution_stats, oracle_iou
from experiments.color_generalization_v1.calibration import (
    calibration_fixtures,
    select_global_tolerance,
)
from experiments.harness.config import load_config
from experiments.harness.fixtures import load_fixture_set
from experiments.illumination_robustness_v1.algorithms import (
    build_algorithms as build_illumination,
)
from experiments.illumination_robustness_v1.illumination import (
    TRANSFORMS,
    border_median_distance,
    gray_world,
    otsu_threshold,
    select_border_ratio,
)

ROOT = Path(__file__).resolve().parents[2]
V2_MANIFEST = ROOT / "experiments" / "fixtures" / "v2" / "manifest.json"


def test_v2_manifest_splits_coverage_and_provenance():
    fixture_set = load_fixture_set(V2_MANIFEST)
    assert fixture_set.set_id == "color_generalization_v1"
    assert fixture_set.version == "1.0.0"
    assert len(fixture_set.fixtures) == 69
    split_counts = {"calibration": 0, "development": 0, "heldout": 0}
    colors = set()
    sizes = set()
    tags = set()
    real_images = []
    stop_motion = []
    for fixture in fixture_set:
        meta = fixture.metadata
        split = meta["split"]
        split_counts[split] += 1
        colors.add(tuple(meta["target_rgb"]))
        sizes.add((fixture.width, fixture.height))
        tags.update(meta.get("tags", []))
        image = fixture.load_image()
        mask = fixture.load_mask()
        assert image.shape == (fixture.height, fixture.width, 3)
        assert mask.shape == (fixture.height, fixture.width)
        assert mask.dtype == np.bool_ and mask.any() and (~mask).any()
        if meta["source_kind"] == "real_image_composite":
            real_images.append(fixture.id)
            assert meta.get("source_id") and meta.get("source_license")
        if "stop_motion" in meta.get("tags", []):
            stop_motion.append(fixture.id)
        if meta.get("occlusion_nominal", 0) > 0:
            assert 0.0 < meta["occlusion_actual"] < 1.0
        if meta.get("jpeg_quality") is not None:
            assert fixture.image_path.suffix == ".jpg"
    assert split_counts == {"calibration": 10, "development": 27, "heldout": 32}
    # Only calibration fixtures may start with cal_ and carry the calibration split.
    assert all(
        fixture.id.startswith("cal_")
        for fixture in fixture_set
        if fixture.metadata["split"] == "calibration"
    )
    assert len(colors) >= 10
    assert len(sizes) >= 5
    for required_tag in (
        "illumination", "brightness", "color_temperature", "shading", "compression", "jpeg",
        "occlusion", "resolution_tiny", "resolution_large", "real_photo", "stop_motion",
        "synthetic_vfx", "close_decoys",
    ):
        assert required_tag in tags, f"missing coverage tag {required_tag}"
    assert len(real_images) >= 12
    assert len(stop_motion) >= 5
    sources = json.loads((V2_MANIFEST.parent / "sources" / "sources.json").read_text(encoding="utf-8"))
    assert len(sources["sources"]) == 9
    assert all(
        source["license"].startswith(("CC0", "Public domain"))
        for source in sources["sources"]
    )


def test_calibration_separation_and_tolerance_selection():
    fixture_set = load_fixture_set(V2_MANIFEST)
    cal_fixtures = calibration_fixtures(fixture_set)
    assert len(cal_fixtures) == 10
    assert all(fixture.metadata["split"] == "calibration" for fixture in cal_fixtures)
    config = load_config(ROOT / "experiments" / "color_generalization_v1" / "config.json")
    algorithms, setup = build_generalization(config, fixture_set)
    assert set(algorithms) == {entry.id for entry in config.algorithms}
    assert set(setup["calibration_fixture_ids"]) == {fixture.id for fixture in cal_fixtures}
    assert setup["calibration_split"] == "calibration"
    for algorithm in algorithms.values():
        assert 0.0 <= algorithm.tolerance_pct <= 100.0

    # Synthetic check: target distances 1..2, background 8..10. The optimal plateau spans 2..8;
    # midpoint selection should choose a robust interior threshold.
    gt = np.zeros((4, 4), dtype=bool)
    gt[0, :] = True
    distance = np.array([
        [1.0, 1.5, 2.0, 2.0],
        [8.0, 8.0, 9.0, 9.0],
        [8.0, 8.0, 9.0, 9.0],
        [8.0, 9.0, 10.0, 10.0],
    ])
    info = select_global_tolerance([("a", distance, gt)])
    assert info["calibration_macro_iou"] == 1.0
    assert 2.0 < info["tolerance_pct"] < 8.0

    gt2 = gt.copy()
    distance2 = distance.copy()
    distance2[1, 0] = 3.0
    info2 = select_global_tolerance([("a", distance, gt), ("b", distance2, gt2)])
    assert info2["calibration_macro_iou"] == 1.0
    assert 2.0 < info2["tolerance_pct"] < 8.0


def test_border_ratio_calibration_and_adaptive_helpers():
    gt = np.zeros((10, 10), dtype=bool)
    gt[4:6, 4:6] = True
    distance = np.full((10, 10), 10.0)
    distance[gt] = 2.0
    info = select_border_ratio([("a", distance, gt)])
    assert info["calibration_macro_iou"] == 1.0
    assert 0.2 <= info["ratio"] < 0.8
    assert border_median_distance(distance) == 10.0

    bimodal = np.array([[1, 1, 1, 1, 9, 9, 9, 9]], dtype=np.float64)
    threshold = otsu_threshold(bimodal)
    assert 1.0 <= threshold < 9.0
    stats = distribution_stats([0.0, 0.5, 1.0])
    assert stats["median"] == 0.5 and stats["min"] == 0.0 and stats["max"] == 1.0


def test_illumination_transforms_and_algorithm_build():
    rng = np.random.default_rng(7)
    image = np.zeros((32, 48, 3), dtype=np.uint8)
    image[:] = (40, 90, 170)
    image[8:24, 12:36] = (64, 112, 176)
    image = np.clip(image.astype(np.float32) + rng.normal(0, 2.0, image.shape), 0, 255).astype(np.uint8)
    for name, transform in TRANSFORMS.items():
        output = transform(image)
        assert output.shape == image.shape and output.dtype == np.uint8, name
        assert np.isfinite(output).all()
    balanced = gray_world(image).astype(np.float32)
    means = balanced.reshape(-1, 3).mean(axis=0)
    assert np.allclose(means, means.mean(), atol=1.5)

    fixture_set = load_fixture_set(V2_MANIFEST)
    config = load_config(ROOT / "experiments" / "illumination_robustness_v1" / "config.json")
    algorithms, setup = build_illumination(config, fixture_set)
    assert set(algorithms) == {entry.id for entry in config.algorithms}
    cal_ids = {fixture.id for fixture in calibration_fixtures(fixture_set)}
    assert set(setup["calibration_fixture_ids"]) == cal_ids
    assert all("cal_" in fixture_id for fixture_id in setup["calibration_fixture_ids"])
    # One fixed and one adaptive algorithm must produce valid offline result structures.
    fixture = fixture_set.get("dev_copper_bright")
    for algorithm_id in ("lab_pct", "lab_local_illum_fixed", "lab_otsu", "lab_border_adaptive"):
        result = algorithms[algorithm_id].run(
            fixture.load_image(), fixture, {"kind": "any"}
        )
        assert result.mask is not None and result.score is not None
        assert result.mask.shape == (fixture.height, fixture.width)
        assert result.mask.dtype == np.bool_
        assert np.isfinite(result.score).all()
    # Fixture images are BGR uint8; verify cv2 import usage remains only offline.
    sample = cv2.imread(str(fixture.image_path), cv2.IMREAD_COLOR)
    assert sample is not None and sample.shape == (fixture.height, fixture.width, 3)


def test_oracle_iou_perfect_and_tied_scores():
    gt = np.zeros((2, 2), dtype=bool)
    gt[0, 0] = True
    score = np.array([[10.0, 0.0], [0.0, 0.0]])
    iou, threshold = oracle_iou(score, gt)
    assert iou == 1.0 and threshold == 10.0
    tied = np.zeros((1, 4), dtype=np.float64)
    tied_gt = np.array([[True, True, False, False]])
    iou_tied, _ = oracle_iou(tied, tied_gt)
    assert 0.4 < iou_tied < 0.6


def test_phase3_experiment_modules_import_isolated():
    files = [
        ROOT / "experiments" / "fixtures" / "generate_color_generalization_v2.py",
        ROOT / "experiments" / "color_generalization_v1" / "algorithms.py",
        ROOT / "experiments" / "color_generalization_v1" / "calibration.py",
        ROOT / "experiments" / "color_generalization_v1" / "analysis.py",
        ROOT / "experiments" / "illumination_robustness_v1" / "illumination.py",
        ROOT / "experiments" / "illumination_robustness_v1" / "algorithms.py",
    ]
    forbidden = (
        "backend.app.input", "backend.app.capture", "backend.app.interaction",
        "backend.app.services", "pyautogui", "win32gui", "urllib.request",
    )
    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            else:
                continue
            for name in names:
                assert not name.startswith(forbidden), f"{path.name}: forbidden import {name}"
