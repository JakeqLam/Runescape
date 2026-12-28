"""CLI for the relocated experiment knowledge registry."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .registry import (
    KnowledgeError,
    discover_experiment_ids,
    load_knowledge,
    render_knowledge_report,
    validate_knowledge,
    write_knowledge_report,
)


def _validation(args: argparse.Namespace):
    registry = load_knowledge(args.registry)
    validation = validate_knowledge(
        registry,
        experiment_ids=discover_experiment_ids(Path(args.repo_root))
        if args.repo_root
        else None,
        check_experiment_files=not args.no_experiment_check,
    )
    return registry, validation


def _validate(args: argparse.Namespace) -> int:
    _, validation = _validation(args)
    print(json.dumps(validation, indent=2))
    return 0


def _report(args: argparse.Namespace) -> int:
    registry, validation = _validation(args)
    if args.output:
        write_knowledge_report(registry, args.output, validation)
        print(args.output)
    else:
        print(render_knowledge_report(registry, validation), end="")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Offline experiment knowledge registry"
    )
    sub = parser.add_subparsers(dest="command", required=True)
    for name, func in (("validate", _validate), ("report", _report)):
        child = sub.add_parser(name)
        child.add_argument("--registry", required=True)
        child.add_argument("--repo-root", default=None)
        child.add_argument("--no-experiment-check", action="store_true")
        if name == "report":
            child.add_argument("--output", default=None)
        child.set_defaults(func=func)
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
