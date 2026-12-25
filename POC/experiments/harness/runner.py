"""Offline experiment runner with timing, metrics, diagnostics, and baselines."""
from __future__ import annotations

import copy
import importlib
import json
import platform
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter_ns
from typing import Any

import cv2
import numpy as np

from .config import ExperimentConfig, RegressionConfig, load_config
from .diagnostics import write_diagnostic_grid
from .fixtures import Fixture, FixtureError, FixtureSet, load_fixture_set
from .metrics import (
    average_precision,
    box_metrics,
    mask_metrics,
    timing_stats,
)
from .report import write_markdown_report
from .types import AlgorithmResult

ROOT = Path(__file__).resolve().parents[2]
_MASK_COUNTS = {"tp", "fp", "fn", "tn", "pixels"}


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _jsonable(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_jsonable(item) for item in value]
    return str(value)


def _relative_to_root(path: str | Path) -> str:
    resolved = Path(path).resolve()
    try:
        return resolved.relative_to(ROOT).as_posix()
    except ValueError:
        return str(resolved)


def _git_commit() -> str | None:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip() or None


def _environment() -> dict[str, Any]:
    return {
        "python": platform.python_version(),
        "implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "opencv": cv2.__version__,
        "numpy": np.__version__,
        "git_commit": _git_commit(),
    }


def _invoke_algorithm(algorithm: Any, image: np.ndarray, fixture: Fixture, params: dict[str, Any]) -> AlgorithmResult:
    raw = algorithm.run(image, fixture, params)
    if isinstance(raw, AlgorithmResult):
        result = raw
    elif isinstance(raw, np.ndarray):
        result = AlgorithmResult(mask=raw)
    elif isinstance(raw, dict):
        result = AlgorithmResult(**raw)
    else:
        raise TypeError(
            f"Algorithm returned unsupported type {type(raw).__name__}; "
            "expected AlgorithmResult, dict, or numpy.ndarray"
        )
    if result.mask is not None:
        if not isinstance(result.mask, np.ndarray) or result.mask.dtype != np.bool_:
            raise TypeError("Algorithm mask must be a boolean numpy array")
        if result.mask.shape != image.shape[:2]:
            raise ValueError(f"Algorithm mask shape {result.mask.shape} != image shape {image.shape[:2]}")
    if result.score is not None:
        if not isinstance(result.score, np.ndarray) or result.score.shape != image.shape[:2]:
            raise ValueError("Algorithm score map must match image height/width")
        if not np.isfinite(result.score).all():
            raise ValueError("Algorithm score map contains NaN or infinite values")
        result.score = result.score.astype(np.float64, copy=False)
    return result


def _load_module_builder(module_name: str):
    module = importlib.import_module(module_name)
    builder = getattr(module, "build_algorithms", None)
    if not callable(builder):
        raise TypeError(f"Algorithm module {module_name} must define build_algorithms(config, fixture_set)")
    return builder


def _aggregate_runs(
    fixture_ids: list[str],
    runs: dict[str, dict[str, dict[str, Any]]],
    timing_samples: dict[str, list[float]],
) -> dict[str, dict[str, Any]]:
    aggregate: dict[str, dict[str, Any]] = {}
    algorithms = sorted({algorithm_id for fixture_runs in runs.values() for algorithm_id in fixture_runs})
    for algorithm_id in algorithms:
        mask_values: dict[str, list[float]] = {}
        box_values: dict[str, list[float]] = {}
        ap_values: list[float] = []
        for fixture_id in fixture_ids:
            run = runs.get(fixture_id, {}).get(algorithm_id)
            if run is None:
                continue
            mask = run.get("metrics", {}).get("mask", {})
            for key, value in mask.items():
                if key in _MASK_COUNTS or isinstance(value, bool) or not isinstance(value, (int, float)):
                    continue
                mask_values.setdefault(key, []).append(float(value))
            boxes = run.get("metrics", {}).get("boxes", {})
            for key, value in boxes.items():
                if key in {"tp", "fp", "fn", "iou_threshold"} or isinstance(value, bool):
                    continue
                if isinstance(value, (int, float)):
                    box_values.setdefault(key, []).append(float(value))
            ap = run.get("metrics", {}).get("average_precision")
            if isinstance(ap, (int, float)) and not isinstance(ap, bool):
                ap_values.append(float(ap))
        entry: dict[str, Any] = {
            "mask": {
                key: round(float(np.mean(values)), 6)
                for key, values in sorted(mask_values.items())
            },
            "average_precision": round(float(np.mean(ap_values)), 6) if ap_values else None,
            "timing": timing_stats(timing_samples.get(algorithm_id, [])),
        }
        if box_values:
            entry["boxes"] = {
                key: round(float(np.mean(values)), 6)
                for key, values in sorted(box_values.items())
            }
        aggregate[algorithm_id] = entry
    return aggregate


