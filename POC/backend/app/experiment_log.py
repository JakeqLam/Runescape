"""Append-only structured ledger for engineering experiments and offline diagnostics.

Records are stored as JSON Lines so they can be inspected with ordinary text tools and
appended safely without rewriting history. The default path lives under the git-ignored
``logs/`` directory; callers may override it for tests or archived runs.
"""
from __future__ import annotations

import json
import subprocess
import threading
from collections import Counter
from collections.abc import Iterable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PATHS = {
    "experiments": ROOT / "logs" / "experiments.jsonl",
    "evaluations": ROOT / "logs" / "evaluations.jsonl",
}
VALID_STATUSES = ("pending", "accepted", "rejected", "inconclusive")
_WRITE_LOCK = threading.Lock()


class ExperimentLogError(RuntimeError):
    """Raised when a ledger record or file is invalid."""


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _git_commit() -> str | None:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=ROOT, check=True, capture_output=True, text=True, timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    value = result.stdout.strip()
    return value or None


def _resolve_path(path: str | Path | None, kind: str = "experiments") -> Path:
    if path is not None:
        candidate = Path(path)
    else:
        candidate = DEFAULT_PATHS.get(kind, DEFAULT_PATHS["experiments"])
    return candidate if candidate.is_absolute() else ROOT / candidate


def _as_jsonable(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(k): _as_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_as_jsonable(v) for v in value]
    return str(value)


def record_experiment(
    experiment_id: str,
    *,
    observation: str,
    problem: str = "",
    hypothesis: str = "",
    alternatives: list[str] | tuple[str, ...] | None = None,
    decision: str = "",
    experiment: str = "",
    validation: Any = None,
    metrics_before: dict[str, Any] | None = None,
    metrics_after: dict[str, Any] | None = None,
    status: str = "inconclusive",
    tags: Iterable[str] | None = None,
    baseline_commit: str | None = None,
    notes: str | None = None,
    extra: dict[str, Any] | None = None,
    path: str | Path | None = None,
    kind: str = "experiments",
) -> dict[str, Any]:
    """Validate and append one experiment record; returns the stored dictionary.

    ``baseline_commit`` defaults to the current short Git commit when available. Pass
    ``baseline_commit=""`` explicitly if a ledger is written outside a Git checkout.
    """
    experiment_id = str(experiment_id).strip()
    if not experiment_id:
        raise ExperimentLogError("experiment_id must be non-empty")
    if status not in VALID_STATUSES:
        raise ExperimentLogError(f"status must be one of {VALID_STATUSES}")
    if not str(observation).strip():
        raise ExperimentLogError("observation must be non-empty")
    if metrics_before is not None and not isinstance(metrics_before, dict):
        raise ExperimentLogError("metrics_before must be a dict")
    if metrics_after is not None and not isinstance(metrics_after, dict):
        raise ExperimentLogError("metrics_after must be a dict")

    record: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "timestamp": utc_now(),
        "experiment_id": experiment_id,
        "baseline_commit": baseline_commit if baseline_commit is not None else _git_commit(),
        "status": status,
        "tags": list(tags or []),
        "observation": observation,
        "problem": problem,
        "hypothesis": hypothesis,
        "alternatives": list(alternatives or []),
        "decision": decision,
        "experiment": experiment,
        "validation": validation,
        "metrics_before": metrics_before or {},
        "metrics_after": metrics_after or {},
        "notes": notes,
    }
    if extra:
        if any(key in record for key in extra):
            raise ExperimentLogError("extra must not overwrite schema fields")
        record["extra"] = _as_jsonable(extra)
    record = _as_jsonable(record)
    target = _resolve_path(path, kind)
    target.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(record, ensure_ascii=False, separators=(",", ":"))
    with _WRITE_LOCK, target.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(line + "\n")
    return record


def load_experiments(path: str | Path | None = None, *, strict: bool = True,
                     kind: str = "experiments") -> list[dict[str, Any]]:
    """Read ledger records in append order.

    When ``strict`` is false, malformed or non-object lines are skipped instead of raising.
    """
    target = _resolve_path(path, kind)
    if not target.exists():
        return []
    records: list[dict[str, Any]] = []
    for line_no, line in enumerate(target.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            if strict:
                raise ExperimentLogError(f"{target}:{line_no}: invalid JSON ({exc.msg})") from exc
            continue
        if not isinstance(record, dict) or "experiment_id" not in record:
            if strict:
                raise ExperimentLogError(f"{target}:{line_no}: not an experiment record")
            continue
        records.append(record)
    return records


def iter_experiments(path: str | Path | None = None, *, strict: bool = True,
                     kind: str = "experiments") -> Iterator[dict[str, Any]]:
    yield from load_experiments(path, strict=strict, kind=kind)


def summarize_experiments(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate status counts and latest timestamps for quick CLI/status reporting."""
    statuses = Counter(str(record.get("status", "unknown")) for record in records)
    by_status = {status: statuses.get(status, 0) for status in VALID_STATUSES}
    for status, count in statuses.items():
        by_status.setdefault(status, count)
    latest = max((str(record.get("timestamp", "")) for record in records), default=None)
    return {
        "count": len(records),
        "by_status": by_status,
        "experiment_ids": [record.get("experiment_id") for record in records],
        "latest_timestamp": latest or None,
    }


def _cli() -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Inspect the Vision Studio experiment ledger.")
    parser.add_argument("--path", default=None, help="Ledger JSONL path (default: logs/experiments.jsonl)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("summary", help="Print status counts and experiment IDs")
    list_parser = sub.add_parser("list", help="Print records")
    list_parser.add_argument("--status", default=None, help="Filter by status")
    list_parser.add_argument("--limit", type=int, default=None, help="Show only the last N records")
    args = parser.parse_args()
    records = load_experiments(args.path)
    if args.command == "summary":
        print(json.dumps(summarize_experiments(records), indent=2))
        return 0
    if args.status:
        records = [record for record in records if record.get("status") == args.status]
    if args.limit is not None:
        records = records[-max(0, args.limit):]
    for record in records:
        print(json.dumps(record, ensure_ascii=False))
    return 0


if __name__ == "__main__":  # pragma: no cover - CLI smoke path
    raise SystemExit(_cli())
