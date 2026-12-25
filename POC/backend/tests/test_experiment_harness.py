"""Tests for the isolated offline experiment harness and knowledge registry."""
from __future__ import annotations

import copy
import json
import sys
import types
from pathlib import Path

import cv2
import numpy as np
import pytest

from experiments.color_distance_v1.algorithms import build_algorithms, select_tolerance
from experiments.color_distance_v1.color_math import (
    distance_map,
    rgb_to_hsl,
    rgb_to_hsv,
    rgb_to_lab,
)
from experiments.harness.config import ConfigError, RegressionConfig, load_config
from experiments.harness.fixtures import FixtureError, load_fixture_set
from experiments.harness.knowledge import (
    KnowledgeError,
    discover_experiment_ids,
    load_knowledge,
    render_knowledge_report,
    validate_knowledge,
)
from experiments.harness.metrics import (
    average_precision,
    box_metrics,
    mask_metrics,
    timing_stats,
)
from experiments.harness.runner import compare_to_baseline, run_experiment
from experiments.harness.types import AlgorithmResult

ROOT = Path(__file__).resolve().parents[2]


def _write_fixture_set(base: Path) -> Path:
    base.mkdir(parents=True)
    image = np.zeros((48, 64, 3), dtype=np.uint8)
    image[:] = (32, 48, 64)
    image[10:30, 10:30] = (64, 112, 176)
    mask = np.zeros((48, 64), dtype=np.uint8)
    mask[10:30, 10:30] = 255
    image_path = base / "image.png"
    mask_path = base / "mask.png"
    assert cv2.imwrite(str(image_path), image)
    assert cv2.imwrite(str(mask_path), mask)
    import hashlib

    def digest(path: Path) -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest()

    manifest = {
        "schema_version": 1,
        "set_id": "tiny",
        "version": "1.0.0",
        "fixtures": [{
            "id": "tiny_mask",
            "version": "1.0.0",
            "image": "image.png",
            "sha256": digest(image_path),
            "width": 64,
            "height": 48,
            "annotations": [{
                "id": "target_mask",
                "kind": "mask",
                "path": "mask.png",
                "sha256": digest(mask_path),
            }],
            "metadata": {"target_rgb": [176, 112, 64]},
        }],
    }
    manifest_path = base / "manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    return manifest_path


def _fake_algorithm_module(monkeypatch: pytest.MonkeyPatch, invert: bool = False) -> None:
    module = types.ModuleType("fake_offline_algorithm")

    def build_algorithms(config, fixture_set):
        class FixedMask:
            description = "Fixed test mask"

            def run(self, image, fixture, params):
                mask = np.zeros(image.shape[:2], dtype=bool)
                mask[10:30, 10:30] = True
                if params.get("invert", invert):
                    mask = ~mask
                return AlgorithmResult(
                    mask=mask,
                    score=mask.astype(np.float64),
                    metadata={"kind": "fixed"},
                )

        return {"fixed": FixedMask()}, {"note": "test setup"}

    module.build_algorithms = build_algorithms
    monkeypatch.setitem(sys.modules, "fake_offline_algorithm", module)


def _experiment_config(manifest_path: Path, *, extra_algo: dict | None = None) -> Path:
    config = {
        "schema_version": 1,
        "experiment_id": "tiny-exp",
        "version": "1.0.0",
        "title": "Tiny harness experiment",
        "description": "Unit-test fixture configuration.",
        "fixture_manifest": manifest_path.name,
        "fixture_set_id": "tiny",
        "fixture_set_version": "1.0.0",
        "algorithms_module": "fake_offline_algorithm",
        "algorithms": [{"id": "fixed", "params": extra_algo or {}}],
        "timing": {"warmup": 0, "repetitions": 2},
        "output": {
            "result": "out/latest.json",
            "report": "out/report.md",
            "diagnostics": "out/diag",
        },
        "regression": {
            "baseline_path": "out/baseline.json",
            "metrics": ["iou", "f1", "precision", "recall", "average_precision"],
            "min_delta": 0.0,
            "check_latency": False,
        },
    }
    config_path = manifest_path.parent / "config.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    return config_path


