"""City travel bot: replays a recorded route of minimap / screen clicks.

Routes are recorded once with the route recorder (walk from city A to city B
using the minimap and any doors/obstacles with your real mouse; the recorder
stores minimap clicks relative to the minimap centre and other clicks as
client fractions).  This bot replays the route with the chosen input backend,
WindMouse movement and jittered delays, so you can send the character between
Lumbridge, Draynor, Varrock, ... by picking a route and pressing START.
"""

from __future__ import annotations

import time
from typing import Any

from opencvbot import win32
from opencvbot.antiban import BreakScheduler, LongBreakScheduler
from opencvbot.bots.base import (
    BotRunContext,
    BotSpec,
    OptionField,
    Tally,
    focus_ready,
    make_input,
)
from opencvbot.macro import play_macro
from opencvbot.storage import get_macro, list_macros


def route_choices() -> list[str]:
    return list_macros("route")


def _parse_repeat(value: Any) -> int:
    try:
        return max(1, int(float(value)))
    except (TypeError, ValueError):
        return 1


def run(options: dict[str, Any], ctx: BotRunContext) -> Tally:
    ctx.timer.start()
    tally = Tally(
        label="routes",
        started_at=ctx.timer.started_at,
        timer=ctx.timer,
    )
    name = str(options.get("route") or "").strip()
    repeat = _parse_repeat(options.get("repeat", 1))
    macro = get_macro(name) if name else None
    if macro is None:
        available = route_choices()
        ctx.log(
            f"no recorded route selected (available: {', '.join(available) or 'none'}). "
            "Record one with 'Record new route' first."
        )
        return tally
    events = macro.get("events", [])
    if not events:
        ctx.log(f"route {name!r} contains no clicks - record it again.")
        return tally
    try:
        mouse, require_foreground = make_input(ctx)
    except (RuntimeError, ValueError) as exc:
        ctx.log(f"input init failed: {exc}")
        return tally
    if require_foreground and not win32.focus_window(ctx.hwnd):
        ctx.log("could not focus RuneLite yet - will keep trying")
    deadline = time.monotonic() + ctx.duration if ctx.duration else 0.0
    long_breaks = LongBreakScheduler(
        ctx.rng,
        break_after_minutes=ctx.break_after_minutes,
        break_for_minutes=ctx.break_for_minutes,
    )
    short_breaks = BreakScheduler(ctx.rng, ctx.policy)
    ctx.log(
        f"travelling: route {name!r} ({len(events)} clicks), repeat {repeat}, "
        f"{'cursor' if require_foreground else 'background'} input"
    )
    for index in range(repeat):
        if ctx.stopping():
            break
        if deadline and time.monotonic() >= deadline:
            break
        if long_breaks.due():
            length = long_breaks.take()
            tally.bump("breaks")
            ctx.log(
                f"taking a scheduled break for {length / 60.0:.1f} min "
                f"(configured {ctx.break_for_minutes:g} min, random +/- 1-30)"
            )
            if not ctx.long_break(length, feed=ctx.feed):
                break
            ctx.log("break finished - resuming")
            continue
        if short_breaks.due():
            length = short_breaks.take()
            tally.bump("breaks")
            ctx.log(f"taking a short idle break ({length:.0f}s)")
            if not ctx.sleep(length):
                break
            continue
        if not focus_ready(ctx.hwnd, require_foreground):
            if not ctx.sleep(0.25):
                break
            continue
        played = play_macro(
            macro,
            mouse=mouse,
            hwnd=ctx.hwnd,
            stop=ctx.stopping,
            rng=ctx.rng,
            layout=ctx.layout,
            log=ctx.log,
            name=name,
        )
        tally.actions += 1
        tally.bump("clicks", played)
        ctx.record_progress(
            "route",
            {"routes": tally.actions, "clicks": played, "route": name},
        )
        if ctx.max_actions and tally.actions >= ctx.max_actions:
            break
        if index + 1 < repeat and not ctx.sleep(ctx.rng.uniform(0.4, 0.9)):
            break
    ctx.log("travel finished: " + tally.summary())
    return tally


SPEC = BotSpec(
    id="travel",
    name="Travel — city to city",
    tagline="Replays a recorded minimap route",
    description=(
        "Replays a route you recorded once with the real mouse: minimap clicks are stored "
        "relative to the minimap centre, other clicks (doors, obstacles) as screen fractions. "
        "Record 'Lumbridge to Draynor', 'Draynor to Varrock', ... once, then pick the route "
        "here and START to walk there with WindMouse movement and human timing."
    ),
    options=(
        OptionField(
            key="route",
            label="Route / destination",
            kind="choice",
            default="",
            choices=route_choices,
            help="Recorded routes from user data (Record new route button).",
        ),
        OptionField(
            key="repeat",
            label="Times to replay",
            kind="int",
            default="1",
            help="How many times to replay the route (e.g. 2 for there-and-back if recorded).",
        ),
    ),
    runner=run,
    accent="#4c7fd0",
    antiban_details=(
        "Humanised mouse movement via human_path/WindMouse timing with curved trajectories, hand tremor, overshoot/correction and jittered settle/dwell/hold.",
        "PlayerSense per-account profile is loaded on START and tunes reaction, pause and mouse-speed traits consistently across sessions.",
        "Recorded clicks replay with jittered delays (+/-12%); the bot follows only your recorded route rather than generating live movement paths.",
        "Short pauses between routes, short idle breaks, and scheduled long breaks between routes with +/-1-30 minute jitter.",
    ),
)
