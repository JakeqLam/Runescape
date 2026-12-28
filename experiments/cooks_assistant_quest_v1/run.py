"""Run the QH-001 Cook's Assistant quest benchmark."""

from __future__ import annotations

import json
from pathlib import Path

from experiments.quest_harness.runner import run_benchmark

BASE_DIR = Path(__file__).resolve().parent
MANIFEST = BASE_DIR / "fixtures" / "manifest.json"
RESULTS_DIR = BASE_DIR / "results"


def main() -> int:
    result = run_benchmark(
        MANIFEST,
        output_path=RESULTS_DIR / "latest.json",
        report_path=RESULTS_DIR / "report.md",
        baseline_path=RESULTS_DIR / "baseline.json",
    )
    summary = {
        "experiment": result["experiment"]["id"],
        "episodes": result["verified_harness"]["episode_count"],
        "passed_episodes": result["verified_harness"]["passed_episode_count"],
        "verified_all_annotations_passed_accuracy": result["aggregate"][
            "verified_harness"
        ]["overall"]["all_annotations_passed_accuracy"],
        "raw_unvalidated_all_annotations_passed_accuracy": result["aggregate"][
            "raw_unvalidated_baseline"
        ]["overall"]["all_annotations_passed_accuracy"],
        "verified_fail_closed_accuracy": result["aggregate"]["verified_harness"][
            "overall"
        ]["fail_closed_accuracy"],
        "raw_unvalidated_fail_closed_accuracy": result["aggregate"][
            "raw_unvalidated_baseline"
        ]["overall"]["fail_closed_accuracy"],
        "verified_quest_completion_accuracy": result["aggregate"]["verified_harness"][
            "quest_progression"
        ]["completion_accuracy"],
        "action_ack_quest_completion_accuracy": result["aggregate"][
            "action_acknowledgement_baseline"
        ]["quest_progression"]["completion_accuracy"],
        "regression": result.get("regression", {}).get("status"),
        "result": str(RESULTS_DIR / "latest.json"),
        "report": str(RESULTS_DIR / "report.md"),
    }
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
