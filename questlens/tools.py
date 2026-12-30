"""Additional commands using the v1 transport and existing verification contracts."""

import json
from pathlib import Path

from . import diagnostics as diag
from .observation import ObservationError, read_json, validate, wait_for_newer
from .outcomes import verdict
from .planning import graph_audit, plan

INDEPENDENT = {
    "graph",
    "profile",
    "scorecard",
    "vision",
    "learn",
    "recall",
    "verify",
    "sample",
    "next",
}


def register(sub):
    for name in ("state", "interface", "graph"):
        sub.add_parser(name)
    p = sub.add_parser("plan")
    p.add_argument("goal", type=int, nargs=3)
    p = sub.add_parser("verify")
    for name in ("before", "after", "expect"):
        p.add_argument(name, type=Path)
    p.add_argument("--journal", type=Path)
    p = sub.add_parser("next")
    p.add_argument("before", type=Path)
    p.add_argument("--timeout", type=float, default=2)
    p = sub.add_parser("profile")
    p.add_argument("paths", type=Path, nargs="+")
    p = sub.add_parser("sample")
    p.add_argument("--count", type=int, default=10)
    p.add_argument("--timeout", type=float, default=3)
    p = sub.add_parser("scorecard")
    p.add_argument("path", type=Path)
    p = sub.add_parser("vision")
    p.add_argument("path", type=Path)
    p.add_argument("--reference", type=Path)
    for name in ("recall", "learn"):
        p = sub.add_parser(name)
        p.add_argument("query")
        p.add_argument("--journal", type=Path, required=name == "learn")
        if name == "learn":
            p.add_argument("--source", required=True)
            p.add_argument("--check", required=True)


def append(path, result):
    if path.suffix.lower() != ".jsonl":
        raise ObservationError("use a separate .jsonl journal")
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(result, allow_nan=False) + "\n")


def dispatch(args):
    cmd = args.command
    if cmd == "graph":
        return graph_audit()
    if cmd == "profile":
        return diag.profile(args.paths)
    if cmd == "scorecard":
        return diag.scorecard(args.path)
    if cmd == "vision":
        return diag.vision(args.path, args.reference)
    if cmd == "learn":
        row = {"source": args.source, "symptom": args.query, "check": args.check}
        append(args.journal, row)
        return {"recorded": True}
    if cmd == "recall":
        return {"matches": diag.recall(args.query, args.journal)}
    if cmd == "verify":
        result = verdict(
            validate(read_json(args.before)),
            validate(read_json(args.after)),
            read_json(args.expect),
        )
        if args.journal:
            append(args.journal, result)
        return result
    if cmd == "sample":
        from .observation import read_live

        if args.snapshot or not 2 <= args.count <= 120:
            raise ObservationError("sample needs a live producer and 2..120 samples")
        data = read_live(
            args.directory,
            pid=args.pid,
            character=args.character,
            max_age_ms=args.max_age_ms,
        )
        samples = []
        for i in range(args.count):
            if i:
                data = wait_for_newer(
                    data,
                    directory=args.directory,
                    timeout=args.timeout,
                    max_age_ms=args.max_age_ms,
                )
            samples.append(
                {
                    "sequence": data["sequence"],
                    "ts": data["ts"],
                    "tick": data.get("tick"),
                    "capture_ms": data.get("capture_ms"),
                    "dialogue_groups": sorted(
                        {
                            w["id"] >> 16
                            for w in (data.get("dialogue") or {}).get("widgets", [])
                        }
                    ),
                    "ui_groups": (data.get("interface") or {}).get("visible_groups"),
                    "coverage": data["coverage"].get("object_exported"),
                }
            )
        return {
            "observation_mode": "live",
            "samples": samples,
            "skipped_sequences": samples[-1]["sequence"]
            - samples[0]["sequence"]
            + 1
            - len(samples),
        }
    if cmd == "next":
        if args.snapshot or not args.character or not args.character.strip():
            raise ObservationError("next requires --character and a live producer")
        before = validate(
            read_json(args.before), pid=args.pid, character=args.character
        )
        return dict(
            diag.compact(
                wait_for_newer(
                    before,
                    directory=args.directory,
                    timeout=args.timeout,
                    max_age_ms=args.max_age_ms,
                )
            ),
            observation_mode="live",
        )
    return None


def scene(args, data):
    if args.command == "plan":
        return plan(data, args.goal)
    if args.command == "state":
        return diag.compact(data)
    return {"source": diag.source_ref(data), "interface": data.get("interface")}
