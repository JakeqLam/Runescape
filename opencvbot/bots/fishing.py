"""Fishing bot: fish any reachable Target Lens fishing spot and bank when full.

The Target Lens plugin exports every visible fishing-spot NPC as category
``fishing`` with its world position, screen click point, actions (Net, Big net,
Bait, Lure, Cage, Harpoon, ...) and reachability.  The bot:

* picks a reachable visible fishing spot from the live feed (sticky on the
  current spot while it remains valid, otherwise another nearby spot - covers
  all fishing spot types without location-specific configuration);
* clicks it with humanised timing and waits for ``player.targeting`` (or a
  known fishing animation) to confirm the cast actually started;
* keeps fishing while the spot remains, switching to the newly moved spot
  when it relocates or disappears, and stops casting once the inventory fills;
* uses the same dynamic banking path as combat: nearest walkable bank via the
  WaspLib web graph (closed gates/doors opened, smooth camera turn toward
  off-screen gates), click a reachable bank booth, Deposit inventory, close,
  and web-walk back to the recorded fishing spot;
* honours scheduled long breaks (logout before, login after), short idle
  breaks, occasional opt-in left/right camera rotation, human mouse paths and
  PlayerSense reaction/pause/mouse-speed traits.
"""

from __future__ import annotations

import math
import os
import random
import time
from typing import Any

from opencvbot import input as wininput
from opencvbot import webwalk, win32
from opencvbot.antiban import BreakScheduler, LongBreakScheduler
from opencvbot.banking import (
    AutoBank,
    bank_close_point,
    bank_deposit_point,
    bank_grid_changed,
    bank_grid_image,
    bank_icon_template,
    bank_quantity_point,
    bank_scroll_point,
    find_bank_booth,
    find_bank_interior_box,
    match_bank_icon,
    nearest_bank,
)
from opencvbot.bots.base import (
    BotRunContext,
    BotSpec,
    OptionField,
    Tally,
    make_input,
)
from opencvbot.camera import (
    CAMERA_PITCH_UNITS_PER_DRAG_PX,
    startup_pitch_target,
)
from opencvbot.layout import inventory_slot_center, is_fixed_classic_snapshot
from opencvbot.minimap import CAMERA_DEG_PER_SECOND
from opencvbot.plugin_feed import (
    FeedInventoryItem,
    FeedNpc,
    FeedSnapshot,
    TargetFeed,
)
from opencvbot.viewport import wrap_for_canvas

SPOT_ACTIONS: tuple[str, ...] = (
    "any",
    "Small net",
    "Big net",
    "Bait",
    "Lure",
    "Cage",
    "Harpoon",
    "Use-rod",
)
_FISHING_ACTION_WORDS = frozenset(
    {
        "net",
        "small net",
        "big net",
        "bait",
        "lure",
        "cage",
        "harpoon",
        "use-rod",
        "fish",
        "fish here",
    }
)
#: OSRS labels differ from short menu names: the small-net spot action is
#: "Small net" (not "Net").  Saved filter values use the short alias too.
_ACTION_ALIASES: dict[str, tuple[str, ...]] = {
    "net": ("small net", "net"),
    "small net": ("small net", "net"),
    "big net": ("big net",),
    "bait": ("bait",),
    "lure": ("lure",),
    "cage": ("cage",),
    "harpoon": ("harpoon",),
    "use-rod": ("use-rod",),
}
#: OSRS fishing player animations used as a fallback when the feed's
#: ``player.targeting`` is unavailable (old plugin jar).
FISHING_ANIMATIONS = frozenset({618, 619, 620, 621, 622, 623})

_OCCASIONAL_CAMERA_MAX_ROTATION_DEG = 180.0
_OCCASIONAL_CAMERA_INTERVAL = (55.0, 160.0)


def is_fishing_spot(npc: FeedNpc) -> bool:
    """True for any Target Lens fishing-spot NPC (all spot/action types)."""
    category = str(getattr(npc, "category", "") or "").lower()
    if category == "fishing":
        return True
    name = str(getattr(npc, "name", "") or "").lower()
    if "fishing" in name:
        return True
    for action in getattr(npc, "actions", ()) or ():
        normalized = str(action).strip().lower()
        if normalized in _FISHING_ACTION_WORDS or normalized.startswith("fish"):
            return True
    return False


def spot_matches_action(npc: FeedNpc, action: str) -> bool:
    """Whether ``npc`` offers the requested fishing action filter."""
    wanted = str(action or "any").strip().lower()
    if wanted in ("", "any", "all"):
        return True
    aliases = _ACTION_ALIASES.get(wanted, (wanted,))
    for raw in getattr(npc, "actions", ()) or ():
        offered = str(raw).strip().lower()
        for alias in aliases:
            if offered == alias or offered.startswith(alias + " "):
                return True
    return False


#: Known OSRS fishing tool/supply item ids (kept in inventory while banking).
FISHING_TOOL_IDS = frozenset(
    {
        301,  # Lobster pot
        303,  # Small fishing net
        305,  # Big fishing net
        307,  # Fishing rod
        309,  # Fly fishing rod
        311,  # Harpoon
        313,  # Fishing bait
        314,  # Feather
        1585,  # Oily fishing rod
        6667,  # Fishbowl
        10087,  # Fishing explosive
        11323,  # Barbarian rod
        11970,  # Karambwan vessel
        11972,  # Karambwan vessel (filled?)
        21028,  # Dragon harpoon
        21031,  # Infernal harpoon
        22100,  # Pearl fishing rod
        22102,  # Pearl fly fishing rod
        22104,  # Pearl barbarian rod
        22106,  # Pearl harpoon
        23822,  # Crystal harpoon
        23824,  # Crystal harpoon (active?)
    }
)
_FISHING_TOOL_TERMS: tuple[str, ...] = (
    "fishing net",
    "small net",
    "big net",
    "fishing rod",
    "fly fishing rod",
    "barbarian rod",
    "oily fishing rod",
    "pearl fishing rod",
    "pearl fly fishing rod",
    "pearl barbarian rod",
    "harpoon",
    "lobster pot",
    "karambwan vessel",
    "fishing explosive",
    "fishbowl",
    "fishing bait",
    "feather",
    "bait",
)


def is_fishing_tool_item(item: FeedInventoryItem) -> bool:
    """True for fishing tools/supplies that must never be banked."""
    if int(getattr(item, "item_id", -1)) in FISHING_TOOL_IDS:
        return True
    name = str(getattr(item, "name", "") or "").strip().lower()
    if not name:
        return False
    return any(term in name for term in _FISHING_TOOL_TERMS)


def fishing_spot_screen_point(
    snapshot: FeedSnapshot,
    npc: FeedNpc,
    fallback_origin: tuple[int, int] | None = None,
) -> tuple[int, int] | None:
    """Logical screen click point for a fishing spot from the feed."""
    point = getattr(npc, "screen_hit", None)
    if point is not None:
        return int(point[0]), int(point[1])
    hit = getattr(npc, "hit", None)
    if hit is None:
        return None
    origin = getattr(snapshot, "canvas_screen", None) or fallback_origin
    if origin is None:
        return None
    return int(hit[0]) + int(origin[0]), int(hit[1]) + int(origin[1])


#: Relative positions inside a fishing spot's projected hull used as extra
#: click points when the hull-centre click did not start fishing (another
#: player or scenery can overlap the centre pixel).
_SPOT_HULL_CLICK_FRACTIONS: tuple[tuple[float, float], ...] = (
    (0.50, 0.68),
    (0.38, 0.58),
    (0.62, 0.58),
    (0.50, 0.78),
)


