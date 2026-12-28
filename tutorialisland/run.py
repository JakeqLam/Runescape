"""Persist TI-001 benchmark results and baseline regression."""

from __future__ import annotations

import json
from pathlib import Path

from .benchmark import regression_check, render_report, run_benchmark
from .paths import bundled_data_root


def results_dir() -> Path:
    import sys

    if getattr(sys, "frozen", False):
        from .storage import benchmark_dir

        return benchmark_dir()
    directory = bundled_data_root() / "benchmark"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def run_and_write(*, reference_enabled: bool = True) -> dict:
    directory = results_dir()
    directory.mkdir(parents=True, exist_ok=True)
    latest = directory / "latest.json"
    baseline = directory / "baseline.json"
    report = directory / "report.md"
    result = run_benchmark(reference_enabled=reference_enabled)
    if not baseline.exists():
        created = json.loads(json.dumps(result))
        created["regression"] = {
            "status": "baseline_created",
            "path": str(baseline),
            "mismatches": [],
        }
        baseline.write_text(
            json.dumps(created, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
    result["regression"] = regression_check(result, baseline)
    latest.write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    report.write_text(render_report(result), encoding="utf-8", newline="\n")
    return result


def main() -> int:
    result = run_and_write()
    print(
        json.dumps(
            {
                "experiment": result["experiment"]["id"],
                "aggregate": result["aggregate"],
                "regression": result.get("regression", {}).get("status"),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