def test_fixture_manifest_verifies_hashes_and_loads_mask(tmp_path):
    manifest = _write_fixture_set(tmp_path / "fixtures")
    fixture_set = load_fixture_set(manifest)
    fixture = fixture_set.get("tiny_mask")
    image = fixture.load_image()
    mask = fixture.load_mask()
    assert image.shape == (48, 64, 3)
    assert mask.dtype == np.bool_
    assert int(mask.sum()) == 400
    assert fixture.metadata["target_rgb"] == [176, 112, 64]

    (tmp_path / "fixtures" / "image.png").write_bytes(b"tampered")
    with pytest.raises(FixtureError, match="hash mismatch"):
        load_fixture_set(manifest)


def test_versioned_synthetic_color_fixtures_load():
    fixture_set = load_fixture_set(ROOT / "experiments" / "fixtures" / "v1" / "manifest.json")
    assert fixture_set.set_id == "synthetic_color_v1"
    assert fixture_set.version == "1.0.0"
    assert len(fixture_set.fixtures) == 6
    for fixture in fixture_set:
        image = fixture.load_image()
        mask = fixture.load_mask()
        assert image.shape == (96, 160, 3)
        assert mask.shape == (96, 160)
        assert mask.any() and (~mask).any()


def test_mask_box_ap_timing_metrics():
    gt = np.zeros((10, 10), dtype=bool)
    gt[2:5, 2:5] = True
    pred = np.zeros((10, 10), dtype=bool)
    pred[2:4, 2:5] = True
    metrics = mask_metrics(pred, gt)
    assert metrics["tp"] == 6 and metrics["fn"] == 3 and metrics["fp"] == 0
    assert metrics["precision"] == 1.0
    assert metrics["recall"] == pytest.approx(6 / 9)
    assert metrics["iou"] == pytest.approx(6 / 9)
    perfect = mask_metrics(gt, gt)
    assert perfect["iou"] == 1.0 and perfect["f1"] == 1.0
    empty = mask_metrics(np.zeros((4, 4), bool), np.zeros((4, 4), bool))
    assert empty["iou"] == 1.0 and empty["precision"] == 1.0
    with pytest.raises(ValueError):
        mask_metrics(np.zeros((4, 4), bool), np.zeros((4, 5), bool))

    predicted_boxes = [
        {"bbox": [0, 0, 10, 10], "score": 0.9},
        {"bbox": [20, 20, 30, 30], "score": 0.8},
    ]
    gt_boxes = [
        {"bbox": [1, 1, 11, 11]},
        {"bbox": [20, 20, 28, 28]},
        {"bbox": [40, 40, 45, 45]},
    ]
    boxes = box_metrics(predicted_boxes, gt_boxes, iou_threshold=0.5)
    assert boxes["tp"] == 2 and boxes["fp"] == 0 and boxes["fn"] == 1
    assert boxes["recall"] == pytest.approx(2 / 3)

    labels = np.array([[True, True, False, False]])
    assert average_precision(np.array([[0.9, 0.8, 0.2, 0.1]]), labels) == 1.0
    equal_scores = average_precision(np.zeros((1, 4)), labels)
    assert equal_scores == pytest.approx(0.5)
    stats = timing_stats([1.0, 2.0, 3.0])
    assert stats["count"] == 3
    assert stats["median_ms"] == 2.0


def test_color_math_reference_and_numeric_stability():
    red = np.array([[[0, 0, 255]]], dtype=np.uint8)  # BGR red
    h, s, v = rgb_to_hsv(np.array([[[255, 0, 0]]], dtype=np.float64))
    assert h.item() == pytest.approx(0.0, abs=1e-6)
    assert s.item() == pytest.approx(100.0)
    assert v.item() == pytest.approx(100.0)
    h_sl, s_sl, l_sl = rgb_to_hsl(np.array([[[255, 0, 0]]], dtype=np.float64))
    assert h_sl.item() == pytest.approx(0.0, abs=1e-6)
    assert s_sl.item() == pytest.approx(100.0)
    assert l_sl.item() == pytest.approx(50.0)
    white_lab = rgb_to_lab(np.array([[[255, 255, 255]]], dtype=np.float64)).reshape(3)
    assert white_lab[0] == pytest.approx(100.0, abs=0.05)
    assert white_lab[1] == pytest.approx(0.0, abs=0.1)
    for metric in ("rgb", "hsv", "hsl", "xyz", "lab", "lch", "deltae"):
        assert distance_map(red, (255, 0, 0), metric).item() == pytest.approx(0.0, abs=1e-6)
        white_black = distance_map(np.full((1, 1, 3), 255, np.uint8), (0, 0, 0), metric).item()
        assert np.isfinite(white_black)
        assert 0.0 <= white_black <= 100.0
    rgb_white_black = distance_map(np.full((1, 1, 3), 255, np.uint8), (0, 0, 0), "rgb").item()
    assert rgb_white_black == pytest.approx(100.0)
    lab_white_black = distance_map(np.full((1, 1, 3), 255, np.uint8), (0, 0, 0), "lab").item()
    assert lab_white_black == pytest.approx(100.0 / 3.0, rel=1e-3)


