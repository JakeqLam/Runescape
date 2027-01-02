"""Woodcutting bot: chop Target Lens trees, auto-bank logs when full.

Tree candidates come from Target Lens exported tree objects when the plugin
feed is active, filtered by the selected tree word ('tree' = plain "Tree"
objects only, 'oak' = "Oak tree", 'any' = every choppable tree); each reachable
``Chop down`` tree's exported hit point is clicked directly (with a fresh feed
re-check and slight jitter), so chopping
works in background mode without relying on tooltips.  A sticky target keeps
chopping the same tree until it is depleted.  Without the feed, foliage-coloured
canopy blobs are hover-probed and must match a tree tooltip word (``oak`` /
``tree``: "Chop down Oak tree", "Chop down Tree").

Banking mirrors the fishing bot: when the inventory is full, web-walk to the
nearest supported ground-floor bank (opening gates/doors and turning the
camera toward off-screen gates), open the bank booth, click "Deposit
inventory" once, then find the axe icon in the bank grid by template matching
(sweeping the scrollbar when needed) and click it to withdraw the axe.  Close
the bank and web-walk back to the chopping spot.  The startup camera uses the
the same ~45 deg player-view pitch as combat/fishing.
"""

from __future__ import annotations

import math
import re
import time
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np

from opencvbot import input as wininput
from opencvbot import win32
from opencvbot.antiban import BreakScheduler, LongBreakScheduler, WorldHopScheduler
from opencvbot.bots.base import (
    TREE_WORD_THRESHOLDS,
    BotRunContext,
    BotSpec,
    OptionField,
    Tally,
    make_input,
    tree_word_choices,
)
from opencvbot.bots.world_runner import WorldToolRunner
from opencvbot.candidates import Candidate, in_zones
from opencvbot.hover import DEFAULT_HOVER_DIR, HoverVerifier
from opencvbot.pathing import SearchPath
from opencvbot.plugin_feed import (
    FeedInventoryItem,
    FeedObject,
    FeedSnapshot,
    TargetFeed,
    feed_canvas_mapping,
    target_lens_inactive_warning,
)
from opencvbot.probe import HoverScanner
from opencvbot.viewport import wrap_for_canvas

#: Foliage palette (OpenCV HSV): tree canopies are darker olive-green than the
#: Lumbridge grass/dirt (grass/dirt hue ~22-25, V varied) - tuned on real
#: 1920x1032 frames at the zoomed-out view, with generous V bounds.
FOLIAGE_HSV_LOWER = (30, 90, 55)
FOLIAGE_HSV_UPPER = (52, 255, 128)
#: Plausible canopy blob bounds in pixels (works from zoomed-out to zoomed-in).
MIN_CANOPY_AREA = 500
MAX_CANOPY_AREA = 150000
MAX_TREE_CANDIDATES = 16

#: Known OSRS axe item ids (protected across banking and withdrawn again).
WOODCUTTING_TOOL_IDS = frozenset(
    {
        1349,  # Iron axe
        1351,  # Bronze axe
        1353,  # Steel axe
        1355,  # Mithril axe
        1357,  # Adamant axe
        1359,  # Rune axe
        1361,  # Black axe
        6739,  # Dragon axe
        13241,  # Infernal axe
        20011,  # 3rd age axe
    }
)
_AXE_WORD = re.compile(r"(?:^|\s)axe(?:\s|$)")

#: Extra click points inside the exported tree hull (fractions of hull x/y/w/h)
#: tried when the plugin's bounding-box-centre hit point does not hit the tree
#: model (e.g. a sparse/far tree whose rectangle centre lands on empty scenery).
_TREE_HULL_CLICK_FRACTIONS: tuple[tuple[float, float], ...] = (
    (0.50, 0.62),
    (0.50, 0.78),
    (0.35, 0.55),
    (0.65, 0.55),
    (0.50, 0.42),
    (0.28, 0.70),
    (0.72, 0.70),
)


def is_woodcutting_tool_item(item: FeedInventoryItem) -> bool:
    """True for axes that must be withdrawn again after banking logs."""
    try:
        item_id = int(getattr(item, "item_id", -1))
    except (TypeError, ValueError):
        item_id = -1
    if item_id in WOODCUTTING_TOOL_IDS:
        return True
    name = " ".join(str(getattr(item, "name", "") or "").strip().lower().split())
    if not name:
        return False
    # Word-boundary match keeps pickaxe/battleaxe from being treated as axes.
    return bool(_AXE_WORD.search(name))


def _valid_mask(
    shape: tuple[int, int], exclude: Iterable[Sequence[int]] | None
) -> np.ndarray:
    height, width = shape
    valid = np.ones((height, width), dtype=np.uint8)
    if not exclude:
        return valid
    for zone in exclude:
        x1, y1, x2, y2 = (int(v) for v in zone)
        x1, x2 = max(0, min(width, x1)), max(0, min(width, x2))
        y1, y2 = max(0, min(height, y1)), max(0, min(height, y2))
        if x2 > x1 and y2 > y1:
            valid[y1:y2, x1:x2] = 0
    return valid