def _metric_value(aggregate_entry: dict[str, Any], metric: str) -> float | None:
    if metric in aggregate_entry.get("mask", {}):
        value = aggregate_entry["mask"][metric]
        return float(value) if isinstance(value, (int, float)) else None
    if metric in aggregate_entry and isinstance(aggregate_entry[metric], (int, float)):
        return float(aggregate_entry[metric])
    return None


def compare_to_baseline(
    current: dict[str, Any],
    baseline: dict[str, Any],
    regression: RegressionConfig,
) -> dict[str, Any]:
    """Compare current aggregate metrics to a baseline with explicit tolerances."""
    comparisons: list[dict[str, Any]] = []
    new_algorithms: list[str] = []
    current_aggregate = current.get("aggregate", {})
    baseline_aggregate = baseline.get("aggregate", {})
    for algorithm_id in sorted(current_aggregate):
        current_entry = current_aggregate[algorithm_id]
        baseline_entry = baseline_aggregate.get(algorithm_id)
        if baseline_entry is None:
            new_algorithms.append(algorithm_id)
            continue
        for metric in regression.metrics:
            baseline_value = _metric_value(baseline_entry, metric)
            if baseline_value is None:
                continue
            current_value = _metric_value(current_entry, metric)
            if current_value is None:
                comparisons.append({
                    "algorithm": algorithm_id,
                    "metric": metric,
                    "baseline": baseline_value,
                    "current": None,
                    "delta": None,
                    "passed": False,
                    "note": "metric missing in current result",
                })
                continue
            delta = current_value - baseline_value
            passed = current_value >= baseline_value - regression.min_delta - 1e-9
            comparisons.append({
                "algorithm": algorithm_id,
                "metric": metric,
                "baseline": baseline_value,
                "current": current_value,
                "delta": round(delta, 6),
                "passed": bool(passed),
                "note": f"allowed drop <= {regression.min_delta:g}",
            })
        if regression.check_latency:
            baseline_ms = baseline_entry.get("timing", {}).get("median_ms")
            current_ms = current_entry.get("timing", {}).get("median_ms")
            if isinstance(baseline_ms, (int, float)) and isinstance(current_ms, (int, float)):
                allowed = max(
                    float(baseline_ms) * regression.latency_factor,
                    float(baseline_ms) + regression.latency_abs_ms,
                )
                comparisons.append({
                    "algorithm": algorithm_id,
                    "metric": "timing_median_ms",
                    "baseline": baseline_ms,
                    "current": current_ms,
                    "delta": round(float(current_ms) - float(baseline_ms), 4),
                    "passed": bool(current_ms <= allowed),
                    "note": f"allowed <= {allowed:.4f} ms (latency checks are environment-sensitive)",
                })
    passed = all(item["passed"] for item in comparisons) if comparisons else True
    return {
        "status": "passed" if passed else "failed",
        "check_latency": regression.check_latency,
        "notes": "Timing comparisons are optional because they depend on hardware/load.",
        "comparisons": comparisons,
        "new_algorithms": new_algorithms,
    }


