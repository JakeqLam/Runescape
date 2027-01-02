"""Reader for the JSON snapshot written by the RuneLite target plugin.

The optional RuneLite plugin ``runelite_plugin/`` (sideloaded in developer
mode) exports, roughly 20 times per second, the local player and every
attackable NPC it can see: name, id, tile distance, health ratio, screen-space
convex hull and click point, in game-canvas and desktop-screen coordinates.

When that feed is present and fresh the combat bot uses its positions as the
primary hover targets; if the file is missing, stale or malformed the bot
silently falls back to its screen-only minimap/motion/colour detection.
"""

from __future__ import annotations

import base64
import json
import math
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

#: Default output path of the RuneLite plugin (and of this reader).
DEFAULT_FEED_PATH = Path.home() / ".runelite" / "target-lens.json"

#: Snapshot older than this (seconds) is considered stale and ignored.
DEFAULT_MAX_AGE = 2.0


def target_lens_inactive_warning(consequence: str = "") -> str:
    """Consistent warning logged by every bot when the Target Lens feed is off."""
    message = (
        "WARNING: Target Lens plugin is not active - enable the Target Lens "
        "plugin in RuneLite (close and reopen RuneLite after plugin updates "
        "so the updated jar loads)"
    )
    consequence = str(consequence).strip()
    return f"{message}; {consequence}" if consequence else message


Point = tuple[int, int]
Box = tuple[int, int, int, int]


def _int(value: object, default: int = 0) -> int:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def _bool(value: object) -> bool:
    return bool(value)


def _point(value: object) -> Point | None:
    if isinstance(value, (list, tuple)) and len(value) == 2:
        try:
            return int(value[0]), int(value[1])
        except (TypeError, ValueError):
            return None
    return None


def _box(value: object) -> Box | None:
    if isinstance(value, (list, tuple)) and len(value) == 4:
        try:
            return int(value[0]), int(value[1]), int(value[2]), int(value[3])
        except (TypeError, ValueError):
            return None
    return None


def _clean_text(value: object) -> str:
    if value is None:
        return ""
    return re.sub(r"<[^>]*>", "", str(value)).strip()


@dataclass(frozen=True)
class FeedPlayer:
    """Local player info from the plugin."""

    name: str = "?"
    world_x: int = 0
    world_y: int = 0
    plane: int = 0
    hit: Point | None = None  # game-canvas pixels
    screen_hit: Point | None = None  # desktop screen pixels
    hull: Box | None = None
    targeting_index: int | None = None  # NPC index the player is interacting with
    animation: int = 0
    dead: bool = False
    health_ratio: int = -1
    health_scale: int = -1


@dataclass(frozen=True)
class FeedWorldRow:
    """One visible row of the in-game world switcher list."""

    world_id: int
    bounds: Box
    safe: bool = True


@dataclass(frozen=True)
class FeedWorldUi:
    """Read-only screen metadata for the logout/world-switcher panel."""

    switcher: Box | None = None
    rows: tuple[FeedWorldRow, ...] = ()
    viewport: Box | None = None  # visible clipped world-list rectangle


@dataclass(frozen=True)
class FeedNpc:
    """One NPC exported by the plugin."""

    index: int
    npc_id: int
    name: str
    combat_level: int
    world_x: int
    world_y: int
    plane: int
    distance: int
    health_ratio: int
    health_scale: int
    dead: bool
    targeting_me: bool
    attackable: bool
    actions: tuple[str, ...] = ()
    hull: Box | None = None
    tile: Point | None = None
    hit: Point | None = None  # game-canvas pixels
    screen_hit: Point | None = None  # desktop screen pixels
    minimap: Point | None = None
    animation: int = 0
    category: str = ""
    reachable: bool = True


@dataclass(frozen=True)
class FeedObject:
    """One interactable game object exported by the plugin (tree, bank booth...)."""

    obj_id: int
    name: str
    kind: str
    world_x: int
    world_y: int
    plane: int
    distance: int
    category: str = ""
    actions: tuple[str, ...] = ()
    hull: Box | None = None
    tile: Point | None = None
    hit: Point | None = None
    screen_hit: Point | None = None
    reachable: bool = True


@dataclass(frozen=True)
class FeedItem:
    """One ground item / drop exported by the plugin."""

    item_id: int
    name: str
    quantity: int
    owner: int
    world_x: int
    world_y: int
    plane: int
    distance: int
    tile: Point | None = None
    hit: Point | None = None
    screen_hit: Point | None = None
    reachable: bool = True


