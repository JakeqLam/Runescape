"""Command-line interface for offline experiment and knowledge infrastructure."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .config import load_config
from .fixtures import load_fixture_set
from .knowledge import (
    KnowledgeError,
    discover_experiment_ids,
    load_knowledge,
    validate_knowledge,
    write_knowledge_report,
)
from .report import write_markdown_report
from .runner import run_experiment


def _run(args: argparse.Namespace) -> int:
    result = run_experiment(
        args.config,
        output_override=args.output,
        report_override=args.report,
        diagnostics_override=args.diagnostics,
        write_baseline=args.write_baseline,
        render_diagnostics=not args.no_diagnostics,
    )
    regression = result.get("regression", {})
    print(json.dumps({
        "experiment": result["experiment"],
        "result_path": str(Path(args.output) if args.output else load_config(args.config).output.result),
        "aggregate": {
            key: {"mask": value.get("mask"), "average_precision": value.get("average_precision"),
                  "timing": value.get("timing")}
            for key, value in result.get("aggregate", {}).items()
        },
        "regression_status": regression.get("status"),
    }, indent=2))
    return 0


def _validate_fixtures(args: argparse.Namespace) -> int:
    fixture_set = load_fixture_set(args.manifest)
    print(json.dumps({
        "valid": True,
        "set_id": fixture_set.set_id,
        "version": fixture_set.version,
        "fixtures": list(fixture_set.fixtures),
    }, indent=2))
    return 0


def _validate_knowledge(args: argparse.Namespace) -> int:
    registry = load_knowledge(args.registry)
    validation = validate_knowledge(
        registry,
        experiment_ids=discover_experiment_ids(Path(args.repo_root)) if args.repo_root else None,
        check_experiment_files=not args.no_experiment_check,
    )
    print(json.dumps(validation, indent=2))
    return 0


def _report_knowledge(args: argparse.Namespace) -> int:
    registry = load_knowledge(args.registry)
    validation = validate_knowledge(
        registry,
        experiment_ids=discover_experiment_ids(Path(args.repo_root)) if args.repo_root else None,
        check_experiment_files=not args.no_experiment_check,
    )
    if args.output:
        write_knowledge_report(registry, args.output, validation)
        print(args.output)
    else:
        from .knowledge import render_knowledge_report
        print(render_knowledge_report(registry, validation), end="")
    return 0


def _render_report(args: argparse.Namespace) -> int:
    result = json.loads(Path(args.result).read_text(encoding="utf-8"))
    write_markdown_report(result, args.output)
    print(args.output)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Offline CV experiment harness")
    sub = parser.add_subparsers(dest="command", required=True)

    run_parser = sub.add_parser("run", help="Run a configured experiment")
    run_parser.add_argument("--config", required=True)
    run_parser.add_argument("--output", default=None, help="Override result JSON path")
    run_parser.add_argument("--report", default=None, help="Override Markdown report path")
    run_parser.add_argument("--diagnostics", default=None, help="Override diagnostics directory")
    run_parser.add_argument("--write-baseline", action="store_true")
    run_parser.add_argument("--no-diagnostics", action="store_true")
    run_parser.set_defaults(func=_run)

    fixture_parser = sub.add_parser("validate-fixtures", help="Validate a fixture manifest and hashes")
    fixture_parser.add_argument("--manifest", required=True)
    fixture_parser.set_defaults(func=_validate_fixtures)

    knowledge_parser = sub.add_parser("knowledge", help="Knowledge registry operations")
    knowledge_sub = knowledge_parser.add_subparsers(dest="knowledge_command", required=True)
    validate_parser = knowledge_sub.add_parser("validate")
    validate_parser.add_argument("--registry", required=True)
    validate_parser.add_argument("--repo-root", default=None)
    validate_parser.add_argument("--no-experiment-check", action="store_true")
    validate_parser.set_defaults(func=_validate_knowledge)

    knowledge_report = knowledge_sub.add_parser("report")
    knowledge_report.add_argument("--registry", required=True)
    knowledge_report.add_argument("--output", default=None)
    knowledge_report.add_argument("--repo-root", default=None)
    knowledge_report.add_argument("--no-experiment-check", action="store_true")
    knowledge_report.set_defaults(func=_report_knowledge)

    report_parser = sub.add_parser("render-report", help="Re-render Markdown from result JSON")
    report_parser.add_argument("--result", required=True)
    report_parser.add_argument("--output", required=True)
    report_parser.set_defaults(func=_render_report)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except (KnowledgeError, RuntimeError, ValueError, TypeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
