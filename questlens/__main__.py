"""CLI for the independent read-only Quest Lens."""

import argparse
import json
import sys
import time
from pathlib import Path

from . import tools
from .observation import (
    DEFAULT_DIR,
    ObservationError,
    inspect_menu,
    legacy_audit,
    locate,
    read_json,
    read_live,
    summary,
    validate,
)
from .spatial import route
from .verification import compare


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--pid", type=int)
    cli.add_argument("--character")
    cli.add_argument("--directory", type=Path, default=DEFAULT_DIR)
    cli.add_argument(
        "--snapshot", type=Path, help="Explicit historical input; never treated as live"
    )
    cli.add_argument("--max-age-ms", type=int, default=1000)
    sub = cli.add_subparsers(dest="command", required=True)
    sub.add_parser("observe")
    p = sub.add_parser("locate")
    p.add_argument("--name")
    p.add_argument("--id", type=int)
    p.add_argument(
        "--kind", choices=["any", "npcs", "objects", "ground_items"], default="any"
    )
    p.add_argument("--at", nargs=3, type=int)
    p.add_argument("--limit", type=int, default=12)
    p = sub.add_parser("menu")
    p.add_argument("option")
    p.add_argument("target")
    p.add_argument("--identifier", type=int)
    p = sub.add_parser("route")
    p.add_argument("destination", nargs=3, type=int)
    p.add_argument("--adjacent", action="store_true")
    for name in ("inventory", "dialogue", "varbits"):
        sub.add_parser(name)
    p = sub.add_parser("record")
    p.add_argument("path", type=Path)
    p = sub.add_parser("compare")
    p.add_argument("before", type=Path)
    p.add_argument("after", type=Path)
    p = sub.add_parser("audit-legacy")
    p.add_argument("path", type=Path)
    tools.register(sub)
    args = cli.parse_args(argv)
    try:
        if not 1 <= args.max_age_ms <= 5000:
            raise ObservationError("max-age-ms must be 1..5000")
        if args.command == "audit-legacy":
            output = legacy_audit(read_json(args.path))
        elif args.command == "compare":
            output = compare(
                validate(read_json(args.before)), validate(read_json(args.after))
            )
        elif args.command in tools.INDEPENDENT:
            output = tools.dispatch(args)
        else:
            data = (
                validate(
                    read_json(args.snapshot), pid=args.pid, character=args.character
                )
                if args.snapshot
                else read_live(
                    args.directory,
                    pid=args.pid,
                    character=args.character,
                    max_age_ms=args.max_age_ms,
                )
            )
            if args.command in ("state", "interface", "plan"):
                output = tools.scene(args, data)
            elif args.command == "observe":
                output = summary(data)
            elif args.command == "locate":
                output = locate(
                    data,
                    name=args.name,
                    entity_id=args.id,
                    kind=args.kind,
                    at=args.at,
                    limit=args.limit,
                )
            elif args.command == "menu":
                output = inspect_menu(
                    data,
                    option=args.option,
                    target=args.target,
                    identifier=args.identifier,
                )
            elif args.command == "route":
                output = route(data, args.destination, adjacent=args.adjacent)
            elif args.command == "record":
                with args.path.open("x", encoding="utf-8") as file:
                    json.dump(data, file, indent=2, ensure_ascii=False, allow_nan=False)
                output = {"recorded": str(args.path)}
            else:
                output = {
                    "source": {
                        k: data.get(k) for k in ("pid", "session", "sequence", "ts")
                    },
                    args.command: data.get(args.command),
                }
            output["observation_mode"] = "recorded" if args.snapshot else "live"
            if args.snapshot is None:
                output["age_ms"] = int(time.time() * 1000) - data["ts"]
        print(json.dumps(output, ensure_ascii=False, allow_nan=False, indent=2))
        return 0
    except (ValueError, OSError, ImportError) as exc:
        print(
            json.dumps({"status": "unavailable", "reason": str(exc)}), file=sys.stderr
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