def fishing_spot_click_points(
    snapshot: FeedSnapshot,
    npc: FeedNpc,
    fallback_origin: tuple[int, int] | None = None,
) -> list[tuple[int, int]]:
    """Ordered screen click points for a fishing spot.

    The first point is the plugin's exact ``screen_hit`` (hull centre); the
    remaining points sit inside the projected hull near the ripple so a retry
    can dodge a player model or scenery overlapping the centre.
    """
    points: list[tuple[int, int]] = []
    primary = fishing_spot_screen_point(snapshot, npc, fallback_origin)
    if primary is not None:
        points.append(primary)
    hull = getattr(npc, "hull", None)
    origin = getattr(snapshot, "canvas_screen", None) or fallback_origin
    if hull is not None and origin is not None:
        hx, hy, hw, hh = (int(value) for value in hull)
        if hw > 0 and hh > 0:
            for fx, fy in _SPOT_HULL_CLICK_FRACTIONS:
                point = (
                    int(origin[0]) + round(hx + hw * fx),
                    int(origin[1]) + round(hy + hh * fy),
                )
                if all(
                    abs(point[0] - old[0]) > 2 or abs(point[1] - old[1]) > 2
                    for old in points
                ):
                    points.append(point)
    return points


def is_fishing_spot_reachable(snapshot: FeedSnapshot, npc: FeedNpc) -> bool:
    """True when the spot is reachable or has a reachable adjacent shore tile.

    Fishing spots themselves sit on water/unwalkable tiles, so a strict
    footprint reachability flag can be false even when the player is standing
    on the bank right next to the spot.  Accept the spot when the plugin says
    reachable or any tile within fishing-interaction range (2 tiles
    Chebyshev) is in the live reachability grid.
    """
    if getattr(npc, "reachable", True):
        return True
    reach = getattr(snapshot, "reach", None)
    checker = getattr(reach, "tile_reachable", None) if reach is not None else None
    if not callable(checker):
        return False
    wx, wy = int(npc.world_x), int(npc.world_y)
    for dy in range(-2, 3):
        for dx in range(-2, 3):
            if checker(wx + dx, wy + dy) is True:
                return True
    return False


def fishing_spot_candidates(
    snapshot: FeedSnapshot,
    action: str = "any",
    *,
    fallback_origin: tuple[int, int] | None = None,
    ignore_indices: frozenset[int] | set[int] | tuple[int, ...] = (),
) -> list[tuple[FeedNpc, tuple[int, int]]]:
    """All reachable, on-screen fishing spots matching the action filter."""
    out: list[tuple[FeedNpc, tuple[int, int]]] = []
    ignored = {int(index) for index in ignore_indices}
    for npc in getattr(snapshot, "npcs", ()) or ():
        if int(npc.index) in ignored:
            continue
        if not is_fishing_spot(npc):
            continue
        if getattr(npc, "dead", False):
            continue
        if not is_fishing_spot_reachable(snapshot, npc):
            continue
        if not spot_matches_action(npc, action):
            continue
        point = fishing_spot_screen_point(snapshot, npc, fallback_origin)
        if point is None:
            continue
        out.append((npc, point))
    return out


def select_fishing_spot(
    snapshot: FeedSnapshot,
    action: str = "any",
    *,
    current_index: int | None = None,
    fallback_origin: tuple[int, int] | None = None,
    rng: random.Random | None = None,
    ignore_indices: frozenset[int] | set[int] | tuple[int, ...] = (),
) -> tuple[FeedNpc, tuple[int, int]] | None:
    """Choose a fishing spot; keep the sticky current one while valid."""
    candidates = fishing_spot_candidates(
        snapshot,
        action,
        fallback_origin=fallback_origin,
        ignore_indices=ignore_indices,
    )
    if not candidates:
        return None
    if current_index is not None:
        for npc, point in candidates:
            if npc.index == current_index:
                return npc, point
    candidates.sort(key=lambda item: (int(item[0].distance), int(item[0].index)))
    nearest = int(candidates[0][0].distance)
    # Small anti-pattern choice among nearby equally-close spots.
    pool = [item for item in candidates[:4] if int(item[0].distance) <= nearest + 1]
    if rng is not None and len(pool) > 1:
        return rng.choice(pool)
    return candidates[0]


def is_fishing_active(
    snapshot: FeedSnapshot,
    selected_index: int | None = None,
) -> bool:
    """True when the player is actively fishing (not just a stale target).

    OSRS can keep ``player.targeting`` on the last fishing spot even after the
    fishing animation stops (e.g. after a level-up or when the spot moves).
    Require a live animation as well as the targeting match so the bot notices
    an idle character and re-casts.
    """
    player = getattr(snapshot, "player", None)
    if player is None:
        return False
    animation = int(getattr(player, "animation", -1) or -1)
    targeting = getattr(player, "targeting_index", None)
    targeting_spot = False
    if targeting is not None:
        for npc in getattr(snapshot, "npcs", ()) or ():
            if int(npc.index) == int(targeting) and is_fishing_spot(npc):
                targeting_spot = True
                break
    if targeting_spot and animation > 0:
        return True
    if selected_index is not None and animation > 0:
        for npc in getattr(snapshot, "npcs", ()) or ():
            if int(npc.index) == int(selected_index) and is_fishing_spot(npc):
                if animation in FISHING_ANIMATIONS:
                    return True
                if int(getattr(npc, "animation", 0) or 0) > 0:
                    return True
    return False


