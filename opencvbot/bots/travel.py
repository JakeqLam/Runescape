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
from opencvbot.antiban import BreakScheduler, LongBreakScheduler, WorldHopScheduler
from opencvbot.bots.base import (
    BotRunContext,
    BotSpec,
    OptionField,
    Tally,
    focus_ready,
    make_input,
)
from opencvbot.macro import play_macro
from opencvbot.plugin_feed import target_lens_inactive_warning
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
        break_after_range=ctx.break_after_range,
        break_for_range=ctx.break_for_range,
        on_schedule=ctx.break_schedule_callback,
    )
    short_breaks = BreakScheduler(ctx.rng, ctx.policy)
    world_hops = WorldHopScheduler(ctx.world_hop_timer_minutes)
    ctx.log(
        f"travelling: route {name!r} ({len(events)} clicks), repeat {repeat}, "
        f"{'cursor' if require_foreground else 'background'} input"
    )
    if ctx.feed is not None and ctx.feed.read() is None:
        ctx.log(
            target_lens_inactive_warning(
                "travel replays recorded clicks and does not need Target Lens "
                "targets, but breaks/telemetry helpers are limited until the "
                "plugin feed is active"
            )
        )
    for index in range(repeat):
        if ctx.stopping():
            break
        if deadline and time.monotonic() >= deadline:
            break
        snapshot = ctx.feed.read() if ctx.feed is not None else None
        if ctx.check_death(snapshot):
            break
        if world_hops.due():
            world_hops.take()
            ctx.log(
                f"world hop timer: hopping to a new world "
                f"(every {ctx.world_hop_timer_minutes:g} min)"
            )
            if ctx.world_hop(feed=ctx.feed) is None:
                ctx.log("world hop failed - continuing on current world")
            continue
        if long_breaks.due():
            length = long_breaks.take()
            tally.bump("breaks")
            after_lo, after_hi = long_breaks.after_range
            for_lo, for_hi = long_breaks.for_range
            ctx.log(
                f"taking a scheduled break for {length / 60.0:.1f} min "
                f"(configured {for_lo:g}-{for_hi:g} min; "
                f"next after {after_lo:g}-{after_hi:g} min)"
            )
            if not ctx.long_break(length, feed=ctx.feed):
                break
            ctx.log("break finished - resuming")
            if ctx.world_hop_after_break:
                ctx.log("world hop: hopping to a new world after break")
                if ctx.world_hop(feed=ctx.feed) is not None:
                    world_hops.take()
                else:
                    ctx.log(
                        "world hop after break failed - continuing on current world"
                    )
            continue
        if short_breaks.due():
            length = short_breaks.take()
            tally.bump("breaks")
            ctx.log(f"taking a short idle break ({length:.0f}s)")
            if not ctx.antiban_sleep(length):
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
            pause_fn=lambda: ctx.policy.action_pause_delay(ctx.rng),
        )
        tally.actions += 1
        tally.bump("clicks", played)
        ctx.record_progress(
            "route",
            {"routes": tally.actions, "clicks": played, "route": name},
        )
        if ctx.max_actions and tally.actions >= ctx.max_actions:
            break
        if index + 1 < repeat:
            extra_pause = ctx.policy.action_pause_delay(ctx.rng)
            if extra_pause > 0.0:
                ctx.log(
                    f"human pause: waiting {extra_pause:.1f}s before the next route"
                )
                if not ctx.antiban_sleep(extra_pause):
                    break
            if not ctx.sleep(ctx.rng.uniform(0.4, 0.9)):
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
        "Short pauses between routes (occasionally longer human pauses before clicks/routes), short idle breaks, and scheduled long breaks between routes inside the configured after/for minute ranges.",
    ),
)
