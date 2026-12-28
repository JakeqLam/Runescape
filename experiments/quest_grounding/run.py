"""Run the QH-002 real-screenshot grounding benchmark and persist results."""

from __future__ import annotations

import json
from pathlib import Path

from .benchmark import (
    regression_check,
    result_summary,
    run_benchmark,
    write_report,
)

BASE_DIR = Path(__file__).resolve().parent
RESULTS_DIR = BASE_DIR / "results"
LATEST_PATH = RESULTS_DIR / "latest.json"
BASELINE_PATH = RESULTS_DIR / "baseline.json"
REPORT_PATH = RESULTS_DIR / "report.md"


def main() -> int:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    result = run_benchmark()
    if not BASELINE_PATH.exists():
        baseline = json.loads(json.dumps(result))
        baseline["regression"] = {
            "status": "baseline_created",
            "path": str(BASELINE_PATH),
            "mismatches": [],
        }
        BASELINE_PATH.write_text(
            json.dumps(baseline, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
    regression = regression_check(result, BASELINE_PATH)
    result["regression"] = regression
    LATEST_PATH.write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    write_report(result, REPORT_PATH)
    print(
        json.dumps(
            {**result_summary(result), "regression": regression["status"]}, indent=2
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
