"""Run the hover-verified goblin bot on the live RuneLite client.

Example (run from the repository root)::

    uv run python -m opencvbot.tools.run_bot --duration 60

The bot brings the game window to the foreground, then loops: hover-probe
candidates, confirm the ``Goblin`` tooltip, click, wait for the kill, and loot
gold piles when a ``coins`` hover template exists.  Press F12 (or Ctrl+C) to
stop early.  ``--max-attacks N`` stops after N attacks, ``--duration SECONDS``
after a time limit.
"""

from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path

from opencvbot import win32
from opencvbot.antiban import HumanMouse
from opencvbot.bot import GoblinBot
from opencvbot.hover import DEFAULT_HOVER_DIR, HoverVerifier
from opencvbot.observability import Telemetry
from opencvbot.plugin_feed import TargetFeed
from opencvbot.probe import HoverScanner
from opencvbot.storage import user_data_dir
from opencvbot.vision import DEFAULT_TEMPLATES_DIR, GoblinVision


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m opencvbot.tools.run_bot",
        description="Hover-verified goblin bot: verify targets via the OSRS tooltip, attack and loot.",
    )
    parser.add_argument(
        "--duration", type=float, default=60.0, help="seconds to run (default 60)"
    )
    parser.add_argument(
        "--max-attacks", type=int, default=None, help="stop after this many attacks"
    )
    parser.add_argument("--templates-dir", type=Path, default=DEFAULT_TEMPLATES_DIR)
    parser.add_argument("--hover-dir", type=Path, default=DEFAULT_HOVER_DIR)
    parser.add_argument(
        "--layout", choices=("auto", "resizable", "fixed", "none"), default="auto"
    )
    parser.add_argument(
        "--max-probes", type=int, default=18, help="hover probes per scan (default 18)"
    )
    parser.add_argument("--max-candidates", type=int, default=24)
    parser.add_argument(
        "--speed", type=float, default=1.0, help="mouse speed multiplier"
    )
    parser.add_argument(
        "--probe-speed", type=float, default=1.2, help="hover speed multiplier"
    )
    parser.add_argument(
        "--seed", type=int, default=None, help="RNG seed (default: system randomness)"
    )
    parser.add_argument(
        "--title",
        action="append",
        dest="titles",
        help="window title substring (repeatable; default RuneLite / Old School RuneScape)",
    )
    parser.add_argument(
        "--pid",
        type=int,
        default=None,
        help="bind to the RuneLite client owned by this process id",
    )
    parser.add_argument(
        "--monster",
        default="goblin",
        help="hover word of the monster to hunt, e.g. goblin (must exist in assets/hover)",
    )
    parser.add_argument(
        "--background",
        action="store_true",
        help="send mouse input as window messages (PostMessage) and leave the real cursor free",
    )
    args = parser.parse_args(argv)

    telemetry = Telemetry(
        user_data_dir(),
        component="cli.run_bot",
        initial_state="starting",
        metadata={
            "command": "run_bot",
            "monster": args.monster,
            "duration": args.duration,
            "max_attacks": args.max_attacks,
            "background": bool(args.background),
            "layout": args.layout,
            "pid": args.pid,
        },
    )

    def finish(code: int) -> int:
        telemetry.set_state(
            "idle",
            phase="idle",
            details={
                "outcome": "completed" if code == 0 else "error",
                "exit_code": code,
            },
        )
        telemetry.close(final_state="stopped")
        return code

    telemetry.set_state("running", phase="initializing")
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
        return finish(2)

    telemetry.log(
        f"window {hwnd:#x} {win32.get_window_title(hwnd)!r}",
        event="cli_log",
    )
    print(f"window {hwnd:#x} {win32.get_window_title(hwnd)!r}")
    if not args.background:
        if not win32.focus_window(hwnd):
            message = (
                "warning: could not focus the game window yet; the bot will keep trying"
            )
            print(message)
            telemetry.log(message, level="WARNING", event="cli_log")
        print(f"foreground: {win32.is_foreground(hwnd)}")
    else:
        print(
            "background input mode: using posted window messages (real cursor stays free)"
        )
        telemetry.log(
            "background input mode: using posted window messages",
            event="cli_log",
        )

    monster = args.monster.strip().lower()
    try:
        vision = GoblinVision(templates_dir=args.templates_dir)
        verifier = HoverVerifier(args.hover_dir)
    except (FileNotFoundError, ValueError) as exc:
        message = f"cannot load assets: {exc}"
        print(message, file=sys.stderr)
        telemetry.record_error(
            exc, context={"where": "load_assets"}, include_traceback=False
        )
        return finish(2)
    if not vision.has_goblin_templates:
        message = (
            "warning: no goblin_*.png templates loaded; hover probing will still work"
        )
        print(message, file=sys.stderr)
        telemetry.log(message, level="WARNING", event="cli_log")
    if monster not in verifier.labels():
        message = (
            f"error: no {monster!r} hover word template in {args.hover_dir} "
            f"(available: {verifier.labels() or 'none'}). Capture one with "
            "tools/capture_hover.py."
        )
        print(message, file=sys.stderr)
        telemetry.record_error(
            "missing hover template",
            context={"monster": monster},
            message=message,
            include_traceback=False,
        )
        return finish(2)
    loot_words = [w for w in verifier.labels() if w != monster]
    print(
        f"assets: {vision.matcher.count('goblin')} goblin templates, "
        f"monster {monster!r}, hover words {verifier.labels()}, "
        f"loot hover words {loot_words or 'none yet (coins missing)'}"
    )

    rng = random.Random(args.seed) if args.seed is not None else random.Random()

    if args.background:
        from opencvbot.background import BackgroundMouse

        def bg_guard() -> bool:
            return not win32.is_key_down(win32.VK_F12)

        mouse = BackgroundMouse(hwnd, guard=bg_guard, rng=rng, speed=args.speed)
    else:

        def guard() -> bool:
            return win32.is_foreground(hwnd) and not win32.is_key_down(win32.VK_F12)

        mouse = HumanMouse(guard=guard, rng=rng, speed=args.speed)
    try:
        with win32.WindowCapture(hwnd) as capture:
            rect = win32.get_client_rect(hwnd)
            offset = (rect[0], rect[1]) if rect is not None else (0, 0)
            scanner = HoverScanner(
                mouse=mouse,
                grab=capture.grab,
                verifier=verifier,
                offset=offset,
                rng=rng,
                max_probes=args.max_probes,
                max_candidates=args.max_candidates,
                probe_speed=args.probe_speed,
            )
            feed = TargetFeed(
                max_age=5.0,
                player_name=win32.game_window_character(win32.get_window_title(hwnd)),
            )
            bot = GoblinBot(
                hwnd=hwnd,
                capture=capture,
                mouse=mouse,
                vision=vision,
                verifier=verifier,
                scanner=scanner,
                rng=rng,
                logger=lambda message: (
                    print(f"[bot] {message}", flush=True),
                    telemetry.log(message, event="bot_log"),
                ),
                layout=args.layout,
                monster=monster,
                target_feed=feed,
                require_foreground=not args.background,
                progress_callback=lambda note, fields: telemetry.progress(
                    note, fields=fields
                ),
            )
            telemetry.set_state(
                "running", phase="monster", details={"monster": monster}
            )
            stats = bot.run(duration=args.duration, max_attacks=args.max_attacks)
            if stats.timer is not None:
                elapsed, active, antiban = stats.timer.times()
                telemetry.set_metrics(
                    {
                        "elapsed_s": round(elapsed, 1),
                        "active_s": round(active, 1),
                        "antiban_s": round(antiban, 1),
                        "attacks": stats.attacks,
                        "kills": stats.kills,
                        "breaks": stats.breaks,
                    }
                )
            summary = stats.summary()
            telemetry.log(summary, event="result")
            telemetry.progress(
                "run_complete",
                fields={"kills": stats.kills, "attacks": stats.attacks},
            )
    except KeyboardInterrupt:
        print("\ninterrupted")
        telemetry.record_error(
            "interrupted by user",
            context={"where": "run_bot"},
            message="interrupted by user",
            include_traceback=False,
        )
        return finish(130)
    print("done: " + stats.summary())
    return finish(0)


if __name__ == "__main__":
    raise SystemExit(main())
