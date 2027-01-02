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
)
from opencvbot.hover import (
    ANY_MONSTER,
    ATTACK_LABEL,
    DEFAULT_HOVER_DIR,
    HoverVerifier,
)
from opencvbot.loot import monster_loot_names
from opencvbot.probe import HoverScanner
from opencvbot.vision import GoblinVision


def _monster_help() -> str:
    return (
        "Type the monster name to hunt (e.g. goblin, cow, giant rat), matching "
        "the in-game NPC name. With Target Lens the name filters live NPCs and "
        "a captured hover word verifies the tooltip; if no dedicated word exists, "
        "the generic 'Attack' hover word is used with the name filter. Type "
        "'any' for any attackable monster; capture a dedicated word with "
        "tools/capture_hover.py --auto --name <monster>."
    )


def run(options: dict[str, Any], ctx: BotRunContext) -> BotStats:
    ctx.timer.start()
    stats = BotStats(started_at=ctx.timer.started_at, timer=ctx.timer)
    raw_monster = str(options.get("monster") or "goblin").strip().lower()
    monster = "any" if raw_monster.startswith("any") else raw_monster
    pickup_loot = bool(options.get("pickup_loot", True))
    loot_mode = "valuable"
    loot_items = str(options.get("loot_items") or "")
    wait_for_loot = bool(options.get("wait_for_loot", True))
    try:
        loot_wait_seconds = max(
            0.0,
            min(
                60.0,
                float(str(options.get("loot_wait_seconds") or "5").strip() or "5"),
            ),
        )
    except (TypeError, ValueError):
        loot_wait_seconds = 5.0
    try:
        bank_after_kills = max(
            0, int(float(str(options.get("bank_after_kills") or "25").strip() or "25"))
        )
    except (TypeError, ValueError):
        bank_after_kills = 25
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
        if ATTACK_LABEL not in verifier.labels():
            ctx.log(
                f"monster hover word {monster!r} not found and generic "
                "'attack' template is missing from opencvbot/assets/hover; "
                "capture one with tools/capture_hover.py --auto --name <monster>."
            )
            return stats
        ctx.log(
            f"monster {monster!r} has no dedicated hover word; Target Lens "
            "filters NPCs by this name and tooltips are verified with the "
            "generic 'Attack' hover word"
        )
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
                wait_for_loot=wait_for_loot,
                loot_wait_seconds=loot_wait_seconds,
                bank_after_kills=bank_after_kills,
                kill_radius=kill_radius,
                search_style=search_style,
                use_minimap=use_minimap,
                rotate_camera_start=rotate_camera_start,
                occasional_camera_rotation=ctx.occasional_camera_rotation,
                break_after_range=ctx.break_after_range,
                break_for_range=ctx.break_for_range,
                break_schedule_callback=ctx.break_schedule_callback,
                timer=ctx.timer,
                target_feed=ctx.feed,
                progress_callback=ctx.record_progress,
                world_hop_after_break=ctx.world_hop_after_break,
                world_hop_every_minutes=ctx.world_hop_timer_minutes,
                death_failsafe=ctx.death_failsafe(),
                mouse_position=ctx.mouse_position,
                mouse_activity=ctx.mouse_moved,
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
        "a kill, the custom comma-separated loot list (or the monster's default "
        "OSRS Wiki coins & valuables drops) is matched against "
        "Target Lens ground items and probed with captured hover words.  With "
        "Wait for loot enabled, the bot waits for drops after a kill, "
        "right-clicks the loot and picks Take before the next monster.  "
        "Banking: after the configured number of kills the bot automatically "
        "picks the nearest supported ground-floor bank (by web-graph route "
        "distance) and walks there with live Target Lens telemetry, clicks a "
        "reachable bank booth, deposits the inventory and walks back.  Only "
        "targets within the distance limit are attacked; "
        "unreachable spots are blacklisted.  At startup the camera is set to "
        "a ~45 deg player-view pitch (2048 JAU14, random +/-3 deg offset; not "
        "flat first-person, not top-down; toggle '45° camera at startup'); the Antiban tab "
        "can optionally rotate the yaw left/right by a random angle up to 180 deg "
        "using the LEFT/RIGHT arrow keys."
    ),
    options=(
        OptionField(
            key="monster",
            label="Monster to kill",
            kind="text",
            default="goblin",
            width=24,
            help=_monster_help(),
        ),
        OptionField(
            key="pickup_loot",
            label="Pick up loot after kills",
            kind="bool",
            default=True,
            help="Uses the custom loot items list when filled, otherwise the OSRS Wiki loot database + captured item hover words.",
        ),
        OptionField(
            key="loot_items",
            label="Loot items (comma-separated)",
            kind="text",
            default="",
            width=38,
            help="Custom loot list, e.g. 'Coins, Bones'. Leave blank to use the monster's default loot database drops (coins & valuables). With Target Lens, items are matched by their plugin names; the screen CV fallback needs a captured hover word per item.",
        ),
        OptionField(
            key="wait_for_loot",
            label="Wait for loot before next fight",
            kind="bool",
            default=True,
            help="After a kill, keep checking for matching drops up to the timeout, right-click each drop, choose the Take menu option, then loot before acquiring another monster.",
        ),
        OptionField(
            key="loot_wait_seconds",
            label="Loot wait timeout (seconds)",
            kind="float",
            default="5",
            help="How long to wait for matching drops to appear after a kill when Wait for loot is on (0 = check once).",
        ),
        OptionField(
            key="bank_after_kills",
            label="Bank after kills",
            kind="int",
            default="25",
            help="After this many confirmed kills, or when the inventory becomes full (requires the updated Target Lens plugin feed), automatically walk to the nearest supported ground-floor bank, deposit the inventory and return (0 = banking off; runs between fights, never during one).",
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
            label="45° camera at startup",
            kind="bool",
            default=True,
            help="Sets the camera to a ~45 deg pitch looking at the player (OSRS pitch ~2048, random +/-3 deg offset) when the bot starts - not flat first-person and not top-down. Uses a real middle-drag in cursor mode, posted middle-drag in background mode, and Target Lens camera-pitch feedback when available.",
        ),
    ),
    runner=run,
    antiban_details=(
        "Humanised mouse paths (human_path): Fitts-law speed, curved Bezier trajectory, hand tremor, overshoot/correction and jittered settle/dwell/hold timing.",
        "PlayerSense per-account profile is loaded on START and tunes reaction, dwell, hold, pause, retry and mouse-speed traits consistently across sessions (editable in the Antiban tab).",
        "Every target is hover-tooltip verified before clicking; clicks use small random aim jitter inside the monster hull (exact + fallback). No random mouse or camera movement while the Target Lens feed is active, apart from the optional occasional left/right arrow-key camera rotation (random angle up to 180 deg) when enabled.",
        "Only targets within the anchored kill radius are attacked, unreachable targets are skipped, and each kill finishes before another monster is engaged (less erratic target switching).",
        "Randomized retry/kill/loot pauses plus occasional longer human pauses between fights (logged as human pause), configurable short idle breaks, and scheduled long breaks inside the configured after/for minute ranges. Optional occasional left/right camera rotation (random angle up to 180 deg via the LEFT/RIGHT arrow keys, no pitch tilt) mimics natural camera adjustments.",
        "Banking after kills: automatically picks the nearest supported ground-floor bank (Draynor, Falador West/East, Varrock West/East, Edgeville, Grand Exchange, Seers' Village, Catherby) by WaspLib web-graph route distance and walks there with live Target Lens player/camera/gate telemetry, opens the bank via a reachable bank booth, clicks Deposit inventory, closes the interface and walks back.",
        "With Wait for loot enabled, the bot ignores other players' drops (owner=2), waits for matching drops after a kill, right-clicks the loot, selects the exact Take <item> menu row exported by Target Lens (or the first Take row on an older jar), and confirms the pickup disappeared from the feed before acquiring the next monster.",
    ),
)
