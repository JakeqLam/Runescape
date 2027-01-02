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

import random
import time
from typing import Any

from opencvbot import win32
from opencvbot.antiban import BreakScheduler, LongBreakScheduler, WorldHopScheduler
from opencvbot.bots.base import (
    BotRunContext,
    BotSpec,
    OptionField,
    Tally,
    make_input,
)
from opencvbot.bots.world_runner import WorldToolRunner
from opencvbot.plugin_feed import (
    FeedInventoryItem,
    FeedNpc,
    FeedSnapshot,
    TargetFeed,
    target_lens_inactive_warning,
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


class _FishingRunner(WorldToolRunner):
    """Stateful fishing/banking runner shared by the bot and unit tests."""

    tool_label = "fishing gear"
    home_label = "fishing spot"
    activity_label = "fishing"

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
        super().__init__(
            options,
            ctx,
            mouse=mouse,
            capture=capture,
            transform=transform,
            feed=feed,
            tally_label="casts",
        )
        self.action = str(options.get("spot_action") or "any").strip()
        self.selected_index: int | None = None
        self.awaiting_index: int | None = None
        self.awaiting_until = 0.0
        self.next_cast_at = 0.0
        self.fishing_was_active = False
        # Per-spot cast failure state: repeated misses on one spot (e.g. an
        # occluded click point with another player standing in front) make the
        # bot vary the click point inside the hull, then skip that spot for a
        # while instead of hammering it forever.
        self.spot_failures: dict[int, int] = {}
        self.spot_fail_tiles: dict[int, tuple[int, int]] = {}
        self.spot_skip_until: dict[int, float] = {}

    def _is_tool_item(self, item: FeedInventoryItem) -> bool:
        return is_fishing_tool_item(item)

    def _on_bank_trip_returned(self) -> None:
        self.selected_index = None
        self.awaiting_index = None
        self.next_cast_at = time.monotonic() + self.rng.uniform(1.0, 2.0)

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
            break_after_range=ctx.break_after_range,
            break_for_range=ctx.break_for_range,
            on_schedule=ctx.break_schedule_callback,
        )
        short_breaks = BreakScheduler(ctx.rng, ctx.policy)
        world_hops = WorldHopScheduler(ctx.world_hop_timer_minutes)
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
        if self.feed.read() is None:
            self.log(
                target_lens_inactive_warning(
                    "fishing uses the Target Lens feed for spots, banking and "
                    "telemetry and waits until it is active"
                )
            )
        idle_scans = 0
        while not ctx.stopping():
            if deadline and time.monotonic() >= deadline:
                break
            if ctx.max_actions and self.tally.actions >= ctx.max_actions:
                break
            if world_hops.due():
                hop_snapshot = self.feed.read()
                if ctx.check_death(hop_snapshot):
                    break
                world_hops.take()
                self.log(
                    f"world hop timer: hopping to a new world "
                    f"(every {ctx.world_hop_timer_minutes:g} min)"
                )
                if ctx.world_hop(feed=self.feed) is None:
                    self.log("world hop failed - continuing on current world")
                self.selected_index = None
                self.awaiting_index = None
                self.next_cast_at = time.monotonic() + self.rng.uniform(0.4, 0.9)
                continue
            if long_breaks.due():
                length = long_breaks.take()
                self.tally.bump("breaks")
                after_lo, after_hi = long_breaks.after_range
                for_lo, for_hi = long_breaks.for_range
                self.log(
                    f"taking a scheduled break for {length / 60.0:.1f} min "
                    f"(configured {for_lo:g}-{for_hi:g} min; "
                    f"next after {after_lo:g}-{after_hi:g} min)"
                )
                if not ctx.long_break(length, feed=self.feed):
                    break
                self.log("break finished - resuming")
                if ctx.world_hop_after_break:
                    self.log("world hop: hopping to a new world after break")
                    if ctx.world_hop(feed=self.feed) is not None:
                        world_hops.take()
                    else:
                        self.log(
                            "world hop after break failed - continuing on current world"
                        )
                self.selected_index = None
                self.awaiting_index = None
                self.next_cast_at = time.monotonic() + self.rng.uniform(0.4, 0.9)
                continue
            if short_breaks.due():
                length = short_breaks.take()
                self.tally.bump("breaks")
                self.log(f"taking a short idle break ({length:.0f}s)")
                if not ctx.antiban_sleep(length):
                    break
                continue

            snapshot = self.feed.read()
            if ctx.check_death(snapshot):
                break
            if snapshot is None:
                self._log_throttled(
                    "no_feed",
                    target_lens_inactive_warning(
                        "fishing is waiting for the Target Lens feed before casting"
                    ),
                    8.0,
                )
                if not ctx.sleep(0.3):
                    break
                continue
            if not snapshot.logged_in or snapshot.player is None:
                self._log_throttled(
                    "not_logged_in",
                    "fishing: Target Lens feed is active but the game is not "
                    "logged in yet - waiting for the game feed",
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

            if self._maybe_select_inventory_tab(snapshot):
                if not ctx.sleep(self.rng.uniform(0.25, 0.45)):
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
            if not self._maybe_human_pause("cast"):
                break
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
        "startup the camera is set to a ~45 deg player view like the combat bot "
        "(OSRS pitch ~2048, random +/-3 deg offset, not flat first-person, not "
        "top-down) for a clear angled view of the water and "
        "spots (toggle '45° camera at startup').  Failed casts retry from a "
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
            label="45° camera at startup",
            kind="bool",
            default=True,
            help="Sets the camera to a ~45 deg pitch looking at the player (OSRS pitch ~2048, random +/-3 deg offset) when the bot starts (same as combat) - not flat first-person and not top-down. Uses a real middle-drag in cursor mode, posted middle-drag in background mode, and Target Lens camera-pitch feedback when available.",
        ),
    ),
    runner=run,
    accent="#3b8ea5",
    antiban_details=(
        "Humanised mouse paths (human_path): Fitts-law speed, curved trajectory, hand tremor, overshoot/correction and jittered settle/dwell/hold timing.",
        "PlayerSense per-account profile is loaded on START and tunes reaction, pause and mouse-speed traits consistently across sessions.",
        "Fishing spots are chosen among nearby visible reachable spots with a sticky current-spot lock while valid; the live feed is re-read before every click with small click jitter. Repeated failed casts vary the clicked point inside the spot's hull and then ignore that spot briefly.",
        "Randomized cast reaction delays with a human grace pause after fishing stops, occasional longer human pauses before casts, short idle breaks, scheduled long breaks inside the configured after/for minute ranges (logout/login cycle), plus opt-in occasional left/right camera rotation up to 180 deg (no pitch tilt) when no spot is visible.",
        "Banking uses the same human-like web walk/pathing as combat: long minimap strides near the edge, gate/door opening, smooth camera turn toward off-screen gates, booth settle pause, deposit polling and return walk.",
    ),
)
