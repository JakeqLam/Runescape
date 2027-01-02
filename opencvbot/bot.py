"""Combat fighter loop with hover-verified targets, loot picking and reachability checks.

Loop per iteration:

0. Preferred target source: the optional RuneLite "Target Lens" plugin
   (runelite_plugin/, sideloaded through the Jagex Launcher-compatible
   launcher settings) writes a JSON snapshot of every visible NPC, interactable
   object and ground item ~20x/second with exact screen-space click boxes.
   When that feed is fresh the bot re-reads it before every hover, picks a
   RANDOM visible attackable target inside the reachable radius (no screen
   sweeping or random mouse/camera movement while waiting), confirms it with
   the hover tooltip, and tracks the fight/kill by NPC index.  If the feed is
   missing or stale the screen-only pipeline below is used.
1. Grab a frame pair (motion) and propose candidate points.  Candidates are
   filtered to the **reachable** area around the player (viewport centre,
   the starting-position kill radius) and to spots not recently marked unreachable or
   rejected, keeping plausibility order (motion/template hits first).
   The monster can be a named hover word or ``"any"`` (generic white
   ``Attack`` tooltip word, works for every attackable NPC).
   In the realistic style the **minimap** gates the search: yellow NPC dots
   must be near the player, and if the nearest dot is not in the camera's
   front cone the camera is turned toward it with arrow keys (no mouse move).
2. Up to four most plausible candidates are hover-checked per look (failed
   spots are cached 20-40 s); in the realistic style they are the *moving*
   motion blobs first, because a creature that moved is far more likely to be
   a monster than a colour window, and static scenery is skipped.  Scans
   without a nearby NPC dot do not move the mouse at all.  The tooltip word is
   verified with horizontal-scale-tolerant masked NCC, so it works across
   RuneLite window sizes/text rendering.
3. Left-click the confirmed monster (the cursor is already resting on it) with
   human-like dwell and hold timing.  If OSRS prints ``I can't reach that!``
   in the chatbox, the spot is blacklisted for 60 s and the bot searches on.
4. Wait out the fight; hover the same spot again to confirm the monster is
   gone (tooltip no longer says the monster word).
5. Loot: when pickup is enabled, a named monster is selected, hover word
   templates exist for drops of the monster from the loot database
   (``assets/loot_tables.json``) and the minimap shows a red ground-item dot
   near the player, probe a small grid around the kill point, verify the
   ground item's tooltip word, and click to pick it up (multiple drops on
   one tile are handled).
6. If nothing is found: brief human pause, occasional camera nudge with an
   arrow key, and periodic idle breaks on longer sessions.

F12 stops the bot at the next check; Ctrl+C also works.
"""

from __future__ import annotations

import ctypes
import math
import os
import random
import threading
import time
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from opencvbot import input as wininput
from opencvbot import win32
from opencvbot.antiban import (
    AntibanPolicy,
    BreakScheduler,
    HumanMouse,
    LongBreakScheduler,
    RunTimer,
    WorldHopScheduler,
)
from opencvbot.background import BackgroundMouse
from opencvbot.banking import (
    AutoBank,
    bank_close_point,
    bank_deposit_point,
    find_bank_booth,
    find_bank_interior_box,
    nearest_bank,
)
from opencvbot.camera import (
    CAMERA_PITCH_UNITS_PER_DRAG_PX,
    STARTUP_DRAG_MAX_PX,
    STARTUP_DRAG_MIN_PX,
    STARTUP_MAX_DRAGS,
    STARTUP_PITCH_TOLERANCE,
    STARTUP_PRE_PAUSE,
    STARTUP_SETTLE_PAUSE,
    STARTUP_STALL_UNITS,
    THIRD_PERSON_CAMERA_PITCH,
    startup_pitch_target,
    startup_settle_pause,
    startup_tilt_pixels,
    tilt_start_fraction,
)
from opencvbot.candidates import Candidate, in_zones
from opencvbot.chat import ChatWatcher
from opencvbot.hover import ANY_MONSTER, ATTACK_LABEL, HoverVerifier
from opencvbot.layout import (
    exclusions_in_frame,
    frame_canvas_rect,
    frame_exclusions,
    is_fixed_classic_canvas,
    resolve_layout,
)
from opencvbot.lens import detect_enemy_boxes
from opencvbot.loot import (
    DEFAULT_LOOT_DB,
    LOOT_MODES,
    LootItem,
    loot_for_monster,
    normalize_item_name,
    parse_loot_items,
    select_loot,
)
from opencvbot.minimap import (
    CAMERA_DEG_PER_SECOND,
    DEFAULT_FRONT_DEG,
    DEFAULT_NEAR_RADIUS,
    DEFAULT_PROJECTION_SCALE,
    MinimapDot,
    choose_npc_dot,
    detect_item_dots,
    detect_npc_dots,
    estimate_projection_scales,
    player_anchor,
    project_npc_candidates,
    steering_hold,
)
from opencvbot.pathing import SearchPath
from opencvbot.plugin_feed import (
    FeedNpc,
    FeedObject,
    FeedSnapshot,
    TargetFeed,
    feed_canvas_mapping,
    target_lens_inactive_warning,
)
from opencvbot.probe import HoverScanner, VerifiedTarget
from opencvbot.viewport import wrap_for_canvas
from opencvbot.vision import Detection, GoblinVision, find_gold_blobs
from opencvbot.webwalk import walk_to as webwalk_to
from opencvbot.webwalk import world_to_minimap_delta

Logger = Callable[[str], None]

#: Realistic search style: maximum hover checks per look.  The checks go to
#: the most plausible *moving* candidates first (motion blobs), so one look
#: can try up to four likely creatures without turning into a mouse sweep.
REALISTIC_MAX_PROBES = 4

#: When several looks in a row found nothing, realistic mode escalates its
#: per-look hover budget (4 -> 6 -> 8) so a rare monster in a crowded scene
#: still gets found; it drops back to 4 as soon as one is.
REALISTIC_MAX_ESCALATED_PROBES = 8

#: OSRS blocks logout for 10 seconds after combat; scheduled long breaks wait
#: this long after the last fight (including the assumed-kill fallback) before
#: logging out, leaving margin for feed/server timing.
LOGOUT_COMBAT_DELAY_S = 20.0

#: After this many consecutive empty looks in realistic mode, start rotating
#: the camera to look for monsters instead of staring at the same empty spot.
PATROL_AFTER_LOOKS = 3

#: Patrol turns the same way for this many gentle steps (a full circle at
#: ~29 deg/step) before reversing, so no direction is never looked at.
PATROL_SWEEP_STEPS = 12

#: The bot never walks the player around (no minimap roam clicks): it only
#: attacks monsters within the starting-position kill radius and waits /
#: turns the camera when the area is empty.

#: Optional occasional camera rotation: a random left/right turn of up to
#: 180 degrees using the LEFT/RIGHT arrow keys (no up/down pitch drift),
#: paced like a human glancing around rather than a periodic mechanical sweep.
OCCASIONAL_CAMERA_MAX_ROTATION_DEG = 180.0
OCCASIONAL_CAMERA_INTERVAL = (55.0, 160.0)
#: Seconds before retrying a gate/door click that did not open it.
GATE_OPEN_COOLDOWN = 8.0


def filter_reachable_candidates(
    candidates: list[Candidate],
    width: int,
    height: int,
    max_distance: float,
    blacklist: Iterable[tuple[float, float]] = (),
) -> list[Candidate]:
    """Keep only nearby candidates, drop blacklisted spots, keep plausibility order.

    The player stands at the viewport centre in OSRS; targets farther than
    ``max_distance`` px (0 disables) are ignored as out of reach.  The incoming
    order is preserved: motion/template hits and the strongest colour windows
    already come first, so the first hover goes to the most plausible monster
    instead of the nearest piece of scenery.
    """
    cx, cy = width * 0.5, height * 0.5
    blocked = list(blacklist)
    kept: list[Candidate] = []
    for cand in candidates:
        if max_distance > 0 and math.hypot(cand.x - cx, cand.y - cy) > max_distance:
            continue
        # Each rejected spot only blacklists a ~1-tile patch (22 px); crowded
        # spots have monsters spawning within 20-30 px of townsfolk, so a
        # wider 34 px radius hid fresh spawns for the whole cache lifetime.
        if any((cand.x - bx) ** 2 + (cand.y - by) ** 2 < 22.0**2 for bx, by in blocked):
            continue
        kept.append(cand)
    return kept


@dataclass
class BotStats:
    attacks: int = 0
    kills: int = 0
    loots: int = 0
    scans: int = 0
    probes: int = 0
    breaks: int = 0
    steers: int = 0
    started_at: float = 0.0
    timer: RunTimer | None = None

    def summary(self, now: float | None = None) -> str:
        current = time.monotonic() if now is None else float(now)
        if self.timer is not None:
            elapsed, active, antiban = self.timer.times(current)
        else:
            elapsed = current - self.started_at if self.started_at else 0.0
            active = elapsed
            antiban = 0.0
        return (
            f"elapsed={elapsed:.1f}s active={active:.1f}s "
            f"antiban={antiban:.1f}s attacks={self.attacks} kills={self.kills} "
            f"loots={self.loots} scans={self.scans} probes={self.probes} "
            f"steers={self.steers} breaks={self.breaks}"
        )