def _validate_setup(setup_info: Any) -> dict[str, Any]:
    if not isinstance(setup_info, dict):
        raise TypeError("build_algorithms must return (algorithms, setup_info_dict)")
    try:
        json.dumps(_jsonable(setup_info))
    except (TypeError, ValueError) as exc:
        raise TypeError("Algorithm setup info must be JSON-serializable") from exc
    return _jsonable(setup_info)


def run_experiment(
    config: ExperimentConfig | str | Path,
    *,
    output_override: str | Path | None = None,
    report_override: str | Path | None = None,
    diagnostics_override: str | Path | None = None,
    write_baseline: bool = False,
    render_diagnostics: bool = True,
) -> dict[str, Any]:
    """Execute an offline experiment and persist results, report, and diagnostics."""
    cfg = load_config(config) if isinstance(config, (str, Path)) else config
    fixture_set: FixtureSet = load_fixture_set(cfg.fixture_manifest)
    if fixture_set.set_id != cfg.fixture_set_id or fixture_set.version != cfg.fixture_set_version:
        raise FixtureError(
            f"Fixture set mismatch: config expects {cfg.fixture_set_id}@{cfg.fixture_set_version}, "
            f"manifest contains {fixture_set.set_id}@{fixture_set.version}"
        )
    builder = _load_module_builder(cfg.algorithms_module)
    built = builder(cfg, fixture_set)
    if not isinstance(built, tuple) or len(built) != 2:
        raise ValueError("build_algorithms must return (algorithms_dict, setup_info_dict)")
    algorithms, setup_info = built
    if not isinstance(algorithms, dict):
        raise TypeError("build_algorithms algorithms must be a mapping")
    setup_info = _validate_setup(setup_info)
    config_ids = {item.id for item in cfg.algorithms}
    if set(algorithms) != config_ids:
        raise ValueError(
            f"Algorithm registry mismatch: config={sorted(config_ids)}, built={sorted(algorithms)}"
        )
    params_by_id = {item.id: dict(item.params) for item in cfg.algorithms}

    fixture_ids = list(fixture_set.fixtures)
    runs: dict[str, dict[str, dict[str, Any]]] = {}
    diagnostics: dict[str, str] = {}
    timing_samples: dict[str, list[float]] = {algorithm_id: [] for algorithm_id in sorted(algorithms)}
    result = {
        "schema_version": 1,
        "experiment": {
            "id": cfg.experiment_id,
            "version": cfg.version,
            "title": cfg.title,
            "description": cfg.description,
            "note": cfg.note,
        },
        "generated_at": utc_now(),
        "config_path": _relative_to_root(cfg.source_path) if cfg.source_path else "config.json",
        "environment": _environment(),
        "fixture_set": {
            "id": fixture_set.set_id,
            "version": fixture_set.version,
            "manifest": _relative_to_root(fixture_set.manifest_path),
            "fixtures": [
                {
                    "id": fixture.id,
                    "version": fixture.version,
                    "image": _relative_to_root(fixture.image_path),
                    "sha256": fixture.image_sha256,
                    "width": fixture.width,
                    "height": fixture.height,
                    "metadata": _jsonable(fixture.metadata),
                    "annotations": [
                        {
                            "id": annotation.id,
                            "kind": annotation.kind,
                            "path": _relative_to_root(annotation.path),
                            "sha256": annotation.sha256,
                        }
                        for annotation in fixture.annotations.values()
                    ],
                }
                for fixture in fixture_set
            ],
        },
        "algorithm_setup": setup_info,
        "algorithms": {
            algorithm_id: {
                "description": str(getattr(algorithms[algorithm_id], "description", "")),
                "params": _jsonable(params_by_id[algorithm_id]),
            }
            for algorithm_id in sorted(algorithms)
        },
        "timing_config": {"warmup": cfg.timing.warmup, "repetitions": cfg.timing.repetitions},
        "runs": runs,
        "aggregate": {},
        "diagnostics": diagnostics,
        "regression": None,
    }

    diagnostics_dir = Path(diagnostics_override) if diagnostics_override else cfg.output.diagnostics
    for fixture in fixture_set:
        image = fixture.load_image()
        gt_mask = fixture.load_mask("target_mask") if "target_mask" in fixture.annotations else None
        gt_boxes = fixture.load_boxes("objects") if "objects" in fixture.annotations else None
        fixture_results: dict[str, AlgorithmResult] = {}
        runs[fixture.id] = {}
        for algorithm_id in sorted(algorithms):
            algorithm = algorithms[algorithm_id]
            params = params_by_id[algorithm_id]
            for _ in range(cfg.timing.warmup):
                _invoke_algorithm(algorithm, image, fixture, params)
            samples: list[float] = []
            last_result: AlgorithmResult | None = None
            for _ in range(cfg.timing.repetitions):
                started = perf_counter_ns()
                last_result = _invoke_algorithm(algorithm, image, fixture, params)
                elapsed_ms = (perf_counter_ns() - started) / 1_000_000.0
                samples.append(elapsed_ms)
            assert last_result is not None
            timing_samples[algorithm_id].extend(samples)
            fixture_results[algorithm_id] = last_result
            metrics: dict[str, Any] = {}
            if last_result.mask is not None and gt_mask is not None:
                metrics["mask"] = mask_metrics(last_result.mask, gt_mask)
            if last_result.score is not None and gt_mask is not None:
                metrics["average_precision"] = round(
                    average_precision(last_result.score, gt_mask), 6
                )
            if last_result.boxes is not None and gt_boxes is not None:
                pred_boxes = _jsonable(last_result.boxes)
                metrics["boxes"] = box_metrics(pred_boxes, gt_boxes)
            runs[fixture.id][algorithm_id] = {
                "metrics": metrics,
                "timing": timing_stats(samples),
                "metadata": _jsonable(last_result.metadata),
            }
        if render_diagnostics and gt_mask is not None and fixture_results:
            diagnostic_path = diagnostics_dir / f"{fixture.id}.png"
            metrics_by_algorithm = {
                algorithm_id: entry["metrics"]
                for algorithm_id, entry in runs[fixture.id].items()
            }
            write_diagnostic_grid(
                fixture_id=fixture.id,
                image=image,
                gt_mask=gt_mask,
                results=fixture_results,
                metrics_by_algorithm=metrics_by_algorithm,
                path=diagnostic_path,
            )
            diagnostics[fixture.id] = _relative_to_root(diagnostic_path)

    result["aggregate"] = _aggregate_runs(fixture_ids, runs, timing_samples)

    if cfg.regression is not None:
        baseline_path = cfg.regression.baseline_path
        if write_baseline:
            baseline_path.parent.mkdir(parents=True, exist_ok=True)
            baseline_doc = copy.deepcopy(result)
            baseline_doc.pop("regression", None)
            baseline_doc["baseline_created_at"] = baseline_doc["generated_at"]
            baseline_path.write_text(
                json.dumps(baseline_doc, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            result["regression"] = {
                "status": "baseline_created",
                "baseline_path": _relative_to_root(baseline_path),
                "comparisons": [],
                "new_algorithms": [],
            }
        elif baseline_path.is_file():
            try:
                baseline_doc = json.loads(baseline_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid baseline JSON: {baseline_path}: {exc}") from exc
            comparison = compare_to_baseline(result, baseline_doc, cfg.regression)
            comparison["baseline_path"] = _relative_to_root(baseline_path)
            result["regression"] = comparison
        else:
            result["regression"] = {
                "status": "no_baseline",
                "baseline_path": _relative_to_root(baseline_path),
                "comparisons": [],
                "new_algorithms": [],
            }
    elif write_baseline:
        raise ValueError("write_baseline requires config.regression")

    result_path = Path(output_override) if output_override else cfg.output.result
    report_path = Path(report_override) if report_override else cfg.output.report
    result_path.parent.mkdir(parents=True, exist_ok=True)
    result_path.write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    write_markdown_report(result, report_path)
    return result