def test_tolerance_calibration_prefers_midpoint_and_handles_overlap():
    gt = np.zeros((4, 4), dtype=bool)
    gt[0, :] = True
    distance = np.array([
        [1.0, 2.0, 3.0, 4.0],
        [6.0, 7.0, 8.0, 9.0],
        [6.0, 7.0, 8.0, 9.0],
        [6.0, 7.0, 8.0, 9.0],
    ])
    info = select_tolerance(distance, gt)
    assert info["selection_method"] == "midpoint_between_max_target_and_min_background"
    assert info["tolerance_pct"] == pytest.approx(5.0)
    assert info["calibration_iou"] == 1.0
    overlap = distance.copy()
    overlap[1, 0] = 3.0  # background pixel overlaps target distance range
    fallback = select_tolerance(overlap, gt)
    assert fallback["selection_method"] == "max_calibration_iou_grid"
    assert 0.0 <= fallback["tolerance_pct"] <= 100.0


def test_runner_baseline_report_and_regression(tmp_path, monkeypatch):
    manifest = _write_fixture_set(tmp_path / "fixtures")
    config_path = _experiment_config(manifest)
    _fake_algorithm_module(monkeypatch)
    config = load_config(config_path)

    baseline_result = run_experiment(config, write_baseline=True)
    assert baseline_result["regression"]["status"] == "baseline_created"
    output_dir = manifest.parent
    assert (output_dir / "out" / "latest.json").is_file()
    assert (output_dir / "out" / "baseline.json").is_file()
    assert (output_dir / "out" / "report.md").is_file()
    assert (output_dir / "out" / "diag" / "tiny_mask.png").is_file()
    assert baseline_result["aggregate"]["fixed"]["mask"]["iou"] == 1.0
    assert baseline_result["aggregate"]["fixed"]["average_precision"] == 1.0
    report = (output_dir / "out" / "report.md").read_text(encoding="utf-8")
    assert "Tiny harness experiment" in report
    assert "Baseline regression" in report
    assert "tiny_mask" in report

    second = run_experiment(config)
    assert second["regression"]["status"] == "passed"
    assert second["regression"]["comparisons"]
    assert all(item["passed"] for item in second["regression"]["comparisons"])

    current = copy.deepcopy(second)
    current["aggregate"]["fixed"]["mask"]["iou"] = 0.5
    regression = RegressionConfig(baseline_path=output_dir / "out" / "baseline.json", min_delta=0.01)
    failed = compare_to_baseline(current, second, regression)
    assert failed["status"] == "failed"
    assert any(item["metric"] == "iou" and not item["passed"] for item in failed["comparisons"])


def test_config_rejects_unsupported_schema(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"schema_version": 99}), encoding="utf-8")
    with pytest.raises(ConfigError, match="schema_version"):
        load_config(path)


def test_color_experiment_builds_calibrated_algorithms():
    config = load_config(ROOT / "experiments" / "color_distance_v1" / "config.json")
    fixture_set = load_fixture_set(config.fixture_manifest)
    algorithms, setup = build_algorithms(config, fixture_set)
    assert len(algorithms) == 7
    assert set(algorithms) == {entry.id for entry in config.algorithms}
    assert setup["calibration_fixture"] == "clean_patches"
    for algorithm_id, info in setup["algorithms"].items():
        assert info["calibration_iou"] == 1.0
        assert info["target_max_distance_pct"] < info["nearest_background_distance_pct"]
        assert 0.0 <= info["tolerance_pct"] <= 100.0
        assert algorithms[algorithm_id].description