@dataclass(frozen=True)
class FeedMenuEntry:
    """One entry of the OSRS right-click / minimenu, bottom-to-top order."""

    option: str
    target: str = ""
    identifier: int = 0


@dataclass(frozen=True)
class FeedMenu:
    """The currently open right-click menu exported by the plugin."""

    x: int
    y: int
    width: int
    height: int
    entries: tuple[FeedMenuEntry, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class FeedWidget:
    """One visible widget text/bounds row exported for dialogue UI."""

    widget_id: int
    group: int
    child: int
    index: int
    text: str
    bounds: Box | None = None


@dataclass(frozen=True)
class FeedReach:
    """Collision flood-fill reachable tile grid exported by the plugin.

    ``x, y`` is the world tile of grid cell (0, 0); bits are row-major by
    world tile Y then X (``bit = (wy - y) * width + (wx - x)``).
    """

    x: int
    y: int
    width: int
    height: int
    bits: bytes

    def tile_reachable(self, world_x: float, world_y: float) -> bool | None:
        """True/False when inside the local scene grid, None when outside."""
        col = round(float(world_x)) - self.x
        row = round(float(world_y)) - self.y
        if col < 0 or row < 0 or col >= self.width or row >= self.height:
            return None
        bit = row * self.width + col
        byte_index = bit >> 3
        if byte_index >= len(self.bits):
            return None
        return bool(self.bits[byte_index] & (1 << (bit & 7)))


@dataclass(frozen=True)
class FeedInventoryItem:
    """One occupied backpack slot exported by the plugin."""

    slot: int
    item_id: int
    name: str = ""
    quantity: int = 1


@dataclass(frozen=True)
class FeedInventory:
    """Player inventory usage exported by the plugin."""

    used: int
    slots: int
    items: tuple[FeedInventoryItem, ...] = ()

    @property
    def free(self) -> int:
        return max(0, self.slots - self.used)

    @property
    def full(self) -> bool:
        return self.slots > 0 and self.used >= self.slots


@dataclass(frozen=True)
class FeedSkill:
    """One read-only skill observation exported by the plugin."""

    skill: str
    xp: int
    level: int = 0
    boosted: int | None = None


@dataclass(frozen=True)
class FeedSnapshot:
    """One consistent snapshot written by the plugin."""

    timestamp: float  # wall-clock seconds (from the plugin's ``ts`` field)
    game_state: str
    canvas_w: int
    canvas_h: int
    canvas_screen: Point | None = None
    player: FeedPlayer | None = None
    npcs: tuple[FeedNpc, ...] = field(default_factory=tuple)
    objects: tuple[FeedObject, ...] = field(default_factory=tuple)
    items: tuple[FeedItem, ...] = field(default_factory=tuple)
    read_at: float = 0.0  # time.monotonic() when Python read it
    camera_pitch: int | None = None  # raw client camera pitch (angle units)
    camera_yaw: int | None = None
    is_resized: bool | None = None  # client.isResized() (False = Fixed mode)
    menu: FeedMenu | None = None
    menu_supported: bool = False  # plugin JSON carries the "menu" field
    reach: FeedReach | None = None
    inventory: FeedInventory | None = None
    quest_npcs: tuple[FeedNpc, ...] | None = None
    quest_objects: tuple[FeedObject, ...] | None = None
    widgets: tuple[FeedWidget, ...] | None = None
    tabs: dict[str, Box] | None = None
    inventory_bounds: Box | None = None
    tick: int | None = None
    skills: tuple[FeedSkill, ...] = ()
    skills_timestamp: float | None = None
    skills_supported: bool = False  # plugin JSON carries the "skills" field
    world: int = 0  # current OSRS world id reported by the plugin
    world_candidates: tuple[int, ...] = ()
    world_ui: FeedWorldUi | None = None
    world_supported: bool = False  # plugin JSON carries the "world" field

    @property
    def age(self) -> float:
        """Seconds since the plugin wrote this snapshot."""
        return max(0.0, time.time() - self.timestamp)

    @property
    def logged_in(self) -> bool:
        return self.game_state == "LOGGED_IN" and self.player is not None


def _parse_npcs(raw_npcs: object) -> tuple[FeedNpc, ...]:
    npcs: list[FeedNpc] = []
    if isinstance(raw_npcs, list):
        for raw in raw_npcs:
            if not isinstance(raw, dict):
                continue
            world = raw.get("world")
            if not isinstance(world, (list, tuple)) or len(world) < 2:
                continue
            actions_raw = raw.get("actions")
            actions = (
                tuple(str(action) for action in actions_raw)
                if isinstance(actions_raw, list)
                else ()
            )
            npcs.append(
                FeedNpc(
                    index=_int(raw.get("index"), -1),
                    npc_id=_int(raw.get("id"), -1),
                    name=str(raw.get("name", "?")),
                    combat_level=_int(raw.get("level"), 0),
                    world_x=_int(world[0]),
                    world_y=_int(world[1]),
                    plane=_int(raw.get("plane"), 0),
                    distance=_int(raw.get("dist"), 0),
                    health_ratio=_int(raw.get("hp"), -1),
                    health_scale=_int(raw.get("hps"), -1),
                    dead=_bool(raw.get("dead")),
                    targeting_me=_bool(raw.get("targeting_me")),
                    attackable=_bool(raw.get("attackable")),
                    actions=actions,
                    hull=_box(raw.get("hull")),
                    tile=_point(raw.get("tile")),
                    hit=_point(raw.get("hit")),
                    screen_hit=_point(raw.get("screen_hit")),
                    minimap=_point(raw.get("minimap")),
                    animation=_int(raw.get("anim"), 0),
                    category=str(raw.get("category", "")),
                    reachable=_bool(raw.get("reachable", True)),
                )
            )
    return tuple(npcs)


def _parse_objects(raw_objects: object) -> tuple[FeedObject, ...]:
    objects: list[FeedObject] = []
    if isinstance(raw_objects, list):
        for raw in raw_objects:
            if not isinstance(raw, dict):
                continue
            world = raw.get("world")
            if not isinstance(world, (list, tuple)) or len(world) < 2:
                continue
            actions_raw = raw.get("actions")
            actions = (
                tuple(str(action) for action in actions_raw)
                if isinstance(actions_raw, list)
                else ()
            )
            objects.append(
                FeedObject(
                    obj_id=_int(raw.get("id"), -1),
                    name=str(raw.get("name", "?")),
                    kind=str(raw.get("kind", "game")),
                    world_x=_int(world[0]),
                    world_y=_int(world[1]),
                    plane=_int(raw.get("plane"), 0),
                    distance=_int(raw.get("dist"), 0),
                    category=str(raw.get("category", "")),
                    actions=actions,
                    hull=_box(raw.get("hull")),
                    tile=_point(raw.get("tile")),
                    hit=_point(raw.get("hit")),
                    screen_hit=_point(raw.get("screen_hit")),
                    reachable=_bool(raw.get("reachable", True)),
                )
            )
    return tuple(objects)


def _finite_number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        number = float(value)
    except (OverflowError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _parse_skills(raw_skills: object) -> tuple[tuple[FeedSkill, ...], float | None]:
    """Parse the optional read-only ``skills`` block; malformed entries skipped."""
    if not isinstance(raw_skills, dict):
        return (), None
    raw_ts = _finite_number(raw_skills.get("ts"))
    timestamp = raw_ts / 1000.0 if raw_ts is not None and raw_ts > 0 else None
    raw_entries = raw_skills.get("entries")
    if not isinstance(raw_entries, dict):
        return (), timestamp
    entries: list[FeedSkill] = []
    seen: set[str] = set()
    for raw_key, value in raw_entries.items():
        key = _clean_text(raw_key).lower()
        if not key or key in seen or not isinstance(value, dict):
            continue
        xp_value = _finite_number(value.get("xp"))
        if xp_value is None or xp_value < 0:
            continue
        level_value = _finite_number(value.get("level"))
        boosted_value = _finite_number(value.get("boosted"))
        seen.add(key)
        entries.append(
            FeedSkill(
                skill=key,
                xp=int(xp_value),
                level=max(0, int(level_value)) if level_value is not None else 0,
                boosted=(
                    max(0, int(boosted_value)) if boosted_value is not None else None
                ),
            )
        )
    return tuple(entries), timestamp


def parse_snapshot(data: object) -> FeedSnapshot | None:
    """Parse a decoded JSON object into a :class:`FeedSnapshot`."""
    if not isinstance(data, dict) or data.get("plugin") != "target-lens":
        return None
    ts_ms = data.get("ts")
    if not isinstance(ts_ms, (int, float)) or ts_ms <= 0:
        return None
    canvas = data.get("canvas") if isinstance(data.get("canvas"), dict) else {}
    canvas_w = _int(canvas.get("w"), 0)
    canvas_h = _int(canvas.get("h"), 0)
    if canvas_w <= 0 or canvas_h <= 0:
        return None
    screen_x = _int(canvas.get("screen_x"), -1)
    screen_y = _int(canvas.get("screen_y"), -1)
    # Negative coordinates are valid on monitors left of / above the primary;
    # the plugin writes (-1, -1) only when the canvas screen position is unavailable.
    has_canvas_screen = not (screen_x == -1 and screen_y == -1)
    canvas_screen = (screen_x, screen_y) if has_canvas_screen else None
    raw_camera_pitch = canvas.get("camera_pitch")
    raw_camera_yaw = canvas.get("camera_yaw")
    camera_pitch = _int(raw_camera_pitch) if raw_camera_pitch is not None else None
    camera_yaw = _int(raw_camera_yaw) if raw_camera_yaw is not None else None
    is_resized = bool(canvas.get("resized")) if "resized" in canvas else None
    player: FeedPlayer | None = None
    raw_player = data.get("player")
    if isinstance(raw_player, dict):
        world = raw_player.get("world")
        world_x = _int(world[0]) if isinstance(world, (list, tuple)) and world else 0
        world_y = (
            _int(world[1]) if isinstance(world, (list, tuple)) and len(world) > 1 else 0
        )
        raw_targeting = raw_player.get("targeting")
        targeting_index = _int(raw_targeting, -1) if raw_targeting is not None else None
        player = FeedPlayer(
            name=str(raw_player.get("name", "?")),
            world_x=world_x,
            world_y=world_y,
            plane=_int(raw_player.get("plane"), 0),
            hit=_point(raw_player.get("hit")),
            screen_hit=_point(raw_player.get("screen_hit")),
            hull=_box(raw_player.get("hull")),
            targeting_index=targeting_index,
            animation=_int(raw_player.get("anim"), 0),
            dead=_bool(raw_player.get("dead", False)),
            health_ratio=_int(raw_player.get("hp"), -1),
            health_scale=_int(raw_player.get("hps"), -1),
        )
    quest_rows = data.get("quest_npcs")
    objects = _parse_objects(data.get("objects"))
    raw_quest_objects = data.get("quest_objects")
    quest_objects = (
        _parse_objects(raw_quest_objects)
        if isinstance(raw_quest_objects, list)
        else None
    )
    items: list[FeedItem] = []
    raw_items = data.get("items")
    if isinstance(raw_items, list):
        for raw in raw_items:
            if not isinstance(raw, dict):
                continue
            world = raw.get("world")
            if not isinstance(world, (list, tuple)) or len(world) < 2:
                continue
            items.append(
                FeedItem(
                    item_id=_int(raw.get("id"), -1),
                    name=str(raw.get("name", "?")),
                    quantity=_int(raw.get("qty"), 0),
                    owner=_int(raw.get("owner"), 0),
                    world_x=_int(world[0]),
                    world_y=_int(world[1]),
                    plane=_int(raw.get("plane"), 0),
                    distance=_int(raw.get("dist"), 0),
                    tile=_point(raw.get("tile")),
                    hit=_point(raw.get("hit")),
                    screen_hit=_point(raw.get("screen_hit")),
                    reachable=_bool(raw.get("reachable", True)),
                )
            )
    menu: FeedMenu | None = None
    raw_menu = data.get("menu")
    if isinstance(raw_menu, dict):
        raw_entries = raw_menu.get("entries")
        menu_entries: list[FeedMenuEntry] = []
        if isinstance(raw_entries, list):
            for raw in raw_entries:
                if not isinstance(raw, dict):
                    continue
                menu_entries.append(
                    FeedMenuEntry(
                        option=_clean_text(raw.get("option")),
                        target=_clean_text(raw.get("target")),
                        identifier=_int(raw.get("id"), 0),
                    )
                )
        if menu_entries:
            menu = FeedMenu(
                x=_int(raw_menu.get("x"), 0),
                y=_int(raw_menu.get("y"), 0),
                width=_int(raw_menu.get("width"), 0),
                height=_int(raw_menu.get("height"), 0),
                entries=tuple(menu_entries),
            )
    widgets: tuple[FeedWidget, ...] | None = None
    raw_widgets = data.get("widgets")
    if isinstance(raw_widgets, list):
        parsed_widgets: list[FeedWidget] = []
        for raw in raw_widgets:
            if not isinstance(raw, dict):
                continue
            text = _clean_text(raw.get("text"))
            if not text:
                continue
            parsed_widgets.append(
                FeedWidget(
                    widget_id=_int(raw.get("id"), 0),
                    group=_int(raw.get("group"), 0),
                    child=_int(raw.get("child"), 0),
                    index=_int(raw.get("index"), 0),
                    text=text,
                    bounds=_box(raw.get("bounds")),
                )
            )
        widgets = tuple(parsed_widgets)
    inventory_bounds = _box(data.get("inventory_bounds"))
    if inventory_bounds is not None and (
        inventory_bounds[2] <= 0 or inventory_bounds[3] <= 0
    ):
        inventory_bounds = None
    tabs: dict[str, Box] | None = None
    raw_tabs = data.get("tabs")
    if isinstance(raw_tabs, dict):
        parsed_tabs: dict[str, Box] = {}
        for key, value in raw_tabs.items():
            box = _box(value)
            if box is not None and box[2] > 0 and box[3] > 0:
                parsed_tabs[str(key)] = box
        tabs = parsed_tabs
    reach: FeedReach | None = None
    raw_reach = data.get("reach")
    if isinstance(raw_reach, dict):
        reach_x = _int(raw_reach.get("x"), 0)
        reach_y = _int(raw_reach.get("y"), 0)
        reach_w = _int(raw_reach.get("w"), 0)
        reach_h = _int(raw_reach.get("h"), 0)
        raw_bits = raw_reach.get("bits")
        if isinstance(raw_bits, str) and 0 < reach_w <= 512 and 0 < reach_h <= 512:
            try:
                bits = base64.b64decode(raw_bits, validate=True)
            except (ValueError, TypeError):
                bits = b""
            if len(bits) >= (reach_w * reach_h + 7) // 8:
                reach = FeedReach(reach_x, reach_y, reach_w, reach_h, bits)
    inventory: FeedInventory | None = None
    raw_inventory = data.get("inventory")
    if isinstance(raw_inventory, dict):
        inv_used = _int(raw_inventory.get("used"), -1)
        inv_slots = _int(raw_inventory.get("slots"), 0)
        if inv_used >= 0 and inv_slots > 0:
            # The OSRS player backpack always has 28 slots.  Older plugin
            # builds derived "slots" from ItemContainer.getItems().length,
            # which can be trimmed to the last occupied slot (e.g. 1/1 after a
            # single cowhide) and falsely triggers full-inventory banking.
            inv_slots = max(inv_slots, 28)
            inv_used = min(inv_used, inv_slots)
            inv_items: list[FeedInventoryItem] = []
            raw_items = raw_inventory.get("items")
            if isinstance(raw_items, list):
                for raw_item in raw_items:
                    if not isinstance(raw_item, dict):
                        continue
                    slot = _int(raw_item.get("slot"), -1)
                    item_id = _int(raw_item.get("id"), -1)
                    if slot < 0 or slot >= inv_slots or item_id < 0:
                        continue
                    quantity = max(1, _int(raw_item.get("qty"), 1))
                    name = _clean_text(raw_item.get("name")) or f"item {item_id}"
                    inv_items.append(
                        FeedInventoryItem(
                            slot=slot,
                            item_id=item_id,
                            name=name,
                            quantity=quantity,
                        )
                    )
            inventory = FeedInventory(inv_used, inv_slots, tuple(inv_items))
    raw_skills = data.get("skills")
    skills, skills_timestamp = _parse_skills(raw_skills)
    skills_supported = "skills" in data
    world = _int(data.get("world"), 0)
    raw_world_candidates = data.get("world_candidates")
    world_candidates: tuple[int, ...] = ()
    if isinstance(raw_world_candidates, (list, tuple)):
        seen_worlds: set[int] = set()
        parsed_worlds: list[int] = []
        for raw_world in raw_world_candidates:
            world_id = _int(raw_world, 0)
            if world_id <= 0 or world_id in seen_worlds:
                continue
            seen_worlds.add(world_id)
            parsed_worlds.append(world_id)
        world_candidates = tuple(parsed_worlds)
    world_ui: FeedWorldUi | None = None
    raw_world_ui = data.get("world_ui")
    if isinstance(raw_world_ui, dict):
        switcher = _box(raw_world_ui.get("switcher"))
        viewport = _box(raw_world_ui.get("viewport"))
        rows: list[FeedWorldRow] = []
        raw_rows = raw_world_ui.get("rows")
        if isinstance(raw_rows, list):
            for raw_row in raw_rows:
                if not isinstance(raw_row, dict):
                    continue
                world_id = _int(raw_row.get("world"), 0)
                bounds = _box(raw_row.get("bounds"))
                if world_id <= 0 or bounds is None:
                    continue
                rows.append(
                    FeedWorldRow(
                        world_id=world_id,
                        bounds=bounds,
                        safe=_bool(raw_row.get("safe", True)),
                    )
                )
        world_ui = FeedWorldUi(switcher=switcher, rows=tuple(rows), viewport=viewport)
    world_supported = "world" in data
    return FeedSnapshot(
        timestamp=float(ts_ms) / 1000.0,
        game_state=str(data.get("game_state", "UNKNOWN")),
        canvas_w=canvas_w,
        canvas_h=canvas_h,
        canvas_screen=canvas_screen,
        player=player,
        npcs=_parse_npcs(data.get("npcs")),
        quest_npcs=_parse_npcs(quest_rows) if isinstance(quest_rows, list) else None,
        quest_objects=quest_objects,
        widgets=widgets,
        tabs=tabs,
        inventory_bounds=inventory_bounds,
        tick=_int(canvas["tick"]) if type(canvas.get("tick")) is int else None,
        objects=objects,
        items=tuple(items),
        read_at=time.monotonic(),
        camera_pitch=camera_pitch,
        camera_yaw=camera_yaw,
        is_resized=is_resized,
        menu=menu,
        menu_supported="menu" in data,
        reach=reach,
        inventory=inventory,
        skills=skills,
        skills_timestamp=skills_timestamp,
        skills_supported=skills_supported,
        world=world,
        world_candidates=world_candidates,
        world_ui=world_ui,
        world_supported=world_supported,
    )


@dataclass(frozen=True)
class FeedCanvasMapping:
    """Map Target Lens logical canvas coordinates to physical pixels.

    RuneLite reports ``canvas.w/h`` and screen-space points in its logical
    rendering coordinate system.  Under display scaling or stretched mode the
    AWT canvas component on screen can be larger/smaller, so the logical canvas
    must be scaled to the physical canvas rectangle before converting to
    desktop screen pixels or captured-frame pixels.
    """

    origin: Point  # physical desktop origin of the game canvas
    scale_x: float
    scale_y: float
    logical_origin: Point | None = None
    client_origin: Point = (0, 0)

    def screen_point(
        self,
        *,
        hit: Point | None = None,
        screen_hit: Point | None = None,
    ) -> Point | None:
        """Return the physical desktop point for a feed point, or None."""
        if screen_hit is not None and self.logical_origin is not None:
            lx = int(screen_hit[0]) - int(self.logical_origin[0])
            ly = int(screen_hit[1]) - int(self.logical_origin[1])
        elif hit is not None:
            lx, ly = int(hit[0]), int(hit[1])
        elif screen_hit is not None:
            lx, ly = int(screen_hit[0]), int(screen_hit[1])
        else:
            return None
        return (
            round(self.origin[0] + lx * self.scale_x),
            round(self.origin[1] + ly * self.scale_y),
        )

    def frame_point(
        self,
        *,
        hit: Point | None = None,
        screen_hit: Point | None = None,
    ) -> Point | None:
        """Return the physical point relative to the captured client area."""
        point = self.screen_point(hit=hit, screen_hit=screen_hit)
        if point is None:
            return None
        return point[0] - int(self.client_origin[0]), point[1] - int(
            self.client_origin[1]
        )


def feed_canvas_mapping(
    snapshot: FeedSnapshot,
    *,
    canvas_rect: tuple[int, int, int, int, int] | None = None,
    client_rect: tuple[int, int, ...] | None = None,
) -> FeedCanvasMapping:
    """Build the logical-to-physical transform for the live game canvas.

    ``canvas_rect`` is the live AWT child rectangle ``(hwnd, left, top, w, h)``
    from :func:`opencvbot.win32.find_game_canvas`.  When it is unavailable
    (offline tests / minimized window) the feed's own canvas geometry is used
    unscaled, preserving the raw plugin behavior.
    """
    logical_origin = snapshot.canvas_screen
    client_origin = (
        (int(client_rect[0]), int(client_rect[1]))
        if client_rect is not None and len(client_rect) >= 2
        else (0, 0)
    )
    logical_w = int(snapshot.canvas_w) if snapshot.canvas_w else 0
    logical_h = int(snapshot.canvas_h) if snapshot.canvas_h else 0
    if canvas_rect is not None and len(canvas_rect) >= 5:
        _hwnd, left, top, width, height = canvas_rect[:5]
        if logical_w > 0 and logical_h > 0 and width > 0 and height > 0:
            return FeedCanvasMapping(
                origin=(int(left), int(top)),
                scale_x=float(width) / float(logical_w),
                scale_y=float(height) / float(logical_h),
                logical_origin=logical_origin,
                client_origin=client_origin,
            )
    origin = logical_origin if logical_origin is not None else client_origin
    return FeedCanvasMapping(
        origin=(int(origin[0]), int(origin[1])),
        scale_x=1.0,
        scale_y=1.0,
        logical_origin=logical_origin,
        client_origin=client_origin,
    )


class TargetFeed:
    """Reads the plugin's JSON file safely; returns ``None`` when unusable.

    RuneLite's Target Lens plugin writes one shared ``target-lens.json`` path,
    so when several clients run at once each client overwrites the file in
    turn.  ``player_name`` binds a reader to one character: snapshots from
    other clients are ignored and the last matching snapshot is reused
    briefly while the other client's write is on disk (``filter_cache_s``).
    """

    def __init__(
        self,
        path: Path | str | None = None,
        max_age: float = DEFAULT_MAX_AGE,
        *,
        player_name: str | None = None,
        filter_cache_s: float = 2.0,
    ) -> None:
        self.path = Path(path) if path is not None else DEFAULT_FEED_PATH
        self.max_age = float(max_age)
        self.filter_cache_s = max(0.0, min(self.max_age, float(filter_cache_s)))
        self.player_name: str | None = None
        self._cached_snapshot: FeedSnapshot | None = None
        self._cached_at = 0.0
        self.set_player_name(player_name)

    def set_player_name(self, player_name: str | None) -> None:
        """Bind this reader to a character name (or ``None`` for any client)."""
        name = str(player_name).strip() if player_name else None
        if name == "?" or (name is not None and name.startswith("#")):
            # "?" and Jagex-account placeholder labels such as "#Player1971"
            # are not real character names; don't filter the feed by them.
            name = None
        if name == self.player_name:
            return
        self.player_name = name
        self._cached_snapshot = None
        self._cached_at = 0.0

    def _fresh_cached(self) -> FeedSnapshot | None:
        snapshot = self._cached_snapshot
        if snapshot is None:
            return None
        age = time.time() - snapshot.timestamp
        cached_age = time.monotonic() - self._cached_at
        limit = min(self.max_age, self.filter_cache_s)
        if age > limit or age < -5.0 or cached_age > limit:
            return None
        return snapshot

    def read(self) -> FeedSnapshot | None:
        """Return the latest fresh snapshot, or None if missing/stale/invalid."""
        try:
            raw = self.path.read_bytes()
        except OSError:
            return self._fresh_cached() if self.player_name else None
        try:
            data = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return self._fresh_cached() if self.player_name else None
        snapshot = parse_snapshot(data)
        if snapshot is None:
            return self._fresh_cached() if self.player_name else None
        age = time.time() - snapshot.timestamp
        if age > self.max_age or age < -5.0:
            if self.player_name:
                return self._fresh_cached()
            return None
        if not self.player_name:
            return snapshot
        player = snapshot.player
        if player is not None and player.name == self.player_name:
            self._cached_snapshot = snapshot
            self._cached_at = time.monotonic()
            return snapshot
        # Snapshot belongs to another client (or has no player while our
        # client is transitioning).  Reuse our last matching snapshot while
        # it is still fresh enough, otherwise treat the feed as absent.
        return self._fresh_cached()
