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
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

#: Default output path of the RuneLite plugin (and of this reader).
DEFAULT_FEED_PATH = Path.home() / ".runelite" / "target-lens.json"

#: Snapshot older than this (seconds) is considered stale and ignored.
DEFAULT_MAX_AGE = 2.0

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
    menu: FeedMenu | None = None
    reach: FeedReach | None = None

    @property
    def age(self) -> float:
        """Seconds since the plugin wrote this snapshot."""
        return max(0.0, time.time() - self.timestamp)

    @property
    def logged_in(self) -> bool:
        return self.game_state == "LOGGED_IN" and self.player is not None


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
    canvas_screen = (screen_x, screen_y) if screen_x >= 0 and screen_y >= 0 else None
    raw_camera_pitch = canvas.get("camera_pitch")
    raw_camera_yaw = canvas.get("camera_yaw")
    camera_pitch = _int(raw_camera_pitch) if raw_camera_pitch is not None else None
    camera_yaw = _int(raw_camera_yaw) if raw_camera_yaw is not None else None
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
        )
    npcs: list[FeedNpc] = []
    raw_npcs = data.get("npcs")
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
    objects: list[FeedObject] = []
    raw_objects = data.get("objects")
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
    return FeedSnapshot(
        timestamp=float(ts_ms) / 1000.0,
        game_state=str(data.get("game_state", "UNKNOWN")),
        canvas_w=canvas_w,
        canvas_h=canvas_h,
        canvas_screen=canvas_screen,
        player=player,
        npcs=tuple(npcs),
        objects=tuple(objects),
        items=tuple(items),
        read_at=time.monotonic(),
        camera_pitch=camera_pitch,
        camera_yaw=camera_yaw,
        menu=menu,
        reach=reach,
    )


class TargetFeed:
    """Reads the plugin's JSON file safely; returns ``None`` when unusable."""

    def __init__(
        self,
        path: Path | str | None = None,
        max_age: float = DEFAULT_MAX_AGE,
    ) -> None:
        self.path = Path(path) if path is not None else DEFAULT_FEED_PATH
        self.max_age = float(max_age)

    def read(self) -> FeedSnapshot | None:
        """Return the latest fresh snapshot, or None if missing/stale/invalid."""
        try:
            raw = self.path.read_bytes()
        except OSError:
            return None
        try:
            data = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return None
        snapshot = parse_snapshot(data)
        if snapshot is None:
            return None
        age = time.time() - snapshot.timestamp
        if age > self.max_age or age < -5.0:
            return None
        return snapshot
