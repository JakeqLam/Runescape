"""Reproducible experiment configuration loading and validation."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


class ConfigError(RuntimeError):
    """Raised when an experiment configuration is invalid."""


@dataclass(frozen=True)
class TimingConfig:
    warmup: int = 1
    repetitions: int = 5


@dataclass(frozen=True)
class RegressionConfig:
    baseline_path: Path
    metrics: tuple[str, ...] = ("iou", "f1", "precision", "recall", "accuracy", "average_precision")
    min_delta: float = 0.0
    check_latency: bool = False
    latency_factor: float = 2.0
    latency_abs_ms: float = 5.0


@dataclass(frozen=True)
class OutputConfig:
    result: Path
    report: Path
    diagnostics: Path


@dataclass(frozen=True)
class AlgorithmConfig:
    id: str
    params: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ExperimentConfig:
    schema_version: int
    experiment_id: str
    version: str
    title: str
    description: str
    fixture_manifest: Path
    fixture_set_id: str
    fixture_set_version: str
    algorithms_module: str
    algorithms: tuple[AlgorithmConfig, ...]
    output: OutputConfig
    timing: TimingConfig
    regression: RegressionConfig | None
    note: str = ""
    source_path: Path | None = None
    raw: dict[str, Any] = field(default_factory=dict)


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ConfigError(message)


def _resolve(base: Path, value: str, field_name: str) -> Path:
    _require(isinstance(value, str) and bool(value.strip()), f"{field_name} must be a non-empty path")
    path = Path(value)
    return path if path.is_absolute() else (base / path).resolve()


def load_config(path: str | Path) -> ExperimentConfig:
    config_path = Path(path).resolve()
    _require(config_path.is_file(), f"Missing experiment config: {config_path}")
    try:
        raw = json.loads(config_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigError(f"Invalid JSON in {config_path}: {exc}") from exc
    _require(isinstance(raw, dict), "Experiment config root must be an object")
    _require(raw.get("schema_version") == 1, "Unsupported experiment config schema_version")
    for key in ("experiment_id", "version", "title", "description", "fixture_manifest",
                "fixture_set_id", "fixture_set_version", "algorithms_module"):
        _require(isinstance(raw.get(key), str) and bool(raw[key].strip()), f"Config field {key} is required")
    base = config_path.parent

    raw_algorithms = raw.get("algorithms")
    _require(isinstance(raw_algorithms, list) and raw_algorithms, "algorithms must be a non-empty list")
    algorithms: list[AlgorithmConfig] = []
    seen_ids: set[str] = set()
    for item in raw_algorithms:
        _require(isinstance(item, dict), "Each algorithm entry must be an object")
        algorithm_id = item.get("id")
        _require(isinstance(algorithm_id, str) and bool(algorithm_id), "Algorithm id is required")
        _require(algorithm_id not in seen_ids, f"Duplicate algorithm id: {algorithm_id}")
        seen_ids.add(algorithm_id)
        params = item.get("params", {})
        _require(isinstance(params, dict), f"Algorithm {algorithm_id} params must be an object")
        algorithms.append(AlgorithmConfig(id=algorithm_id, params=dict(params)))

    raw_output = raw.get("output", {})
    _require(isinstance(raw_output, dict), "output must be an object")
    output = OutputConfig(
        result=_resolve(base, raw_output.get("result", "results/latest.json"), "output.result"),
        report=_resolve(base, raw_output.get("report", "results/latest_report.md"), "output.report"),
        diagnostics=_resolve(base, raw_output.get("diagnostics", "diagnostics"), "output.diagnostics"),
    )

    raw_timing = raw.get("timing", {})
    _require(isinstance(raw_timing, dict), "timing must be an object")
    timing = TimingConfig(
        warmup=int(raw_timing.get("warmup", 1)),
        repetitions=int(raw_timing.get("repetitions", 5)),
    )
    _require(timing.warmup >= 0 and timing.repetitions >= 1, "timing requires warmup >= 0, repetitions >= 1")

    raw_regression = raw.get("regression")
    regression: RegressionConfig | None = None
    if raw_regression is not None:
        _require(isinstance(raw_regression, dict), "regression must be an object")
        baseline_raw = raw_regression.get("baseline_path")
        baseline_path = _resolve(base, baseline_raw, "regression.baseline_path")
        metric_names = raw_regression.get(
            "metrics", raw_regression.get("mask_metrics", ["iou", "f1", "precision", "recall", "accuracy", "average_precision"])
        )
        _require(isinstance(metric_names, list) and all(isinstance(v, str) for v in metric_names),
                 "regression.metrics must be a list of strings")
        regression = RegressionConfig(
            baseline_path=baseline_path,
            metrics=tuple(metric_names),
            min_delta=float(raw_regression.get("min_delta", 0.0)),
            check_latency=bool(raw_regression.get("check_latency", False)),
            latency_factor=float(raw_regression.get("latency_factor", 2.0)),
            latency_abs_ms=float(raw_regression.get("latency_abs_ms", 5.0)),
        )
        _require(regression.min_delta >= 0, "regression.min_delta must be non-negative")
        _require(regression.latency_factor >= 1, "regression.latency_factor must be >= 1")
        _require(regression.latency_abs_ms >= 0, "regression.latency_abs_ms must be non-negative")

    return ExperimentConfig(
        schema_version=1,
        experiment_id=raw["experiment_id"],
        version=raw["version"],
        title=raw["title"],
        description=raw["description"],
        fixture_manifest=_resolve(base, raw["fixture_manifest"], "fixture_manifest"),
        fixture_set_id=raw["fixture_set_id"],
        fixture_set_version=raw["fixture_set_version"],
        algorithms_module=raw["algorithms_module"],
        algorithms=tuple(algorithms),
        output=output,
        timing=timing,
        regression=regression,
        note=raw.get("note", ""),
        source_path=config_path,
        raw=raw,
    )
