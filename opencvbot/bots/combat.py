"""Combat Fighter: hover-verified monster farming with loot pickup and reachability."""

from __future__ import annotations

from typing import Any

from opencvbot import win32
from opencvbot.bot import BotStats, GoblinBot
from opencvbot.bots.base import (
    BotRunContext,
    BotSpec,
    OptionField,
    make_input,
    monster_word_choices,
)
from opencvbot.hover import (
    ANY_MONSTER,
    ATTACK_LABEL,
    DEFAULT_HOVER_DIR,
    HoverVerifier,
)
from opencvbot.loot import LOOT_MODE_LABELS, monster_loot_names
from opencvbot.probe import HoverScanner
from opencvbot.vision import GoblinVision


def _loot_mode_labels() -> list[str]:
    return list(LOOT_MODE_LABELS)


def _monster_help() -> str:
    return (
        "'any attackable monster' matches the generic white 'Attack' tooltip word "
        "(works for every monster with Attack as its left-click action). Named "
        "monsters use hover words from opencvbot/assets/hover; add one with "
        "tools/capture_hover.py --auto --name <monster>."
    )


def run(options: dict[str, Any], ctx: BotRunContext) -> BotStats:
    stats = BotStats(started_at=0.0)
    raw_monster = str(options.get("monster") or "goblin").strip().lower()
    monster = "any" if raw_monster.startswith("any") else raw_monster
    pickup_loot = bool(options.get("pickup_loot", True))
    loot_mode = LOOT_MODE_LABELS.get(str(options.get("loot_mode") or ""), "valuable")
    loot_items = str(options.get("loot_items") or "")
    use_minimap = bool(options.get("use_minimap", True))
    rotate_camera_start = bool(options.get("rotate_camera_start", True))
    try:
        kill_radius = float(options.get("kill_radius", 8))
    except (TypeError, ValueError):
        kill_radius = 8.0
    style_text = str(options.get("search_style") or "").lower()
    search_style = "thorough" if style_text.startswith("thorough") else "realistic"
    try:
        verifier = HoverVerifier(DEFAULT_HOVER_DIR)
        vision = GoblinVision()
    except (FileNotFoundError, ValueError) as exc:
        ctx.log(f"asset error: {exc}")
        return stats
    if monster == "any":
        if ATTACK_LABEL not in verifier.labels():
            ctx.log(
                "generic 'attack' hover word template is missing from "
                "opencvbot/assets/hover (attack.png); cannot target any monster."
            )
            return stats
        ctx.log(
            f"target: {ANY_MONSTER} (matches the generic 'Attack' tooltip word; "
            "works for any attackable monster)"
        )
    elif monster not in verifier.labels():
        ctx.log(
            f"monster hover word {monster!r} not found (available: {verifier.labels()}). "
            "Capture one with tools/capture_hover.py --auto --name <monster>."
        )
        return stats
    if monster == "any":
        ctx.log(
            "loot database: goblin drops not used for 'any attackable monster' (pick a named "
            "monster to use its OSRS Wiki drop table)"
        )
    else:
        drops = monster_loot_names(monster)
        if drops:
            ctx.log(
                f"loot database: {monster} can drop {', '.join(drops[:8])}"
                + (" …" if len(drops) > 8 else "")
            )
        else:
            ctx.log(
                f"loot database has no table for {monster!r} (loot pickup will not know drops)"
            )
    try:
        mouse, require_foreground = make_input(ctx)
    except (RuntimeError, ValueError) as exc:
        ctx.log(f"input init failed: {exc}")
        return stats
    if require_foreground:
        ctx.log("Input: cursor via SendInput (RuneLite will be focused).")
        if not win32.focus_window(ctx.hwnd):
            ctx.log("Could not focus RuneLite yet - the bot keeps trying.")
    else:
        ctx.log("Input: background window messages; your real mouse stays free.")
    try:
        with win32.WindowCapture(ctx.hwnd) as capture:
            rect = win32.get_client_rect(ctx.hwnd)
            offset = (rect[0], rect[1]) if rect is not None else (0, 0)
            scanner = HoverScanner(
                mouse=mouse,
                grab=capture.grab,
                verifier=verifier,
                offset=offset,
                rng=ctx.rng,
                max_probes=ctx.max_probes,
                max_candidates=ctx.max_candidates,
                probe_speed=ctx.probe_speed,
                settle=(0.055, 0.11),
            )
            bot = GoblinBot(
                hwnd=ctx.hwnd,
                capture=capture,
                mouse=mouse,
                vision=vision,
                verifier=verifier,
                scanner=scanner,
                rng=ctx.rng,
                logger=ctx.log,
                layout=ctx.layout,
                monster=monster,
                require_foreground=require_foreground,
                stop_event=ctx.stop_event,
                policy=ctx.policy,
                pickup_loot=pickup_loot,
                loot_mode=loot_mode,
                loot_items=loot_items,
                kill_radius=kill_radius,
                search_style=search_style,
                use_minimap=use_minimap,
                rotate_camera_start=rotate_camera_start,
                occasional_camera_rotation=ctx.occasional_camera_rotation,
                break_after_minutes=ctx.break_after_minutes,
                break_for_minutes=ctx.break_for_minutes,
            )
            return bot.run(
                duration=ctx.duration or None,
                max_attacks=ctx.max_actions or None,
            )
    except (RuntimeError, ValueError) as exc:
        ctx.log(f"combat bot error: {exc}")
        return stats