def tree_candidates(
    frame: np.ndarray,
    exclude: Iterable[Sequence[int]] | None = None,
    max_candidates: int = MAX_TREE_CANDIDATES,
) -> list[Candidate]:
    """Propose canopy blob centres, ranked by size and nearness to the player."""
    if not isinstance(frame, np.ndarray) or frame.ndim != 3 or frame.shape[2] != 3:
        raise ValueError("frame must be a BGR numpy array of shape (h, w, 3)")
    height, width = frame.shape[:2]
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV).astype(np.int16)
    mask = cv2.inRange(hsv, np.array(FOLIAGE_HSV_LOWER), np.array(FOLIAGE_HSV_UPPER))
    valid = _valid_mask((height, width), exclude)
    mask = cv2.bitwise_and(mask, valid)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    count, _labels, stats, centroids = cv2.connectedComponentsWithStats(
        mask, connectivity=8
    )
    cx0, cy0 = width * 0.5, height * 0.5
    raw: list[tuple[float, int, int]] = []
    for index in range(1, count):
        bw = int(stats[index, cv2.CC_STAT_WIDTH])
        bh = int(stats[index, cv2.CC_STAT_HEIGHT])
        area = int(stats[index, cv2.CC_STAT_AREA])
        if not (MIN_CANOPY_AREA <= area <= MAX_CANOPY_AREA):
            continue
        aspect = bw / float(max(bh, 1))
        fill = area / float(max(bw * bh, 1))
        if not (0.45 <= aspect <= 2.8) or not (0.25 <= fill <= 0.96):
            continue
        cx, cy = (int(v) for v in centroids[index])
        if not (0 <= cx < width and 0 <= cy < height):
            continue
        base = math.sqrt(min(area, 25000))
        distance = math.hypot(cx - cx0, cy - cy0)
        raw.append((base / (1.0 + distance / 300.0), cx, cy))
    raw.sort(reverse=True)
    candidates: list[Candidate] = []
    for score, cx, cy in raw[:max_candidates]:
        candidates.append(Candidate(cx, cy, round(score, 3), "tree"))
    return candidates