class _FishingRunner:
    """Stateful fishing/banking runner shared by the bot and unit tests."""

    def __init__(
        self,
        options: dict[str, Any],
        ctx: BotRunContext,
        *,
        mouse: Any,
        capture: Any,
        transform: Any,
        feed: Any,
    ) -> None:
        self.options = options
        self.ctx = ctx
        self.mouse = mouse
        self.capture = capture
        self.transform = transform
        self.feed = feed
        self.log = ctx.log
        self.rng = ctx.rng
        self.policy = ctx.policy
        self.action = str(options.get("spot_action") or "any").strip()
        raw_bank = options.get("bank_when_full", True)
        self.bank_when_full = (
            raw_bank
            if isinstance(raw_bank, bool)
            else str(raw_bank).strip().lower() not in {"", "0", "false", "no", "off"}
        )
        raw_camera = options.get("rotate_camera_start", True)
        self.rotate_camera_start = (
            raw_camera
            if isinstance(raw_camera, bool)
            else str(raw_camera).strip().lower() not in {"", "0", "false", "no", "off"}
        )
        self._startup_camera_done = not self.rotate_camera_start
        self.tally = Tally(
            label="casts",
            started_at=0.0,
            timer=ctx.timer,
        )
        self.home: tuple[float, float, int] | None = None
        self.selected_index: int | None = None
        self.awaiting_index: int | None = None
        self.awaiting_until = 0.0
        self.next_cast_at = 0.0
        self.last_used: int | None = None
        self.bank_retry_at = 0.0
        self.bank_return_home: tuple[float, float] | None = None
        self.camera_rotation_next_at = time.monotonic() + self.rng.uniform(
            *_OCCASIONAL_CAMERA_INTERVAL
        )
        self._log_at: dict[str, float] = {}
        self._bank_disabled_logged = False
        self._full_logged = False
        self.fishing_was_active = False
        # Per-spot cast failure state: repeated misses on one spot (e.g. an
        # occluded click point with another player standing in front) make the
        # bot vary the click point inside the hull, then skip that spot for a
        # while instead of hammering it forever.
        self.spot_failures: dict[int, int] = {}
        self.spot_fail_tiles: dict[int, tuple[int, int]] = {}
        self.spot_skip_until: dict[int, float] = {}

    # ------------------------------------------------------------------ logging
    def _log_throttled(self, key: str, message: str, interval: float = 8.0) -> None:
        now = time.monotonic()
        if now - self._log_at.get(key, 0.0) >= interval:
            self._log_at[key] = now
            self.log(message)

    def _layout(self, snapshot: FeedSnapshot | None) -> str:
        requested = str(getattr(self.ctx, "layout", "auto") or "auto").lower()
        if requested != "auto":
            return requested
        if snapshot is not None:
            resized = getattr(snapshot, "is_resized", None)
            if resized is not None:
                return "fixed" if resized is False else "resizable"
        return "auto"

    # ------------------------------------------------------------------ geometry
    def _logical_rect(self) -> tuple[int, int, int, int] | None:
        rect = win32.get_client_rect(self.ctx.hwnd)
        if rect is None:
            return None
        return self.transform.logical_client_rect(rect)

    def _fallback_canvas_origin(self) -> tuple[int, int] | None:
        origin = getattr(self.transform, "_canvas_screen", None)
        if origin is None:
            return None
        return int(origin[0]), int(origin[1])

    def _slot_layout(self, snapshot: FeedSnapshot) -> str:
        layout = self._layout(snapshot)
        if layout in ("fixed", "resizable"):
            return layout
        return "fixed" if is_fixed_classic_snapshot(snapshot) else "resizable"

    def _inventory_template(
        self, frame: Any, snapshot: FeedSnapshot, slot: int
    ) -> Any | None:
        """Crop a reference icon template from an inventory slot on screen."""
        rect = self._logical_rect()
        canvas = getattr(snapshot, "canvas_screen", None)
        if rect is None or canvas is None or frame is None:
            return None
        canvas_w = int(getattr(snapshot, "canvas_w", 0) or 0)
        canvas_h = int(getattr(snapshot, "canvas_h", 0) or 0)
        if canvas_w <= 0 or canvas_h <= 0:
            return None
        try:
            cx, cy = inventory_slot_center(
                canvas_w, canvas_h, int(slot), layout=self._slot_layout(snapshot)
            )
        except ValueError:
            return None
        frame_center = (
            int(canvas[0]) - int(rect[0]) + int(cx),
            int(canvas[1]) - int(rect[1]) + int(cy),
        )
        return bank_icon_template(frame, frame_center)

    def _focus_ok(self) -> bool:
        hwnd = int(self.ctx.hwnd)
        if win32.is_minimized(hwnd):
            self._log_throttled(
                "minimized",
                "RuneLite window is minimized - restore it so the bot can "
                "capture the game and verify tooltips (background mode "
                "still needs the game visible)",
                4.0,
            )
            return False
        if self.ctx.background:
            if win32.is_cursor_in_window(hwnd):
                self._log_throttled(
                    "cursor",
                    "real cursor is over the RuneLite window - background bot "
                    "paused; move the cursor off the game window to resume",
                    4.0,
                )
                return False
            return True
        if win32.is_foreground(hwnd):
            return True
        foreground = win32.foreground_window()
        if foreground and win32.get_window_pid(foreground) == os.getpid():
            return False
        win32.focus_window(hwnd)
        return win32.is_foreground(hwnd)

    # ------------------------------------------------------------------ camera
    def _current_camera_yaw(self) -> int | None:
        try:
            snapshot = self.feed.read()
        except Exception:  # noqa: BLE001 - optional feed
            return None
        if snapshot is None or not getattr(snapshot, "logged_in", False):
            return None
        return getattr(snapshot, "camera_yaw", None)

    def _current_camera_pitch(self) -> int | None:
        try:
            snapshot = self.feed.read()
        except Exception:  # noqa: BLE001 - optional feed
            return None
        if snapshot is None or not getattr(snapshot, "logged_in", False):
            return None
        return getattr(snapshot, "camera_pitch", None)

    def _send_camera_tilt(self, pixels: float) -> bool:
        """Tilt the camera: real middle-drag or posted drag (no yaw change)."""
        if pixels == 0.0 or not self._focus_ok():
            return False
        if not self.ctx.background:
            drag = getattr(self.mouse, "middle_drag", None)
            if drag is None:
                return False
            rect = self._logical_rect()
            if rect is None:
                return False
            left, top, width, height = rect
            start_x = left + int(width * self.rng.uniform(0.50, 0.56))
            if pixels > 0:
                start_y = top + int(height * self.rng.uniform(0.20, 0.25))
            else:
                start_y = top + int(height * self.rng.uniform(0.75, 0.80))
            return bool(drag(start_x, start_y, 0, round(pixels)))
        tilt = getattr(self.mouse, "tilt_camera", None)
        if tilt is None:
            return False
        direction = 1 if pixels > 0 else -1
        return bool(tilt(direction, abs(pixels)))

    def _rotate_camera_at_start(self) -> bool:
        """Set the same mid-angle (~57 deg) camera pitch as the combat bot.

        Halfway between third-person (1024) and top-down (4160) is 2592 with a
        random +/-5 deg offset.  Uses Target Lens ``camera_pitch`` feedback in
        a closed loop; without telemetry it clamps low then raises to target.
        No horizontal turn is made.
        """
        if self._startup_camera_done or not self.rotate_camera_start:
            return False
        target_pitch, offset_deg = startup_pitch_target(self.rng)
        current = self._current_camera_pitch()
        drags = 0
        final_pitch: int | None = None
        if current is not None:
            for _attempt in range(4):
                error = target_pitch - current
                if abs(error) <= 60:
                    break
                pixels = max(
                    8.0,
                    min(300.0, abs(error) / CAMERA_PITCH_UNITS_PER_DRAG_PX),
                )
                signed = pixels if error > 0 else -pixels
                if not self._send_camera_tilt(signed):
                    if drags == 0:
                        return False
                    break
                drags += 1
                if not self.ctx.sleep(self.rng.uniform(0.18, 0.28)):
                    return False
                updated = self._current_camera_pitch()
                if updated is None:
                    break
                current = updated
            final_pitch = current
        else:
            if not self._send_camera_tilt(-380.0):
                return False
            drags += 1
            if not self.ctx.sleep(self.rng.uniform(0.20, 0.30)):
                return False
            up_units = max(1.0, target_pitch - 160.0)
            pixels = max(
                8.0,
                min(300.0, up_units / CAMERA_PITCH_UNITS_PER_DRAG_PX),
            )
            if not self._send_camera_tilt(pixels):
                return False
            drags += 1
            if not self.ctx.sleep(self.rng.uniform(0.18, 0.28)):
                return False
        self._startup_camera_done = True
        self.camera_rotation_next_at = time.monotonic() + self.rng.uniform(
            *_OCCASIONAL_CAMERA_INTERVAL
        )
        how = "posted middle-drag" if self.ctx.background else "real middle-drag"
        offset_text = f"{offset_deg:+.1f} deg"
        if final_pitch is not None:
            self.log(
                f"startup: setting mid-angle camera pitch {final_pitch} "
                f"(target {target_pitch}, {offset_text} offset, {how})"
            )
        else:
            self.log(
                f"startup: setting mid-angle camera pitch ~{target_pitch} "
                f"({offset_text} offset, {how})"
            )
        return True

    def _rotate_camera_with_arrow_keys(
        self, angle_deg: float, direction: int
    ) -> tuple[bool, int | None, int | None]:
        """Smoothly hold LEFT/RIGHT for the calculated turn (no pitch tilt)."""
        if angle_deg <= 0.0 or direction == 0:
            return False, None, None
        if not self._focus_ok() or self.ctx.stopping():
            return False, None, None
        key = wininput.VK_RIGHT if direction > 0 else wininput.VK_LEFT
        hwnd = int(self.ctx.hwnd)
        previous_fg = win32.foreground_window()
        restore_fg = int(previous_fg) if previous_fg != hwnd else 0
        sent_any = False
        key_is_down = False
        start_yaw: int | None = None
        try:
            if not win32.is_foreground(hwnd):
                if not win32.focus_window(hwnd):
                    return False, start_yaw, start_yaw
                if not self.ctx.sleep(self.rng.uniform(0.05, 0.09)):
                    return False, start_yaw, start_yaw
                if not win32.is_foreground(hwnd):
                    return False, start_yaw, start_yaw
            start_yaw = self._current_camera_yaw()
            hold = max(0.05, min(6.0, float(angle_deg) / CAMERA_DEG_PER_SECOND))
            wininput.key_down(key)
            key_is_down = True
            sent_any = True
            deadline = time.monotonic() + hold
            while time.monotonic() < deadline:
                if self.ctx.stopping():
                    break
                if not win32.is_foreground(hwnd):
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
                except Exception as exc:  # noqa: BLE001
                    self.log(f"camera: arrow key release failed ({exc})")
            if restore_fg and win32.foreground_window() == hwnd:
                try:
                    win32.focus_window(restore_fg)
                except Exception:  # noqa: BLE001
                    self._log_throttled(
                        "restore_fg",
                        "camera: could not restore previous foreground window",
                        10.0,
                    )

    def _rotate_camera_towards(self, world_x: float, world_y: float) -> bool:
        """Turn toward an off-screen gate/door before webwalk tries to open it."""
        try:
            snapshot = self.feed.read()
        except Exception:  # noqa: BLE001
            return False
        if snapshot is None or not getattr(snapshot, "logged_in", False):
            return False
        player = getattr(snapshot, "player", None)
        if player is None or snapshot.camera_yaw is None:
            return False
        dx = float(world_x) - float(player.world_x)
        dy = float(world_y) - float(player.world_y)
        vx, vy = webwalk.world_to_minimap_delta(dx, dy, snapshot.camera_yaw)
        bearing = math.degrees(math.atan2(vx, -vy))
        if abs(bearing) < 4.0:
            return True
        direction = 1 if bearing > 0 else -1
        angle = min(_OCCASIONAL_CAMERA_MAX_ROTATION_DEG, abs(bearing))
        sent, _before, _after = self._rotate_camera_with_arrow_keys(angle, direction)
        if sent:
            side = "right" if direction > 0 else "left"
            self.log(
                f"webwalk: rotated camera {side} {angle:.0f} deg via {side} arrow "
                f"key to face gate/door at ({world_x:.0f},{world_y:.0f})"
            )
        return sent

    def _maybe_occasional_camera_rotation(self) -> bool:
        if not getattr(self.ctx, "occasional_camera_rotation", False):
            return False
        now = time.monotonic()
        if now < self.camera_rotation_next_at:
            return False
        if not self._focus_ok():
            self.camera_rotation_next_at = now + 12.0
            return False
        direction = 1 if self.rng.choice((True, False)) else -1
        angle_deg = self.rng.uniform(1.0, _OCCASIONAL_CAMERA_MAX_ROTATION_DEG)
        sent, before_yaw, after_yaw = self._rotate_camera_with_arrow_keys(
            angle_deg, direction
        )
        self.camera_rotation_next_at = now + self.rng.uniform(
            *_OCCASIONAL_CAMERA_INTERVAL
        )
        if not sent:
            self.camera_rotation_next_at = now + 12.0
            return False
        side = "right" if direction > 0 else "left"
        yaw_text = ""
        if before_yaw is not None and after_yaw is not None:
            yaw_text = f" (yaw {before_yaw} -> {after_yaw})"
        self.log(
            f"camera: occasional rotation {side} {angle_deg:.1f} deg via "
            f"{side} arrow key{yaw_text}"
        )
        return True

    # ------------------------------------------------------------------ banking
    def _bank_box(
        self,
    ) -> tuple[tuple[int, int, int, int], tuple[int, int, int, int]] | None:
        rect = self._logical_rect()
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
        return self._bank_box() is not None

    def _auto_open_bank(self) -> bool:
        for attempt in range(4):
            if self.ctx.stopping() or not self._focus_ok():
                return False
            if not self.ctx.sleep(
                self.rng.uniform(0.90, 1.15)
                if attempt == 0
                else self.rng.uniform(0.75, 0.95)
            ):
                return False
            snapshot = self.feed.read()
            if snapshot is None or not snapshot.logged_in:
                return False
            if self._bank_ui_open():
                if not self.ctx.sleep(
                    self.policy.reaction_delay(self.rng) + self.rng.uniform(0.22, 0.38)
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
            if not self.ctx.sleep(self.policy.reaction_delay(self.rng)):
                return False
            self.log(
                f"banking: opening {booth.name} at ({booth.world_x},{booth.world_y})"
            )
            if not self.mouse.click(sx, sy):
                continue
            deadline = time.monotonic() + 2.4
            while time.monotonic() < deadline and not self.ctx.stopping():
                if not self.ctx.sleep(self.rng.uniform(0.07, 0.13)):
                    return False
                if self._bank_ui_open():
                    if not self.ctx.sleep(
                        self.policy.reaction_delay(self.rng)
                        + self.rng.uniform(0.22, 0.40)
                    ):
                        return False
                    if self._bank_ui_open():
                        return True
        return False

    @staticmethod
    def _item_key(name: str) -> str:
        return " ".join(str(name or "").strip().lower().split())

    def _inventory_tool_quantity(self, item_id: int, name: str) -> int:
        snapshot = self.feed.read()
        inventory = getattr(snapshot, "inventory", None)
        if inventory is None:
            return 0
        total = 0
        wanted_name = self._item_key(name)
        for item in getattr(inventory, "items", ()) or ():
            try:
                qty = max(1, int(getattr(item, "quantity", 1) or 1))
            except (TypeError, ValueError):
                qty = 1
            if int(item_id) > 0:
                if int(getattr(item, "item_id", 0) or 0) == int(item_id):
                    total += qty
            elif self._item_key(getattr(item, "name", "")) == wanted_name:
                total += qty
        return total

    def _click_bank_control(
        self,
        rect: tuple[int, int, int, int],
        point: tuple[int, int],
        *,
        jitter: tuple[int, int] = (1, 1),
    ) -> bool:
        sx = int(rect[0]) + int(point[0]) + self.rng.randint(-jitter[0], jitter[0])
        sy = int(rect[1]) + int(point[1]) + self.rng.randint(-jitter[1], jitter[1])
        return bool(self.mouse.click(sx, sy))

    def _set_bank_quantity_mode(self, mode: str) -> bool:
        info = self._bank_box()
        if info is None:
            return False
        rect, box = info
        if not self._click_bank_control(rect, bank_quantity_point(box, mode)):
            return False
        return self.ctx.sleep(self.rng.uniform(0.16, 0.28))

    def _capture_bank_view(
        self,
    ) -> tuple[tuple[int, int, int, int], tuple[int, int, int, int], Any] | None:
        """Capture the current frame and locate the open bank box in it."""
        rect = self._logical_rect()
        if rect is None:
            return None
        try:
            frame = self.capture.grab()
        except RuntimeError:
            return None
        if frame is None:
            return None
        box = find_bank_interior_box(frame)
        if box is None:
            return None
        return rect, box, frame

    def _find_bank_tool(self, template: Any):
        view = self._capture_bank_view()
        if view is None:
            return None
        rect, box, frame = view
        _score, center = match_bank_icon(frame, box, template)
        if center is None:
            return None
        return rect, box, frame, center

    def _scroll_bank_to_find(
        self, template: Any, direction: str, *, max_steps: int = 160
    ):
        view = self._capture_bank_view()
        if view is None:
            return None
        rect, box, frame = view
        previous = bank_grid_image(frame, box)
        for _step in range(max_steps):
            if self.ctx.stopping():
                return None
            if not self._click_bank_control(
                rect, bank_scroll_point(box, direction), jitter=(2, 2)
            ):
                return None
            if not self.ctx.sleep(self.rng.uniform(0.16, 0.26)):
                return None
            view = self._capture_bank_view()
            if view is None:
                return None
            rect, box, frame = view
            _score, center = match_bank_icon(frame, box, template)
            if center is not None:
                return rect, box, frame, center
            current = bank_grid_image(frame, box)
            if not bank_grid_changed(previous, current):
                return None
            previous = current
        return None

    def _locate_bank_tool(self, template: Any):
        """Find a fishing tool's icon in the visible bank grid (click-only)."""
        found = self._find_bank_tool(template)
        if found is not None:
            return found
        # The deposited item can sit below the visible rows in a large bank:
        # sweep the bank scrollbar (up to the top, then down to the bottom),
        # matching every visible view; no typing or bank search needed.
        found = self._scroll_bank_to_find(template, "up")
        if found is not None:
            return found
        return self._scroll_bank_to_find(template, "down")

    def _withdraw_tool_from_bank(
        self, item_id: int, name: str, quantity: int, template: Any
    ) -> bool:
        """Click a fishing tool's icon in the open bank and confirm it left."""
        need = max(1, int(quantity))
        located = self._locate_bank_tool(template)
        if located is None:
            self.log(f"banking: could not find {name} in the bank grid")
            return False
        for attempt in range(2):
            if attempt:
                located = self._find_bank_tool(template)
                if located is None:
                    break
            rect, _box, _frame, center = located
            if not self.ctx.sleep(self.rng.uniform(0.08, 0.15)):
                return False
            if not self._click_bank_control(rect, center, jitter=(6, 4)):
                return False
            deadline = time.monotonic() + 1.6
            while time.monotonic() < deadline and not self.ctx.stopping():
                if not self.ctx.sleep(self.rng.uniform(0.08, 0.14)):
                    return False
                if self._inventory_tool_quantity(item_id, name) >= need:
                    return True
        self.log(f"banking: bank withdraw of {name} was not confirmed in inventory")
        return False

    def _withdraw_fishing_tools(self, tools: list[Any]) -> bool:
        """Withdraw deposited fishing gear/supplies by clicking bank icons."""
        if not tools:
            return True
        if not self._bank_ui_open() and not self._auto_open_bank():
            return False
        any_stack = any(int(tool[2]) > 1 for tool in tools)
        stack_mode = False
        ok = True
        try:
            if any_stack:
                stack_mode = True
                if not self._set_bank_quantity_mode("all"):
                    ok = False
            if ok:
                for item_id, name, quantity, template in tools:
                    if self.ctx.stopping():
                        ok = False
                        break
                    if not self._withdraw_tool_from_bank(
                        item_id, name, quantity, template
                    ):
                        ok = False
                        break
        finally:
            if stack_mode and not self.ctx.stopping():
                self._set_bank_quantity_mode("1")
        if not ok:
            return False
        deadline = time.monotonic() + 1.2
        missing: list[tuple[str, int, int]] = []
        while time.monotonic() < deadline and not self.ctx.stopping():
            missing = [
                (name, quantity, self._inventory_tool_quantity(item_id, name))
                for item_id, name, quantity, _template in tools
                if self._inventory_tool_quantity(item_id, name) < max(1, int(quantity))
            ]
            if not missing:
                return True
            if not self.ctx.sleep(self.rng.uniform(0.10, 0.15)):
                break
        self.log(
            "banking: fishing gear missing after withdrawal: "
            + ", ".join(
                f"{name} (need {need}, have {have})" for name, need, have in missing
            )
        )
        return False

    def _auto_deposit_inventory(self) -> bool:
        """Deposit the whole inventory in one click, then take fishing gear back.

        ``Deposit inventory`` banks every item (fish and fishing gear) at once.
        Reference icons for the carried gear are cropped from the inventory
        before depositing; the gear is then found again among the visible bank
        grid cells by masked template matching and clicked to withdraw it, with
        scrollbar sweeps when the bank is taller than the visible rows (no
        typing or bank search).  Needs the Target Lens per-slot inventory export
        to know what gear was carried.
        """
        if not self._bank_ui_open():
            return False
        if not self.ctx.sleep(self.rng.uniform(0.24, 0.42)):
            return False
        snapshot = self.feed.read()
        inventory = getattr(snapshot, "inventory", None)
        items = tuple(getattr(inventory, "items", ()) or ())
        if inventory is None or (
            not items and int(getattr(inventory, "used", 0) or 0) > 0
        ):
            self.log(
                "banking: Target Lens feed has no inventory item details "
                "(restart RuneLite to load the updated plugin jar) - skipping "
                "deposit so fishing tools are not banked"
            )
            return False
        if not items:
            self.last_used = 0
            self.log("banking: inventory is already empty")
            return True
        tool_items = [item for item in items if is_fishing_tool_item(item)]
        tool_templates: dict[int, Any] = {}
        if tool_items:
            try:
                frame = self.capture.grab()
            except RuntimeError:
                frame = None
            if frame is None:
                self.log(
                    "banking: could not capture the inventory to record fishing "
                    "gear icons - skipping deposit so gear is not banked"
                )
                return False
            for item in tool_items:
                slot = int(getattr(item, "slot", -1) or 0)
                template = self._inventory_template(frame, snapshot, slot)
                if template is None:
                    self.log(
                        f"banking: could not record the bank icon for {item.name} "
                        "- skipping deposit so gear is not banked"
                    )
                    return False
                tool_templates[slot] = template
        tools: list[tuple[int, str, int, Any]] = []
        index_by_key: dict[tuple[int, str], int] = {}
        for item in tool_items:
            item_id = int(getattr(item, "item_id", 0) or 0)
            name = str(getattr(item, "name", "") or "")
            try:
                qty = max(1, int(getattr(item, "quantity", 1) or 1))
            except (TypeError, ValueError):
                qty = 1
            slot = int(getattr(item, "slot", -1) or 0)
            template = tool_templates.get(slot)
            if template is None:
                continue
            key = (item_id, self._item_key(name))
            if key in index_by_key:
                index = index_by_key[key]
                tool_id, tool_name, tool_qty, tool_template = tools[index]
                tools[index] = (tool_id, tool_name, tool_qty + qty, tool_template)
            else:
                index_by_key[key] = len(tools)
                tools.append((item_id, name, qty, template))
        if tools:
            names = ", ".join(name for _id, name, _quantity, _template in tools)
            self.log(
                f"banking: deposit all, then taking fishing gear back out: {names}"
            )
        info = self._bank_box()
        if info is None:
            return False
        rect, box = info
        button_x, button_y = bank_deposit_point(box)
        screen_x = int(rect[0]) + int(button_x)
        screen_y = int(rect[1]) + int(button_y)
        if not self.mouse.click(screen_x, screen_y):
            return False
        used_before = int(getattr(inventory, "used", len(items)) or len(items))
        used_last: int | None = used_before
        confirmed = False
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline and not self.ctx.stopping():
            if not self.ctx.sleep(self.rng.uniform(0.08, 0.14)):
                return False
            fresh = self.feed.read()
            fresh_inv = getattr(fresh, "inventory", None)
            if fresh_inv is None:
                continue
            used_last = int(getattr(fresh_inv, "used", 0) or 0)
            fresh_items = tuple(getattr(fresh_inv, "items", ()) or ())
            if used_last == 0 and not fresh_items:
                confirmed = True
                break
        if not confirmed:
            self.log(
                f"banking: inventory still has {used_last} item(s) after "
                "Deposit inventory"
            )
            return False
        self.last_used = 0
        self.log(
            f"banking: clicked Deposit inventory (deposited all {used_before} item(s))"
        )
        if not tools:
            return True
        if not self._withdraw_fishing_tools(tools):
            raise RuntimeError(
                "deposited all items but could not withdraw the fishing gear "
                "from the bank - stopping so the bot does not fish without its tool"
            )
        gear_text = ", ".join(
            f"{name} x{quantity}" if quantity > 1 else name
            for _id, name, quantity, _template in tools
        )
        fresh = self.feed.read()
        fresh_inv = getattr(fresh, "inventory", None)
        if fresh_inv is not None:
            self.last_used = int(getattr(fresh_inv, "used", 0) or 0)
        self.log(f"banking: fishing gear withdrawn: {gear_text}")
        return True

    def _auto_close_bank(self) -> bool:
        for attempt in range(3):
            info = self._bank_box()
            if info is None:
                return True
            if not self.ctx.sleep(self.policy.reaction_delay(self.rng)):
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
            if not self.ctx.sleep(
                self.policy.reaction_delay(self.rng) + self.rng.uniform(0.18, 0.32)
            ):
                return False
            if not self._bank_ui_open():
                return True
            if attempt == 1:
                self.log("banking: banking interface still open - retrying close")
        return not self._bank_ui_open()

    def _walk(
        self,
        goal_xy: tuple[float, float],
        snapshot: FeedSnapshot | None,
        *,
        tolerance: float = 2.5,
        timeout: float = 180.0,
    ) -> bool:
        return bool(
            webwalk.walk_to(
                goal_xy,
                mouse=self.mouse,
                get_rect=self._logical_rect,
                read_feed=self.feed.read,
                stop=self.ctx.stopping,
                sleep=self.ctx.sleep,
                log=self.log,
                focus_ok=self._focus_ok,
                layout=self._layout(snapshot),
                timeout=timeout,
                tolerance=tolerance,
                open_doors=True,
                rng=self.rng,
                rotate_towards=self._rotate_camera_towards,
            )
        )

    def _walk_home(
        self, home_xy: tuple[float, float], snapshot: FeedSnapshot | None
    ) -> bool:
        return self._walk(home_xy, snapshot, tolerance=2.5, timeout=210.0)

    def _resume_walk_home(self) -> bool:
        snapshot = self.feed.read()
        if snapshot is None or not snapshot.logged_in or not self._focus_ok():
            self.bank_retry_at = time.monotonic() + 30.0
            return False
        home_xy = self.bank_return_home
        if home_xy is None:
            return False
        self.log(
            "banking: resuming walk back to fishing spot "
            f"({home_xy[0]:.0f},{home_xy[1]:.0f})"
        )
        if not self._walk_home(home_xy, snapshot):
            self.bank_retry_at = time.monotonic() + 30.0
            self.log("banking: failed to walk back to the fishing spot - will retry")
            return False
        self.bank_return_home = None
        self.bank_retry_at = 0.0
        self.selected_index = None
        self.awaiting_index = None
        self.next_cast_at = time.monotonic() + self.rng.uniform(1.0, 2.0)
        self.log("bank trip finished - back at the fishing spot - resuming fishing")
        return True

    def _run_bank_trip(self, bank: AutoBank, home_xy: tuple[float, float]) -> bool:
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
        self.log(
            f"banking: web-walking to nearest bank {bank.name} at "
            f"({bank.goal[0]:.0f},{bank.goal[1]:.0f})"
        )
        if not self._walk(bank.goal, snapshot, tolerance=bank.tolerance, timeout=180.0):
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
        self.bank_return_home = home_xy
        if not self.ctx.sleep(self.rng.uniform(0.35, 0.65)):
            return False
        self.log(
            "banking: inventory deposited - web-walking back to fishing spot "
            f"({home_xy[0]:.0f},{home_xy[1]:.0f})"
        )
        if not self._walk_home(home_xy, snapshot):
            self.log("banking: failed to walk back to the fishing spot - will retry")
            return False
        self.bank_return_home = None
        self.selected_index = None
        self.awaiting_index = None
        self.next_cast_at = time.monotonic() + self.rng.uniform(1.0, 2.0)
        self.log(
            f"bank trip finished (auto {bank.key}, "
            f"{time.monotonic() - started:.0f}s) - resuming fishing"
        )
        return True

    def _try_bank(self, snapshot: FeedSnapshot) -> bool:
        if not self.bank_when_full:
            return False
        now = time.monotonic()
        if now < self.bank_retry_at:
            return False
        if self.bank_return_home is not None:
            return self._resume_walk_home()
        inventory = getattr(snapshot, "inventory", None)
        if inventory is None or not getattr(inventory, "full", False):
            return False
        player = getattr(snapshot, "player", None)
        if player is None or not snapshot.logged_in:
            return False
        if int(getattr(player, "plane", 0)) != 0:
            if not self._bank_disabled_logged:
                self._bank_disabled_logged = True
                self.log(
                    "banking: auto-bank only supports ground-floor areas - "
                    "banking disabled"
                )
            return False
        if self.home is None:
            self.home = (
                float(player.world_x),
                float(player.world_y),
                int(player.plane),
            )
        if int(self.home[2]) != 0:
            self.log("banking: start plane is not ground floor - aborting trip")
            self.bank_retry_at = now + 30.0
            return False
        home_xy = (float(self.home[0]), float(self.home[1]))
        reach = getattr(snapshot, "reach", None)
        chosen = nearest_bank(
            (float(player.world_x), float(player.world_y)),
            tile_reachable=getattr(reach, "tile_reachable", None),
            snapshot=snapshot,
        )
        if chosen is None:
            self.log(
                "banking: Target Lens feed unavailable - cannot pick a nearest bank yet"
            )
            self.bank_retry_at = now + 30.0
            return False
        bank, distance = chosen
        used = int(getattr(inventory, "used", 0) or 0)
        slots = int(getattr(inventory, "slots", 0) or 0)
        self.log(
            f"banking: inventory full ({used}/{slots} slots) - nearest bank "
            f"{bank.name} ({distance:.0f} tiles), dynamic trip"
        )
        if self._run_bank_trip(bank, home_xy):
            self.bank_retry_at = 0.0
            return True
        self.bank_retry_at = time.monotonic() + 30.0
        return False

    # ------------------------------------------------------------------ fishing
    def _update_inventory_counts(self, snapshot: FeedSnapshot) -> None:
        inventory = getattr(snapshot, "inventory", None)
        if inventory is None:
            return
        used = int(getattr(inventory, "used", 0) or 0)
        if self.last_used is None:
            self.last_used = used
        elif used > self.last_used:
            gained = used - self.last_used
            self.tally.bump("fish", gained)
            self.last_used = used
            self.ctx.record_progress(
                "fish",
                {
                    "fish": int(self.tally.items.get("fish", 0)),
                    "casts": self.tally.actions,
                },
            )
        elif used < self.last_used:
            self.last_used = used

    def _ignored_spot_indices(self, snapshot: FeedSnapshot) -> set[int]:
        """Spot indices temporarily skipped after repeated failed casts.

        Skips expire after a short cooldown; a spot that relocated to a new
        world tile gets a fresh try immediately (new click point/position).
        """
        now = time.monotonic()
        spots = {
            int(npc.index): npc
            for npc in getattr(snapshot, "npcs", ()) or ()
            if is_fishing_spot(npc)
        }
        for index in list(self.spot_failures):
            npc = spots.get(index)
            remembered = self.spot_fail_tiles.get(index)
            if (
                npc is not None
                and remembered is not None
                and (int(npc.world_x), int(npc.world_y)) != remembered
            ):
                self.spot_failures.pop(index, None)
                self.spot_fail_tiles.pop(index, None)
                self.spot_skip_until.pop(index, None)
        ignored: set[int] = set()
        for index, until in list(self.spot_skip_until.items()):
            if now >= until:
                self.spot_skip_until.pop(index, None)
                self.spot_failures.pop(index, None)
                self.spot_fail_tiles.pop(index, None)
            elif index in spots:
                ignored.add(index)
        return ignored

    def _clear_spot_failures(self, index: int | None) -> None:
        if index is None:
            return
        index = int(index)
        self.spot_failures.pop(index, None)
        self.spot_fail_tiles.pop(index, None)
        self.spot_skip_until.pop(index, None)

    def _click_spot(
        self,
        snapshot: FeedSnapshot,
        npc: FeedNpc,
        point: tuple[int, int],
    ) -> bool:
        # Refresh the feed right before the click so a moving spot uses its live
        # point; abort if it vanished or became unreachable/mismatched.
        fresh = self.feed.read()
        if fresh is None or not getattr(fresh, "logged_in", False):
            return False
        live_npc = None
        for candidate in getattr(fresh, "npcs", ()) or ():
            if int(candidate.index) == int(npc.index) and is_fishing_spot(candidate):
                live_npc = candidate
                break
        if live_npc is None or not is_fishing_spot_reachable(fresh, live_npc):
            return False
        if not spot_matches_action(live_npc, self.action):
            return False
        live_points = fishing_spot_click_points(
            fresh, live_npc, self._fallback_canvas_origin()
        )
        if not live_points:
            if point is None:
                return False
            live_points = [point]
        variant = int(self.spot_failures.get(int(live_npc.index), 0))
        sx, sy = live_points[variant % len(live_points)]
        sx += self.rng.randint(-2, 2)
        sy += self.rng.randint(-2, 2)
        if not self.ctx.sleep(self.policy.reaction_delay(self.rng)):
            return False
        if not self._focus_ok():
            return False
        action_text = (
            "/".join(str(a) for a in live_npc.actions[:2])
            if live_npc.actions
            else "fishing"
        )
        next_cast = self.tally.actions + 1
        self.log(
            f"fishing cast #{next_cast}: clicking {live_npc.name} "
            f"({action_text}) at ({live_npc.world_x},{live_npc.world_y})"
        )
        if not self.mouse.click(int(sx), int(sy)):
            self.log("fishing: click was not sent - retrying")
            return False
        self.tally.actions = next_cast
        self.tally.bump("spots")
        self.ctx.record_progress(
            "cast",
            {
                "casts": self.tally.actions,
                "spot": live_npc.name,
                "fish": int(self.tally.items.get("fish", 0)),
            },
        )
        self.selected_index = int(live_npc.index)
        self.awaiting_index = int(live_npc.index)
        self.awaiting_until = time.monotonic() + self.rng.uniform(2.8, 3.8)
        self.next_cast_at = self.awaiting_until + self.rng.uniform(0.35, 0.8)
        return True

    def run(self) -> Tally:
        ctx = self.ctx
        ctx.timer.start()
        self.tally.started_at = ctx.timer.started_at
        deadline = time.monotonic() + ctx.duration if ctx.duration else 0.0
        long_breaks = LongBreakScheduler(
            ctx.rng,
            break_after_minutes=ctx.break_after_minutes,
            break_for_minutes=ctx.break_for_minutes,
        )
        short_breaks = BreakScheduler(ctx.rng, ctx.policy)
        if self.bank_when_full:
            self.log(
                "banking: automatic nearest-bank trip when the inventory is full "
                "(web-walk, deposit, walk back)"
            )
        else:
            self.log(
                "banking: disabled - the bot stops casting when the inventory fills"
            )
        self.log(
            f"fishing started (all fishing spots; action filter: {self.action}) - "
            f"{'background' if ctx.background else 'cursor'} input, F12 stops"
        )
        idle_scans = 0
        while not ctx.stopping():
            if deadline and time.monotonic() >= deadline:
                break
            if ctx.max_actions and self.tally.actions >= ctx.max_actions:
                break
            if long_breaks.due():
                length = long_breaks.take()
                self.tally.bump("breaks")
                self.log(
                    f"taking a scheduled break for {length / 60.0:.1f} min "
                    f"(configured {ctx.break_for_minutes:g} min, random +/- 1-30 min)"
                )
                if not ctx.long_break(length, feed=self.feed):
                    break
                self.log("break finished - resuming")
                self.selected_index = None
                self.awaiting_index = None
                self.next_cast_at = time.monotonic() + self.rng.uniform(0.4, 0.9)
                continue
            if short_breaks.due():
                length = short_breaks.take()
                self.tally.bump("breaks")
                self.log(f"taking a short idle break ({length:.0f}s)")
                if not ctx.sleep(length):
                    break
                continue

            snapshot = self.feed.read()
            if snapshot is None or not snapshot.logged_in or snapshot.player is None:
                self._log_throttled(
                    "no_feed",
                    "fishing: Target Lens feed unavailable/stale or not logged in - "
                    "waiting for the game feed",
                    8.0,
                )
                if not ctx.sleep(0.3):
                    break
                continue
            self._update_inventory_counts(snapshot)
            player = snapshot.player
            if self.home is None and (
                int(player.world_x) != 0 or int(player.world_y) != 0
            ):
                self.home = (
                    float(player.world_x),
                    float(player.world_y),
                    int(player.plane),
                )

            inventory = getattr(snapshot, "inventory", None)
            full = bool(inventory is not None and getattr(inventory, "full", False))
            if self.bank_when_full and self.bank_return_home is not None:
                # Deposit succeeded but the return walk failed earlier: retry
                # getting back to the fishing spot even though the inventory
                # is no longer full.
                if self._try_bank(snapshot):
                    continue
                if not ctx.sleep(0.3):
                    break
                continue
            if full:
                if self.bank_when_full:
                    if self._try_bank(snapshot):
                        continue
                    if not ctx.sleep(0.3):
                        break
                    continue
                if not self._full_logged:
                    self._full_logged = True
                    self.log(
                        "fishing: inventory full and banking is disabled - stopping"
                    )
                break
            self._full_logged = False

            if not self._startup_camera_done and self._rotate_camera_at_start():
                if not ctx.sleep(self.rng.uniform(0.35, 0.75)):
                    break
                continue

            active = is_fishing_active(snapshot, self.selected_index)
            if active:
                idle_scans = 0
                self.awaiting_index = None
                self.fishing_was_active = True
                self._clear_spot_failures(self.selected_index)
                self._clear_spot_failures(getattr(player, "targeting_index", None))
                # Keep polling for spot relocation/break checks while fishing.
                if not ctx.sleep(self.rng.uniform(0.22, 0.42)):
                    break
                continue
            now = time.monotonic()
            if self.fishing_was_active:
                # Fishing stopped (level-up, spot moved, etc.).  Do not
                # instantly re-click: humans notice the idle character/spot
                # after a short beat.  If the same spot is still there wait a
                # little longer before re-casting; a moved spot gets a shorter
                # reaction pause.
                self.fishing_was_active = False
                still_visible = self.selected_index is not None and any(
                    int(npc.index) == int(self.selected_index) and is_fishing_spot(npc)
                    for npc in getattr(snapshot, "npcs", ()) or ()
                )
                notice_delay = (
                    self.rng.uniform(4.0, 7.0)
                    if still_visible
                    else self.rng.uniform(2.5, 4.5)
                )
                self.next_cast_at = max(
                    self.next_cast_at, time.monotonic() + notice_delay
                )
            if self.awaiting_index is not None:
                if now < self.awaiting_until:
                    if not ctx.sleep(self.rng.uniform(0.10, 0.20)):
                        break
                    continue
                # Cast did not start fishing: vary the click point inside the
                # spot hull on the next try, and skip the spot for a while
                # after two missed attempts instead of clicking it forever.
                failed_index = int(self.awaiting_index)
                attempts = int(self.spot_failures.get(failed_index, 0)) + 1
                self.spot_failures[failed_index] = attempts
                for candidate in getattr(snapshot, "npcs", ()) or ():
                    if int(candidate.index) == failed_index:
                        self.spot_fail_tiles[failed_index] = (
                            int(candidate.world_x),
                            int(candidate.world_y),
                        )
                        break
                self.awaiting_index = None
                if attempts >= 2:
                    self.spot_skip_until[failed_index] = now + self.rng.uniform(
                        25.0, 45.0
                    )
                    if self.selected_index == failed_index:
                        self.selected_index = None
                    self.log(
                        f"fishing: cast did not start after {attempts} tries "
                        f"at spot {failed_index} - ignoring that spot for a bit"
                    )
                    self.next_cast_at = now + self.rng.uniform(3.0, 6.0)
                else:
                    self.log(
                        "fishing: cast did not start (spot moved or click "
                        "missed) - retrying with a different point on the spot"
                    )
                    self.next_cast_at = now + self.rng.uniform(2.5, 5.0)
                continue

            if now < self.next_cast_at:
                if not ctx.sleep(min(0.25, self.next_cast_at - now)):
                    break
                continue
            if not self._focus_ok():
                if not ctx.sleep(0.25):
                    break
                continue

            ignored = self._ignored_spot_indices(snapshot)
            if self.selected_index in ignored:
                self.selected_index = None
            spot = select_fishing_spot(
                snapshot,
                self.action,
                current_index=self.selected_index,
                fallback_origin=self._fallback_canvas_origin(),
                rng=self.rng,
                ignore_indices=ignored,
            )
            if spot is None:
                idle_scans += 1
                if ignored:
                    self._log_throttled(
                        "spots_ignored",
                        f"fishing: {len(ignored)} fishing spot(s) temporarily "
                        "ignored after failed casts - waiting for them to move "
                        "or the cooldown to expire",
                        10.0,
                    )
                    if not ctx.sleep(self.rng.uniform(0.5, 0.9)):
                        break
                    continue
                any_spots = fishing_spot_candidates(
                    snapshot,
                    "any",
                    fallback_origin=self._fallback_canvas_origin(),
                )
                if any_spots and str(self.action).strip().lower() not in {
                    "",
                    "any",
                    "all",
                }:
                    available = sorted(
                        {
                            str(action)
                            for npc, _point in any_spots
                            for action in (npc.actions or ())
                        }
                    )
                    self._log_throttled(
                        "no_action_match",
                        f"fishing: {len(any_spots)} reachable fishing spot(s) "
                        f"visible but none match action filter '{self.action}' "
                        f"(available: {', '.join(available) or 'none'})",
                        12.0,
                    )
                else:
                    self._log_throttled(
                        "no_spot",
                        f"fishing: no visible reachable fishing spot in the feed "
                        f"({idle_scans} looks) - waiting quietly; face the water so "
                        "spots enter the Target Lens view (and keep 'Show fishing "
                        "spots' enabled if using an older plugin jar)",
                        12.0,
                    )
                self._maybe_occasional_camera_rotation()
                if not ctx.sleep(self.rng.uniform(0.35, 0.75)):
                    break
                continue
            idle_scans = 0
            npc, point = spot
            self._click_spot(snapshot, npc, point)
            if not ctx.sleep(self.rng.uniform(0.08, 0.16)):
                break
        self.log("fishing stopped: " + self.tally.summary())
        return self.tally


def run(options: dict[str, Any], ctx: BotRunContext) -> Tally:
    ctx.timer.start()
    tally = Tally(label="casts", started_at=ctx.timer.started_at, timer=ctx.timer)
    try:
        raw_mouse, _require_foreground = make_input(ctx)
    except (RuntimeError, ValueError) as exc:
        ctx.log(f"input init failed: {exc}")
        return tally
    feed_reader = ctx.feed if ctx.feed is not None else TargetFeed()
    try:
        with win32.WindowCapture(ctx.hwnd) as raw_capture:
            transform, capture, mouse = wrap_for_canvas(
                ctx.hwnd,
                capture=raw_capture,
                mouse=raw_mouse,
                feed=feed_reader,
            )
            runner = _FishingRunner(
                options,
                ctx,
                mouse=mouse,
                capture=capture,
                transform=transform,
                feed=feed_reader,
            )
            return runner.run()
    except Exception as exc:  # noqa: BLE001 - report in UI, never crash runner
        ctx.log(f"fishing stopped with error: {type(exc).__name__}: {exc}")
        return tally


SPEC = BotSpec(
    id="fishing",
    name="Fishing — all spots & bank",
    tagline="Any fishing spot · nearest-bank webwalk · breaks",
    description=(
        "Fishes any reachable visible Target Lens fishing-spot NPC (Net, Big net, "
        "Bait, Lure, Cage, Harpoon, ...; optional action filter), confirms the cast "
        "via player.targeting/fishing animation, switches to moved spots, and banks "
        "when the inventory is full: nearest walkable bank via the web graph "
        "(opening gates/doors), clicks a reachable booth, deposits everything "
        "with one click, then takes the fishing gear and supplies back out by "
        "finding their icons in the bank grid and clicking them (no typing or "
        "bank search), closes the bank and walks back to where fishing started.  At "
        "startup the camera is set to the same mid-angle pitch as the "
        "combat bot (~57 deg, halfway between third-person and top-down, with a "
        "random +/-5 deg offset) for a clearer top-down view of the water and "
        "spots (toggle 'Mid-angle camera at startup').  Failed casts retry from a "
        "different point inside the spot's ripple and temporarily skip a spot "
        "that keeps failing instead of clicking it endlessly.  Supports any "
        "fishing location - just stand by the water facing the spot."
    ),
    options=(
        OptionField(
            key="spot_action",
            label="Fishing action filter",
            kind="choice",
            default="any",
            choices=list(SPOT_ACTIONS),
            help="'any' fishes every fishing spot the feed exports; choose an action to restrict.",
        ),
        OptionField(
            key="bank_when_full",
            label="Bank at nearest bank when inventory is full",
            kind="bool",
            default=True,
            help="Web-walk to nearest bank, deposit everything in one click, take the fishing gear/supplies back out by finding and clicking them in the bank grid, return to the fishing spot (ground floor).",
        ),
        OptionField(
            key="rotate_camera_start",
            label="Mid-angle camera at startup",
            kind="bool",
            default=True,
            help="Sets the camera halfway between third-person and top-down (~57 deg pitch) with a random +/-5 deg offset when the bot starts (same as the combat bot). Uses a real middle-drag in cursor mode, posted middle-drag in background mode, and Target Lens camera-pitch feedback when available.",
        ),
    ),
    runner=run,
    accent="#3b8ea5",
    antiban_details=(
        "Humanised mouse paths (human_path): Fitts-law speed, curved trajectory, hand tremor, overshoot/correction and jittered settle/dwell/hold timing.",
        "PlayerSense per-account profile is loaded on START and tunes reaction, pause and mouse-speed traits consistently across sessions.",
        "Fishing spots are chosen among nearby visible reachable spots with a sticky current-spot lock while valid; the live feed is re-read before every click with small click jitter. Repeated failed casts vary the clicked point inside the spot's hull and then ignore that spot briefly.",
        "Randomized cast reaction delays with a human grace pause after fishing stops, short idle breaks, scheduled long breaks with +/-1-30 minute jitter (logout/login cycle), plus opt-in occasional left/right camera rotation up to 180 deg (no pitch tilt) when no spot is visible.",
        "Banking uses the same human-like web walk/pathing as combat: long minimap strides near the edge, gate/door opening, smooth camera turn toward off-screen gates, booth settle pause, deposit polling and return walk.",
    ),
)