SPEC = BotSpec(
    id="combat",
    name="Combat Fighter",
    tagline="Target Lens boxes - random target - custom loot list / loot database",
    description=(
        "With the RuneLite 'Target Lens' plugin active, reads its live target "
        "boxes (enemies/attackable NPCs by default), filters them to the "
        "reachable radius and picks a random visible target, confirms it with "
        "the hover tooltip, clicks and tracks the kill by NPC index.  Waits "
        "quietly without moving the mouse/camera when nothing is visible.  "
        "Without the plugin feed the screen-only CV fallback runs.  Loot: after "
        "a kill, the custom comma-separated loot list (or the monster's OSRS Wiki "
        "loot database entries for the selected loot mode) is matched against "
        "Target Lens ground items and probed with captured hover words.  Only "
        "targets within the distance limit are attacked; "
        "unreachable spots are blacklisted.  At startup the camera is set "
        "halfway between third-person and top-down (~57 deg) with a random "
        "+/-5 deg offset (toggle 'Mid-angle camera at startup'); the Antiban tab "
        "can optionally tilt the pitch +/-10 deg up/down occasionally around it."
    ),
    options=(
        OptionField(
            key="monster",
            label="Monster to kill",
            kind="choice",
            default="goblin",
            choices=monster_word_choices,
            help=_monster_help(),
        ),
        OptionField(
            key="pickup_loot",
            label="Pick up loot after kills",
            kind="bool",
            default=True,
            help="Uses the loot database (OSRS Wiki drops) + captured item hover words.",
        ),
        OptionField(
            key="loot_mode",
            label="Loot to pick up",
            kind="choice",
            default="Coins & valuables (skip bones)",
            choices=_loot_mode_labels,
            help="Items need hover words like 'coins' / 'bones' (tools/capture_hover.py --name).",
        ),
        OptionField(
            key="loot_items",
            label="Loot items (comma-separated)",
            kind="text",
            default="",
            width=38,
            help="Custom loot list, e.g. 'Coins, Bones'. Leave blank to use the loot database + loot mode above. With Target Lens, items are matched by their plugin names; the screen CV fallback needs a captured hover word per item.",
        ),
        OptionField(
            key="kill_radius",
            label="Kill radius (tiles from start)",
            kind="int",
            default="8",
            help="Only attack monsters within this many tiles of the position where the bot started (0 = no limit). Anchored at the start position so the bot does not stray away from respawning monsters.",
        ),
        OptionField(
            key="rotate_camera_start",
            label="Mid-angle camera at startup",
            kind="bool",
            default=True,
            help="Sets the camera halfway between third-person and top-down (~57 deg pitch) with a random +/-5 deg offset when the bot starts. Uses a real middle-drag in cursor mode, posted middle-drag in background mode, and Target Lens camera-pitch feedback when available.",
        ),
    ),
    runner=run,
    antiban_details=(
        "Humanised mouse paths (human_path): Fitts-law speed, curved Bezier trajectory, hand tremor, overshoot/correction and jittered settle/dwell/hold timing.",
        "PlayerSense per-account profile is loaded on START and tunes reaction, dwell, hold, pause, retry and mouse-speed traits consistently across sessions (editable in the Antiban tab).",
        "Every target is hover-tooltip verified before clicking; clicks use small random aim jitter inside the monster hull (exact + fallback). No random mouse or camera movement while the Target Lens feed is active, apart from the optional occasional +/-10 deg camera pitch adjustment when enabled.",
        "Only targets within the anchored kill radius are attacked, unreachable targets are skipped, and each kill finishes before another monster is engaged (less erratic target switching).",
        "Randomized retry/kill/loot pauses, configurable short idle breaks, and scheduled long breaks with +/-1-30 minute jitter. Optional occasional up/down camera pitch rotation (+/-10 deg around the startup mid-angle, never side-to-side) mimics natural camera adjustments.",
    ),
)