def _knowledge_entry(entry_id: str, entry_type: str, **overrides):
    entry = {
        "id": entry_id,
        "type": entry_type,
        "title": f"Title {entry_id}",
        "evidence_kind": "observation" if entry_type in {"validated_finding", "failed_approach"} else "interpretation",
        "status": "supported" if entry_type == "validated_finding" else (
            "recorded" if entry_type == "failed_approach" else "proposed"
        ),
        "statement": f"Statement for {entry_id}",
        "observation": "Measured observation." if entry_type == "validated_finding" else "",
        "interpretation": "Interpretation text.",
        "source_refs": ["docs/research/upstream-architecture-study.md"],
        "experiment_refs": ["exp-test"] if entry_type in {"validated_finding", "failed_approach"} else [],
        "related": [],
        "limitations": ["Synthetic fixture scope."],
        "created_at": "2026-12-23T00:00:00Z",
        "updated_at": "2026-12-23T00:00:00Z",
    }
    entry.update(overrides)
    return entry


def test_knowledge_validation_requires_experiment_links_and_separates_evidence():
    entry_types = [
        "research_finding", "algorithm_description", "hypothesis", "validated_finding",
        "failed_approach", "known_limitation", "architectural_decision", "open_question",
    ]
    entries = [
        _knowledge_entry(f"K-{index:03d}", entry_type)
        for index, entry_type in enumerate(entry_types, 1)
    ]
    registry = {"schema_version": 1, "updated_at": "2026-12-23T00:00:00Z", "entries": entries}
    validation = validate_knowledge(registry, experiment_ids={"exp-test"}, check_experiment_files=False)
    assert validation["valid"] is True
    assert validation["entry_count"] == len(entry_types)
    report = render_knowledge_report(registry, validation)
    assert "Validated findings" in report
    assert "Failed approaches and negative results" in report
    assert "**Observation:**" in report and "**Interpretation:**" in report

    missing_experiment = copy.deepcopy(registry)
    missing_experiment["entries"][3]["experiment_refs"] = []
    with pytest.raises(KnowledgeError, match="experiment_ref"):
        validate_knowledge(missing_experiment, experiment_ids={"exp-test"}, check_experiment_files=False)

    unknown_experiment = copy.deepcopy(registry)
    unknown_experiment["entries"][3]["experiment_refs"] = ["missing-exp"]
    with pytest.raises(KnowledgeError, match="unknown experiment"):
        validate_knowledge(unknown_experiment, experiment_ids={"exp-test"}, check_experiment_files=False)

    unknown_related = copy.deepcopy(registry)
    unknown_related["entries"][0]["related"] = ["K-999"]
    with pytest.raises(KnowledgeError, match="unknown related entry"):
        validate_knowledge(unknown_related, experiment_ids={"exp-test"}, check_experiment_files=False)

    wrong_evidence = copy.deepcopy(registry)
    wrong_evidence["entries"][3]["evidence_kind"] = "interpretation"
    with pytest.raises(KnowledgeError, match="must be observations"):
        validate_knowledge(wrong_evidence, experiment_ids={"exp-test"}, check_experiment_files=False)


def test_discover_experiment_ids_from_persisted_results(tmp_path):
    result_dir = tmp_path / "experiments" / "demo" / "results"
    result_dir.mkdir(parents=True)
    (result_dir / "latest.json").write_text(json.dumps({
        "schema_version": 1,
        "experiment": {"id": "demo-exp"},
        "aggregate": {},
    }), encoding="utf-8")
    assert "demo-exp" in discover_experiment_ids(tmp_path)
    assert "color-distance-v1" in discover_experiment_ids(ROOT)


def test_repository_knowledge_registry_validates_with_experiment_links():
    registry = load_knowledge(ROOT / "experiments" / "knowledge" / "knowledge.json")
    validation = validate_knowledge(registry)
    assert validation["valid"] is True
    assert validation["entry_count"] >= 8
    assert validation["experiment_ids"] == ["color-distance-v1"]
    assert all(count > 0 for count in validation["type_counts"].values())