def _parse_float(value: Any, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _tree_key(obj: FeedObject) -> tuple[int, int, int, int]:
    """Stable identity for a tree object across feed snapshots."""
    return (
        int(getattr(obj, "obj_id", 0) or 0),
        int(getattr(obj, "world_x", 0) or 0),
        int(getattr(obj, "world_y", 0) or 0),
        int(getattr(obj, "plane", 0) or 0),
    )


def tree_matches_word(name: str, tree_word: str) -> bool:
    """True when a Target Lens tree object name fits the chosen tree word.

    ``any``/``all`` accepts every choppable tree species (Oak, Willow, Maple,
    Yew, Magic, Redwood, Teak, ...).  A specific word matches species trees by
    name (``oak`` -> "Oak tree", ``willow`` -> "Willow tree"); the generic
    ``tree`` word only matches plain "Tree" objects, not species trees such as
    "Oak tree" / "Willow tree".
    """
    word = str(tree_word or "any").strip().lower()
    if word in ("", "any", "all", "all trees", "(any)"):
        return True
    obj_name = " ".join(str(name or "").lower().split())
    if not obj_name:
        return False
    if word == "tree":
        return obj_name == "tree"
    return word in obj_name


def _is_choppable_tree_object(
    obj: FeedObject,
    *,
    center: tuple[float, float] | None = None,
    radius: float = 0.0,
    tree_word: str = "any",
) -> bool:
    """True for a reachable Target Lens tree object with a Chop action."""
    if not getattr(obj, "reachable", True):
        return False
    actions = getattr(obj, "actions", ()) or ()
    if not any("chop" in str(action).lower() for action in actions):
        return False
    category = str(getattr(obj, "category", "") or "")
    if category and category != "tree":
        return False
    if not tree_matches_word(getattr(obj, "name", ""), tree_word):
        return False
    return not (
        radius > 0.0
        and center is not None
        and math.hypot(
            float(obj.world_x) - float(center[0]),
            float(obj.world_y) - float(center[1]),
        )
        > radius
    )


def feed_tree_candidates(
    snapshot: FeedSnapshot,
    left: int,
    top: int,
    width: int,
    height: int,
    exclude: Iterable[Sequence[int]],
    labels: Sequence[str],
    rng: Any,
    *,
    canvas_rect: tuple[int, int, int, int, int] | None = None,
    filter_names: bool = True,
    center: tuple[float, float] | None = None,
    radius: float = 0.0,
) -> list[Candidate]:
    """Tree candidates from Target Lens exported objects (random order)."""
    wanted = {str(label).lower() for label in labels}
    candidates: list[Candidate] = []
    seen_points: set[tuple[int, int]] = set()
    mapping = feed_canvas_mapping(
        snapshot, canvas_rect=canvas_rect, client_rect=(left, top)
    )
    for obj in snapshot.objects:
        if not _is_choppable_tree_object(obj, center=center, radius=radius):
            continue
        if filter_names and wanted:
            name = obj.name.lower()
            if not any(label in name for label in wanted):
                continue
        point = mapping.screen_point(hit=obj.hit, screen_hit=obj.screen_hit)
        if point is None:
            continue
        sx, sy = point
        fx, fy = sx - left, sy - top
        if not (0 <= fx < width and 0 <= fy < height):
            continue
        if in_zones(fx, fy, exclude):
            continue
        if (fx, fy) in seen_points:
            continue
        seen_points.add((fx, fy))
        candidates.append(
            Candidate(
                x=fx,
                y=fy,
                score=float(1.0 / (1.0 + max(0, obj.distance))),
                source="targetlens",
            )
        )
    rng.shuffle(candidates)
    return candidates


@dataclass(frozen=True)
class _FeedTree:
    """A visible, reachable, choppable Target Lens tree in frame space."""

    key: tuple[int, int, int, int]
    obj: FeedObject
    x: int
    y: int


def _tree_click_points(
    snapshot: FeedSnapshot,
    obj: FeedObject,
    left: int,
    top: int,
    width: int,
    height: int,
    exclude: Iterable[Sequence[int]],
) -> list[tuple[int, int]]:
    """Ordered frame-space click points for a tree (feed hit, then hull)."""
    mapping = feed_canvas_mapping(snapshot, client_rect=(left, top))
    points: list[tuple[int, int]] = []

    def add(fx: int, fy: int) -> None:
        if not (0 <= fx < width and 0 <= fy < height):
            return
        if in_zones(fx, fy, exclude):
            return
        if any(abs(fx - ox) <= 2 and abs(fy - oy) <= 2 for ox, oy in points):
            return
        points.append((fx, fy))

    primary = mapping.screen_point(hit=obj.hit, screen_hit=obj.screen_hit)
    if primary is not None:
        add(primary[0] - left, primary[1] - top)
    hull = getattr(obj, "hull", None)
    if hull is not None:
        hx, hy, hw, hh = (int(value) for value in hull)
        if hw > 0 and hh > 0:
            for frac_x, frac_y in _TREE_HULL_CLICK_FRACTIONS:
                px = mapping.origin[0] + round((hx + hw * frac_x) * mapping.scale_x)
                py = mapping.origin[1] + round((hy + hh * frac_y) * mapping.scale_y)
                add(px - left, py - top)
    return points


def _tree_labels(verifier: HoverVerifier, tree_word: str) -> list[str]:
    available = [
        word
        for word in verifier.labels()
        if word in TREE_WORD_THRESHOLDS or "tree" in word
    ]
    word = tree_word.strip().lower()
    if word in ("", "any", "all", "all trees", "(any)"):
        return available
    if word in verifier.labels():
        return [word]
    # Specific species without its own captured tooltip template still works
    # on the Target Lens feed path; the screen-CV fallback uses the generic
    # "Chop down" prefix template.
    if "chop" in verifier.labels():
        return ["chop"]
    return []


class _WoodcuttingRunner(WorldToolRunner):
    """Stateful woodcutting/banking runner (shares fishing bot's bank/camera)."""

    tool_label = "axe"
    home_label = "chopping spot"
    activity_label = "woodcutting"

    def __init__(
        self,
        options: dict[str, Any],
        ctx: BotRunContext,
        *,
        mouse: Any,
        capture: Any,
        transform: Any,
        feed: Any,
        verifier: HoverVerifier,
        labels: Sequence[str],
        require_foreground: bool,
    ) -> None:
        super().__init__(
            options,
            ctx,
            mouse=mouse,
            capture=capture,
            transform=transform,
            feed=feed,
            tally_label="chops",
        )
        self.verifier = verifier
        self.labels = list(labels)
        self.require_foreground = bool(require_foreground)
        self.search_radius = max(0.0, _parse_float(options.get("search_radius"), 30.0))
        self.tree_word = str(options.get("tree_word") or "any").strip().lower()
        self._feed_active_seen = False
        self.selected_tree: tuple[int, int, int, int] | None = None
        self.awaiting_tree: tuple[int, int, int, int] | None = None
        self.awaiting_until = 0.0
        self.tree_failures: dict[tuple[int, int, int, int], int] = {}
        self.tree_skip_until: dict[tuple[int, int, int, int], float] = {}
        self.home_retry_at = 0.0
        self._last_player_pos: tuple[int, int] | None = None
        self._player_moved_at = 0.0

    def _is_tool_item(self, item: FeedInventoryItem) -> bool:
        return is_woodcutting_tool_item(item)

    def _on_bank_trip_returned(self) -> None:
        self.selected_tree = None
        self.awaiting_tree = None
        self.awaiting_until = 0.0
        self.home_retry_at = 0.0
        self._last_player_pos = None

    def _return_to_home(self, snapshot: FeedSnapshot, *, reason: str) -> bool:
        """Trek back to the chopping spot where the bot started (web-walk)."""
        if self.home is None:
            return False
        now = time.monotonic()
        if now < self.home_retry_at:
            return False
        home_xy = (float(self.home[0]), float(self.home[1]))
        self.log(
            f"woodcutting: {reason} - walking back to the chopping spot "
            f"({home_xy[0]:.0f},{home_xy[1]:.0f})"
        )
        if self._walk(home_xy, snapshot, tolerance=2.5, timeout=180.0):
            self.home_retry_at = 0.0
            self.selected_tree = None
            self.awaiting_tree = None
            self.awaiting_until = 0.0
            self.log("woodcutting: back at the chopping spot")
            return True
        self.home_retry_at = now + 30.0
        self.log("woodcutting: failed to walk back to the chopping spot - will retry")
        return False

    # ------------------------------------------------------------------ Target Lens
    def _anchor(
        self, snapshot: FeedSnapshot, player: Any | None
    ) -> tuple[float, float] | None:
        if self.home is not None and player is not None:
            return (self.home[0], self.home[1])
        if player is not None:
            return (float(player.world_x), float(player.world_y))
        return None

    def _feed_trees(
        self,
        snapshot: FeedSnapshot,
        left: int,
        top: int,
        width: int,
        height: int,
        exclude: Iterable[Sequence[int]],
        center: tuple[float, float] | None,
    ) -> list[_FeedTree]:
        """Visible reachable choppable trees from the export, in frame coords."""
        now = time.monotonic()
        for skipped_key, until in list(self.tree_skip_until.items()):
            if now >= until:
                self.tree_skip_until.pop(skipped_key, None)
                self.tree_failures.pop(skipped_key, None)
        mapping = feed_canvas_mapping(snapshot, client_rect=(left, top))
        trees: list[_FeedTree] = []
        seen: set[tuple[int, int, int, int]] = set()
        for obj in getattr(snapshot, "objects", ()) or ():
            if not _is_choppable_tree_object(
                obj,
                center=center,
                radius=self.search_radius,
                tree_word=self.tree_word,
            ):
                continue
            key = _tree_key(obj)
            if key in seen or key in self.tree_skip_until:
                continue
            point = mapping.screen_point(hit=obj.hit, screen_hit=obj.screen_hit)
            if point is None:
                continue
            fx, fy = point[0] - left, point[1] - top
            if not (0 <= fx < width and 0 <= fy < height):
                continue
            if in_zones(fx, fy, exclude):
                continue
            seen.add(key)
            trees.append(_FeedTree(key=key, obj=obj, x=fx, y=fy))
        return trees

    def _clear_tree_failure(self, key: tuple[int, int, int, int]) -> None:
        self.tree_failures.pop(key, None)
        self.tree_skip_until.pop(key, None)

    def _record_tree_click_failure(self, key: tuple[int, int, int, int]) -> bool:
        """Track a click that did not start chopping; skip after 2 misses.

        Returns True when the tree was put on a temporary skip cooldown (so the
        bot picks another tree instead of clicking it forever).
        """
        failures = int(self.tree_failures.get(key, 0)) + 1
        if failures < 2:
            self.tree_failures[key] = failures
            return False
        cooldown = self.rng.uniform(30.0, 45.0)
        self.tree_skip_until[key] = time.monotonic() + cooldown
        self.tree_failures.pop(key, None)
        if self.selected_tree == key:
            self.selected_tree = None
        if self.awaiting_tree == key:
            self.awaiting_tree = None
        self.log(
            f"woodcutting: tree at ({key[1]},{key[2]}) did not respond after "
            f"{failures} click(s) - ignoring it for {cooldown:.0f}s"
        )
        return True

    def _live_feed_tree(
        self,
        key: tuple[int, int, int, int],
        left: int,
        top: int,
        width: int,
        height: int,
        exclude: Iterable[Sequence[int]],
        center: tuple[float, float] | None,
    ) -> tuple[FeedObject, list[tuple[int, int]]] | None:
        """Re-read the feed and return a still-valid tree + frame click points."""
        if self.tree_skip_until.get(key, 0.0) > time.monotonic():
            return None
        fresh = self.feed.read()
        if fresh is None or not getattr(fresh, "logged_in", False):
            return None
        live: FeedObject | None = None
        for obj in getattr(fresh, "objects", ()) or ():
            if _tree_key(obj) == key and _is_choppable_tree_object(
                obj,
                center=center,
                radius=self.search_radius,
                tree_word=self.tree_word,
            ):
                live = obj
                break
        if live is None:
            return None
        points = _tree_click_points(fresh, live, left, top, width, height, exclude)
        if not points:
            return None
        return live, points

    def _click_feed_tree(
        self,
        key: tuple[int, int, int, int],
        left: int,
        top: int,
        width: int,
        height: int,
        exclude: Iterable[Sequence[int]],
        center: tuple[float, float] | None,
    ) -> bool:
        """Click a Target Lens tree's fresh hit point (no tooltip needed).

        The plugin already confirms the object is a reachable choppable tree
        with a ``Chop down`` action and exports its exact click point; posted
        background moves/clicks do not reliably make RuneLite render a hover
        tooltip, so tooltip verification is only used by the screen-CV
        fallback.  A fresh feed re-read right before the click keeps the point
        live and aborts if the tree is gone/unreachable.  Repeated attempts on
        a tree rotate through alternative points inside its exported hull.
        """
        if self._live_feed_tree(key, left, top, width, height, exclude, center) is None:
            return False
        if not self.ctx.sleep(self.policy.reaction_delay(self.rng)):
            return False
        if not self._focus_ok():
            return False
        fresh_target = self._live_feed_tree(
            key, left, top, width, height, exclude, center
        )
        if fresh_target is None:
            return False
        live, points = fresh_target
        variant = int(self.tree_failures.get(key, 0))
        fx, fy = points[variant % len(points)]
        fx += self.rng.randint(-2, 2)
        fy += self.rng.randint(-2, 2)
        sx, sy = left + fx, top + fy
        next_chop = self.tally.actions + 1
        detail = (
            f" [click point {variant % len(points) + 1}/{len(points)}]"
            if variant
            else ""
        )
        self.log(
            f"chop #{next_chop}: clicking {live.name or 'tree'} "
            f"at ({live.world_x},{live.world_y}) via Target Lens{detail}"
        )
        if not self.mouse.click(int(sx), int(sy)):
            self.log("woodcutting: click was not sent - retrying")
            return False
        self.tally.actions = next_chop
        self.tally.bump("tree")
        self.ctx.record_progress(
            "chop",
            {"chops": self.tally.actions, "tree": live.name or "tree"},
        )
        return True

    def _update_inventory_counts(self, snapshot: FeedSnapshot | None) -> int:
        inventory = getattr(snapshot, "inventory", None)
        if inventory is None:
            return 0
        gained = 0
        used = int(getattr(inventory, "used", 0) or 0)
        if self.last_used is None:
            self.last_used = used
        elif used > self.last_used:
            gained = used - self.last_used
            self.tally.bump("logs", gained)
            self.last_used = used
        elif used < self.last_used:
            self.last_used = used
        return gained

    @staticmethod
    def _is_chopping(snapshot: FeedSnapshot, *, moving: bool) -> bool:
        """True when the player plays a skill animation while standing still."""
        if moving:
            return False
        player = getattr(snapshot, "player", None)
        if player is None:
            return False
        animation = int(getattr(player, "animation", -1) or -1)
        return animation > 0 and animation not in (819, 824)

    def run(self) -> Tally:
        ctx = self.ctx
        ctx.timer.start()
        self.tally.started_at = ctx.timer.started_at
        log = self.log
        deadline = time.monotonic() + ctx.duration if ctx.duration else 0.0
        path = SearchPath(ctx.rng, policy=ctx.policy)
        scanner = HoverScanner(
            mouse=self.mouse,
            grab=self.capture.grab,
            verifier=self.verifier,
            offset=(0, 0),
            rng=ctx.rng,
            max_probes=ctx.max_probes,
            max_candidates=ctx.max_candidates,
            probe_speed=ctx.probe_speed,
        )
        long_breaks = LongBreakScheduler(
            ctx.rng,
            break_after_range=ctx.break_after_range,
            break_for_range=ctx.break_for_range,
            on_schedule=ctx.break_schedule_callback,
        )
        short_breaks = BreakScheduler(ctx.rng, ctx.policy)
        world_hops = WorldHopScheduler(ctx.world_hop_timer_minutes)
        if self.bank_when_full:
            log(
                "banking: automatic nearest-bank trip when the inventory is full "
                "(deposit all, withdraw axe, walk back)"
            )
        else:
            log("banking: disabled - the bot stops chopping when the inventory fills")
        log(
            f"woodcutting started (screen-CV tooltips: {', '.join(self.labels)}) - "
            f"{'cursor' if self.require_foreground else 'background'} input, "
            "F12 stops"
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
                log(
                    f"world hop timer: hopping to a new world "
                    f"(every {ctx.world_hop_timer_minutes:g} min)"
                )
                if ctx.world_hop(feed=self.feed) is None:
                    log("world hop failed - continuing on current world")
                self.selected_tree = None
                self.awaiting_tree = None
                idle_scans = 0
                continue
            if long_breaks.due():
                length = long_breaks.take()
                self.tally.bump("breaks")
                after_lo, after_hi = long_breaks.after_range
                for_lo, for_hi = long_breaks.for_range
                log(
                    f"taking a scheduled break for {length / 60.0:.1f} min "
                    f"(configured {for_lo:g}-{for_hi:g} min; "
                    f"next after {after_lo:g}-{after_hi:g} min)"
                )
                if not ctx.long_break(length, feed=self.feed):
                    break
                log("break finished - resuming")
                if ctx.world_hop_after_break:
                    log("world hop: hopping to a new world after break")
                    if ctx.world_hop(feed=self.feed) is not None:
                        world_hops.take()
                    else:
                        log(
                            "world hop after break failed - continuing on current world"
                        )
                self.selected_tree = None
                self.awaiting_tree = None
                continue
            if short_breaks.due():
                length = short_breaks.take()
                self.tally.bump("breaks")
                log(f"taking a short idle break ({length:.0f}s)")
                if not ctx.antiban_sleep(length):
                    break
                continue
            if not self._focus_ok():
                if not ctx.sleep(0.25):
                    break
                continue
            rect = self._logical_rect()
            if rect is None:
                if not ctx.sleep(0.25):
                    break
                continue
            left, top, width, height = rect
            scanner.set_offset((left, top))

            snapshot = self.feed.read()
            if ctx.check_death(snapshot):
                break
            player = (
                snapshot.player if snapshot is not None and snapshot.logged_in else None
            )
            if (
                self.home is None
                and player is not None
                and (int(player.world_x) != 0 or int(player.world_y) != 0)
            ):
                self.home = (
                    float(player.world_x),
                    float(player.world_y),
                    int(player.plane),
                )
            now = time.monotonic()
            moving = False
            if player is not None:
                player_pos = (int(player.world_x), int(player.world_y))
                if (
                    self._last_player_pos is not None
                    and player_pos != self._last_player_pos
                ):
                    self._player_moved_at = now
                self._last_player_pos = player_pos
                moving = (now - self._player_moved_at) < 2.0
            gained_logs = self._update_inventory_counts(snapshot)
            if self.bank_when_full and self.bank_return_home is not None:
                # Deposit succeeded but the return walk failed earlier: retry
                # getting back to the chopping spot even though the inventory
                # is no longer full.
                if snapshot is not None and self._try_bank(snapshot):
                    continue
                if not ctx.sleep(0.3):
                    break
                continue
            inventory = getattr(snapshot, "inventory", None)
            full = bool(inventory is not None and getattr(inventory, "full", False))
            if full:
                if self.bank_when_full:
                    if snapshot is not None and self._try_bank(snapshot):
                        continue
                    if not ctx.sleep(0.3):
                        break
                    continue
                if not self._full_logged:
                    self._full_logged = True
                    log(
                        "woodcutting: inventory full and banking is disabled - stopping"
                    )
                break
            self._full_logged = False

            if not self._startup_camera_done and self._rotate_camera_at_start():
                if not ctx.sleep(self.rng.uniform(0.35, 0.7)):
                    break
                continue

            if self._maybe_select_inventory_tab(snapshot):
                if not ctx.sleep(self.rng.uniform(0.25, 0.45)):
                    break
                continue

            # If the character has wandered well outside the configured tree
            # search radius (anchored at the start spot), web-walk back to the
            # start spot instead of waiting among trees it is not allowed to
            # chop.  Bank trips return to the start spot themselves.
            if (
                self.home is not None
                and player is not None
                and snapshot is not None
                and snapshot.logged_in
                and self.search_radius > 0.0
                and self.bank_return_home is None
                and time.monotonic() >= self.home_retry_at
            ):
                dist_home = math.hypot(
                    float(player.world_x) - self.home[0],
                    float(player.world_y) - self.home[1],
                )
                if dist_home > self.search_radius + 6.0:
                    self._return_to_home(
                        snapshot,
                        reason=(
                            f"wandered {dist_home:.0f} tiles from the chopping spot"
                        ),
                    )
                    if not ctx.sleep(0.25):
                        break
                    continue

            try:
                frame = self.capture.grab()
            except RuntimeError:
                if not ctx.sleep(0.3):
                    break
                continue
            self.tally.bump("scans")
            plugin_active = snapshot is not None and snapshot.logged_in
            if snapshot is None:
                self._log_throttled(
                    "no_feed",
                    target_lens_inactive_warning(
                        "woodcutting uses Target Lens tree objects when active "
                        "and is using screen-CV foliage detection until the "
                        "feed is live"
                    ),
                    10.0,
                )
            elif not snapshot.logged_in:
                self._log_throttled(
                    "not_logged_in",
                    "woodcutting: Target Lens feed is active but the game is "
                    "not logged in yet - waiting for the game feed",
                    8.0,
                )
                if not ctx.sleep(0.3):
                    break
                continue
            if plugin_active and not self._feed_active_seen:
                self._feed_active_seen = True
                log("Target Lens feed active: using exported tree objects")
            elif not plugin_active:
                self._feed_active_seen = False
            exclude = self._frame_exclusions(snapshot, left, top, width, height)
            if plugin_active:
                anchor = self._anchor(snapshot, player)
                trees = self._feed_trees(
                    snapshot, left, top, width, height, exclude, anchor
                )
                by_key = {tree.key: tree for tree in trees}
                if self.selected_tree is not None and self.selected_tree not in by_key:
                    self.selected_tree = None
                if gained_logs > 0 and self.selected_tree is not None:
                    self._clear_tree_failure(self.selected_tree)
                if self.selected_tree is not None and self._is_chopping(
                    snapshot, moving=moving
                ):
                    # Already chopping the selected tree: poll without clicking.
                    self._clear_tree_failure(self.selected_tree)
                    self.awaiting_tree = None
                    self.awaiting_until = 0.0
                    idle_scans = 0
                    if not ctx.sleep(self.rng.uniform(0.22, 0.42)):
                        break
                    continue
                if self.awaiting_tree is not None:
                    if self.awaiting_tree not in by_key:
                        self.awaiting_tree = None
                    elif time.monotonic() < self.awaiting_until or moving:
                        if not ctx.sleep(self.rng.uniform(0.2, 0.35)):
                            break
                        continue
                    else:
                        failed_key = self.awaiting_tree
                        self.awaiting_tree = None
                        self.awaiting_until = 0.0
                        skipped = self._record_tree_click_failure(failed_key)
                        if not skipped:
                            self.log(
                                f"woodcutting: click on tree at "
                                f"({failed_key[1]},{failed_key[2]}) did not "
                                "start chopping - trying another point on it"
                            )
                        if not ctx.sleep(self.rng.uniform(0.25, 0.5)):
                            break
                        continue
                if not trees:
                    # No usable tree in range while standing away from the
                    # start spot (e.g. after chopping an edge-of-radius tree):
                    # trek back so nearby trees are visible again.
                    if (
                        self.home is not None
                        and player is not None
                        and self.search_radius > 0.0
                        and time.monotonic() >= self.home_retry_at
                        and math.hypot(
                            float(player.world_x) - self.home[0],
                            float(player.world_y) - self.home[1],
                        )
                        > 3.0
                    ):
                        self._return_to_home(snapshot, reason="no usable tree in range")
                        if not ctx.sleep(0.25):
                            break
                        continue
                    # Target Lens is active: wait quietly (no random mouse or
                    # camera wandering) apart from the opt-in occasional
                    # left/right camera rotation.
                    idle_scans += 1
                    if idle_scans >= 6 and idle_scans % 6 == 0:
                        choppable = [
                            obj
                            for obj in (snapshot.objects or ())
                            if any(
                                "chop" in str(action).lower()
                                for action in (obj.actions or ())
                            )
                        ]
                        if not choppable:
                            self._log_throttled(
                                "no_tree",
                                "woodcutting: no choppable trees in the "
                                "Target Lens feed - face trees within 40 tiles "
                                "and restart RuneLite so the updated Target "
                                "Lens jar loads (trees export even when the "
                                "overlay checkbox is off)",
                                12.0,
                            )
                        else:
                            reachable = sum(1 for obj in choppable if obj.reachable)
                            named = sum(
                                1
                                for obj in choppable
                                if tree_matches_word(obj.name, self.tree_word)
                            )
                            self._log_throttled(
                                "no_tree",
                                f"woodcutting: {len(choppable)} choppable "
                                "tree(s) in the feed but none usable "
                                f"(reachable={reachable}, tree word="
                                f"{self.tree_word!r}, matching="
                                f"{named}, radius="
                                f"{self.search_radius:g} tiles) - try tree "
                                "word 'any', facing the trees or increasing "
                                "the tree radius",
                                12.0,
                            )
                    self._maybe_occasional_camera_rotation()
                    if not ctx.sleep(self.rng.uniform(0.35, 0.75)):
                        break
                    continue
                chosen = by_key.get(self.selected_tree) if self.selected_tree else None
                if chosen is None:
                    chosen = ctx.rng.choice(trees)
                if not self._maybe_human_pause("chop"):
                    break
                if self._click_feed_tree(
                    chosen.key, left, top, width, height, exclude, anchor
                ):
                    self.selected_tree = chosen.key
                    self.awaiting_tree = chosen.key
                    self.awaiting_until = time.monotonic() + self.rng.uniform(3.0, 5.0)
                    idle_scans = 0
                    if not ctx.sleep(self.rng.uniform(0.5, 1.0)):
                        break
                else:
                    # Tree vanished/was depleted between scan and click.
                    if self.selected_tree == chosen.key:
                        self.selected_tree = None
                    self._maybe_occasional_camera_rotation()
                    if not ctx.sleep(self.rng.uniform(0.25, 0.55)):
                        break
                continue

            # Screen-CV fallback (Target Lens feed missing/stale).
            candidates = tree_candidates(
                frame, exclude=exclude, max_candidates=ctx.max_candidates
            )
            target = None
            if candidates:
                target = scanner.find_target(
                    frame,
                    exclude=exclude,
                    labels=tuple(self.labels),
                    stop=ctx.stopping,
                    candidates=candidates,
                )
            if target is None:
                idle_scans += 1
                self._log_throttled(
                    "no_cv_tree",
                    "woodcutting: screen-CV fallback found no verified tree "
                    f"(tooltips: {'/'.join(self.labels)}) - enable the Target "
                    "Lens plugin for direct tree clicking",
                    15.0,
                )
                step = path.plan(idle_scans)
                if not ctx.sleep(step.pause):
                    break
                if step.rotate and self.require_foreground and self._focus_ok():
                    key = wininput.VK_LEFT if step.rotate < 0 else wininput.VK_RIGHT
                    wininput.press_key(key, hold=step.rotate_hold)
                    log("no verified tree - nudged camera to look for trees")
                elif step.drift:
                    self.mouse.drift(radius=step.drift_radius)
                continue
            if not self._maybe_human_pause("chop"):
                break
            idle_scans = 0
            self.tally.bump("probes", target.probes)
            if not ctx.sleep(self.policy.reaction_delay(self.rng)):
                break
            if not self._focus_ok():
                continue
            if not self.mouse.click_current(
                "left", dwell=self.policy.dwell, hold=self.policy.hold
            ):
                continue
            self.tally.actions += 1
            self.tally.bump(target.label)
            ctx.record_progress(
                "chop",
                {"chops": self.tally.actions, "tree": target.label},
            )
            log(
                f"chop #{self.tally.actions}: clicked verified tree word "
                f"'{target.label}' at ({target.x},{target.y}) "
                f"[hover={target.hover_score:.2f}, probes={target.probes}]"
            )
            # Keep chopping at human pace; the next scan re-verifies the tree
            # (depleted stumps stop matching and another canopy is chosen).
            if not ctx.sleep(self.rng.uniform(1.5, 2.8)):
                break
        log("woodcutting stopped: " + self.tally.summary())
        return self.tally


def run(options: dict[str, Any], ctx: BotRunContext) -> Tally:
    ctx.timer.start()
    tally = Tally(
        label="chops",
        started_at=ctx.timer.started_at,
        timer=ctx.timer,
    )
    tree_word = str(options.get("tree_word") or "any").strip().lower()
    log = ctx.log

    try:
        verifier = HoverVerifier(
            DEFAULT_HOVER_DIR, word_thresholds=TREE_WORD_THRESHOLDS
        )
    except (FileNotFoundError, ValueError) as exc:
        log(f"asset error: {exc}")
        return tally
    labels = _tree_labels(verifier, tree_word)
    if not labels:
        log(
            f"no tree hover word template for {tree_word!r} (available tree words: "
            f"{_tree_labels(verifier, 'any') or 'none'}). Capture 'Chop down Oak tree' / "
            "'Chop down Tree' with tools/capture_hover.py."
        )
        return tally

    try:
        raw_mouse, require_foreground = make_input(ctx)
    except (RuntimeError, ValueError) as exc:
        log(f"input init failed: {exc}")
        return tally
    if require_foreground and not win32.focus_window(ctx.hwnd):
        log("could not focus RuneLite yet - will keep trying")
    feed_reader = ctx.feed if ctx.feed is not None else TargetFeed()
    try:
        with win32.WindowCapture(ctx.hwnd) as raw_capture:
            transform, capture, mouse = wrap_for_canvas(
                ctx.hwnd,
                capture=raw_capture,
                mouse=raw_mouse,
                feed=feed_reader,
            )
            runner = _WoodcuttingRunner(
                options,
                ctx,
                mouse=mouse,
                capture=capture,
                transform=transform,
                feed=feed_reader,
                verifier=verifier,
                labels=labels,
                require_foreground=require_foreground,
            )
            return runner.run()
    except Exception as exc:  # noqa: BLE001 - report in UI, never crash runner
        ctx.log(f"woodcutting stopped with error: {type(exc).__name__}: {exc}")
        return tally


SPEC = BotSpec(
    id="woodcutting",
    name="Woodcutting — chop & bank logs",
    tagline="All tree types · nearest-bank webwalk · breaks",
    description=(
        "Finds reachable choppable trees from Target Lens exported tree objects "
        "(all tree species with 'any': Tree, Oak, Willow, Maple, Yew, Magic, "
        "Redwood, Teak, Mahogany, Arctic pine, Blisterwood, Jungle; or pick a "
        "specific tree type in the dropdown) and clicks each "
        "tree's exported hit point directly (sticky target until "
        "depleted), or falls back to foliage-colour canopy blobs with hover "
        "tooltip verification when the feed is inactive (the generic 'Chop "
        "down' prefix accepts every tree species).  When the inventory is "
        "full it takes the same dynamic banking trip as the fishing bot: nearest "
        "walkable ground-floor bank via "
        "the web graph (open gates/doors), click a reachable bank booth, deposit "
        "everything in one click, find and click the axe icon in the bank grid to "
        "take it back out (scrolling the bank grid when needed), close the bank "
        "and web-walk back to the chopping spot.  The tree radius option limits "
        "chopping to trees within that many tiles of the start position (0 = no "
        "limit).  At startup the camera is set to a ~45 deg player view like "
        "the combat/fishing bots (OSRS pitch ~2048, random +/-3 deg offset; "
        "not flat first-person, not top-down; toggle '45° camera at "
        "startup').  Needs an axe equipped or in the inventory."
    ),
    options=(
        OptionField(
            key="tree_word",
            label="Tree type (any = all trees)",
            kind="choice",
            default="any",
            choices=lambda: ["any", *tree_word_choices()],
            help="'any' chops every tree type. Pick a specific type to focus on it: tree (plain Tree only), oak, willow, maple, yew, magic, redwood, teak, mahogany, arctic pine, blisterwood, jungle. Target Lens matches the chosen species by object name; the screen-CV fallback verifies the generic 'Chop down' prefix (or exact captured tooltip for tree/oak).",
        ),
        OptionField(
            key="search_radius",
            label="Tree radius (tiles from start)",
            kind="int",
            default="30",
            help="Only chop trees within this many tiles of where the bot started (0 = no limit). Target Lens always exports choppable trees up to 40 tiles for the woodcutting bot.",
        ),
        OptionField(
            key="bank_when_full",
            label="Bank at nearest bank when inventory is full",
            kind="bool",
            default=True,
            help="Web-walk to nearest bank, deposit everything in one click, take the axe back out by finding and clicking it in the bank grid, return to the chopping spot (ground floor).",
        ),
        OptionField(
            key="rotate_camera_start",
            label="45° camera at startup",
            kind="bool",
            default=True,
            help="Sets the camera to a ~45 deg pitch looking at the player (OSRS pitch ~2048, random +/-3 deg offset) when the bot starts (same as combat/fishing) - not flat first-person and not top-down. Uses a real middle-drag in cursor mode, posted middle-drag in background mode, and Target Lens camera-pitch feedback when available.",
        ),
    ),
    runner=run,
    antiban_details=(
        "Humanised mouse paths (human_path): Fitts-law speed, curved Bezier trajectory, hand tremor, overshoot/correction and jittered settle/dwell/hold timing.",
        "PlayerSense per-account profile is loaded on START and tunes reaction, pause and mouse-speed traits consistently across sessions.",
        "Target Lens trees are chosen among visible reachable choppable trees and clicked directly at their fresh exported hit points with slight jitter; the selection stays sticky until the tree is depleted. While the Target Lens feed is active the bot waits quietly without random mouse/camera wandering.",
        "Randomized chop waits, occasional longer human pauses between trees, short idle breaks, scheduled long breaks inside the configured after/for minute ranges, startup ~45 deg camera pitch, opt-in occasional left/right camera rotation up to 180 deg when no tree is visible, and web-walk banking that deposits everything then withdraws the axe by clicking its bank icon.",
    ),
)
