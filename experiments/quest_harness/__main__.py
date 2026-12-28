"""CLI for the QH-001 quest reasoning/evaluation benchmark."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .contracts import ContractError
from .runner import run_benchmark


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Offline quest reasoning/evaluation harness"
    )
    sub = parser.add_subparsers(dest="command", required=True)
    run_parser = sub.add_parser("run-benchmark", help="Run an episode benchmark")
    run_parser.add_argument("--manifest", required=True)
    run_parser.add_argument("--output", default=None)
    run_parser.add_argument("--report", default=None)
    run_parser.add_argument("--baseline", default=None)
    run_parser.add_argument("--write-baseline", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = run_benchmark(
            args.manifest,
            output_path=args.output,
            report_path=args.report,
            baseline_path=args.baseline,
            write_baseline=args.write_baseline,
        )
    except (
        ContractError,
        OSError,
        ValueError,
        KeyError,
    ) as exc:  # pragma: no cover - CLI error path
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(
        json.dumps(
            {
                "experiment": result["experiment"]["id"],
                "generated_at": result["generated_at"],
                "episodes": result["verified_harness"]["episode_count"],
                "passed_episodes": result["verified_harness"]["passed_episode_count"],
                "all_annotations_passed_accuracy": result["aggregate"][
                    "verified_harness"
                ]["overall"]["all_annotations_passed_accuracy"],
                "regression": result.get("regression", {}).get("status"),
                "output": str(Path(args.output)) if args.output else None,
                "report": str(Path(args.report)) if args.report else None,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
