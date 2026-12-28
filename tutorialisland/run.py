"""Persist TI-001 benchmark results and baseline regression."""

from __future__ import annotations

import json
from pathlib import Path

from .benchmark import regression_check, render_report, run_benchmark
from .paths import bundled_data_root


def results_dir(output_dir: Path | str | None = None) -> Path:
    import sys

    if output_dir is not None:
        directory = Path(output_dir)
    elif getattr(sys, "frozen", False):
        from .storage import benchmark_dir

        directory = benchmark_dir()
    else:
        directory = bundled_data_root() / "benchmark"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def run_and_write(
    *, reference_enabled: bool = True, output_dir: Path | str | None = None
) -> dict:
    directory = results_dir(output_dir)
    latest = directory / "latest.json"
    baseline = directory / "baseline.json"
    report = directory / "report.md"
    result = run_benchmark(reference_enabled=reference_enabled)
    if not baseline.exists():
        created = json.loads(json.dumps(result))
        created["regression"] = {
            "status": "baseline_created",
            "path": baseline.name,
            "mismatches": [],
        }
        baseline.write_text(
            json.dumps(created, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
    result["regression"] = regression_check(
        result, baseline, display_path=baseline.name
    )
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