class GoblinBot:
    """Attack goblins found via hover-verified detection and loot gold piles."""

    def __init__(
        self,
        *,
        hwnd: int,
        capture: win32.WindowCapture,
        mouse: HumanMouse | BackgroundMouse,
        vision: GoblinVision,
        verifier: HoverVerifier,
        scanner: HoverScanner,
        rng: random.Random | None = None,
        logger: Logger | None = None,
        layout: str = "auto",
        stop_key: int = win32.VK_F12,
        monster: str = "goblin",
        require_foreground: bool = True,
        stop_event: threading.Event | None = None,
        policy: AntibanPolicy | None = None,
        path: SearchPath | None = None,
        pickup_loot: bool = True,
        loot_mode: str = "valuable",
        loot_items: str = "",
        wait_for_loot: bool = False,
        loot_wait_seconds: float = 5.0,
        bank_after_kills: int = 0,
        kill_radius: float = 8.0,
        loot_db_path: Path | str | None = None,
        chat_watcher: ChatWatcher | None = None,
        search_style: str = "realistic",
        use_minimap: bool = True,
        minimap_near_radius: float = DEFAULT_NEAR_RADIUS,
        minimap_front_deg: float = DEFAULT_FRONT_DEG,
        minimap_item_radius: float = DEFAULT_NEAR_RADIUS,
        minimap_scale: float = DEFAULT_PROJECTION_SCALE,
        target_feed: TargetFeed | None = None,
        use_plugin_feed: bool = True,
        rotate_camera_start: bool = True,
        occasional_camera_rotation: bool = True,
        break_after_range: tuple[float, float] = (0.0, 0.0),
        break_for_range: tuple[float, float] = (0.0, 0.0),
        break_schedule_callback: (
            Callable[[float | None, float | None, float | None], None] | None
        ) = None,
        timer: RunTimer | None = None,
        progress_callback: Callable[[str, dict[str, Any]], None] | None = None,
        world_hop_after_break: bool = False,
        world_hop_every_minutes: float = 0.0,
        death_failsafe: Any | None = None,
        mouse_position: Callable[[int, int], None] | None = None,
        mouse_activity: Callable[[float, str], None] | None = None,
    ) -> None:
        self.hwnd = int(hwnd)
        self.capture = capture
        self.mouse = mouse
        self.vision = vision
        self.verifier = verifier
        self.scanner = scanner
        self.timer = timer if timer is not None else RunTimer()
        self._progress_callback = progress_callback
        self.rng = rng or random.Random()
        self.policy = policy or AntibanPolicy()
        self.realistic_search = not str(search_style).lower().startswith("thorough")
        self.search_style = "realistic" if self.realistic_search else "thorough"
        self.path = path or SearchPath(
            self.rng,
            policy=self.policy,
            drift_radius=(5, 12) if self.realistic_search else (12, 22),
            pause_range=(0.25, 0.62) if self.realistic_search else (0.35, 0.9),
        )
        self.breaks = BreakScheduler(self.rng, self.policy)
        self.long_breaks = LongBreakScheduler(
            self.rng,
            break_after_range=break_after_range,
            break_for_range=break_for_range,
            on_schedule=break_schedule_callback,
        )
        self.world_hop_after_break = bool(world_hop_after_break)
        self.world_hop_every_minutes = max(0.0, float(world_hop_every_minutes))
        self.world_hops = WorldHopScheduler(self.world_hop_every_minutes)
        self._death_failsafe = death_failsafe
        self._mouse_position_cb = mouse_position
        self._mouse_activity_cb = mouse_activity
        self._hop_wait_logged = False
        self.log: Logger = logger or (lambda message: None)
        self.layout = layout
        self.stop_key = stop_key
        raw_monster = str(monster).strip().lower()
        if raw_monster in {"any", ANY_MONSTER, "any monster", "any npc"}:
            self.monster = "any"
            self.monster_display = ANY_MONSTER
            self.target_label = ATTACK_LABEL
            self.hover_label = ATTACK_LABEL
        else:
            self.monster = raw_monster
            self.monster_display = raw_monster
            self.target_label = raw_monster
            available = set(self.verifier.labels())
            if raw_monster in available:
                self.hover_label = raw_monster
            elif ATTACK_LABEL in available:
                # Typed names without a dedicated tooltip template are
                # filtered by name in the Target Lens feed and verified with
                # the generic white "Attack" tooltip word.
                self.hover_label = ATTACK_LABEL
            else:
                self.hover_label = raw_monster
        self.require_foreground = bool(require_foreground)
        self.use_minimap = bool(use_minimap)
        self.feed = target_feed if target_feed is not None else TargetFeed()
        # Logical-canvas mapping for RuneLite's Stretched Mode: mouse input is
        # scaled from plugin/feed canvas pixels to the actual stretched AWT
        # canvas, and captured client frames are normalised back to the
        # logical canvas grid for vision / tooltip verification / HUD zones.
        self._transform, self.capture, self.mouse = wrap_for_canvas(
            self.hwnd,
            capture=capture,
            mouse=mouse,
            feed=self.feed,
            scanner=scanner,
        )
        # Live bots run in logical Target Lens canvas coordinates: captured
        # frames are normalised and the wrapped mouse scales logical screen
        # coordinates onto the actual (possibly stretched) canvas.  Unit tests
        # that construct GoblinBot via object.__new__ keep the physical
        # feed_canvas_mapping path.
        self._viewport_logical = bool(capture is not None and mouse is not None)
        self.use_plugin_feed = bool(use_plugin_feed)
        self.rotate_camera_start = bool(rotate_camera_start)
        self.occasional_camera_rotation = bool(occasional_camera_rotation)
        self._startup_camera_done = not self.rotate_camera_start
        self._startup_pitch_target: int | None = None
        self._camera_rotation_next_at = 0.0
        self._feed_active = False
        self._feed_motion: dict[int, tuple[tuple[int, int], float]] = {}
        self._target_lock_index: int | None = None
        self._target_lock_fails = 0
        self.minimap_near_radius = float(minimap_near_radius)
        self.minimap_front_deg = float(minimap_front_deg)
        self.minimap_item_radius = float(minimap_item_radius)
        self._minimap_scale = float(minimap_scale)
        self._minimap_scale_y = float(minimap_scale)
        self._last_scale_log = 0.0
        self._empty_looks = 0
        self._patrol_step = 0
        self._last_steer_log = 0.0
        self._loot_gate_logged = 0
        self._gate_cooldowns: dict[tuple[int, int, int, int], float] = {}
        self.stop_event = stop_event
        self._last_combat_at = 0.0
        self._break_wait_logged = False
        self.pickup_loot = bool(pickup_loot)
        self.loot_mode = str(loot_mode)
        self.loot_items: tuple[str, ...] = parse_loot_items(loot_items)
        self._loot_keys = frozenset(
            normalize_item_name(name) for name in self.loot_items
        )
        self.wait_for_loot = bool(wait_for_loot)
        try:
            self.loot_wait_seconds = max(0.0, float(loot_wait_seconds))
        except (TypeError, ValueError):
            self.loot_wait_seconds = 5.0
        try:
            self.bank_after_kills = max(0, int(bank_after_kills))
        except (TypeError, ValueError):
            self.bank_after_kills = 0
        self._kills_since_bank = 0
        self._bank_disabled = False
        self._bank_retry_at = 0.0
        self._bank_return_home: tuple[float, float] | None = None
        self._last_selection_clear = 0.0
        self.kill_radius = max(0.0, float(kill_radius))
        self._start_world: tuple[int, int, int] | None = None
        self.chat_watcher = chat_watcher or ChatWatcher()
        self.stats = BotStats()
        self.template_min_score = 0.80
        self.use_templates = False
        self._stop_at = 0.0
        self._last_focus_log = 0.0
        self._last_window_rect: tuple[int, int, int, int] | None = None
        self._unreachable: list[tuple[float, float, float]] = []
        self._rejected: list[tuple[float, float, float]] = []
        self._loot_logged_missing = False
        db_path = loot_db_path or DEFAULT_LOOT_DB
        self._loot_db_path = Path(db_path)
        if self.pickup_loot and self.loot_items:
            available = set(self.verifier.labels())
            pickable = []
            missing = []
            for name in self.loot_items:
                word = normalize_item_name(name)
                entry = LootItem(item=name, hover_word=word)
                if word in available:
                    pickable.append(entry)
                else:
                    missing.append(entry)
        elif self.pickup_loot:
            pickable, missing = select_loot(
                self.monster, self.loot_mode, self.verifier.labels(), db_path
            )
        else:
            pickable, missing = [], []
        self._loot_pickable: list[LootItem] = pickable
        self._loot_missing: list[LootItem] = missing
        self._loot_words: dict[str, LootItem] = {
            item.hover_word: item for item in pickable
        }

    # ------------------------------------------------------------------ helpers
    def _verify_labels(self) -> tuple[str, ...]:
        """Tooltip hover-word label(s) used to confirm a target."""
        return (getattr(self, "hover_label", self.target_label),)

    def _stopping(self) -> bool:
        if self.stop_event is not None and self.stop_event.is_set():
            return True
        if self._stop_at and time.monotonic() >= self._stop_at:
            return True
        return bool(win32.is_key_down(self.stop_key))

    def _sleep(self, seconds: float) -> bool:
        """Sleep unless stopping; returns False when interrupted by stop.

        Normal combat waits/scans/pauses count toward active time; only
        explicit breaks and human pauses wrap the sleep in a timer pause via
        :meth:`_antiban_sleep`.
        """
        deadline = time.monotonic() + max(0.0, float(seconds))
        while time.monotonic() < deadline:
            if self._stopping():
                return False
            time.sleep(min(0.04, max(0.0, deadline - time.monotonic())))
        return not self._stopping()

    def _antiban_sleep(self, seconds: float) -> bool:
        """Sleep counted as antiban time (idle break / long human pause)."""
        timer = getattr(self, "timer", None)
        if timer is not None:
            timer.begin_pause()
        try:
            return self._sleep(seconds)
        finally:
            if timer is not None:
                timer.end_pause()

    def _long_break_blocked(
        self, snapshot: FeedSnapshot | None, now: float | None = None
    ) -> bool:
        """True while a scheduled long break must wait for combat/logout delay."""
        current = time.monotonic() if now is None else float(now)
        if (
            snapshot is not None
            and snapshot.logged_in
            and self._feed_combat_target(snapshot) is not None
        ):
            return True
        last_combat = float(getattr(self, "_last_combat_at", 0.0))
        return last_combat > 0.0 and current - last_combat < LOGOUT_COMBAT_DELAY_S

    def _take_long_break(self, seconds: float) -> bool:
        """Log out for a scheduled long break, then log back in to resume."""
        from opencvbot.login import logout_login_break

        timer = getattr(self, "timer", None)
        if timer is not None:
            timer.begin_pause()
            timer.begin_break(seconds)
        try:
            return logout_login_break(
                self.hwnd,
                seconds,
                sleep=self._sleep,
                background=not self.require_foreground,
                mouse=getattr(self, "mouse", None),
                feed=self.feed,
                rng=self.rng,
                policy=self.policy,
                stop_event=self.stop_event,
                stop_fn=self._stopping,
                guard=lambda: not self._stopping(),
                log=self.log,
                on_move=getattr(self, "_mouse_position_cb", None),
                on_move_complete=getattr(self, "_mouse_activity_cb", None),
            )
        finally:
            if timer is not None:
                timer.end_break()
                timer.end_pause()

    def _check_death(self, snapshot: FeedSnapshot | None) -> bool:
        """Run the shared one-shot death failsafe if configured."""
        failsafe = getattr(self, "_death_failsafe", None)
        return bool(failsafe is not None and failsafe.check(snapshot))

    def _take_world_hop(self) -> int | None:
        """Hop to a different safe world through the logout panel switcher."""
        from opencvbot.login import world_hop_window

        timer = getattr(self, "timer", None)
        if timer is not None:
            timer.begin_pause()
        try:
            return world_hop_window(
                self.hwnd,
                log=self.log,
                background=not self.require_foreground,
                feed=self.feed,
                rng=self.rng,
                policy=self.policy,
                stop_event=self.stop_event,
                stop_fn=self._stopping,
                guard=lambda: not self._stopping(),
                on_move=getattr(self, "_mouse_position_cb", None),
                on_move_complete=getattr(self, "_mouse_activity_cb", None),
            )
        except Exception as exc:  # noqa: BLE001 - hop failure must not crash
            self.log(f"world hop failed: {exc}")
            return None
        finally:
            if timer is not None:
                timer.end_pause()

    def _focus_ok(self) -> bool:
        if win32.is_minimized(self.hwnd):
            now = time.monotonic()
            if now - self._last_focus_log > 4.0:
                self.log(
                    "RuneLite window is minimized - restore it so the bot can "
                    "capture the game and verify tooltips (background mode "
                    "still needs the game visible)"
                )
                self._last_focus_log = now
            return False
        if not self.require_foreground:
            # Background input posts mouse messages to the canvas; if the real
            # cursor is over the game window the client mixes real mouse moves
            # with the posted ones (middle-drag camera control goes wild), so
            # pause until the cursor leaves the window.
            if win32.is_cursor_in_window(self.hwnd):
                now = time.monotonic()
                if now - self._last_focus_log > 4.0:
                    self.log(
                        "real cursor is over the RuneLite window - background bot "
                        "paused; move the cursor off the game window to resume"
                    )
                    self._last_focus_log = now
                return False
            return True
        if win32.is_foreground(self.hwnd):
            return True
        # If our own UI (same process) is in front, stay paused instead of
        # stealing focus back, so the Stop button stays reachable.
        foreground = win32.foreground_window()
        if foreground and win32.get_window_pid(foreground) == os.getpid():
            now = time.monotonic()
            if now - self._last_focus_log > 5.0:
                self.log(
                    "waiting for RuneLite focus (own panel is in front) - "
                    "click RuneLite, minimise the panel, or press F12 to stop"
                )
                self._last_focus_log = now
            return False
        now = time.monotonic()
        if now - self._last_focus_log > 3.0:
            self.log("game window is not in the foreground - trying to refocus")
            self._last_focus_log = now
        return bool(win32.focus_window(self.hwnd) and win32.is_foreground(self.hwnd))

    def _refresh_offset(self) -> tuple[int, int, int, int] | None:
        rect = win32.get_client_rect(self.hwnd)
        if rect is None:
            return None
        transform = getattr(self, "_transform", None)
        logical_rect = getattr(transform, "logical_client_rect", None)
        if callable(logical_rect):
            rect = logical_rect(rect)
        self.scanner.set_offset((rect[0], rect[1]))
        return rect

    def _canvas_rect(self, width: int, height: int) -> tuple[int, int, int, int]:
        """Game-canvas ``(x, y, width, height)`` inside a captured frame.

        In logical mode (live bot with the viewport wrapper) a normalised
        frame contains the logical canvas at the plugin canvas origin; in
        physical mode the live AWT canvas child rect is used.
        """
        if getattr(self, "_viewport_logical", False):
            snapshot = None
            try:
                snapshot = self.feed.read() if getattr(self, "feed", None) else None
            except Exception:  # noqa: BLE001 - optional telemetry
                snapshot = None
            if (
                snapshot is not None
                and getattr(snapshot, "canvas_screen", None) is not None
                and int(getattr(snapshot, "canvas_w", 0) or 0) > 0
                and int(getattr(snapshot, "canvas_h", 0) or 0) > 0
            ):
                rect = self._refresh_offset()
                if rect is not None:
                    return (
                        int(snapshot.canvas_screen[0]) - int(rect[0]),
                        int(snapshot.canvas_screen[1]) - int(rect[1]),
                        int(snapshot.canvas_w),
                        int(snapshot.canvas_h),
                    )
            return 0, 0, max(0, int(width)), max(0, int(height))
        return frame_canvas_rect(getattr(self, "hwnd", None), width, height)

    def _layout_exclusions(self, *args: Any) -> list[tuple[int, int, int, int]]:
        """HUD exclusion rectangles in captured client-frame coordinates.

        Accepts either ``(width, height)`` or
        ``(snapshot, left, top, width, height)``.
        """
        snapshot: FeedSnapshot | None = None
        left = top = 0
        if len(args) == 5:
            snapshot, left, top, width, height = args
        else:
            width, height = args[0], args[1]
            if getattr(self, "feed", None) is not None:
                try:
                    snapshot = self.feed.read()
                except Exception:  # noqa: BLE001 - optional telemetry
                    snapshot = None
            if getattr(self, "hwnd", None) is not None:
                rect = self._refresh_offset()
                if rect is not None:
                    left, top = int(rect[0]), int(rect[1])
        width, height = int(width), int(height)
        if getattr(self, "_viewport_logical", False):
            canvas_offset: tuple[int, int] | None = None
            canvas_size: tuple[int, int] | None = None
            if (
                snapshot is not None
                and snapshot.canvas_screen is not None
                and int(getattr(snapshot, "canvas_w", 0) or 0) > 0
                and int(getattr(snapshot, "canvas_h", 0) or 0) > 0
            ):
                canvas_offset = (
                    int(snapshot.canvas_screen[0]) - int(left),
                    int(snapshot.canvas_screen[1]) - int(top),
                )
                canvas_size = (int(snapshot.canvas_w), int(snapshot.canvas_h))
            return exclusions_in_frame(
                width,
                height,
                self._effective_layout(snapshot),
                canvas_offset=canvas_offset,
                canvas_size=canvas_size,
            )
        layout_name = (
            self._effective_layout(snapshot) if snapshot is not None else self.layout
        )
        return list(
            frame_exclusions(
                getattr(self, "hwnd", None),
                width,
                height,
                layout_name,
            )
        )

    def _canvas_view(
        self, frame: np.ndarray, width: int, height: int
    ) -> tuple[np.ndarray, int, int, int, int]:
        """Crop a captured frame to the game canvas and return offset/size."""
        x, y, cw, ch = self._canvas_rect(width, height)
        if getattr(self, "_viewport_logical", False):
            # Frames are already normalised to the logical canvas placement.
            return frame, x, y, cw, ch
        if x == 0 and y == 0 and cw == frame.shape[1] and ch == frame.shape[0]:
            return frame, x, y, cw, ch
        return frame[y : y + ch, x : x + cw], x, y, cw, ch

    def _clear_selected_item(self) -> bool:
        """Cancel an active inventory-item 'Use' selection with Escape.

        If a cowhide (or any item) is selected, hovering a monster shows
        ``Use <item> -> <monster>`` instead of the Attack tooltip, so hover
        verification rejects every valid target.  Clearing the selection lets
        normal attacks resume.
        """
        if not self._focus_ok() or self._stopping():
            return False
        if self.require_foreground:
            try:
                wininput.press_key(
                    wininput.VK_ESCAPE, hold=self.rng.uniform(0.05, 0.09)
                )
                return True
            except Exception:  # noqa: BLE001 - input failure must not crash worker
                return False
        # Background mode: try a posted Escape (works if the client accepts
        # posted key events; ignored harmlessly when unfocused).
        canvas = win32.find_game_canvas(self.hwnd)
        if canvas is None:
            return False
        try:
            _u = ctypes.windll.user32
            _u.PostMessageW(canvas[0], 0x0100, wininput.VK_ESCAPE, 0)
            _u.PostMessageW(canvas[0], 0x0101, wininput.VK_ESCAPE, 0)
            return True
        except Exception:  # noqa: BLE001 - best effort
            return False

    # ------------------------------------------------------------------- actions
    def _send_camera_turn(self, direction: int, hold: float) -> bool:
        """Turn the camera: arrow key in cursor mode, middle-drag in background.

        Cursor mode uses the real LEFT/RIGHT arrow keys (requires foreground);
        background mode posts a middle-button drag to the game canvas, which
        rotates the camera without stealing focus (posted key messages are
        ignored by the unfocused client).  Never drags while the real cursor
        is over the game window (the two input streams would fight).
        """
        if direction == 0 or hold <= 0.0:
            return False
        if not self._focus_ok():
            return False
        if self.require_foreground:
            key = wininput.VK_RIGHT if direction > 0 else wininput.VK_LEFT
            # Eased arrow-key turn: short start, longer middle, short end,
            # instead of one flat-speed hold.
            for index, share in enumerate((0.15, 0.35, 0.35, 0.15)):
                if index:
                    time.sleep(self.rng.uniform(0.015, 0.035))
                    if not self._focus_ok():
                        return True  # partial turn already sent
                wininput.press_key(key, hold=max(0.03, hold * share))
            return True
        rotate = getattr(self.mouse, "rotate_camera", None)
        if rotate is None:
            return False
        degrees = max(6.0, min(75.0, hold * CAMERA_DEG_PER_SECOND))
        return bool(rotate(direction, degrees))

    def _send_camera_tilt(self, pixels: float) -> bool:
        """Tilt the camera: real middle-drag or posted drag.

        Positive ``pixels`` drags downward and raises the camera pitch
        (toward top-down); negative drags upward and lowers the pitch (toward
        the horizon/third-person view).  Cursor mode uses a real middle-button
        drag inside the viewport, background mode posts the same drag to the
        canvas.  Never runs while paused.
        """
        if pixels == 0.0 or not self._focus_ok():
            return False
        if self.require_foreground:
            drag = getattr(self.mouse, "middle_drag", None)
            if drag is None:
                return False
            rect = self._refresh_offset()
            if rect is None:
                return False
            left, top, width, height = rect
            x_frac, y_frac = tilt_start_fraction(self.rng, pixels)
            start_x = left + int(width * x_frac)
            start_y = top + int(height * y_frac)
            return bool(drag(start_x, start_y, 0, round(pixels)))
        tilt = getattr(self.mouse, "tilt_camera", None)
        if tilt is None:
            return False
        direction = 1 if pixels > 0 else -1
        return bool(tilt(direction, abs(pixels)))

    def _current_camera_pitch(self) -> int | None:
        """Raw camera pitch from the live Target Lens feed, or None."""
        feed = getattr(self, "feed", None)
        if feed is None:
            return None
        try:
            snapshot = feed.read()
        except Exception:  # noqa: BLE001 - optional telemetry
            return None
        if snapshot is None or not snapshot.logged_in:
            return None
        return snapshot.camera_pitch

    def _current_camera_yaw(self) -> int | None:
        """Raw 14-bit camera yaw from the live Target Lens feed, or None."""
        feed = getattr(self, "feed", None)
        if feed is None:
            return None
        try:
            snapshot = feed.read()
        except Exception:  # noqa: BLE001 - optional telemetry
            return None
        if snapshot is None or not snapshot.logged_in:
            return None
        return snapshot.camera_yaw

    def _rotate_camera_at_start(self) -> bool:
        """Set the camera to a ~45 degree player view at startup.

        OSRS pitch 2048 JAU14 is ~45 deg above horizontal looking at the
        player (1024 is flat first-person-ish, 4096 is straight top-down).
        With Target Lens camera telemetry this is a closed-loop middle-drag in
        either direction until the pitch is within tolerance; without telemetry
        it only drags in the raising direction (never clamps to the flat end).
        No horizontal turn is made.
        """
        if self._startup_camera_done or not self.rotate_camera_start:
            return False
        target_pitch, offset_deg = startup_pitch_target(self.rng)
        current = self._current_camera_pitch()
        drags = 0
        final_pitch: int | None = current
        kept_existing = False
        if current is not None:
            if abs(target_pitch - current) <= STARTUP_PITCH_TOLERANCE:
                kept_existing = True
            else:
                if not self._sleep(self.rng.uniform(*STARTUP_PRE_PAUSE)):
                    return False
                units_per_px = CAMERA_PITCH_UNITS_PER_DRAG_PX
                stalled = 0
                for attempt in range(STARTUP_MAX_DRAGS):
                    error = target_pitch - current
                    if abs(error) <= STARTUP_PITCH_TOLERANCE:
                        break
                    signed = startup_tilt_pixels(error, units_per_px, self.rng, attempt)
                    if not self._send_camera_tilt(signed):
                        if drags == 0:
                            return False
                        break
                    drags += 1
                    if not self._sleep(startup_settle_pause(self.rng)):
                        return False
                    updated = self._current_camera_pitch()
                    if updated is None:
                        break
                    delta = updated - current
                    if abs(delta) < STARTUP_STALL_UNITS:
                        stalled += 1
                        if stalled >= 2:
                            current = updated
                            break
                    else:
                        stalled = 0
                        observed = abs(delta) / max(1.0, abs(signed))
                        if 4.0 <= observed <= 40.0:
                            units_per_px = 0.55 * units_per_px + 0.45 * observed
                    current = updated
                final_pitch = current
        else:
            # No feed camera telemetry: only raise toward the angled view,
            # never clamp down to the flat first-person end.
            fallback_pixels = max(
                STARTUP_DRAG_MIN_PX,
                min(
                    STARTUP_DRAG_MAX_PX,
                    (target_pitch - THIRD_PERSON_CAMERA_PITCH)
                    / CAMERA_PITCH_UNITS_PER_DRAG_PX,
                ),
            )
            if not self._send_camera_tilt(fallback_pixels):
                return False
            drags += 1
            if not self._sleep(self.rng.uniform(*STARTUP_SETTLE_PAUSE)):
                return False
        self._startup_camera_done = True
        self._startup_pitch_target = target_pitch
        self._camera_rotation_next_at = time.monotonic() + self.rng.uniform(
            *OCCASIONAL_CAMERA_INTERVAL
        )
        self.stats.steers += 1
        how = "real middle-drag" if self.require_foreground else "posted middle-drag"
        offset_text = f"{offset_deg:+.1f} deg"
        if kept_existing and final_pitch is not None:
            self.log(
                f"startup: camera pitch {final_pitch} already ~45 deg "
                f"(target {target_pitch}, {offset_text} offset) - keeping it"
            )
        elif final_pitch is not None:
            self.log(
                f"startup: setting ~45 deg camera pitch {final_pitch} "
                f"(target {target_pitch}, {offset_text} offset, {how}, "
                f"{drags} drag(s))"
            )
        else:
            self.log(
                f"startup: setting ~45 deg camera ~{target_pitch} "
                f"({offset_text} offset, {how}, {drags} drag(s))"
            )
        return True

    def _rotate_camera_with_arrow_keys(
        self, angle_deg: float, direction: int
    ) -> tuple[bool, int | None, int | None]:
        """Rotate the camera yaw left/right smoothly using keyboard arrows.

        Holds LEFT or RIGHT down continuously for the calculated duration
        (~100 deg/s) instead of tapping it in chunks, so the camera rotates
        smoothly without jitter.  In background mode the game window is
        focused only for the key hold and the previous foreground window is
        restored afterwards.  Returns ``(sent, yaw_before, yaw_after)``.
        """
        if angle_deg <= 0.0 or direction == 0:
            return False, None, None
        if not self._focus_ok() or self._stopping():
            return False, None, None
        key = wininput.VK_RIGHT if direction > 0 else wininput.VK_LEFT
        hwnd = getattr(self, "hwnd", None)
        previous_fg = win32.foreground_window()
        restore_fg = (
            int(previous_fg)
            if hwnd and previous_fg and int(previous_fg) != int(hwnd)
            else 0
        )
        sent_any = False
        key_is_down = False
        start_yaw: int | None = None
        try:
            if hwnd and not win32.is_foreground(int(hwnd)):
                if not win32.focus_window(int(hwnd)):
                    return False, start_yaw, start_yaw
                if not self._sleep(self.rng.uniform(0.05, 0.09)):
                    return False, start_yaw, start_yaw
                if not win32.is_foreground(int(hwnd)):
                    return False, start_yaw, start_yaw
            start_yaw = self._current_camera_yaw()
            hold = max(0.05, min(6.0, float(angle_deg) / CAMERA_DEG_PER_SECOND))
            wininput.key_down(key)
            key_is_down = True
            sent_any = True
            deadline = time.monotonic() + hold
            while time.monotonic() < deadline:
                if self._stopping():
                    break
                if hwnd and not win32.is_foreground(int(hwnd)):
                    break
                time.sleep(min(0.02, max(0.0, deadline - time.monotonic())))
            end_yaw = self._current_camera_yaw()
            return sent_any, start_yaw, end_yaw
        except Exception:  # noqa: BLE001 - input failure must not crash worker
            return sent_any, start_yaw, self._current_camera_yaw()
        finally:
            if key_is_down:
                try:
                    wininput.key_up(key)
                except Exception as exc:  # noqa: BLE001 - release key best effort
                    self.log(f"camera: arrow key release failed ({exc})")
            if restore_fg and hwnd and win32.foreground_window() == int(hwnd):
                try:
                    win32.focus_window(restore_fg)
                except Exception:  # noqa: BLE001 - focus restore is best effort
                    self.log("camera: could not restore previous foreground window")

    def _rotate_camera_towards(self, world_x: float, world_y: float) -> bool:
        """Turn the camera (keyboard arrows) to face a world tile.

        Used by web walking when a target gate/door is nearby but off-screen
        under the current camera yaw, so its click point is not exported yet.
        """
        feed = getattr(self, "feed", None)
        if feed is None:
            return False
        try:
            snapshot = feed.read()
        except Exception:  # noqa: BLE001 - optional telemetry
            return False
        if snapshot is None or not snapshot.logged_in or snapshot.player is None:
            return False
        if snapshot.camera_yaw is None:
            return False
        dx = float(world_x) - float(snapshot.player.world_x)
        dy = float(world_y) - float(snapshot.player.world_y)
        vx, vy = world_to_minimap_delta(dx, dy, snapshot.camera_yaw)
        bearing = math.degrees(math.atan2(vx, -vy))
        if abs(bearing) < 4.0:
            return True
        direction = 1 if bearing > 0 else -1
        angle = min(OCCASIONAL_CAMERA_MAX_ROTATION_DEG, abs(bearing))
        sent, _before, _after = self._rotate_camera_with_arrow_keys(angle, direction)
        if sent:
            side = "right" if direction > 0 else "left"
            self.log(
                f"webwalk: rotated camera {side} {angle:.0f} deg via {side} arrow "
                f"key to face gate/door at ({world_x:.0f},{world_y:.0f})"
            )
        return sent

    def _maybe_occasional_camera_rotation(self) -> bool:
        """Occasionally rotate the camera left/right with LEFT/RIGHT keys.

        Picks a random direction and a random angle up to 180 degrees, presses
        that arrow key in human-like chunks (no up/down pitch tilt), then
        waits a human-like random interval (~1-2.5 minutes).  Disabled unless
        the Antiban option is checked and the startup camera pass is done.
        """
        if not getattr(self, "occasional_camera_rotation", False):
            return False
        if not getattr(self, "_startup_camera_done", False):
            return False
        now = time.monotonic()
        if now < getattr(self, "_camera_rotation_next_at", 0.0):
            return False
        if not self._focus_ok():
            return False
        direction = 1 if self.rng.choice((True, False)) else -1
        angle_deg = self.rng.uniform(1.0, OCCASIONAL_CAMERA_MAX_ROTATION_DEG)
        sent, before_yaw, after_yaw = self._rotate_camera_with_arrow_keys(
            angle_deg, direction
        )
        if not sent:
            self._camera_rotation_next_at = time.monotonic() + 12.0
            return False
        self.stats.steers += 1
        self._camera_rotation_next_at = time.monotonic() + self.rng.uniform(
            *OCCASIONAL_CAMERA_INTERVAL
        )
        side = "right" if direction > 0 else "left"
        yaw_text = ""
        if before_yaw is not None and after_yaw is not None:
            yaw_text = f" (yaw {before_yaw} -> {after_yaw})"
        elif before_yaw is not None:
            yaw_text = f" (yaw {before_yaw})"
        self.log(
            f"camera: occasional rotation {side} {angle_deg:.1f} deg via "
            f"{side} arrow key{yaw_text}"
        )
        return True

    def _steer_camera(self, dot: MinimapDot) -> bool:
        """Turn toward a minimap NPC dot; True when a turn was sent."""
        direction, hold = steering_hold(dot.bearing_deg)
        if direction == 0 or hold <= 0.0:
            return False
        hold *= self.rng.uniform(0.85, 1.15)
        if not self._send_camera_turn(direction, hold):
            return False
        self.stats.steers += 1
        now = time.monotonic()
        if now - self._last_steer_log > 6.0:
            side = "right" if direction > 0 else "left"
            how = "arrow keys" if self.require_foreground else "middle-drag"
            self.log(
                f"minimap: NPC dot {dot.distance:.0f}px at bearing "
                f"{dot.bearing_deg:+.0f} deg - turning camera {side} "
                f"({hold:.2f}s {how})"
            )
            self._last_steer_log = now
        return True

    def _patrol_camera(self) -> bool:
        """Rotate the camera gently to look around when nothing is in view."""
        self._patrol_step += 1
        base = self.path.direction or 1
        direction = (
            base if ((self._patrol_step - 1) // PATROL_SWEEP_STEPS) % 2 == 0 else -base
        )
        hold = self.rng.uniform(0.22, 0.36)
        if not self._send_camera_turn(direction, hold):
            return False
        self.stats.steers += 1
        now = time.monotonic()
        if now - self._last_steer_log > 4.0:
            side = "right" if direction > 0 else "left"
            how = "arrow keys" if self.require_foreground else "middle-drag"
            self.log(
                f"no verified target after {self._empty_looks} looks - turning "
                f"camera {side} gently ({hold:.2f}s {how}) to look for monsters"
            )
            self._last_steer_log = now
        return True

    def _learn_minimap_scale(
        self,
        dots: list[MinimapDot],
        target: VerifiedTarget,
        width: int,
        height: int,
        anchor: tuple[float, float] | None = None,
    ) -> None:
        """Refine minimap -> viewport projection from a verified target hit."""
        if not dots:
            return
        ax, ay = anchor if anchor is not None else player_anchor(None, width, height)
        estimate = estimate_projection_scales(
            dots,
            target.x,
            target.y,
            ax,
            ay,
            scale_x=self._minimap_scale,
            scale_y=self._minimap_scale_y,
        )
        if estimate is None:
            return
        # Smooth updates, but jump quickly when the measured scale differs a
        # lot from the current one (e.g. camera zoom changed or first hit).
        new_x, new_y = estimate
        for current, new, axis in (
            (self._minimap_scale, new_x, "x"),
            (self._minimap_scale_y, new_y, "y"),
        ):
            alpha = 0.45 if abs(new / current - 1.0) > 0.12 else 0.15
            updated = min(48.0, max(5.0, (1.0 - alpha) * current + alpha * new))
            if axis == "x":
                self._minimap_scale = updated
            else:
                self._minimap_scale_y = updated
        now = time.monotonic()
        if now - self._last_scale_log > 8.0 and (
            abs(new_x / self._minimap_scale - 1.0) > 0.25
            or abs(new_y / self._minimap_scale_y - 1.0) > 0.25
        ):
            self._last_scale_log = now
            self.log(
                f"minimap projection scale now {self._minimap_scale:.1f} x "
                f"{self._minimap_scale_y:.1f} px/minimap px"
            )

    def _search_behavior(
        self,
        idle_scans: int,
        failed_probes: int = 0,
        nearest_npc: MinimapDot | None = None,
        minimap_active: bool = False,
    ) -> None:
        now = time.monotonic()
        if self.breaks.due(now):
            length = self.breaks.take(now)
            self.stats.breaks += 1
            self.log(f"taking a short idle break ({length:.0f}s)")
            rect = self._refresh_offset()
            if rect is not None and self._focus_ok():
                left, top, width, height = rect
                self.mouse.hover(
                    left + int(width * self.rng.uniform(0.45, 0.6)),
                    top + int(height * self.rng.uniform(0.25, 0.35)),
                    speed=0.8,
                )
            self._antiban_sleep(length)
            return
        step = self.path.plan(idle_scans)
        pause = step.pause
        if self.realistic_search and failed_probes > 0:
            # After missed hover checks, watch the field briefly instead of
            # immediately darting to the next candidate.
            pause += self.rng.uniform(0.15, 0.35)
        if not self._sleep(pause):
            return
        if minimap_active:
            if (
                self.realistic_search
                and nearest_npc is not None
                and not nearest_npc.is_front(self.minimap_front_deg)
                and self._steer_camera(nearest_npc)
            ):
                # Rotate toward the nearest NPC dot (arrow keys or middle-drag).
                return
            if (
                self.realistic_search
                and self._empty_looks >= PATROL_AFTER_LOOKS
                and self._patrol_camera()
            ):
                # Same empty view for several looks (e.g. only hidden or
                # non-attackable NPC dots nearby): look around instead of
                # hovering the same dead ground again.  The player itself is
                # never walked elsewhere.
                return
            # The dot is in front (watch the field; nothing to rotate) or no
            # NPC dot is nearby (just occasional tiny fidget / break).
            if nearest_npc is None and step.drift:
                self.mouse.drift(radius=step.drift_radius)
            if self._empty_looks >= 6 and self._empty_looks % 6 == 0:
                self.log(
                    f"still searching: {self._empty_looks} looks without an "
                    f"attackable monster in view (probes={self.stats.probes}); "
                    "rotating the camera and waiting for respawns"
                )
            return
        if step.rotate and self.require_foreground and self._focus_ok():
            key = wininput.VK_LEFT if step.rotate < 0 else wininput.VK_RIGHT
            wininput.press_key(key, hold=step.rotate_hold)
            self.log("no verified target - nudged camera to look for targets")
        elif step.drift:
            # Background mode cannot safely press camera keys: fidget instead.
            self.mouse.drift(radius=step.drift_radius)

    def _loot_missing_examples(self, limit: int = 6) -> list[str]:
        """Suggested hover words to capture, most common drops first."""
        examples: list[str] = []
        for item in self._loot_missing:
            word = item.hover_word
            if word and word not in examples:
                examples.append(word)
            if len(examples) >= limit:
                break
        return examples or ["coins", "bones"]

    def _note_rejected(self, candidate: Candidate) -> None:
        """Cache a spot whose hover tooltip did not match the monster."""
        expiry = time.monotonic() + self.rng.uniform(20.0, 40.0)
        self._rejected.append((float(candidate.x), float(candidate.y), expiry))

    def _remember_start(self, snapshot: FeedSnapshot | None = None) -> None:
        """Anchor the kill radius at the player's position when the bot starts."""
        if getattr(self, "_start_world", None) is not None:
            return
        player = snapshot.player if snapshot is not None else None
        if player is None:
            feed = getattr(self, "feed", None)
            if feed is not None:
                try:
                    fresh = feed.read()
                except Exception:  # noqa: BLE001 - optional feed
                    fresh = None
                if fresh is not None and fresh.logged_in:
                    player = fresh.player
        if player is not None and (player.world_x != 0 or player.world_y != 0):
            self._start_world = (player.world_x, player.world_y, player.plane)

    def _record_progress(self, note: str, **fields: Any) -> None:
        """Report meaningful forward progress without affecting gameplay."""
        callback = getattr(self, "_progress_callback", None)
        if callback is None:
            return
        try:
            callback(note, dict(fields))
        except Exception:  # noqa: BLE001 - telemetry hooks must not affect bots
            return

    def _record_kill(self) -> None:
        """Count a confirmed kill and advance the bank trip counter."""
        self.stats.kills += 1
        self._kills_since_bank = getattr(self, "_kills_since_bank", 0) + 1
        self._record_progress(
            "kill",
            kills=self.stats.kills,
            attacks=self.stats.attacks,
        )

    def _inventory_full(self, snapshot: FeedSnapshot | None = None) -> bool:
        if snapshot is None:
            feed = getattr(self, "feed", None)
            if feed is None:
                return False
            try:
                snapshot = feed.read()
            except Exception:  # noqa: BLE001 - optional telemetry
                return False
        inventory = (
            getattr(snapshot, "inventory", None) if snapshot is not None else None
        )
        return bool(inventory is not None and getattr(inventory, "full", False))

    def _bank_due(self, snapshot: FeedSnapshot | None = None) -> bool:
        if getattr(self, "_bank_disabled", False):
            return False
        threshold = int(getattr(self, "bank_after_kills", 0))
        if threshold <= 0:
            return False
        if getattr(self, "_kills_since_bank", 0) >= threshold:
            return True
        return self._inventory_full(snapshot)

    def _choose_bank(
        self, snapshot: FeedSnapshot | None
    ) -> tuple[AutoBank, float] | None:
        """Pick the supported bank with the shortest web-graph route."""
        player = getattr(snapshot, "player", None) if snapshot is not None else None
        if player is None or not getattr(snapshot, "logged_in", False):
            return None
        start = (float(player.world_x), float(player.world_y))
        reach = getattr(snapshot, "reach", None)
        tile_reachable = getattr(reach, "tile_reachable", None)
        return nearest_bank(start, tile_reachable=tile_reachable, snapshot=snapshot)

    def _note_window_geometry(self, rect: tuple[int, int, int, int]) -> bool:
        """Detect a mid-run window move/resize and reset frame-keyed state.

        Background posted-message input clamps to the canvas rectangle and
        screen-side target caches store frame pixel coordinates, so a moved or
        resized client must refresh the mouse geometry and drop stale cached
        spots instead of silently failing hover verification.
        """
        previous = getattr(self, "_last_window_rect", None)
        if previous is None:
            self._last_window_rect = tuple(rect)
            return False
        if tuple(rect) == tuple(previous):
            return False
        self._last_window_rect = tuple(rect)
        refresh = getattr(self.mouse, "refresh_geometry", None)
        if callable(refresh):
            try:
                refresh()
            except Exception:  # noqa: BLE001, S110 - best-effort refresh
                pass
        self._unreachable = []
        self._rejected = []
        self.log(
            f"window geometry changed to {rect[2]}x{rect[3]} at "
            f"({rect[0]},{rect[1]}) - input geometry refreshed and "
            "target cache reset"
        )
        return True

    def _bank_layout_supported(self, snapshot: FeedSnapshot | None = None) -> bool:
        """Auto-banking layout check.

        Live bots use the logical viewport mapping and support both resizable
        and Fixed-classic/stretched canvases; object.__new__ unit bots without
        that mapping keep the resizable-only guard.
        """
        if getattr(self, "_viewport_logical", False):
            return True
        refresh = getattr(self, "_refresh_offset", None)
        if not callable(refresh) or getattr(self, "hwnd", None) is None:
            return True
        try:
            rect = refresh()
        except Exception:  # noqa: BLE001 - optional live geometry
            return True
        if rect is None:
            return True
        if snapshot is None:
            feed = getattr(self, "feed", None)
            if feed is not None:
                try:
                    snapshot = feed.read()
                except Exception:  # noqa: BLE001 - optional telemetry
                    snapshot = None
        layout_name = self._effective_layout(snapshot)
        if layout_name == "auto":
            configured = getattr(self, "layout", "auto")
            layout_name = resolve_layout(int(rect[2]), int(rect[3]), configured).name
            if str(configured).lower() == "auto" and int(rect[2]) < 1000:
                # Legacy no-feed fallback: narrow clients were classic fixed.
                layout_name = "fixed"
        if layout_name == "resizable":
            return True
        self._bank_disabled = True
        self.log(
            "banking: disabled - web walking requires the resizable layout, "
            f"got {layout_name!r} (use resizable RuneLite or set "
            "bank_after_kills = 0)"
        )
        return False

    def _walk_back_to_farming_spot(
        self, home_xy: tuple[float, float], snapshot: FeedSnapshot
    ) -> bool:
        """Web-walk from a bank back to the farming spot."""
        return bool(
            webwalk_to(
                home_xy,
                mouse=self.mouse,
                get_rect=self._refresh_offset,
                read_feed=self.feed.read,
                stop=self._stopping,
                sleep=self._sleep,
                log=self.log,
                focus_ok=self._focus_ok,
                layout=self._effective_layout(snapshot),
                timeout=210.0,
                tolerance=2.5,
                open_doors=True,
                rng=self.rng,
                rotate_towards=self._rotate_camera_towards,
            )
        )

    def _resume_walk_back_home(self, home_xy: tuple[float, float]) -> bool:
        """Retry returning to the farming spot after a failed post-bank walk."""
        snapshot = None
        feed = getattr(self, "feed", None)
        if feed is not None:
            try:
                snapshot = feed.read()
            except Exception:  # noqa: BLE001 - optional telemetry
                snapshot = None
        if (
            snapshot is None
            or not getattr(snapshot, "logged_in", False)
            or not self._focus_ok()
        ):
            self._bank_retry_at = time.monotonic() + 30.0
            return False
        self.log(
            "banking: resuming walk back to farming spot "
            f"({home_xy[0]:.0f},{home_xy[1]:.0f})"
        )
        if not self._walk_back_to_farming_spot(home_xy, snapshot):
            self._bank_retry_at = time.monotonic() + 30.0
            self.log("banking: failed to walk back to the farming spot - will retry")
            return False
        self._bank_return_home = None
        self._bank_retry_at = 0.0
        self.log("bank trip finished - back at the farming spot - resuming combat")
        return True

    def _try_bank(self) -> bool:
        """Bank after enough kills or when the inventory is full."""
        if getattr(self, "_bank_disabled", False):
            return False
        if time.monotonic() < getattr(self, "_bank_retry_at", 0.0):
            return False
        if not self._focus_ok():
            return False
        pending_home = getattr(self, "_bank_return_home", None)
        if pending_home is not None:
            return self._resume_walk_back_home(pending_home)
        snapshot = None
        feed = getattr(self, "feed", None)
        if feed is not None:
            try:
                snapshot = feed.read()
            except Exception:  # noqa: BLE001 - optional telemetry
                snapshot = None
        if not self._bank_due(snapshot):
            return False
        if not self._bank_layout_supported(snapshot):
            return False
        kills = getattr(self, "_kills_since_bank", 0)
        target = int(getattr(self, "bank_after_kills", 0))
        chosen = self._choose_bank(snapshot)
        if chosen is None:
            self.log(
                "banking: Target Lens feed unavailable - cannot pick a nearest bank yet"
            )
            self._bank_retry_at = time.monotonic() + 30.0
            return False
        bank, distance = chosen
        if target > 0 and kills >= target:
            reason = f"{kills}/{target} kills reached"
        else:
            inventory = getattr(snapshot, "inventory", None)
            used = int(getattr(inventory, "used", 0) or 0)
            slots = int(getattr(inventory, "slots", 0) or 0)
            reason = f"inventory full ({used}/{slots} slots)"
        self.log(
            f"banking: {reason} - nearest bank "
            f"{bank.name} ({distance:.0f} tiles), dynamic trip"
        )
        if self._try_auto_bank(bank):
            self._kills_since_bank = 0
            self._bank_retry_at = 0.0
            return True
        self._bank_retry_at = time.monotonic() + 30.0
        return False

    def _canvas_origin_in_frame(
        self,
        snapshot: FeedSnapshot | None,
        rect: tuple[int, int, int, int],
    ) -> tuple[int, int]:
        """Canvas top-left relative to the captured client frame."""
        if snapshot is not None and snapshot.canvas_screen is not None:
            return (
                int(snapshot.canvas_screen[0]) - int(rect[0]),
                int(snapshot.canvas_screen[1]) - int(rect[1]),
            )
        # Measured default on the resizable 1282x785 RuneLite client (custom
        # title/toolbar inset); only used if the plugin omitted canvas_screen.
        return 4, 27

    def _reaction_delay(self) -> float:
        """Human reaction pause (policy range, or a sensible default)."""
        policy = getattr(self, "policy", None)
        if policy is not None:
            return policy.reaction_delay(self.rng)
        return self.rng.uniform(0.12, 0.32)

    def _between_kill_pause(self) -> bool:
        """Pause between kills, occasionally adding a longer human pause."""
        delay = self.policy.between_kills(self.rng)
        if delay > self.policy.post_kill[1]:
            self.log(f"human pause: waiting {delay:.1f}s before the next fight")
            return self._antiban_sleep(delay)
        return self._sleep(delay)

    def _effective_layout(self, snapshot: FeedSnapshot | None) -> str:
        """Resolve ``auto`` layout using the client's actual resized flag."""
        requested = str(getattr(self, "layout", "auto") or "auto").lower()
        if requested != "auto":
            return requested
        if snapshot is not None:
            if getattr(snapshot, "is_resized", None) is not None:
                return "fixed" if snapshot.is_resized is False else "resizable"
            return (
                "fixed"
                if is_fixed_classic_canvas(
                    int(getattr(snapshot, "canvas_w", 0) or 0),
                    int(getattr(snapshot, "canvas_h", 0) or 0),
                )
                else "resizable"
            )
        return "auto"

    def _bank_box(
        self,
    ) -> tuple[tuple[int, int, int, int], tuple[int, int, int, int]] | None:
        """Capture a frame and locate ``(client_rect, bank_interior_box)``."""
        rect = self._refresh_offset()
        if rect is None:
            return None
        try:
            frame = self.capture.grab()
        except RuntimeError:
            return None
        box = find_bank_interior_box(frame)
        if box is None:
            return None
        return rect, box

    def _bank_ui_open(self) -> bool:
        """Capture a frame and detect the full-bank interface."""
        return self._bank_box() is not None

    def _auto_open_bank(self) -> bool:
        """Walk up to a reachable bank booth and click it until the UI opens."""
        for attempt in range(4):
            if self._stopping() or not self._focus_ok():
                return False
            # Object exports are cached ~250 ms and update while stationary;
            # let them settle before trusting a booth's screen point.
            if not self._sleep(
                self.rng.uniform(0.90, 1.15)
                if attempt == 0
                else self.rng.uniform(0.75, 0.95)
            ):
                return False
            snapshot = self.feed.read()
            if snapshot is None or not snapshot.logged_in:
                return False
            if self._bank_ui_open():
                # Human reaction time to the window appearing, plus a moment
                # for the opening animation / server bank data to load.
                if not self._sleep(
                    self._reaction_delay() + self.rng.uniform(0.22, 0.38)
                ):
                    return False
                if self._bank_ui_open():
                    return True
            booth = find_bank_booth(snapshot)
            if booth is None:
                self.log(
                    "banking: no reachable bank booth in the feed yet "
                    f"(attempt {attempt + 1}/4)"
                )
                continue
            if booth.screen_hit is None:
                continue
            sx, sy = int(booth.screen_hit[0]), int(booth.screen_hit[1])
            # Brief human notice/aim pause before clicking the booth.
            if not self._sleep(self._reaction_delay()):
                return False
            self.log(
                f"banking: opening {booth.name} at ({booth.world_x},{booth.world_y})"
            )
            if not self.mouse.click(sx, sy):
                continue
            deadline = time.monotonic() + 2.4
            while time.monotonic() < deadline and not self._stopping():
                if not self._sleep(self.rng.uniform(0.07, 0.13)):
                    return False
                if self._bank_ui_open():
                    # React like a player: short pause after seeing the bank
                    # interface, then let the animation/data settle.
                    if not self._sleep(
                        self._reaction_delay() + self.rng.uniform(0.22, 0.40)
                    ):
                        return False
                    if self._bank_ui_open():
                        return True
        return False

    def _auto_deposit_inventory(self) -> bool:
        """Deposit all inventory items via the bank's Deposit inventory button."""
        if not self._bank_ui_open():
            return False
        if not self._sleep(self.rng.uniform(0.24, 0.42)):
            return False
        used_last: int | None = None
        confirmed = False
        for attempt in range(2):
            info = self._bank_box()
            if info is None:
                return False
            rect, box = info
            button_x, button_y = bank_deposit_point(box)
            screen_x = int(rect[0]) + int(button_x)
            screen_y = int(rect[1]) + int(button_y)
            if not self.mouse.click(screen_x, screen_y):
                return False
            # Watch the inventory like a player: wait a human beat for the
            # deposit packet, polling briefly, then only retry if items remain.
            for _poll in range(10):
                if not self._sleep(self.rng.uniform(0.08, 0.16)):
                    return False
                fresh = self.feed.read()
                inventory = getattr(fresh, "inventory", None)
                if inventory is not None:
                    used_last = int(getattr(inventory, "used", 0) or 0)
                    if used_last == 0:
                        confirmed = True
                        break
            if confirmed:
                break
            # Human reaction pause before an idempotent second click in case
            # the first landed during the interface animation.
            if attempt == 0 and not self._sleep(self._reaction_delay()):
                return False
        if not confirmed and used_last is not None and used_last > 0:
            self.log(
                f"banking: inventory still has {used_last} item(s) after "
                "Deposit inventory"
            )
            return False
        self.log("banking: clicked Deposit inventory (deposited inventory)")
        return True

    def _auto_close_bank(self) -> bool:
        """Close the bank interface with its X button and verify it closed."""
        for attempt in range(3):
            info = self._bank_box()
            if info is None:
                return True
            if not self._sleep(self._reaction_delay()):
                return False
            info = self._bank_box()
            if info is None:
                return True
            rect, box = info
            button_x, button_y = bank_close_point(box)
            close_x = int(rect[0]) + int(button_x)
            close_y = int(rect[1]) + int(button_y)
            if not self.mouse.click(close_x, close_y):
                return False
            if not self._sleep(self._reaction_delay() + self.rng.uniform(0.18, 0.32)):
                return False
            if not self._bank_ui_open():
                return True
            if attempt == 1:
                self.log("banking: bank interface still open - retrying close")
        return not self._bank_ui_open()

    def _try_auto_bank(self, bank: AutoBank) -> bool:
        """Dynamic bank trip: web-walk to bank, deposit, web-walk home."""
        started = time.monotonic()
        snapshot = self.feed.read()
        if (
            snapshot is None
            or not snapshot.logged_in
            or snapshot.player is None
            or snapshot.canvas_screen is None
            or snapshot.camera_yaw is None
        ):
            self.log("banking: Target Lens feed/telemetry unavailable - aborting")
            return False
        player = snapshot.player
        if int(player.plane) != 0:
            self.log("banking: auto-bank only supports ground-floor areas")
            return False
        home = getattr(self, "_start_world", None)
        if home is None:
            home = (int(player.world_x), int(player.world_y), int(player.plane))
        if int(home[2]) != 0:
            self.log("banking: start plane is not ground floor - aborting")
            return False
        home_xy = (float(home[0]), float(home[1]))
        self.log(
            f"banking: web-walking to nearest bank {bank.name} at "
            f"({bank.goal[0]:.0f},{bank.goal[1]:.0f})"
        )
        if not webwalk_to(
            bank.goal,
            mouse=self.mouse,
            get_rect=self._refresh_offset,
            read_feed=self.feed.read,
            stop=self._stopping,
            sleep=self._sleep,
            log=self.log,
            focus_ok=self._focus_ok,
            layout=self._effective_layout(snapshot),
            timeout=180.0,
            tolerance=bank.tolerance,
            open_doors=True,
            rng=self.rng,
            rotate_towards=self._rotate_camera_towards,
        ):
            self.log("banking: failed to reach the bank - aborting trip")
            return False
        if not self._auto_open_bank():
            self.log("banking: failed to open the bank interface - aborting trip")
            return False
        if not self._auto_deposit_inventory():
            self.log("banking: failed to deposit inventory - aborting trip")
            return False
        if not self._auto_close_bank():
            self.log("banking: failed to close bank interface - aborting trip")
            return False
        # The deposit succeeded; reset the kill counter now so a failed return
        # trip does not immediately re-trigger another bank walk.  Remember the
        # home target instead so a return failure is retried on its own without
        # walking back to the bank or stranding the bot away from the farm.
        self._kills_since_bank = 0
        self._bank_return_home = home_xy
        if not self._sleep(self.rng.uniform(0.35, 0.65)):
            return False
        self.log(
            f"banking: inventory deposited - web-walking back to farming spot "
            f"({home_xy[0]:.0f},{home_xy[1]:.0f})"
        )
        if not self._walk_back_to_farming_spot(home_xy, snapshot):
            self.log("banking: failed to walk back to the farming spot - will retry")
            return False
        self._bank_return_home = None
        self.log(
            f"bank trip finished (auto {bank.key}, "
            f"{time.monotonic() - started:.0f}s) - resuming combat"
        )
        return True

    def _has_unreachable_target(self, snapshot: FeedSnapshot) -> bool:
        """True when a wanted live monster is nearby but not reachable yet."""
        for npc in snapshot.npcs:
            if npc.dead or (not npc.attackable and npc.category != "enemy"):
                continue
            if npc.reachable:
                continue
            if not self._within_kill_radius(
                snapshot, npc.world_x, npc.world_y, npc.plane
            ):
                continue
            if (
                self.target_label != ATTACK_LABEL
                and self.target_label not in npc.name.lower()
            ):
                continue
            return True
        return False

    @staticmethod
    def _object_screen_point(
        snapshot: FeedSnapshot, obj: FeedObject
    ) -> tuple[int, int] | None:
        if obj.screen_hit is not None:
            return int(obj.screen_hit[0]), int(obj.screen_hit[1])
        if obj.hit is not None and snapshot.canvas_screen is not None:
            return (
                int(obj.hit[0]) + int(snapshot.canvas_screen[0]),
                int(obj.hit[1]) + int(snapshot.canvas_screen[1]),
            )
        return None

    @staticmethod
    def _has_open_action(obj: FeedObject) -> bool:
        return any(
            action.strip().lower() == "open"
            or action.strip().lower().startswith("open ")
            for action in obj.actions
        )

    def _try_open_gate(
        self,
        snapshot: FeedSnapshot,
        left: int,
        top: int,
        width: int,
        height: int,
        exclude: Sequence[Sequence[int]],
    ) -> bool:
        """Click a reachable closed gate/door when a wanted monster is blocked.

        Target Lens exports closed gates/doors with an ``Open`` action and a
        screen click point, while monsters behind them are marked
        ``reachable=false`` by the collision flood fill.  The bot opens the
        nearest usable gate/door, waits for the resulting reachability update,
        and then acquires the now-reachable monster normally.
        """
        if not self._has_unreachable_target(snapshot):
            return False
        now = time.monotonic()
        cooldowns = getattr(self, "_gate_cooldowns", None)
        if cooldowns is None:
            cooldowns = {}
            self._gate_cooldowns = cooldowns
        for key, expiry in list(cooldowns.items()):
            if expiry <= now:
                cooldowns.pop(key, None)
        candidates: list[
            tuple[int, tuple[int, int, int, int], FeedObject, int, int]
        ] = []
        for obj in snapshot.objects:
            if not obj.reachable or not self._has_open_action(obj):
                continue
            name = obj.name.lower()
            category = obj.category.lower()
            if category not in {"gate", "door"} and not (
                "gate" in name or "door" in name
            ):
                continue
            if self.kill_radius > 0 and not self._within_kill_radius(
                snapshot, obj.world_x, obj.world_y, obj.plane, slack=2.0
            ):
                continue
            key = (obj.obj_id, obj.world_x, obj.world_y, obj.plane)
            if key in cooldowns:
                continue
            point = self._object_screen_point(snapshot, obj)
            if point is None:
                continue
            fx, fy = point[0] - left, point[1] - top
            if not (0 <= fx < width and 0 <= fy < height) or in_zones(fx, fy, exclude):
                continue
            candidates.append((obj.distance, key, obj, point[0], point[1]))
        if not candidates:
            return False
        candidates.sort(key=lambda entry: entry[0])
        for _distance, key, obj, sx, sy in candidates[:2]:
            if self._stopping() or not self._focus_ok():
                return False
            speed = max(2.0, float(getattr(self.scanner, "probe_speed", 1.2)))
            if not self.mouse.hover(sx, sy, speed=speed):
                return False
            if not self._sleep(self.rng.uniform(0.07, 0.13)):
                return False
            fresh = self.feed.read()
            if fresh is None or not fresh.logged_in:
                return False
            fresh_obj = next(
                (
                    item
                    for item in fresh.objects
                    if item.obj_id == obj.obj_id
                    and item.world_x == obj.world_x
                    and item.world_y == obj.world_y
                    and item.plane == obj.plane
                ),
                None,
            )
            if (
                fresh_obj is None
                or not fresh_obj.reachable
                or not self._has_open_action(fresh_obj)
            ):
                continue
            fresh_point = self._object_screen_point(fresh, fresh_obj)
            if fresh_point is not None:
                sx, sy = fresh_point
            if not self._focus_ok():
                return False
            if not self.mouse.click_current(
                "left", dwell=self.policy.dwell, hold=self.policy.hold
            ):
                return False
            cooldowns[key] = time.monotonic() + GATE_OPEN_COOLDOWN
            kind = obj.category if obj.category in {"gate", "door"} else "gate/door"
            self.log(f"opened {kind} {obj.name!r} at ({sx},{sy}) to reach monsters")
            return True
        return False

    def _feed_combat_target(self, snapshot: FeedSnapshot) -> int | None:
        """NPC index the player is already interacting with, or None.

        Used as a guard so the bot never starts a new attack while still in
        combat with (or approaching) another monster.
        """
        player = snapshot.player
        if player is None or player.targeting_index is None:
            return None
        index = player.targeting_index
        if index < 0:
            return None
        npc = next((item for item in snapshot.npcs if item.index == index), None)
        if npc is not None and npc.dead:
            return None
        return index

    def _lock_target(self, index: int | None) -> None:
        """Remember the current target so retries stay on the same monster."""
        if index is None:
            return
        idx = int(index)
        if getattr(self, "_target_lock_index", None) != idx:
            self._target_lock_index = idx
            self._target_lock_fails = 0

    def _confirm_target_lock(self, index: int | None) -> None:
        """A verified lock attempt succeeded; reset its failure counter."""
        if index is not None and getattr(self, "_target_lock_index", None) == int(
            index
        ):
            self._target_lock_fails = 0

    def _fail_target_lock(self, index: int | None = None, limit: int = 6) -> None:
        """Count a failed attempt on the locked target; release after ``limit``."""
        current = getattr(self, "_target_lock_index", None)
        if current is None or (index is not None and current != int(index)):
            return
        fails = int(getattr(self, "_target_lock_fails", 0)) + 1
        self._target_lock_fails = fails
        if fails >= limit:
            self._clear_target_lock()

    def _clear_target_lock(self, index: int | None = None) -> None:
        """Release the sticky target (optionally only if it matches ``index``)."""
        current = getattr(self, "_target_lock_index", None)
        if index is not None and current != int(index):
            return
        self._target_lock_index = None
        self._target_lock_fails = 0

    def _within_kill_radius(
        self,
        snapshot: FeedSnapshot,
        world_x: int,
        world_y: int,
        plane: int,
        slack: float = 0.0,
    ) -> bool:
        """True when a tile is within the configured radius of the start tile."""
        radius = float(getattr(self, "kill_radius", 0.0))
        if radius <= 0.0:
            return True
        self._remember_start(snapshot)
        if self._start_world is None:
            return True
        start_x, start_y, start_plane = self._start_world
        if plane != start_plane:
            return False
        return math.hypot(world_x - start_x, world_y - start_y) <= radius + slack

    def _candidate_filter(
        self, width: int, height: int
    ) -> Callable[[list[Candidate]], list[Candidate]]:
        """Keep only nearby (reachable) candidates, not cached/blacklisted, in plausibility order."""
        # Screen-only fallback has no world coordinates: approximate the tile
        # radius around the current player using ~40 px/tile.
        max_distance = self.kill_radius * 40.0 if self.kill_radius > 0 else 0.0

        def _filter(candidates: list[Candidate]) -> list[Candidate]:
            now = time.monotonic()
            self._unreachable = [entry for entry in self._unreachable if entry[2] > now]
            self._rejected = [entry for entry in self._rejected if entry[2] > now]
            blocked = [(bx, by) for bx, by, _expiry in self._unreachable]
            blocked += [(bx, by) for bx, by, _expiry in self._rejected]
            return filter_reachable_candidates(
                candidates, width, height, max_distance, blocked
            )

        return _filter

    def _feed_mapping(self, snapshot: FeedSnapshot, left: int, top: int):
        """Logical Target Lens canvas -> screen/client coordinate transform.

        The live viewport wrapper keeps the bot in logical canvas coordinates
        (frames normalised; mouse scaled on input), so feed points already map
        identity onto logical screen/frame coordinates.  Unit bots without the
        wrapper (and direct feed_canvas_mapping tests) use the physical AWT
        canvas scale from ``win32.find_game_canvas``.
        """
        if getattr(self, "_viewport_logical", False):
            return feed_canvas_mapping(snapshot, client_rect=(left, top))
        hwnd = getattr(self, "hwnd", None)
        canvas_rect = None
        if hwnd:
            try:
                canvas_rect = win32.find_game_canvas(int(hwnd))
            except Exception:  # noqa: BLE001 - optional geometry lookup
                canvas_rect = None
        return feed_canvas_mapping(
            snapshot,
            canvas_rect=canvas_rect,
            client_rect=(left, top),
        )

    def _feed_frame_point(
        self, snapshot: FeedSnapshot, npc: FeedNpc, left: int, top: int
    ) -> tuple[int, int] | None:
        mapping = self._feed_mapping(snapshot, left, top)
        return mapping.frame_point(hit=npc.hit, screen_hit=npc.screen_hit)

    def _feed_screen_point(
        self, snapshot: FeedSnapshot, npc: FeedNpc, left: int, top: int
    ) -> tuple[int, int] | None:
        mapping = self._feed_mapping(snapshot, left, top)
        return mapping.screen_point(hit=npc.hit, screen_hit=npc.screen_hit)

    def _feed_index_at(
        self, snapshot: FeedSnapshot, left: int, top: int, fx: int, fy: int
    ) -> int | None:
        """Nearest attackable feed NPC index to a detected box centre."""
        best: tuple[float, int] | None = None
        label = getattr(self, "target_label", ATTACK_LABEL)
        for npc in snapshot.npcs:
            if npc.dead or not npc.reachable:
                continue
            if not npc.attackable and npc.category != "enemy":
                continue
            if label != ATTACK_LABEL and label not in npc.name.lower():
                continue
            point = self._feed_frame_point(snapshot, npc, left, top)
            if point is None:
                continue
            error = math.hypot(point[0] - fx, point[1] - fy)
            if error <= 28.0 and (best is None or error < best[0]):
                best = (error, npc.index)
        return best[1] if best is not None else None

    def _update_feed_motion(self, snapshot: FeedSnapshot, now: float) -> set[int]:
        """Track feed NPC positions and return indexes seen moving since last read."""
        moving: set[int] = set()
        for npc in snapshot.npcs:
            if npc.dead or npc.screen_hit is None:
                continue
            pos = (int(npc.screen_hit[0]), int(npc.screen_hit[1]))
            previous = self._feed_motion.get(npc.index)
            if previous is not None:
                ppos, ptime = previous
                if (
                    now - ptime <= 2.0
                    and math.hypot(pos[0] - ppos[0], pos[1] - ppos[1]) > 3.0
                ):
                    moving.add(npc.index)
            self._feed_motion[npc.index] = (pos, now)
        if len(self._feed_motion) > 160:
            cutoff = now - 5.0
            self._feed_motion = {
                index: value
                for index, value in self._feed_motion.items()
                if value[1] >= cutoff
            }
        return moving

    def _find_target_from_lens_boxes(
        self, max_probes: int
    ) -> tuple[VerifiedTarget | None, bool]:
        """Detect Target Lens enemy boxes visually, then click the '+' point.

        Each probe re-reads the JSON feed and recaptures the viewport: the
        drawn cyan/orange box with a '+' is matched to the enemy's live '+'
        screen point; a small human click offset (a few px inside the hull) is
        applied, the mouse smoothly moves there, hover verification confirms
        the tooltip and the bot clicks.  Stationary enemies are preferred over
        ones that moved between feed snapshots so moving targets don't step
        away during the human-like mouse travel.
        """
        any_boxes_seen = False
        self._last_lens_target_seen = False
        tried_indexes: set[int] = set()
        # Never sweep across many monsters in one look: at most two box
        # attempts, with a same-spot re-check before moving elsewhere.
        budget = max(1, min(int(max_probes), 2))
        settle = (0.06, 0.10)
        hover_speed = max(2.8, float(self.scanner.probe_speed) * 1.5)
        for attempt in range(budget):
            if self._stopping():
                return None, any_boxes_seen
            snapshot = self.feed.read()
            if snapshot is None or not snapshot.logged_in:
                return None, any_boxes_seen
            if not self._focus_ok():
                return None, any_boxes_seen
            rect = self._refresh_offset()
            if rect is None:
                return None, any_boxes_seen
            left, top, width, height = rect
            mapping = self._feed_mapping(snapshot, left, top)
            exclude = self._layout_exclusions(snapshot, left, top, width, height)
            try:
                frame = self.capture.grab()
            except RuntimeError:
                return None, any_boxes_seen
            boxes = detect_enemy_boxes(frame, exclude=exclude)
            if not boxes:
                return None, any_boxes_seen
            any_boxes_seen = True
            now = time.monotonic()
            moving = self._update_feed_motion(snapshot, now)
            self._unreachable = [entry for entry in self._unreachable if entry[2] > now]
            self._rejected = [entry for entry in self._rejected if entry[2] > now]
            blocked: list[tuple[float, float]] = [
                (bx, by) for bx, by, _expiry in self._unreachable
            ]
            blocked += [(bx, by) for bx, by, _expiry in self._rejected]
            player_screen: tuple[int, int] | None = None
            if snapshot.player is not None:
                player_screen = mapping.screen_point(
                    hit=snapshot.player.hit, screen_hit=snapshot.player.screen_hit
                )
            if player_screen is not None:
                px, py = player_screen[0] - left, player_screen[1] - top
            else:
                cx, cy, cw, ch = self._canvas_rect(width, height)
                ax, ay = player_anchor(None, cw, ch)
                px, py = cx + ax, cy + ay
            enemy_points: list[
                tuple[
                    int,
                    int,
                    int,
                    int,
                    int,
                    bool,
                    tuple[int, int, int, int] | None,
                ]
            ] = []
            for npc in snapshot.npcs:
                if (
                    npc.dead
                    or not npc.reachable
                    or (not npc.attackable and npc.category != "enemy")
                    or not self._within_kill_radius(
                        snapshot, npc.world_x, npc.world_y, npc.plane
                    )
                ):
                    continue
                if (
                    self.target_label != ATTACK_LABEL
                    and self.target_label not in npc.name.lower()
                ):
                    continue
                point = mapping.frame_point(hit=npc.hit, screen_hit=npc.screen_hit)
                screen_point = mapping.screen_point(
                    hit=npc.hit, screen_hit=npc.screen_hit
                )
                if point is None or screen_point is None:
                    continue
                enemy_points.append(
                    (
                        point[0],
                        point[1],
                        screen_point[0],
                        screen_point[1],
                        npc.index,
                        npc.index in moving,
                        npc.hull,
                    )
                )
            matched_candidates: list[
                tuple[
                    int,
                    int,
                    int,
                    int,
                    int,
                    tuple[int, int, int, int] | None,
                    bool,
                ]
            ] = []
            used: set[int] = set()
            for box in boxes:
                match: (
                    tuple[
                        float,
                        int,
                        int,
                        int,
                        int,
                        int,
                        tuple[int, int, int, int] | None,
                    ]
                    | None
                ) = None
                for ex, ey, esx, esy, index, is_moving, hull in enemy_points:
                    error = math.hypot(ex - box.center_x, ey - box.center_y)
                    if error <= 30.0 and (match is None or error < match[0]):
                        match = (error, ex, ey, esx, esy, index, hull)
                if match is None:
                    continue
                _error, fx, fy, screen_x, screen_y, index, hull = match
                if index in used or index in tried_indexes:
                    continue
                if any((fx - bx) ** 2 + (fy - by) ** 2 < 22.0**2 for bx, by in blocked):
                    continue
                used.add(index)
                matched_candidates.append(
                    (
                        fx,
                        fy,
                        screen_x,
                        screen_y,
                        index,
                        hull,
                        index in moving,
                    )
                )
            # True only when a visible box matched a reachable in-radius NPC
            # with our chosen monster name; unrelated monster boxes on a mixed
            # map must not trigger the Escape retry loop or block feed fallback.
            self._last_lens_target_seen = bool(matched_candidates)
            if not matched_candidates:
                return None, any_boxes_seen
            locked_index = getattr(self, "_target_lock_index", None)
            locked_candidates = [
                candidate
                for candidate in matched_candidates
                if candidate[4] == locked_index
            ]
            if locked_candidates:
                # Stay on the locked monster instead of hopping to another
                # viable box while it is still alive/reachable.
                chosen = locked_candidates[0]
            else:
                stationary = [
                    candidate for candidate in matched_candidates if not candidate[6]
                ]
                pool = stationary or matched_candidates
                # Weighted random choice favouring boxes near the current
                # cursor: shorter smooth moves are faster and less likely to
                # let the monster walk away.
                cursor = getattr(self.mouse, "_pos", None)
                if cursor is None:
                    cursor = win32.cursor_position()
                cursor_x, cursor_y = cursor[0] - left, cursor[1] - top
                weights = [
                    (
                        1.0
                        / (
                            1.0
                            + math.hypot(
                                candidate[0] - cursor_x, candidate[1] - cursor_y
                            )
                            / 260.0
                        )
                    )
                    * (
                        1.0
                        / (
                            1.0
                            + math.hypot(candidate[0] - px, candidate[1] - py) / 320.0
                        )
                    )
                    for candidate in pool
                ]
                pick = self.rng.random() * sum(weights)
                chosen = pool[-1]
                upto = 0.0
                for candidate, weight in zip(pool, weights):
                    upto += weight
                    if pick <= upto:
                        chosen = candidate
                        break
            fx, fy, screen_x, screen_y, matched_index, hull, _is_moving = chosen
            self._lock_target(matched_index)
            # Human-like click imprecision: aim at a random point inside the
            # monster's hull (up to ~25% of its half-size, capped at 8 px),
            # not always the exact geometric `+` centre.  Hover verification
            # still guarantees the cursor is actually on the monster.
            if hull is not None and hull[2] > 0 and hull[3] > 0:
                max_off_x = max(1, min(5, hull[2] // 4))
                max_off_y = max(1, min(5, hull[3] // 4))
            else:
                max_off_x, max_off_y = 4, 3
            offset_x = self.rng.randint(-max_off_x, max_off_x)
            offset_y = self.rng.randint(-max_off_y, max_off_y)
            click_screen_x = screen_x + offset_x
            click_screen_y = screen_y + offset_y
            click_frame_x = click_screen_x - left
            click_frame_y = click_screen_y - top
            tried_indexes.add(matched_index)
            self.scanner.probes += 1

            def _verify_here() -> object | None:
                try:
                    frame = self.capture.grab()
                except RuntimeError:
                    return None
                checked = self.verifier.verify(frame, labels=self._verify_labels())
                if not (checked.matched and checked.label is not None):
                    # Tooltip may render one frame late; check once more at
                    # the same spot before calling it a miss (stops hopping
                    # the mouse across several monsters).
                    if not self._sleep(self.rng.uniform(0.035, 0.06)):
                        return None
                    try:
                        frame = self.capture.grab()
                    except RuntimeError:
                        return None
                    checked = self.verifier.verify(frame, labels=self._verify_labels())
                if checked.matched and checked.label is not None:
                    return checked
                return None

            if not self.mouse.hover(click_screen_x, click_screen_y, speed=hover_speed):
                return None, any_boxes_seen
            if not self._sleep(self.rng.uniform(*settle)):
                return None, any_boxes_seen
            result = _verify_here()
            if result is None and (offset_x or offset_y):
                # The jittered point missed the monster (or the monster moved):
                # fall back to the exact Target Lens '+' crosshair point.
                exact_x, exact_y = int(screen_x), int(screen_y)
                if self.mouse.hover(
                    exact_x, exact_y, speed=hover_speed
                ) and self._sleep(self.rng.uniform(0.045, 0.08)):
                    result = _verify_here()
                    if result is not None:
                        click_screen_x, click_screen_y = exact_x, exact_y
                        click_frame_x, click_frame_y = (
                            exact_x - left,
                            exact_y - top,
                        )
            if result is not None and result.matched and result.label is not None:
                self.scanner.verified += 1
                fresh = self.feed.read()
                if fresh is None or not fresh.logged_in:
                    return None, any_boxes_seen
                fresh_index = self._feed_index_at(
                    fresh, left, top, click_frame_x, click_frame_y
                )
                if fresh_index is None:
                    # Gone, dead or now engaged by another player: never click
                    # someone else's monster.  Keep the lock only for a short
                    # retry budget, then let another target be chosen.
                    self._fail_target_lock(matched_index)
                    if getattr(self, "_target_lock_index", None) == matched_index:
                        tried_indexes.discard(matched_index)
                    continue
                self._lock_target(fresh_index)
                self._confirm_target_lock(fresh_index)
                return (
                    VerifiedTarget(
                        label=result.label,
                        x=click_frame_x,
                        y=click_frame_y,
                        source="lensbox",
                        candidate_score=1.0,
                        hover_score=result.score,
                        probes=attempt + 1,
                        npc_index=fresh_index,
                    ),
                    True,
                )
            self._fail_target_lock(matched_index)
            if getattr(self, "_target_lock_index", None) == matched_index:
                # Retry the same monster at its refreshed position on the
                # next box attempt rather than switching to another target.
                tried_indexes.discard(matched_index)
            if attempt + 1 < budget and not self._sleep(self.rng.uniform(0.04, 0.09)):
                return None, any_boxes_seen
        return None, any_boxes_seen

    def _feed_candidates(
        self,
        snapshot: FeedSnapshot,
        left: int,
        top: int,
        width: int,
        height: int,
        exclude: Iterable[Sequence[int]],
        tried: Sequence[tuple[int, int]] = (),
    ) -> list[tuple[FeedNpc, int, int, int, int]]:
        """Turn plugin NPCs into hover candidates: (npc, screen_x, screen_y, frame_x, frame_y).

        Targets are filtered by layout exclusion zones, the starting-position
        kill radius, cached unreachable / rejected spots and spots already
        tried in this look, then ordered by screen distance to the player
        (nearest first).
        """
        now = time.monotonic()
        self._unreachable = [entry for entry in self._unreachable if entry[2] > now]
        self._rejected = [entry for entry in self._rejected if entry[2] > now]
        blocked: list[tuple[float, float]] = [
            (bx, by) for bx, by, _expiry in self._unreachable
        ]
        blocked += [(bx, by) for bx, by, _expiry in self._rejected]
        blocked += [(float(x), float(y)) for x, y in tried]
        mapping = self._feed_mapping(snapshot, left, top)
        player_screen: tuple[int, int] | None = None
        if snapshot.player is not None:
            player_screen = mapping.screen_point(
                hit=snapshot.player.hit, screen_hit=snapshot.player.screen_hit
            )
        cx, cy, cw, ch = self._canvas_rect(width, height)
        ax, ay = player_anchor(None, cw, ch)
        anchor_frame = (cx + ax, cy + ay)
        ranked: list[tuple[float, int, FeedNpc, int, int, int, int]] = []
        for npc in snapshot.npcs:
            if npc.dead or not npc.reachable or not npc.attackable:
                continue
            if not self._within_kill_radius(
                snapshot, npc.world_x, npc.world_y, npc.plane
            ):
                continue
            if (
                self.target_label != ATTACK_LABEL
                and self.target_label not in npc.name.lower()
            ):
                continue
            screen = mapping.screen_point(hit=npc.hit, screen_hit=npc.screen_hit)
            if screen is None:
                continue
            sx, sy = int(screen[0]), int(screen[1])
            fx, fy = sx - left, sy - top
            if not (cx <= fx < cx + cw and cy <= fy < cy + ch):
                continue
            if in_zones(fx, fy, exclude):
                continue
            if player_screen is not None:
                px, py = player_screen
                distance_px = math.hypot(sx - px, sy - py)
            else:
                distance_px = math.hypot(fx - anchor_frame[0], fy - anchor_frame[1])
            if any((fx - bx) ** 2 + (fy - by) ** 2 < 22.0**2 for bx, by in blocked):
                continue
            ranked.append((distance_px, npc.index, npc, sx, sy, fx, fy))
        ranked.sort(key=lambda item: (item[0], item[1]))
        return [
            (npc, sx, sy, fx, fy) for _distance, _index, npc, sx, sy, fx, fy in ranked
        ]

    def _find_target_with_feed(self, max_probes: int) -> VerifiedTarget | None:
        """Hover-verify live targets from the RuneLite plugin feed.

        The snapshot is re-read before every probe so walking NPCs are followed
        at their current position and returned click points match their live
        convex hull.  Returns None when the feed disappears or the probe budget
        is spent; the caller then treats the look as empty / falls back.
        """
        tried: list[tuple[int, int]] = []
        budget = max(1, int(max_probes))
        settle = self.scanner.settle
        for attempt in range(budget):
            if self._stopping():
                return None
            snapshot = self.feed.read()
            if snapshot is None or not snapshot.logged_in:
                return None
            if not self._focus_ok():
                return None
            rect = self._refresh_offset()
            if rect is None:
                return None
            left, top, width, height = rect
            exclude = self._layout_exclusions(snapshot, left, top, width, height)
            candidates = self._feed_candidates(
                snapshot, left, top, width, height, exclude, tried
            )
            if not candidates:
                return None
            locked_index = getattr(self, "_target_lock_index", None)
            locked_candidates = [
                candidate
                for candidate in candidates
                if candidate[0].index == locked_index
            ]
            if locked_candidates:
                npc, sx, sy, fx, fy = locked_candidates[0]
            else:
                # Pick a random visible boxed target instead of always walking
                # the list nearest-first (less robotic, and every candidate is
                # already a real Target Lens box inside the reachable radius).
                npc, sx, sy, fx, fy = candidates[self.rng.randrange(len(candidates))]
                self._lock_target(npc.index)
            self.scanner.probes += 1
            if not self.mouse.hover(sx, sy, speed=self.scanner.probe_speed):
                return None
            if not self._sleep(self.rng.uniform(*settle)):
                return None
            try:
                check_frame = self.capture.grab()
            except RuntimeError:
                return None
            result = self.verifier.verify(check_frame, labels=self._verify_labels())
            if result.matched and result.label is not None:
                self._confirm_target_lock(npc.index)
                self.scanner.verified += 1
                return VerifiedTarget(
                    label=result.label,
                    x=fx,
                    y=fy,
                    source="runelite",
                    candidate_score=float(max(0.0, 1.0 / (1.0 + npc.distance))),
                    hover_score=result.score,
                    probes=attempt + 1,
                    npc_index=npc.index,
                )
            self._fail_target_lock(npc.index)
            if getattr(self, "_target_lock_index", None) == npc.index:
                tried.clear()  # retry the same locked target at its fresh point
            else:
                tried.append((fx, fy))
            if attempt + 1 < budget and not self._sleep(self.rng.uniform(0.04, 0.09)):
                return None
        return None

    def _feed_idle_wait(self, idle_scans: int) -> None:
        """Wait calmly when Target Lens is active but shows no usable target.

        The screen-only path needs camera patrols and fidgets to find monsters;
        with the plugin feed those would just be random mouse/camera movement.
        This method never moves the mouse or camera - it only pauses (and
        takes normal idle breaks).
        """
        now = time.monotonic()
        if self.breaks.due(now):
            length = self.breaks.take(now)
            self.stats.breaks += 1
            self.log(f"taking a short idle break ({length:.0f}s)")
            self._antiban_sleep(length)
            return
        self._sleep(self.rng.uniform(0.2, 0.45))
        if self._empty_looks >= 6 and self._empty_looks % 6 == 0:
            self.log(
                f"still looking: {self._empty_looks} looks without a target "
                f"on screen (Target Lens feed active; waiting quietly, "
                f"no mouse movement)"
            )

    def _try_loot_with_items(
        self,
        snapshot: FeedSnapshot,
        kx: int,
        ky: int,
        left: int,
        top: int,
        width: int,
        height: int,
    ) -> None:
        """Pick up our Target Lens ground items around the kill point.

        The plugin names every ground item, marks its tile click point and
        reports ownership (0 none, 1 self, 2 other player, 3 group).  Drops
        owned by other players are ignored so the bot only collects its own
        kills and does not waste clicks on private drops it cannot take.
        Each pickup is verified against a fresh feed snapshot after the click.
        """
        inventory = getattr(snapshot, "inventory", None)
        if inventory is not None and getattr(inventory, "full", False):
            return
        custom_loot = tuple(getattr(self, "loot_items", ()) or ())
        if custom_loot:
            wanted_names = set(getattr(self, "_loot_keys", ()) or ()) or {
                normalize_item_name(name) for name in custom_loot
            }
            mode_label = "lootlist"
        else:
            allowed = set(LOOT_MODES.get(self.loot_mode, LOOT_MODES["valuable"]))
            wanted_names = {
                normalize_item_name(item.item)
                for item in loot_for_monster(self.monster, self._loot_db_path)
                if item.category in allowed
            }
            mode_label = self.loot_mode
        if not wanted_names:
            return
        exclude = self._layout_exclusions(snapshot, left, top, width, height)
        cx, cy, cw, ch = self._canvas_rect(width, height)
        mapping = self._feed_mapping(snapshot, left, top)
        pickups: list[tuple[float, int, int, int, int, str, int, Any]] = []
        seen: set[tuple[int, int, int]] = set()
        for item in snapshot.items:
            if not item.reachable:
                continue
            if int(getattr(item, "owner", 0) or 0) == 2:
                # OWNERSHIP_OTHER: another player's private drop.
                continue
            if not self._within_kill_radius(
                snapshot, item.world_x, item.world_y, item.plane, slack=0.5
            ):
                continue
            name = item.name.strip()
            if normalize_item_name(name) not in wanted_names:
                continue
            point = mapping.screen_point(hit=item.hit, screen_hit=item.screen_hit)
            if point is None:
                continue
            sx, sy = int(point[0]), int(point[1])
            fx, fy = sx - left, sy - top
            if not (cx <= fx < cx + cw and cy <= fy < cy + ch):
                continue
            if in_zones(fx, fy, exclude):
                continue
            distance_to_kill = math.hypot(fx - kx, fy - ky)
            key = (int(item.item_id), int(item.world_x), int(item.world_y))
            if key in seen:
                continue
            seen.add(key)
            pickups.append(
                (distance_to_kill, fx, fy, sx, sy, name, item.quantity, item)
            )
        if not pickups:
            return
        # Slight random tie-breaking so repeated kills do not always pick the
        # same drops in the exact same order.
        pickups.sort(
            key=lambda entry: (
                entry[0] + self.rng.uniform(0.0, 6.0),
                entry[1],
                entry[2],
            )
        )
        if not self._sleep(self.rng.uniform(*self.policy.loot_delay)):
            return
        picked = 0
        for _dist, fx, fy, sx, sy, name, qty, item in pickups[:12]:
            if self._stopping() or not self._focus_ok():
                return
            # The camera follows the player, so after taking one drop all
            # remaining drop screen positions shift.  Re-read their live
            # screen point from Target Lens before each right-click instead of
            # reusing the stale positions from the initial snapshot (which
            # made the second/third cowhide click miss the tile and fail).
            fresh_snapshot = self.feed.read() if getattr(self, "feed", None) else None
            fresh_inventory = (
                getattr(fresh_snapshot, "inventory", None)
                if fresh_snapshot is not None
                else None
            )
            if fresh_inventory is not None and getattr(fresh_inventory, "full", False):
                # Inventory filled up (last pickup); stop clicking more drops.
                return
            if fresh_snapshot is not None and fresh_snapshot.logged_in:
                initial_name = normalize_item_name(str(getattr(item, "name", "")))
                fresh_item = next(
                    (
                        other
                        for other in fresh_snapshot.items
                        if other.item_id == item.item_id
                        and normalize_item_name(str(getattr(other, "name", "")))
                        == initial_name
                        and other.world_x == item.world_x
                        and other.world_y == item.world_y
                        and other.plane == item.plane
                    ),
                    None,
                )
                if fresh_item is None:
                    continue  # already looted / despawned
                if not fresh_item.reachable or fresh_item.screen_hit is None:
                    continue
                sx = int(fresh_item.screen_hit[0])
                sy = int(fresh_item.screen_hit[1])
                fx, fy = sx - left, sy - top
                if not (0 <= fx < width and 0 <= fy < height):
                    continue
                fresh_exclude = self._layout_exclusions(
                    fresh_snapshot, left, top, width, height
                )
                if in_zones(fx, fy, fresh_exclude):
                    continue
                item = fresh_item
                name = fresh_item.name.strip()
                qty = int(fresh_item.quantity)
            # Hover a small random point inside the item tile, not the exact
            # same pixel every time.
            hx = sx + self.rng.randint(-2, 2)
            hy = sy + self.rng.randint(-2, 2)
            hx = max(left + 2, min(left + width - 3, hx))
            hy = max(top + 2, min(top + height - 3, hy))
            if not self.mouse.hover(
                hx,
                hy,
                speed=self.rng.uniform(*self.policy.loot_hover_speed),
            ):
                return
            if not self._sleep(self.rng.uniform(*self.policy.loot_hover_settle)):
                return
            if not self._click_loot_at(hx, hy, left, top, width, height, item=item):
                self.log(
                    f"loot: click on {name} at ({fx},{fy}) did not pick it up "
                    "from the feed - will retry while waiting"
                )
                if not self._sleep(self.rng.uniform(*self.policy.loot_failed_retry)):
                    return
                continue
            picked += 1
            self.stats.loots += 1
            label = f"{name} x{qty}" if qty > 1 else name
            self.log(
                f"looted {label} at ({fx},{fy}) [lensitem, {mode_label}] "
                f"(loot #{self.stats.loots})"
            )
            pause = self.rng.uniform(*self.policy.post_loot)
            if self.rng.random() < self.policy.loot_pause_chance:
                pause += self.rng.uniform(*self.policy.loot_pause)
            if not self._sleep(pause):
                return
        if picked:
            self.log(f"picked up {picked} drop stack(s) near the kill")

    def _wait_loot_menu_entry(
        self, item_name: str, item_id: int, timeout: float = 0.22
    ) -> tuple[FeedSnapshot, Any, int] | None:
        """Wait for the plugin menu export and find our "Take <item>" row.

        Returns ``(status, snapshot, menu, display_row)`` where ``status`` is
        ``"row"`` when the target row was found, ``"other"`` when a menu is
        open but does not offer this item (e.g. a monster covers the drop) and
        ``"none"`` when no menu was observed.  ``display_row`` is 0-based from
        the top of the menu.
        """
        wanted = normalize_item_name(item_name)
        feed = getattr(self, "feed", None)
        if feed is None:
            return "none", None, None, -1
        deadline = time.monotonic() + max(0.05, timeout)
        last_snapshot: Any = None
        saw_other: tuple[Any, Any] | None = None
        while not self._stopping() and time.monotonic() < deadline:
            snapshot = feed.read()
            if snapshot is not None:
                last_snapshot = snapshot
            menu = getattr(snapshot, "menu", None) if snapshot is not None else None
            if snapshot is not None and menu is not None and menu.entries:
                entries = menu.entries
                for index, entry in enumerate(entries):
                    option = " ".join(str(entry.option or "").strip().lower().split())
                    if not (option == "take" or option.startswith("take ")):
                        continue
                    target = normalize_item_name(entry.target)
                    id_match = (
                        item_id > 0
                        and int(getattr(entry, "identifier", 0) or 0) == item_id
                    )
                    name_match = bool(wanted) and target == wanted
                    if id_match or name_match:
                        # OSRS menu entries are stored bottom-to-top: the
                        # last array entry is the top displayed row.
                        return (
                            "row",
                            snapshot,
                            menu,
                            len(entries) - 1 - index,
                        )
                saw_other = (snapshot, menu)
            if not self._sleep(0.01):
                break
        if saw_other is not None:
            return "other", saw_other[0], saw_other[1], -1
        return "none", last_snapshot, None, -1

    def _cancel_loot_menu(
        self,
        snapshot: Any,
        menu: Any,
        sx: int,
        sy: int,
        left: int,
        top: int,
        width: int,
        height: int,
    ) -> None:
        """Close an unrelated right-click menu without walking the player."""
        entries = tuple(getattr(menu, "entries", ()) or ())
        for index, entry in enumerate(entries):
            option = str(getattr(entry, "option", "") or "").strip().lower()
            if option == "cancel":
                row = len(entries) - 1 - index
                cx, cy = self._loot_menu_click_point(
                    snapshot, menu, row, sx, sy, left, top, width, height
                )
                self._fast_menu_click(cx, cy)
                return
        # Fallback: send Escape to the game canvas.
        hwnd = getattr(self, "hwnd", None)
        if hwnd:
            try:
                canvas = win32.find_game_canvas(int(hwnd))
                if canvas is not None:
                    _u = ctypes.windll.user32
                    _u.PostMessageW(canvas[0], 0x0100, 0x1B, 0)
                    _u.PostMessageW(canvas[0], 0x0101, 0x1B, 0)
            except Exception:  # noqa: BLE001 - menu cancel is best effort
                return

    def _loot_menu_click_point(
        self,
        snapshot: FeedSnapshot,
        menu: Any,
        display_row: int,
        sx: int,
        sy: int,
        left: int,
        top: int,
        width: int,
        height: int,
    ) -> tuple[int, int]:
        """Convert a display row of a plugin menu export to screen pixels."""
        canvas = getattr(snapshot, "canvas_screen", None)
        origin_x, origin_y = (
            (int(canvas[0]), int(canvas[1])) if canvas is not None else (left, top)
        )
        menu_x = origin_x + int(getattr(menu, "x", 0))
        menu_y = origin_y + int(getattr(menu, "y", 0))
        menu_width = int(getattr(menu, "width", 0))
        # If the menu coordinate space differs from the canvas (defensive),
        # anchor the known geometry at the right-click point instead.
        if abs(menu_x - sx) > 420 or abs(menu_y - sy) > 320:
            menu_x, menu_y = sx, sy
        if menu_width <= 0:
            menu_width = max(90, min(240, width - 8))
        # OSRS context menu rows: 18 px header then 15 px per entry; the
        # clickable highlight of row r spans y+18+15r .. y+33+15r.
        row_center = menu_y + 26 + int(display_row) * 15
        text_span = max(18, min(menu_width - 8, 90))
        click_x = menu_x + self.rng.randint(10, text_span)
        click_y = row_center + self.rng.randint(-2, 2)
        click_x = max(left + 2, min(left + width - 3, click_x))
        click_y = max(top + 2, min(top + height - 3, click_y))
        return int(click_x), int(click_y)

    def _fast_menu_click(self, x: int, y: int, speed: float = 1.8) -> bool:
        """Select an open context-menu row before the menu auto-closes."""
        fast = getattr(self.mouse, "click_fast", None)
        if callable(fast):
            try:
                return bool(fast(int(x), int(y), button="left"))
            except TypeError:
                pass
        try:
            return bool(
                self.mouse.click(
                    int(x), int(y), button="left", speed=max(1.8, speed), drift=False
                )
            )
        except TypeError:
            return bool(self.mouse.click(int(x), int(y), button="left"))

    def _take_menu_row(self, snapshot: Any, item_name: str, item_id: int) -> int | None:
        """Return the current display row for ``Take <item>`` in a snapshot."""
        if snapshot is None:
            return None
        menu = getattr(snapshot, "menu", None)
        if menu is None:
            return None
        entries = tuple(getattr(menu, "entries", ()) or ())
        if not entries:
            return None
        wanted = normalize_item_name(item_name)
        for index, entry in enumerate(entries):
            option = " ".join(str(entry.option or "").strip().lower().split())
            if not (option == "take" or option.startswith("take ")):
                continue
            target = normalize_item_name(entry.target)
            id_match = (
                item_id > 0 and int(getattr(entry, "identifier", 0) or 0) == item_id
            )
            name_match = bool(wanted) and target == wanted
            if id_match or name_match:
                # OSRS menu entries are stored bottom-to-top: the last array
                # entry is the top displayed row.
                return len(entries) - 1 - index
        return None

    def _verify_loot_picked(self, item: Any, timeout: float = 2.0) -> bool:
        """True once the target item disappears / shrinks in a fresh feed."""
        if item is None or getattr(self, "feed", None) is None:
            return True
        item_id = int(getattr(item, "item_id", -1))
        world_x = int(getattr(item, "world_x", 0))
        world_y = int(getattr(item, "world_y", 0))
        plane = int(getattr(item, "plane", 0))
        initial = int(getattr(item, "quantity", 0) or 0)
        started = time.monotonic()
        deadline = started + max(0.2, float(timeout))
        last_pos: tuple[float, float] | None = None
        last_moved = started
        baseline: int | None = None
        while not self._stopping() and time.monotonic() < deadline:
            snapshot = self.feed.read()
            if snapshot is not None and snapshot.logged_in:
                remaining = 0
                for other in snapshot.items:
                    if (
                        other.item_id == item_id
                        and other.world_x == world_x
                        and other.world_y == world_y
                        and other.plane == plane
                        # Another player's private drop on the same tile must
                        # not keep this pickup looking "not taken".
                        and int(getattr(other, "owner", 0) or 0) != 2
                    ):
                        remaining += int(other.quantity)
                if remaining <= 0:
                    return True
                if baseline is None:
                    baseline = max(initial, remaining)
                if initial > 0 and remaining < initial:
                    return True
                if remaining < baseline:
                    return True
                player = getattr(snapshot, "player", None)
                if player is not None:
                    now = time.monotonic()
                    pos = (float(player.world_x), float(player.world_y))
                    if last_pos is None or pos != last_pos:
                        last_pos = pos
                        last_moved = now
                    # If the click did not start a walk/pickup at all (lost
                    # menu click or wrong row), fail early so _wait_and_loot
                    # can retry within the loot wait.  Keep the grace long
                    # enough for game ticks + server round-trip: legitimate
                    # pickups of adjacent drops can take 1-2 s before the
                    # first movement shows up in the feed.
                    if now - last_moved >= 2.6 and now - started >= 2.6:
                        return False
            if not self._sleep(0.08):
                return False
        return False

    def _cancel_open_loot_menu(
        self, sx: int, sy: int, left: int, top: int, width: int, height: int
    ) -> None:
        """Close a context menu left open by a failed/aborted loot attempt."""
        feed = getattr(self, "feed", None)
        if feed is None:
            return
        snapshot = feed.read()
        menu = getattr(snapshot, "menu", None) if snapshot is not None else None
        if menu is not None and getattr(menu, "entries", ()):
            self._cancel_loot_menu(snapshot, menu, sx, sy, left, top, width, height)

    def _click_open_take_row(
        self,
        item_name: str,
        item_id: int,
        snapshot: Any,
        menu: Any,
        row: int,
        sx: int,
        sy: int,
        left: int,
        top: int,
        width: int,
        height: int,
        probe_speed: float,
    ) -> bool | None:
        """Click an observed Take row immediately.

        Returns ``True`` when the row click was sent, ``False`` when the click
        itself failed, and ``None`` when the menu vanished or changed before
        the click (the caller should right-click again).
        """
        feed = getattr(self, "feed", None)
        fresh = feed.read() if feed is not None else None
        fresh_menu = getattr(fresh, "menu", None) if fresh is not None else None
        if fresh_menu is not None and getattr(fresh_menu, "entries", ()):
            fresh_row = self._take_menu_row(fresh, item_name, item_id)
            if fresh_row is None:
                self._cancel_loot_menu(
                    fresh, fresh_menu, sx, sy, left, top, width, height
                )
                return None
            snapshot, menu, row = fresh, fresh_menu, fresh_row
        elif fresh is not None and bool(getattr(fresh, "menu_supported", False)):
            # OSRS/RuneLite closes a context menu as soon as the real OS
            # pointer is outside the menu box, and posted background input
            # never moves the real cursor.  Re-open the menu instead of
            # clicking where the row used to be.
            return None
        click_x, click_y = self._loot_menu_click_point(
            snapshot, menu, row, sx, sy, left, top, width, height
        )
        # No human pause here: the context menu disappears quickly when the
        # real cursor is elsewhere, so click the row immediately (the pacing
        # already sits in the hover path, settle and right-click press).
        return self._fast_menu_click(click_x, click_y, probe_speed)

    def _click_loot_at(
        self,
        sx: int,
        sy: int,
        left: int,
        top: int,
        width: int,
        height: int,
        *,
        item: Any | None = None,
    ) -> bool:
        """Click a verified loot item; wait mode right-clicks then picks Take.

        With a new Target Lens plugin the open context menu is exported in
        the feed, so the exact "Take <name>" row is selected instead of
        assuming the wanted drop is the first row.  An older plugin jar falls
        back to the first row below the "Choose Option" header.  When ``item``
        is supplied the pickup is confirmed against the live feed before it
        counts as looted.
        """
        item_name = str(getattr(item, "name", "") or "")
        item_id = int(getattr(item, "item_id", -1)) if item is not None else -1
        scanner = getattr(self, "scanner", None)
        probe_speed = float(getattr(scanner, "probe_speed", 1.2))
        if not getattr(self, "wait_for_loot", False):
            clicked = bool(
                self.mouse.click_current(
                    "left",
                    dwell=self.policy.loot_click_dwell,
                    hold=self.policy.hold,
                )
            )
            if clicked and item is not None:
                return self._verify_loot_picked(item)
            return clicked
        attempts = 3
        for attempt in range(attempts):
            if self._stopping():
                return False
            if not self.mouse.click_current(
                "right",
                dwell=self.policy.loot_click_dwell,
                hold=self.policy.loot_right_click_hold,
            ):
                return False
            # Poll the exported menu immediately.  Any extra post-click pause
            # gives the game time to auto-close the menu: OSRS/RuneLite hides
            # a context menu as soon as the real OS cursor is outside the menu
            # box, which is always the case under posted background input.
            status, snapshot, menu, row = self._wait_loot_menu_entry(
                item_name, item_id, timeout=0.35
            )
            if status == "row":
                clicked = self._click_open_take_row(
                    item_name,
                    item_id,
                    snapshot,
                    menu,
                    row,
                    sx,
                    sy,
                    left,
                    top,
                    width,
                    height,
                    probe_speed,
                )
                if clicked is None:
                    # Menu vanished or its rows changed before the click;
                    # re-open it right away instead of wasting the loot wait.
                    if attempt + 1 >= attempts or not self._sleep(
                        self.rng.uniform(0.03, 0.08)
                    ):
                        return False
                    continue
                if not clicked:
                    return False
                if item is None:
                    return True
                # The character may have to walk to the drop after choosing
                # Take (common when the killed monster drifted a few tiles),
                # so scale the pickup confirmation window with the distance.
                distance = float(getattr(item, "distance", 0) or 0)
                pickup_timeout = max(3.0, min(8.0, 1.5 + 0.85 * distance))
                verified = self._verify_loot_picked(item, timeout=pickup_timeout)
                if not verified:
                    # Close any menu still open so the retry right-clicks
                    # cleanly.
                    self._cancel_open_loot_menu(sx, sy, left, top, width, height)
                return verified
            if status == "other":
                # A monster or another entity is under the cursor and the menu
                # has no Take row for our item (e.g. a cow standing on the
                # drop).  Cancel instead of blind-clicking a row or the ground.
                self._cancel_loot_menu(snapshot, menu, sx, sy, left, top, width, height)
                return False
            if bool(getattr(snapshot, "menu_supported", False)) or (
                snapshot is None and getattr(self, "feed", None) is not None
            ):
                # Current plugin exports menus but none was observed: the
                # right-click may not have registered or the menu closed
                # before the plugin sampled it.  Retry the right-click
                # quickly; never blind-click an offset row with this jar.
                if attempt + 1 >= attempts or not self._sleep(
                    self.rng.uniform(0.03, 0.08)
                ):
                    return False
                continue
            # OSRS/RuneLite context menu fallback for an older plugin jar (or
            # no Target Lens feed at all): top edge at the click, "Choose
            # Option" header ~19 px, then the first entry row at about
            # +23..+31 px.
            if snapshot is None and not self._sleep(
                self.rng.uniform(*self.policy.loot_menu_delay)
            ):
                return False
            click_x = min(left + width - 2, sx + self.rng.randint(12, 22))
            click_y = min(top + height - 2, sy + self.rng.randint(23, 31))
            clicked = self._fast_menu_click(click_x, click_y, probe_speed)
            if clicked and item is not None:
                distance = float(getattr(item, "distance", 0) or 0)
                pickup_timeout = max(3.0, min(8.0, 1.5 + 0.85 * distance))
                return self._verify_loot_picked(item, timeout=pickup_timeout)
            return clicked
        return False

    def _wait_and_loot(
        self,
        kx: int,
        ky: int,
        width: int,
        height: int,
        snapshot: FeedSnapshot | None = None,
    ) -> None:
        """Loot after a kill; optionally wait for drops and right-click Take."""
        if not getattr(self, "pickup_loot", True):
            return
        inventory = (
            getattr(snapshot, "inventory", None) if snapshot is not None else None
        )
        if inventory is not None and getattr(inventory, "full", False):
            if not getattr(self, "_loot_full_logged", False):
                self._loot_full_logged = True
                self.log(
                    "loot: inventory full - skipping drop pickup until after banking"
                )
            return
        self._loot_full_logged = False
        wait_enabled = bool(getattr(self, "wait_for_loot", False))
        try:
            timeout = max(0.0, float(getattr(self, "loot_wait_seconds", 5.0)))
        except (TypeError, ValueError):
            timeout = 5.0
        deadline = time.monotonic() + (timeout if wait_enabled else 0.0)
        while not self._stopping():
            before = self.stats.loots
            self._try_loot(kx, ky, width, height)
            picked = self.stats.loots > before
            if picked:
                if not wait_enabled or timeout <= 0.0:
                    return
                if not self._sleep(self.rng.uniform(0.32, 0.55)):
                    return
                # Give any remaining drops a brief moment, then stop waiting
                # once a poll finds nothing new (bounded retries, not forever).
                for _round in range(3):
                    if self._stopping() or time.monotonic() >= deadline:
                        return
                    if not self._sleep(self.rng.uniform(0.38, 0.65)):
                        return
                    before = self.stats.loots
                    self._try_loot(kx, ky, width, height)
                    if self.stats.loots == before:
                        return
                return
            if not wait_enabled or time.monotonic() >= deadline:
                return
            if not self._sleep(self.rng.uniform(0.32, 0.55)):
                return

    def _try_loot(self, kx: int, ky: int, width: int, height: int) -> None:
        """Pick up drops near the kill point using loot-DB hover words."""
        if not self.pickup_loot or self._inventory_full():
            return
        rect = self._refresh_offset()
        if rect is None or not self._focus_ok():
            return
        left, top = rect[0], rect[1]
        custom_loot = tuple(getattr(self, "loot_items", ()) or ())
        if self.monster == "any" and not custom_loot:
            if not self._loot_logged_missing:
                self._loot_logged_missing = True
                self.log(
                    "loot pickup skipped for 'any attackable monster' - pick a named "
                    "monster for the loot database or enter a custom loot item list"
                )
            return
        # Preferred: Target Lens item lens (names + tile click points), which
        # needs no captured item hover words.
        if self.use_plugin_feed:
            snapshot = self.feed.read()
            if snapshot is not None and snapshot.logged_in:
                self._try_loot_with_items(snapshot, kx, ky, left, top, width, height)
                return
        labels = tuple(self._loot_words)
        if not labels:
            if not self._loot_logged_missing:
                self._loot_logged_missing = True
                examples = self._loot_missing_examples()
                if custom_loot:
                    self.log(
                        f"no captured loot hover word templates for the custom list "
                        f"({', '.join(custom_loot)}) - capture e.g. "
                        f"{', '.join(examples)} with tools/capture_hover.py --name "
                        "<word>; Target Lens items are still looted by name"
                    )
                else:
                    self.log(
                        f"no loot hover word templates for {self.monster}'s drops yet "
                        f"(capture e.g. {', '.join(examples)} with "
                        "tools/capture_hover.py --name <word>); skipping loot pickup"
                    )
            return
        if not self._sleep(self.rng.uniform(*self.policy.loot_delay)):
            return
        # Minimap red dots are ground items: no red dot near the player -> no
        # loot here, so don't move the mouse over a grid of empty tiles.
        fallback_snapshot = self.feed.read() if self.use_plugin_feed else None
        if self.use_minimap:
            try:
                loot_frame = self.capture.grab()
            except RuntimeError:
                return
            if getattr(self, "_viewport_logical", False):
                dot_canvas: dict[str, object] = {}
                if (
                    fallback_snapshot is not None
                    and fallback_snapshot.canvas_screen is not None
                    and int(fallback_snapshot.canvas_w) > 0
                    and int(fallback_snapshot.canvas_h) > 0
                ):
                    dot_canvas = {
                        "canvas_offset": (
                            int(fallback_snapshot.canvas_screen[0]) - int(left),
                            int(fallback_snapshot.canvas_screen[1]) - int(top),
                        ),
                        "canvas_size": (
                            int(fallback_snapshot.canvas_w),
                            int(fallback_snapshot.canvas_h),
                        ),
                    }
                item_dots = detect_item_dots(
                    loot_frame,
                    self._effective_layout(fallback_snapshot),
                    **dot_canvas,
                )
            else:
                view, _cx, _cy, _cw, _ch = self._canvas_view(loot_frame, width, height)
                item_dots = detect_item_dots(view, self.layout)
            if not any(dot.distance <= self.minimap_item_radius for dot in item_dots):
                if self._loot_gate_logged < 3:
                    self._loot_gate_logged += 1
                    self.log(
                        "minimap shows no red item dot near the player - skipping loot probes"
                    )
                return
        exclude = self._layout_exclusions(fallback_snapshot, left, top, width, height)

        def excluded(px: int, py: int) -> bool:
            return any(x1 <= px < x2 and y1 <= py < y2 for x1, y1, x2, y2 in exclude)

        # Ground items lie on the tile where the monster died: probe a small
        # human-scale grid around the kill point (the hovered body point is
        # slightly above the tile).
        offsets = (
            (0, 12),
            (0, 24),
            (-12, 12),
            (12, 12),
            (0, 0),
            (-12, 24),
            (12, 24),
            (0, 36),
            (-24, 18),
            (24, 18),
            (0, -12),
            (-24, 30),
            (24, 30),
        )
        points: list[tuple[int, int]] = []
        for dx, dy in offsets:
            px, py = int(kx + dx), int(ky + dy)
            if 0 <= px < width and 0 <= py < height and not excluded(px, py):
                points.append((px, py))
        # Bright-gold coins piles are also found by colour and probed first.
        try:
            frame0 = self.capture.grab()
        except RuntimeError:
            frame0 = None
        if frame0 is not None:
            region = (
                max(0, kx - 120),
                max(0, ky - 100),
                min(width, kx + 120),
                min(height, ky + 100),
            )
            for blob in find_gold_blobs(frame0, region=region, exclude=exclude)[:2]:
                bcx, bcy = blob.center
                if all((bcx - px) ** 2 + (bcy - py) ** 2 >= 6**2 for px, py in points):
                    points.append((bcx, bcy))

        picked = 0
        max_pickups = 4
        for px, py in points:
            if picked >= max_pickups:
                break
            if self._stopping() or not self._focus_ok():
                return
            for _attempt in range(3):
                if picked >= max_pickups or self._stopping() or not self._focus_ok():
                    break
                if not self.mouse.hover(
                    px + left,
                    py + top,
                    speed=self.rng.uniform(*self.policy.loot_hover_speed),
                ):
                    return
                time.sleep(self.rng.uniform(*self.policy.loot_hover_settle))
                try:
                    check = self.capture.grab()
                except RuntimeError:
                    return
                result = self.verifier.verify(check, labels=labels)
                if result.matched and result.label is not None:
                    item = self._loot_words.get(result.label)
                    item_name = item.item if item is not None else result.label
                    if not self._click_loot_at(
                        px + left, py + top, left, top, width, height
                    ):
                        return
                    picked += 1
                    self.stats.loots += 1
                    mode_label = "lootlist" if custom_loot else self.loot_mode
                    self.log(
                        f"looted {item_name} at ({px},{py}) hover={result.score:.2f} "
                        f"[{mode_label}] (loot #{self.stats.loots})"
                    )
                    if not self._sleep(self.rng.uniform(*self.policy.post_loot)):
                        return
                    continue  # the same tile may hold more drops (bones + coins)
                break

    def _click_fresh_npc(self, npc_index: int) -> tuple[bool, str]:
        """Re-hover and click a live NPC at its current feed position.

        Used during a fight/navigation when the first click did not engage the
        NPC (walk-only click, or the monster moved while walking).  Always
        confirms the tooltip right before clicking so a retry cannot click
        ground.  Returns ``(clicked, npc_name)``.
        """
        snapshot = self.feed.read()
        if snapshot is None or not snapshot.logged_in:
            return False, ""
        npc = next((n for n in snapshot.npcs if n.index == npc_index), None)
        if (
            npc is None
            or npc.dead
            or not npc.reachable
            or (npc.hit is None and npc.screen_hit is None)
        ):
            return False, npc.name if npc is not None else ""
        if not self._focus_ok():
            return False, npc.name
        rect = self._refresh_offset()
        if rect is None:
            return False, npc.name
        left, top, width, height = rect
        mapping = self._feed_mapping(snapshot, left, top)
        point = mapping.frame_point(hit=npc.hit, screen_hit=npc.screen_hit)
        screen_point = mapping.screen_point(hit=npc.hit, screen_hit=npc.screen_hit)
        cx, cy, cw, ch = self._canvas_rect(width, height)
        if (
            point is None
            or screen_point is None
            or not (cx <= point[0] < cx + cw and cy <= point[1] < cy + ch)
        ):
            return False, npc.name
        exclude = self._layout_exclusions(snapshot, left, top, width, height)
        if in_zones(point[0], point[1], exclude):
            return False, npc.name
        sx = int(screen_point[0]) + self.rng.randint(-2, 2)
        sy = int(screen_point[1]) + self.rng.randint(-2, 2)
        speed = max(2.8, float(getattr(self.scanner, "probe_speed", 1.2)) * 1.5)
        if not self.mouse.hover(sx, sy, speed=speed):
            return False, npc.name
        if not self._sleep(self.rng.uniform(0.055, 0.09)):
            return False, npc.name
        try:
            frame = self.capture.grab()
        except RuntimeError:
            return False, npc.name
        result = self.verifier.verify(frame, labels=self._verify_labels())
        if not (result.matched and result.label is not None):
            if not self._sleep(self.rng.uniform(0.035, 0.06)):
                return False, npc.name
            try:
                frame = self.capture.grab()
            except RuntimeError:
                return False, npc.name
            result = self.verifier.verify(frame, labels=self._verify_labels())
        if not (result.matched and result.label is not None):
            return False, npc.name
        if not self.mouse.click_current(
            "left",
            dwell=(0.035, 0.065),
            hold=self.policy.hold,
        ):
            return False, npc.name
        self._last_combat_at = time.monotonic()
        return True, npc.name

    def _fight_and_loot(
        self,
        kx: int,
        ky: int,
        width: int,
        height: int,
        npc_index: int | None = None,
    ) -> None:
        """Watch the target, retry a missed attack, and loot when it is gone.

        With the Target Lens feed the clicked NPC is tracked by index.  The
        plugin also exports the player's current target
        (``player.targeting_index``); if the player is not interacting with the
        clicked NPC (a walk-only click, or the monster moved while navigating),
        the bot re-clicks the monster at its fresh position.  This method does
        **not** time out and move on while the target is alive/aggroed: the
        next monster is only considered after this one is dead/gone.
        """
        start = time.monotonic()
        if npc_index is not None and self.use_plugin_feed:
            tracked_index = npc_index
            tracked_name = self.monster_display
            next_wait = self.rng.uniform(0.22, 0.34)
            engaged = False
            last_pos: tuple[int, int] | None = None
            last_move_at = start
            last_retry_at = 0.0
            retries = 0
            while not self._stopping():
                if not self._sleep(next_wait):
                    return
                if self._stopping():
                    return
                if getattr(self, "hwnd", None) is not None:
                    rect = self._refresh_offset()
                    if rect is not None:
                        self._note_window_geometry(rect)
                snapshot = self.feed.read()
                if snapshot is None or not snapshot.logged_in:
                    break
                if self._check_death(snapshot):
                    return
                by_index = {item.index: item for item in snapshot.npcs}
                npc = by_index.get(tracked_index)
                player = snapshot.player
                targeting = player.targeting_index if player is not None else None
                now = time.monotonic()
                # If the player is actually interacting with another live enemy
                # (overlapping monsters at the click point, or auto-retaliate),
                # adopt it as the target being killed instead of switching away
                # to re-click a different monster mid-combat.
                if (
                    targeting is not None
                    and targeting >= 0
                    and targeting != tracked_index
                ):
                    actual = by_index.get(targeting)
                    if (
                        actual is not None
                        and not actual.dead
                        and (actual.attackable or actual.category == "enemy")
                    ):
                        self.log(
                            f"combat: tracking actual target {actual.name} "
                            f"#{targeting} (clicked #{tracked_index})"
                        )
                        tracked_index = targeting
                        tracked_name = actual.name
                        npc = actual
                        self._lock_target(targeting)
                        engaged = True
                        self._last_combat_at = now
                        last_pos = None
                        last_move_at = now
                        retries = 0
                        next_wait = self.rng.uniform(0.18, 0.30)
                        continue
                    if actual is None or actual.dead:
                        # Interacting with an NPC not currently exported/dead:
                        # wait for it to clear or die; never start another fight.
                        next_wait = self.rng.uniform(0.18, 0.30)
                        continue
                if npc is None:
                    if targeting == tracked_index:
                        # Still interacting even though the NPC is missing from
                        # the feed: keep waiting rather than starting another.
                        next_wait = self.rng.uniform(0.18, 0.30)
                        continue
                    elapsed = time.monotonic() - start
                    self._last_combat_at = time.monotonic()
                    self._record_kill()
                    self._clear_target_lock(tracked_index)
                    self.log(
                        f"{tracked_name} gone after {elapsed:.1f}s "
                        f"- assuming kill #{self.stats.kills} (runelite feed)"
                    )
                    self._wait_and_loot(kx, ky, width, height, snapshot=snapshot)
                    return
                if npc.dead:
                    elapsed = time.monotonic() - start
                    self._last_combat_at = time.monotonic()
                    self._record_kill()
                    self._clear_target_lock(tracked_index)
                    self.log(
                        f"{tracked_name} gone after {elapsed:.1f}s "
                        f"- assuming kill #{self.stats.kills} (runelite feed)"
                    )
                    self._wait_and_loot(kx, ky, width, height, snapshot=snapshot)
                    return
                if targeting is None:
                    # Older plugin without player.targeting: wait until the
                    # tracked NPC is dead/gone (never move on while alive).
                    next_wait = self.rng.uniform(0.2, 0.36)
                    continue
                if targeting == tracked_index:
                    self._last_combat_at = now
                    if not engaged:
                        engaged = True
                        self.log(
                            f"attack engaged on {npc.name} #{tracked_index} "
                            f"(targeting confirmed, dist {npc.distance})"
                        )
                    next_wait = self.rng.uniform(0.18, 0.30)
                    continue
                # Not targeting this NPC: either walking to it or the click
                # did not start an attack (walked to the spot / monster moved).
                if engaged:
                    engaged = False
                if not npc.reachable:
                    # Do not switch to another monster while this one is alive.
                    next_wait = self.rng.uniform(0.25, 0.40)
                    continue
                pos = (player.world_x, player.world_y) if player is not None else None
                if last_pos is None or (pos is not None and pos != last_pos):
                    last_pos = pos
                    last_move_at = now
                stationary_for = now - last_move_at
                close_enough = npc.distance <= 1
                if close_enough:
                    # Adjacent but not attacking: re-click quickly.
                    stationary_for = max(stationary_for, now - start)
                should_retry = stationary_for >= (0.45 if close_enough else 0.70)
                cooldown = 0.85 if retries < 5 else 1.5
                if should_retry and now - last_retry_at >= cooldown:
                    last_retry_at = now
                    clicked, name = self._click_fresh_npc(tracked_index)
                    if clicked:
                        retries += 1
                        self.stats.attacks += 1
                        self.log(
                            f"attack retry #{self.stats.attacks} on {name} "
                            f"#{tracked_index} at dist {npc.distance} - click did not engage"
                        )
                        last_pos = None
                        last_move_at = time.monotonic()
                    else:
                        next_wait = self.rng.uniform(0.14, 0.22)
                        continue
                next_wait = self.rng.uniform(0.12, 0.20)
                continue
            if self._stopping():
                return
            # Feed vanished mid-fight: hover-tooltip polling takes over until
            # the target is no longer under the cursor (no early abandon).
        next_wait = self.rng.uniform(0.62, 0.95)
        gone = False
        while not self._stopping():
            if not self._sleep(next_wait):
                return
            if self._stopping():
                return
            if getattr(self, "use_plugin_feed", False) and self._check_death(
                self.feed.read()
            ):
                return
            rect = self._refresh_offset()
            if rect is None or not self._focus_ok():
                return
            left, top, width, height = rect
            if not self.mouse.hover(kx + left, ky + top):
                return
            if not self._sleep(self.rng.uniform(*self.policy.retry_hover_settle)):
                return
            try:
                frame = self.capture.grab()
            except RuntimeError:
                return
            result = self.verifier.verify(frame, labels=self._verify_labels())
            if not result.matched:
                gone = True
                break
            # Still the target at this spot: keep waiting for the kill; do not
            # move on to attack another monster while this one is alive.
            next_wait = self.rng.uniform(*self.policy.retry_wait)
        if not gone:
            return
        elapsed = time.monotonic() - start
        self._last_combat_at = time.monotonic()
        self._record_kill()
        self._clear_target_lock()
        self.log(
            f"{self.monster_display} gone after {elapsed:.1f}s "
            f"- assuming kill #{self.stats.kills}"
        )
        self._wait_and_loot(kx, ky, width, height)

    def _reach_fail_counts(self, frame: np.ndarray) -> tuple[int, int]:
        """Count ``I can't reach that!`` lines in the (logical) chatbox."""
        watcher = getattr(self, "chat_watcher", None)
        if watcher is None:
            return (0, 0)
        snapshot = None
        if getattr(self, "use_plugin_feed", False):
            try:
                snapshot = self.feed.read()
            except Exception:  # noqa: BLE001 - optional telemetry
                snapshot = None
        layout = self._effective_layout(snapshot)
        canvas_offset: tuple[int, int] | None = None
        canvas_size: tuple[int, int] | None = None
        rect = self._refresh_offset()
        if (
            rect is not None
            and snapshot is not None
            and snapshot.canvas_screen is not None
            and int(getattr(snapshot, "canvas_w", 0) or 0) > 0
            and int(getattr(snapshot, "canvas_h", 0) or 0) > 0
        ):
            cw, ch = int(snapshot.canvas_w), int(snapshot.canvas_h)
            ox = int(snapshot.canvas_screen[0]) - int(rect[0])
            oy = int(snapshot.canvas_screen[1]) - int(rect[1])
            if ox >= 0 and oy >= 0 and ox + cw <= rect[2] and oy + ch <= rect[3]:
                canvas_offset = (ox, oy)
                canvas_size = (cw, ch)
        try:
            return watcher.reach_fail_counts(
                frame,
                layout,
                canvas_offset=canvas_offset,
                canvas_size=canvas_size,
            )
        except TypeError:
            # Older/custom watcher objects only accept (frame, layout).
            return watcher.reach_fail_counts(frame, self.layout)

    def _handle_target(
        self,
        target: VerifiedTarget,
        width: int,
        height: int,
    ) -> bool:
        """Verify and click a target; returns True when a click was sent.

        For Target Lens targets the same NPC is followed across short retries
        using its fresh feed position and hover-tooltip re-verification before
        falling back to target selection.  This keeps a moving monster locked
        instead of hopping between viable targets.
        """
        if target.source == "lensbox":
            reaction = self.rng.uniform(0.04, 0.10)
            dwell = (
                max(0.025, self.policy.dwell[0] * 0.5),
                max(0.045, self.policy.dwell[1] * 0.5),
            )
        else:
            reaction = self._reaction_delay()
            dwell = self.policy.dwell
        if not self._sleep(reaction):
            return False
        if not self._focus_ok():
            return False
        follow_feed = bool(target.npc_index is not None and self.use_plugin_feed)
        attempts = 4 if follow_feed else 1
        for attempt in range(attempts):
            if attempt and not self._sleep(self.rng.uniform(0.04, 0.08)):
                return False
            click_x, click_y = target.x, target.y
            before_frame: np.ndarray | None = None
            verified_before = False
            if follow_feed:
                fresh_snapshot = self.feed.read()
                if self._check_death(fresh_snapshot):
                    return False
                fresh_npc = (
                    next(
                        (
                            npc
                            for npc in fresh_snapshot.npcs
                            if npc.index == target.npc_index
                        ),
                        None,
                    )
                    if fresh_snapshot is not None and fresh_snapshot.logged_in
                    else None
                )
                if (
                    fresh_npc is None
                    or fresh_npc.dead
                    or not fresh_npc.reachable
                    or not self._within_kill_radius(
                        fresh_snapshot,
                        fresh_npc.world_x,
                        fresh_npc.world_y,
                        fresh_npc.plane,
                    )
                ):
                    self._clear_target_lock(target.npc_index)
                    self.log(
                        f"target #{target.npc_index} gone/unreachable/outside kill "
                        "radius/engaged by another player - skipping click"
                    )
                    return False
                if self._feed_combat_target(fresh_snapshot) is not None:
                    self.log(
                        f"player is already in combat - skipping click on "
                        f"target #{target.npc_index}"
                    )
                    return False
                rect = self._refresh_offset()
                if rect is None:
                    return False
                left, top = rect[0], rect[1]
                point = self._feed_frame_point(fresh_snapshot, fresh_npc, left, top)
                if point is None:
                    if attempt + 1 < attempts:
                        continue
                    self._clear_target_lock(target.npc_index)
                    self.log(
                        f"target #{target.npc_index} moved before click - re-acquiring"
                    )
                    return False
                exclusions = self._layout_exclusions(
                    fresh_snapshot, left, top, width, height
                )
                if getattr(self, "_viewport_logical", False):
                    in_bounds = 0 <= point[0] < width and 0 <= point[1] < height
                else:
                    cx, cy, cw, ch = self._canvas_rect(width, height)
                    in_bounds = cx <= point[0] < cx + cw and cy <= point[1] < cy + ch
                if not in_bounds or in_zones(point[0], point[1], exclusions):
                    if attempt + 1 < attempts:
                        continue
                    self._clear_target_lock(target.npc_index)
                    self.log(
                        f"target #{target.npc_index} moved before click - re-acquiring"
                    )
                    return False
                moved = math.hypot(point[0] - target.x, point[1] - target.y)
                if moved > 3.5 or attempt > 0:
                    hover_x, hover_y = left + point[0], top + point[1]
                    speed = max(
                        2.8,
                        float(getattr(self.scanner, "probe_speed", 1.2)) * 1.5,
                    )
                    if not self.mouse.hover(hover_x, hover_y, speed=speed):
                        return False
                    if not self._sleep(self.rng.uniform(0.045, 0.08)):
                        return False
                    try:
                        before_frame = self.capture.grab()
                    except RuntimeError:
                        before_frame = None
                    if before_frame is None:
                        if attempt + 1 < attempts:
                            continue
                        return False
                    still_there = self.verifier.verify(
                        before_frame, labels=self._verify_labels()
                    )
                    if not (still_there.matched and still_there.label is not None):
                        if not self._sleep(self.rng.uniform(0.035, 0.06)):
                            return False
                        try:
                            before_frame = self.capture.grab()
                        except RuntimeError:
                            before_frame = None
                        if before_frame is not None:
                            still_there = self.verifier.verify(
                                before_frame, labels=self._verify_labels()
                            )
                    if not (
                        before_frame is not None
                        and still_there.matched
                        and still_there.label is not None
                    ):
                        if attempt + 1 < attempts:
                            continue
                        self._clear_target_lock(target.npc_index)
                        self.log(
                            f"target #{target.npc_index} moved before click - "
                            "re-acquiring"
                        )
                        return False
                    click_x, click_y = point
                    verified_before = True
                else:
                    click_x, click_y = point
            if not verified_before:
                if before_frame is None:
                    try:
                        before_frame = self.capture.grab()
                    except RuntimeError:
                        before_frame = None
                if before_frame is not None:
                    still_there = self.verifier.verify(
                        before_frame, labels=self._verify_labels()
                    )
                    if not (still_there.matched and still_there.label is not None):
                        if not self._sleep(self.rng.uniform(0.035, 0.06)):
                            return False
                        try:
                            before_frame = self.capture.grab()
                        except RuntimeError:
                            before_frame = None
                        if before_frame is not None:
                            still_there = self.verifier.verify(
                                before_frame, labels=self._verify_labels()
                            )
                    if before_frame is not None and not (
                        still_there.matched and still_there.label is not None
                    ):
                        if attempt + 1 < attempts:
                            continue
                        self._clear_target_lock(target.npc_index)
                        self.log(
                            f"target moved before the click at ({click_x},{click_y}) "
                            "- re-acquiring"
                        )
                        return False
            before_counts = (
                self._reach_fail_counts(before_frame)
                if before_frame is not None
                else None
            )
            if not self.mouse.click_current("left", dwell=dwell, hold=self.policy.hold):
                self.log("click aborted (mouse guard)")
                return False
            self._confirm_target_lock(target.npc_index)
            self._last_combat_at = time.monotonic()
            self.stats.attacks += 1
            self.log(
                f"attack #{self.stats.attacks} on verified {self.monster_display} at "
                f"({click_x},{click_y}) [source, hover={target.hover_score:.2f}, "
                f"probes={target.probes}]"
            )
            # Reachability: OSRS prints "I can't reach that!" when no path exists.
            if not self._sleep(self.rng.uniform(0.30, 0.42)):
                return True
            have_after = False
            try:
                after_frame = self.capture.grab()
                have_after = True
            except RuntimeError:
                after_frame = None
            if have_after and after_frame is not None:
                after_counts = self._reach_fail_counts(after_frame)
                if self.chat_watcher.new_reach_failure(before_counts, after_counts):
                    self._unreachable.append(
                        (float(click_x), float(click_y), time.monotonic() + 60.0)
                    )
                    self.log(
                        f"unreachable {self.monster_display} at ({click_x},{click_y}) - "
                        "'I can't reach that!' (skipping that spot for 60s)"
                    )
                    return True
            self._fight_and_loot(
                click_x, click_y, width, height, npc_index=target.npc_index
            )
            return True
        return False

    # ----------------------------------------------------------------------- run
    def run(
        self, duration: float | None = None, max_attacks: int | None = None
    ) -> BotStats:
        """Run the loop for ``duration`` seconds, ``max_attacks`` clicks or until F12."""
        if getattr(self, "timer", None) is None:
            self.timer = RunTimer()
        self.timer.start()
        self.stats = BotStats(
            started_at=self.timer.started_at,
            timer=self.timer,
        )
        self._startup_camera_done = not self.rotate_camera_start
        self._startup_pitch_target = None
        self._camera_rotation_next_at = 0.0
        self._start_world = None
        self._last_window_rect = None
        self._target_lock_index = None
        self._target_lock_fails = 0
        self._stop_at = time.monotonic() + float(duration) if duration else 0.0
        self._last_combat_at = 0.0
        self._break_wait_logged = False
        self._hop_wait_logged = False
        self._kills_since_bank = 0
        self._bank_disabled = False
        self._bank_return_home = None
        self._last_selection_clear = 0.0
        self.breaks = BreakScheduler(self.rng, self.policy)
        self.world_hops = WorldHopScheduler(self.world_hop_every_minutes)
        idle_scans = 0
        if self.bank_after_kills > 0:
            self.log(
                f"banking: automatic nearest-bank trip after "
                f"{self.bank_after_kills} kill(s) or when the inventory is full"
            )
        self.log(
            f"bot loop started (target: {self.monster_display}) - press F12 to stop"
        )
        if self.use_plugin_feed and self.feed.read() is None:
            self.log(
                target_lens_inactive_warning(
                    "combat uses Target Lens for enemy, inventory and bank "
                    "telemetry and is using the screen-CV fallback until the "
                    "feed is active"
                )
            )
        if self.pickup_loot:
            if getattr(self, "loot_items", ()):
                names = ", ".join(self.loot_items)
                self.log(f"loot list [custom]: {names}")
                if self._loot_missing:
                    missing = ", ".join(item.hover_word for item in self._loot_missing)
                    self.log(
                        f"screen CV fallback has no hover word templates for: {missing} "
                        "(Target Lens feed items are matched by name; capture hover "
                        "words with tools/capture_hover.py --name <word> for screen-only CV)"
                    )
            elif self.monster == "any":
                self.log(
                    "loot pickup skipped for 'any attackable monster' - pick a named "
                    "monster for the loot database or enter a custom loot item list"
                )
            elif self._loot_pickable:
                names = ", ".join(
                    f"{item.item} ({item.hover_word})" for item in self._loot_pickable
                )
                self.log(f"loot pickup [{self.loot_mode}]: {names}")
            else:
                examples = self._loot_missing_examples()
                self.log(
                    f"loot pickup enabled [{self.loot_mode}] but no hover word templates "
                    f"match {self.monster}'s drops yet; capture {', '.join(examples)} "
                    "with tools/capture_hover.py --name <word>"
                )
        else:
            self.log("loot pickup disabled")
        if self.pickup_loot and getattr(self, "wait_for_loot", False):
            self.log(
                f"loot wait: waiting up to {self.loot_wait_seconds:g}s for drops; "
                "right-click -> Take before the next fight"
            )
        if self.kill_radius > 0:
            self.log(
                f"kill radius: only monsters within {self.kill_radius:g} tiles of "
                "the starting position are attacked (0 = no limit); reachable "
                "targets only; 'I can't reach that!' spots are blacklisted"
            )
        else:
            self.log(
                "kill radius: unlimited; 'I can't reach that!' spots are blacklisted"
            )
        if self.use_plugin_feed:
            self.log(
                f"RuneLite Target Lens feed: {self.feed.path} "
                "(used automatically when fresh; screen CV fallback if absent)"
            )
        if self.realistic_search:
            self.log(
                f"search style: realistic - {REALISTIC_MAX_PROBES} hover checks per look "
                f"on the most plausible candidates (escalating to "
                f"{REALISTIC_MAX_ESCALATED_PROBES} + colour scan after empty looks), "
                "failed spots cached 20-40s, gentle camera turns instead of sweeping"
            )
        else:
            self.log("search style: thorough - probes up to max probes per scan")
        if self.realistic_search and self.use_minimap:
            steering = (
                "arrow keys toward yellow NPC dots"
                if self.require_foreground
                else "posted middle-button drag toward yellow NPC dots"
            )
            self.log(
                f"minimap sensing: yellow NPC dots within {self.minimap_near_radius:.0f}px "
                f"(front cone +-{self.minimap_front_deg:.0f} deg) steer the camera ({steering}); "
                f"NPC dots projected onto the viewport (scale {self._minimap_scale:.1f} x"
                f" {self._minimap_scale_y:.1f} px/minimap px, adapted per axis from "
                "verified hits) are hover-checked first; "
                f"after {PATROL_AFTER_LOOKS} empty looks the camera is rotated to look "
                "for monsters (the player is never walked around - only monsters within "
                "the kill radius of the starting position are attacked); red item dots "
                "gate loot probes"
            )
        elif self.realistic_search:
            self.log("minimap sensing disabled")
        try:
            while not self._stopping():
                if max_attacks is not None and self.stats.attacks >= int(max_attacks):
                    break
                if self.use_plugin_feed and self._check_death(self.feed.read()):
                    break
                if self.world_hops.due():
                    hop_snapshot = self.feed.read() if self.use_plugin_feed else None
                    if self._check_death(hop_snapshot):
                        break
                    if self._long_break_blocked(hop_snapshot):
                        if not getattr(self, "_hop_wait_logged", False):
                            self._hop_wait_logged = True
                            self.log(
                                "world hop timer waiting for combat/logout delay to clear"
                            )
                        if not self._sleep(0.25):
                            break
                        continue
                    self._hop_wait_logged = False
                    self.world_hops.take()
                    self.log(
                        f"world hop timer: hopping to a new world "
                        f"(every {self.world_hop_every_minutes:g} min)"
                    )
                    if self._take_world_hop() is None:
                        self.log("world hop failed - continuing on current world")
                    else:
                        self._target_lock_index = None
                        self._target_lock_fails = 0
                        self._start_world = None
                        self._last_combat_at = 0.0
                    continue
                if self.long_breaks.due():
                    break_snapshot = self.feed.read() if self.use_plugin_feed else None
                    if self._long_break_blocked(break_snapshot):
                        if not getattr(self, "_break_wait_logged", False):
                            self._break_wait_logged = True
                            self.log(
                                "scheduled break waiting for combat/logout delay to clear"
                            )
                        if not self._sleep(0.25):
                            break
                        continue
                    self._break_wait_logged = False
                    length = self.long_breaks.take()
                    self.stats.breaks += 1
                    after_lo, after_hi = self.long_breaks.after_range
                    for_lo, for_hi = self.long_breaks.for_range
                    self.log(
                        f"taking a scheduled break for {length / 60.0:.1f} min "
                        f"(configured {for_lo:g}-{for_hi:g} min; "
                        f"next break in {after_lo:g}-{after_hi:g} min)"
                    )
                    if not self._take_long_break(length):
                        break
                    self.log("break finished - resuming")
                    if self.world_hop_after_break:
                        self.log("world hop: hopping to a new world after break")
                        if self._take_world_hop() is not None:
                            self.world_hops.take()
                            self._target_lock_index = None
                            self._target_lock_fails = 0
                            self._start_world = None
                            self._last_combat_at = 0.0
                        else:
                            self.log(
                                "world hop after break failed - continuing on "
                                "current world"
                            )
                    continue
                if not self._focus_ok():
                    if not self._sleep(0.5):
                        break
                    continue
                rect = self._refresh_offset()
                if rect is None:
                    if not self._sleep(0.5):
                        break
                    continue
                if self._note_window_geometry(rect):
                    if not self._sleep(0.25):
                        break
                    continue
                width, height = rect[2], rect[3]
                left, top = rect[0], rect[1]
                if not self._startup_camera_done:
                    if self._rotate_camera_at_start():
                        if not self._sleep(self.rng.uniform(0.18, 0.30)):
                            break
                        continue
                    if not self._sleep(0.15):
                        break
                    continue
                self.stats.scans += 1
                feed_active = False
                feed_snapshot: FeedSnapshot | None = None
                if self.use_plugin_feed:
                    feed_snapshot = self.feed.read()
                    if self._check_death(feed_snapshot):
                        break
                    feed_active = bool(
                        feed_snapshot is not None and feed_snapshot.logged_in
                    )
                exclude = self._layout_exclusions(
                    feed_snapshot, left, top, width, height
                )
                if feed_active and feed_snapshot is not None:
                    self._remember_start(feed_snapshot)
                if feed_active and not self._feed_active:
                    self._feed_active = True
                    self._feed_inactive_warn_at = 0.0
                    self.log(
                        f"RuneLite Target Lens feed active: "
                        f"{len(feed_snapshot.npcs)} attackable NPC"
                        f"{'s' if len(feed_snapshot.npcs) != 1 else ''} visible"
                    )
                    if (
                        feed_snapshot is not None
                        and feed_snapshot.player is not None
                        and feed_snapshot.player.targeting_index is None
                    ):
                        self.log(
                            "WARNING: Target Lens plugin is outdated (feed has no "
                            "player.targeting) - restart RuneLite from the Jagex "
                            "Launcher to load the new jar; attack confirmation/retry "
                            "is disabled until then"
                        )
                elif not feed_active and self.use_plugin_feed:
                    self._feed_active = False
                    now_warn = time.monotonic()
                    if now_warn - getattr(self, "_feed_inactive_warn_at", 0.0) >= 10.0:
                        self._feed_inactive_warn_at = now_warn
                        self.log(
                            target_lens_inactive_warning(
                                "combat is using the screen-CV fallback "
                                "(slower; hover tooltips required) until the "
                                "Target Lens feed is active"
                            )
                        )
                if feed_active:
                    if (
                        feed_snapshot is not None
                        and self._feed_combat_target(feed_snapshot) is not None
                    ):
                        # Already interacting with/approaching a live monster:
                        # finish that fight before acquiring another target.
                        if not self._sleep(self.rng.uniform(0.15, 0.25)):
                            break
                        continue
                    if self._try_bank():
                        if not self._sleep(self.rng.uniform(0.35, 0.70)):
                            break
                        continue
                    if self._maybe_occasional_camera_rotation():
                        if not self._sleep(self.rng.uniform(0.18, 0.30)):
                            break
                        continue
                    # Fast path: no double-frame motion capture or 0.1 s wait.
                    # The lens-box scanner re-reads the feed and grabs a fresh
                    # viewport frame for every probe itself.
                    feed_budget = (
                        min(
                            REALISTIC_MAX_ESCALATED_PROBES,
                            REALISTIC_MAX_PROBES + 2 * max(0, self._empty_looks - 1),
                        )
                        if self.realistic_search
                        else self.scanner.max_probes
                    )
                    target, boxes_seen = self._find_target_from_lens_boxes(
                        min(2, feed_budget)
                    )
                    lens_target_seen = bool(
                        getattr(self, "_last_lens_target_seen", False)
                    )
                    if target is None and (not boxes_seen or not lens_target_seen):
                        target = self._find_target_with_feed(feed_budget)
                    self.stats.probes = self.scanner.probes
                    if target is not None:
                        idle_scans = 0
                        self._empty_looks = 0
                        clicked = self._handle_target(target, width, height)
                        if not clicked:
                            # Target moved/gone before the click or the click
                            # aborted: re-scan immediately instead of pausing
                            # between kills, so we do not keep chasing stale
                            # targets.
                            continue
                        if not self._between_kill_pause():
                            break
                        continue
                    if (
                        boxes_seen
                        and lens_target_seen
                        and time.monotonic()
                        - getattr(self, "_last_selection_clear", 0.0)
                        > 3.0
                        and self._clear_selected_item()
                    ):
                        self._last_selection_clear = time.monotonic()
                        self.log(
                            "attack: hover tooltips did not show Attack - cleared "
                            "any selected item (Escape) and retrying"
                        )
                        if not self._sleep(self.rng.uniform(0.12, 0.22)):
                            break
                        continue
                    if feed_snapshot is not None and self._try_open_gate(
                        feed_snapshot, left, top, width, height, exclude
                    ):
                        if not self._sleep(self.rng.uniform(0.7, 1.1)):
                            break
                        continue
                    idle_scans += 1
                    self._empty_looks += 1
                    self._feed_idle_wait(idle_scans)
                    continue
                if self._try_bank():
                    if not self._sleep(self.rng.uniform(0.35, 0.70)):
                        break
                    continue
                if self._maybe_occasional_camera_rotation():
                    if not self._sleep(self.rng.uniform(0.18, 0.30)):
                        break
                    continue
                try:
                    prev_frame = self.capture.grab()
                except RuntimeError:
                    if not self._sleep(0.4):
                        break
                    continue
                # Two frames ~0.1 s apart: changed pixels reveal moving monsters.
                if not self._sleep(self.rng.uniform(0.07, 0.12)):
                    break
                try:
                    frame = self.capture.grab()
                except RuntimeError:
                    frame = prev_frame
                # Minimap sensing (realistic style): only hover when a yellow
                # NPC dot is near the player, and steer the camera toward it
                # with arrow keys instead of moving the mouse across scenery.
                minimap_on = self.use_minimap and self.realistic_search
                nearest_npc: MinimapDot | None = None
                npc_dots: list[MinimapDot] = []
                priority: list[Candidate] = []
                canvas_cx, canvas_cy, canvas_cw, canvas_ch = self._canvas_rect(
                    width, height
                )
                ax, ay = player_anchor(None, canvas_cw, canvas_ch)
                anchor = (float(canvas_cx + ax), float(canvas_cy + ay))
                if minimap_on:
                    dot_canvas: dict[str, object] = {}
                    if (
                        feed_snapshot is not None
                        and feed_snapshot.canvas_screen is not None
                        and int(feed_snapshot.canvas_w) > 0
                        and int(feed_snapshot.canvas_h) > 0
                    ):
                        dot_canvas = {
                            "canvas_offset": (
                                int(feed_snapshot.canvas_screen[0]) - int(left),
                                int(feed_snapshot.canvas_screen[1]) - int(top),
                            ),
                            "canvas_size": (
                                int(feed_snapshot.canvas_w),
                                int(feed_snapshot.canvas_h),
                            ),
                        }
                    npc_dots = detect_npc_dots(
                        frame,
                        self._effective_layout(feed_snapshot),
                        **dot_canvas,
                    )
                    nearest_npc, npc_in_front = choose_npc_dot(
                        npc_dots,
                        self.minimap_near_radius,
                        self.minimap_front_deg,
                    )
                    if nearest_npc is None or not npc_in_front:
                        # No NPC dot near the player, or the nearest one is
                        # outside the camera's front cone: steer toward it
                        # (arrow keys in cursor mode, posted middle-drag in
                        # background mode) instead of hovering empty scenery.
                        self._empty_looks += 1
                        idle_scans += 1
                        self._search_behavior(
                            idle_scans, 0, nearest_npc, minimap_active=True
                        )
                        continue
                    priority = project_npc_candidates(
                        npc_dots,
                        width,
                        height,
                        scale=self._minimap_scale,
                        scale_y=self._minimap_scale_y,
                        near_radius=self.minimap_near_radius,
                        max_distance=self.kill_radius * 40.0
                        if self.kill_radius > 0
                        else 0.0,
                        exclude=exclude,
                        anchor=anchor,
                        limit=12,
                    )
                # Template matching is deliberately skipped before hover probing:
                # it costs ~1 s per frame, during which goblins and the camera
                # move and the probe candidates go stale.  The colour candidates
                # are computed from this fresh frame and verified by the tooltip.
                hits: list[Detection] = []
                if self.use_templates and self.monster == "goblin":
                    hits = self.vision.find_goblins(
                        frame, exclude=exclude, threshold=self.template_min_score
                    )
                probe_budget = None
                include_color = True
                if self.realistic_search:
                    probe_budget = min(
                        REALISTIC_MAX_ESCALATED_PROBES,
                        REALISTIC_MAX_PROBES + 2 * max(0, self._empty_looks - 1),
                    )
                    # The multi-scale colour scan costs ~0.9 s per look; keep
                    # the fast motion-only path while 4 probes suffice and
                    # add colour candidates once several looks came up empty.
                    include_color = self._empty_looks >= 2
                target = self.scanner.find_target(
                    frame,
                    exclude=exclude,
                    template_hits=hits,
                    prev_frame=prev_frame,
                    labels=self._verify_labels(),
                    stop=self._stopping,
                    candidate_filter=self._candidate_filter(width, height),
                    max_probes=probe_budget,
                    on_reject=self._note_rejected,
                    probe_gap=(0.07, 0.15) if self.realistic_search else (0.0, 0.0),
                    prefer_motion=self.realistic_search,
                    include_color=include_color,
                    priority_candidates=priority,
                )
                self.stats.probes = self.scanner.probes
                if target is None:
                    idle_scans += 1
                    self._empty_looks += 1
                    probes_this_look = 1 if self.realistic_search else 0
                    self._search_behavior(
                        idle_scans,
                        probes_this_look,
                        nearest_npc,
                        minimap_active=minimap_on,
                    )
                    continue
                idle_scans = 0
                self._empty_looks = 0
                if minimap_on and npc_dots:
                    self._learn_minimap_scale(npc_dots, target, width, height, anchor)
                self._handle_target(target, width, height)
                # Short human pause between kills (occasionally a longer one).
                if not self._between_kill_pause():
                    break
        except KeyboardInterrupt:
            self.log("interrupted by Ctrl+C")
        finally:
            self.log("stopped: " + self.stats.summary())
        return self.stats
