"""Drive RuneLite's login/logout screens from the command line.

Examples (run from the repository root)::

    uv run python -m opencvbot.tools.login
    uv run python -m opencvbot.tools.login --logout --settle-ms 5000
    uv run python -m opencvbot.tools.login --background

The game must already be running.  This tool never launches RuneLite and never
handles Jagex account credentials; authenticate in the Jagex Launcher/panel
first, then use this for the in-client Play Now -> lobby -> in-game flow.
"""

from __future__ import annotations

import argparse
import random
import sys

from opencvbot import win32
from opencvbot.login import LoginError, LoginHandler
from opencvbot.observability import Telemetry
from opencvbot.plugin_feed import TargetFeed
from opencvbot.storage import user_data_dir


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m opencvbot.tools.login",
        description="Drive RuneLite login/logout screens using humanised input.",
    )
    parser.add_argument(
        "--logout",
        action="store_true",
        help="log out instead of logging in",
    )
    parser.add_argument(
        "--settle-ms",
        type=int,
        default=5000,
        help="wait before logging out from in-game (default 5000 ms)",
    )
    parser.add_argument(
        "--background",
        action="store_true",
        help="post window messages instead of moving the real cursor",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=20.0,
        help="seconds to wait for each screen transition (default 20)",
    )
    parser.add_argument(
        "--poll",
        type=float,
        default=0.25,
        help="seconds between screen polls (default 0.25)",
    )
    parser.add_argument(
        "--title",
        action="append",
        dest="titles",
        help="window title substring (repeatable; default RuneLite/OSRS hints)",
    )
    parser.add_argument(
        "--pid",
        type=int,
        default=None,
        help="bind to the RuneLite client owned by this process id",
    )
    args = parser.parse_args(argv)

    telemetry = Telemetry(
        user_data_dir(),
        component="cli.login",
        initial_state="starting",
        metadata={
            "command": "login",
            "logout": bool(args.logout),
            "background": bool(args.background),
            "timeout_s": args.timeout,
            "pid": args.pid,
        },
    )

    def finish(code: int, outcome: str) -> int:
        telemetry.set_state(
            "idle",
            phase="idle",
            details={"outcome": outcome, "exit_code": code},
        )
        telemetry.close(final_state="stopped")
        return code

    telemetry.set_state("running", phase="logout" if args.logout else "login")
    win32.enable_dpi_awareness()
    titles = tuple(args.titles) if args.titles else win32.DEFAULT_TITLE_HINTS
    hwnd = win32.find_game_window(title_hints=titles, pid=args.pid)
    if hwnd is None:
        message = (
            f"No RuneLite / Old School RuneScape window found for PID {args.pid}."
            if args.pid is not None
            else "No RuneLite / Old School RuneScape window found (or it is minimised). "
            "Restore the client and try again."
        )
        print(message, file=sys.stderr)
        telemetry.record_error(
            "RuneLite window not found",
            context={"where": "find_game_window"},
            message=message,
            include_traceback=False,
        )
        return finish(2, "error")

    telemetry.log(
        f"window {hwnd:#x} {win32.get_window_title(hwnd)!r}",
        event="cli_log",
    )
    print(f"window {hwnd:#x} {win32.get_window_title(hwnd)!r}")
    stop_requested = {"value": False}

    def guard() -> bool:
        if stop_requested["value"] or win32.is_key_down(win32.VK_F12):
            return False
        return True if args.background else win32.is_foreground(hwnd)

    feed = TargetFeed(
        max_age=5.0,
        player_name=win32.game_window_character(win32.get_window_title(hwnd)),
    )
    try:
        with LoginHandler(
            hwnd,
            background=args.background,
            feed=feed,
            rng=random.Random(),
            guard=guard,
            stop_event=None,
        ) as handler:
            if args.logout:
                result = handler.logout(
                    settle_ms=args.settle_ms,
                    timeout_s=args.timeout,
                    poll_s=args.poll,
                )
            else:
                result = handler.login(timeout_s=args.timeout, poll_s=args.poll)
    except (LoginError, RuntimeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        telemetry.record_error(
            exc,
            context={"where": "login_handler", "logout": bool(args.logout)},
            include_traceback=False,
        )
        return finish(1, "error")
    summary = result.summary()
    telemetry.record_event(
        "login_result",
        fields={
            "action": result.action,
            "ok": result.ok,
            "final_state": result.final_state,
            "already_done": result.already_done,
            "clicks": len(result.clicks),
            "elapsed_ms": result.elapsed_ms,
            "steps": list(result.steps),
        },
    )
    telemetry.log(summary, event="result")
    if result.ok:
        telemetry.progress(
            "login",
            fields={"action": result.action, "final_state": result.final_state},
        )
    print(summary)
    for step in result.steps:
        print(f"  {step}")
    return finish(0 if result.ok else 1, "completed" if result.ok else "error")


if __name__ == "__main__":
    raise SystemExit(main())
