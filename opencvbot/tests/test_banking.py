"""Tests for dynamic banking, web walking and the new menu-aware looting."""

from __future__ import annotations

import itertools
import random
import time

import numpy as np
import pytest

from opencvbot import webwalk
from opencvbot.antiban import AntibanPolicy
from opencvbot.banking import (
    AUTO_BANKS,
    DRAYNOR_BANK,
    GRAND_EXCHANGE_BANK,
    bank_interface_open,
    find_bank_booth,
    nearest_bank,
)
from opencvbot.bot import BotStats, GoblinBot
from opencvbot.layout import minimap_geometry
from opencvbot.loot import DEFAULT_LOOT_DB
from opencvbot.plugin_feed import (
    FeedItem,
    FeedMenu,
    FeedMenuEntry,
    FeedObject,
    FeedPlayer,
    FeedSnapshot,
    parse_snapshot,
)


def _player(x: int = 3253, y: int = 3261, yaw: int = 15090) -> FeedPlayer:
    return FeedPlayer(
        name="Qwilogo",
        world_x=x,
        world_y=y,
        plane=0,
        hit=(624, 373),
        screen_hit=(918, 556),
    )


def _snapshot(
    *,
    items: tuple[FeedItem, ...] = (),
    objects: tuple[FeedObject, ...] = (),
    menu: FeedMenu | None = None,
    player: FeedPlayer | None = None,
    yaw: int = 15090,
) -> FeedSnapshot:
    return FeedSnapshot(
        timestamp=time.time(),
        game_state="LOGGED_IN",
        canvas_w=1243,
        canvas_h=754,
        canvas_screen=(294, 183),
        player=player or _player(),
        npcs=(),
        objects=objects,
        items=items,
        camera_yaw=yaw,
        menu=menu,
    )


def test_parse_snapshot_menu_export() -> None:
    now_ms = int(time.time() * 1000)
    snapshot = parse_snapshot(
        {
            "plugin": "target-lens",
            "ts": now_ms,
            "game_state": "LOGGED_IN",
            "canvas": {
                "w": 1243,
                "h": 754,
                "screen_x": 294,
                "screen_y": 183,
                "camera_yaw": 15090,
                "camera_pitch": 2628,
            },
            "player": {"name": "Qwilogo", "world": [3253, 3261], "plane": 0},
            "npcs": [],
            "objects": [],
            "items": [],
            "menu": {
                "x": 470,
                "y": 400,
                "width": 120,
                "height": 80,
                "entries": [
                    {"option": "Cancel", "target": "", "id": 0},
                    {
                        "option": "Take",
                        "target": "<col=ff9040>Cowhide</col>",
                        "id": 1739,
                    },
                ],
            },
        }
    )
    assert snapshot is not None and snapshot.menu is not None
    assert (snapshot.menu.x, snapshot.menu.y) == (470, 400)
    assert snapshot.menu.entries[1].option == "Take"
    assert snapshot.menu.entries[1].target == "Cowhide"
    assert snapshot.menu.entries[1].identifier == 1739


def test_open_nearby_door_ignores_unrelated_route_door() -> None:
    door = FeedObject(
        obj_id=1558,
        name="Door",
        kind="game",
        world_x=3250,
        world_y=3267,
        plane=0,
        distance=5,
        category="door",
        actions=("Open",),
        screen_hit=(600, 400),
        reachable=True,
    )
    clicks: list[tuple[int, int]] = []

    class FakeMouse:
        def click(self, x: int, y: int, **_kw: object) -> bool:
            clicks.append((x, y))
            return True

    class FakeFeed:
        def read(self) -> FeedSnapshot:
            return _snapshot(objects=(door,), player=_player(3250, 3260))

    opened = webwalk._open_nearby_door(
        (3250.0, 3260.0),
        (3260.0, 3260.0),
        mouse=FakeMouse(),
        read_feed=FakeFeed().read,
        sleep=lambda _seconds: True,
        stop=lambda: False,
        log=lambda _message: None,
        route=[(3250.0, 3260.0), (3260.0, 3260.0)],
        idx=1,
    )
    assert opened is False
    assert clicks == []


def test_parse_snapshot_reachability_grid() -> None:
    import base64

    # 4x2 grid anchored at world (3200, 3260): reachable tiles (3201,3260)
    # and (3203,3261) -> bit indices 1 and 7.
    bits = bytearray(1)
    bits[0] |= 1 << 1
    bits[0] |= 1 << 7
    snapshot = parse_snapshot(
        {
            "plugin": "target-lens",
            "ts": int(time.time() * 1000),
            "game_state": "LOGGED_IN",
            "canvas": {"w": 1243, "h": 754},
            "reach": {
                "x": 3200,
                "y": 3260,
                "w": 4,
                "h": 2,
                "bits": base64.b64encode(bytes(bits)).decode("ascii"),
            },
            "player": {"name": "Qwilogo", "world": [3201, 3260], "plane": 0},
            "npcs": [],
            "objects": [],
            "items": [],
        }
    )
    assert snapshot is not None and snapshot.reach is not None
    reach = snapshot.reach
    assert reach.tile_reachable(3201, 3260) is True
    assert reach.tile_reachable(3203, 3261) is True
    assert reach.tile_reachable(3200, 3260) is False
    assert reach.tile_reachable(3199, 3260) is None
    assert reach.tile_reachable(3200, 3262) is None


def test_best_route_skips_unreachable_start_node() -> None:
    # The collision reachability grid must steer the start connection away
    # from a node that is on the far side of a fence/wall.
    start = (3256.0, 3225.0)
    goal = (3256.0, 3267.0)
    unfiltered_route, unfiltered_node = webwalk._best_route(start, goal, set())
    assert unfiltered_node is not None
    first_xy = unfiltered_route[1]

    def reachable(x: float, y: float) -> bool:
        return abs(x - first_xy[0]) > 0.01 or abs(y - first_xy[1]) > 0.01

    route, start_node = webwalk._best_route(
        start, goal, set(), tile_reachable=reachable
    )
    assert start_node is not None and start_node != unfiltered_node
    assert route[1] != first_xy


def test_bank_interface_detection_and_booth_selection() -> None:
    closed = np.full((785, 1282, 3), 110, dtype=np.uint8)
    assert not bank_interface_open(closed, (4, 27))
    opened = closed.copy()
    # Canvas interior region (346..726, 223..493) offset by canvas origin (4, 27)
    opened[27 + 223 : 27 + 493, 4 + 346 : 4 + 726] = (52, 62, 72)
    assert bank_interface_open(opened, (4, 27))
    assert not bank_interface_open(opened, (200, 200))
    assert not bank_interface_open(None, (4, 27))
    assert not bank_interface_open(closed, None)

    def obj(
        name: str,
        world: tuple[int, int],
        dist: int,
        *,
        category: str = "bank",
        reachable: bool = True,
        actions: tuple[str, ...] = ("Bank", "Collect"),
    ) -> FeedObject:
        return FeedObject(
            obj_id=1,
            name=name,
            kind="game",
            world_x=world[0],
            world_y=world[1],
            plane=0,
            distance=dist,
            category=category,
            actions=actions,
            screen_hit=(700, 500),
            reachable=reachable,
        )

    snapshot = _snapshot(
        objects=(
            obj("Bank Deposit Box", (3094, 3240), 1),
            obj("Bank booth", (3091, 3243), 3, reachable=False),
            obj("Bank booth", (3091, 3242), 4),
            obj("Bank booth", (3091, 3245), 2),
        )
    )
    booth = find_bank_booth(snapshot)
    assert booth is not None and booth.world_y == 3245


def test_nearest_bank_selection_and_try_bank_dispatch() -> None:
    assert DRAYNOR_BANK in AUTO_BANKS and len(AUTO_BANKS) >= 8
    names = {bank.name for bank in AUTO_BANKS}
    assert {
        "Draynor",
        "Falador West",
        "Falador East",
        "Varrock West",
        "Varrock East",
        "Edgeville",
        "Grand Exchange",
        "Seers' Village",
        "Catherby",
    } <= names
    # Cow pen in Lumbridge -> Draynor (Al Kharid is excluded: toll gate).
    cow = nearest_bank((3256.0, 3267.0))
    assert cow is not None and cow[0] is DRAYNOR_BANK and cow[1] > 100
    # Grand Exchange -> its own bank.
    ge = nearest_bank((3160.0, 3490.0))
    assert ge is not None and ge[0] is GRAND_EXCHANGE_BANK

    calls: list[object] = []
    logs: list[str] = []
    bot = object.__new__(GoblinBot)
    bot.bank_after_kills = 2
    bot._kills_since_bank = 2
    bot._bank_disabled = False
    bot._bank_retry_at = 0.0
    bot.stats = BotStats()
    bot._focus_ok = lambda: True
    bot.log = logs.append
    bot.feed = type("F", (), {"read": staticmethod(lambda: None)})()
    bot._choose_bank = lambda _snapshot: (DRAYNOR_BANK, 189.5)  # type: ignore[method-assign]
    bot._try_auto_bank = lambda bank: calls.append(bank) or True  # type: ignore[method-assign]
    assert bot._try_bank() is True
    assert calls == [DRAYNOR_BANK]
    assert bot._kills_since_bank == 0
    assert any("nearest bank Draynor" in line for line in logs)
    assert any("dynamic trip" in line for line in logs)

    # A failed trip is retried after a cooldown instead of every loop.
    calls.clear()
    bot._kills_since_bank = 2
    bot._try_auto_bank = lambda bank: calls.append(bank) or False  # type: ignore[method-assign]
    assert bot._try_bank() is False
    assert len(calls) == 1
    assert bot._bank_retry_at > time.monotonic()
    assert bot._try_bank() is False
    assert len(calls) == 1

    # Missing feed telemetry delays the trip instead of replaying a macro.
    bot._bank_retry_at = 0.0
    bot._choose_bank = lambda _snapshot: None  # type: ignore[method-assign]
    assert bot._try_bank() is False
    assert bot._bank_retry_at > time.monotonic()


class _FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += max(0.0, float(seconds))


def test_webwalk_route_and_minimap_rotation() -> None:
    route = webwalk.world_route((3256, 3267), (3093, 3245))
    assert route[0] == (3256.0, 3267.0)
    assert route[-1] == (3093.0, 3245.0)
    assert len(route) > 8
    length = sum(
        ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5
        for a, b in itertools.pairwise(route)
    )
    assert 130.0 < length < 260.0
    map_x, map_y = webwalk.world_to_map(3210.5, 3220.25)
    assert webwalk.map_to_world(map_x, map_y) == pytest.approx((3210.5, 3220.25))
    # Live-calibrated rotation: at yaw 15090 a north-east world delta appears
    # up/right on the minimap.
    vx, vy = webwalk.world_to_minimap_delta(7, 8, 15090)
    assert vx > 0 and vy < 0

    center_x, center_y, _ = minimap_geometry(1282, 785, "auto")
    north_x, north_y = webwalk.minimap_click_point((0, 0), (0, 10), 0, 1282, 785)
    assert abs(north_x - center_x) <= 1
    assert 18 <= center_y - north_y <= 22  # 10 tiles at ~2 px/tile
    east_x, east_y = webwalk.minimap_click_point((0, 0), (10, 0), 0, 1282, 785)
    assert 18 <= east_x - center_x <= 22
    assert abs(east_y - center_y) <= 1
    with pytest.raises(ValueError):
        webwalk.minimap_click_point((0, 0), (1, 1), 0, 765, 503)


def test_webwalk_walk_to_clicks_minimap_and_arrives(monkeypatch) -> None:
    clock = _FakeClock()
    monkeypatch.setattr(webwalk, "time", clock)
    monkeypatch.setattr(
        webwalk,
        "world_route",
        lambda start, goal, **_kwargs: [tuple(start), tuple(goal)],
    )
    state = {"x": 3250.0, "y": 3268.0}
    mouse_clicks: list[tuple[int, int]] = []

    class FakeFeed:
        def read(self) -> FeedSnapshot:
            return _snapshot(
                player=_player(round(state["x"]), round(state["y"]), yaw=0),
                yaw=0,
            )

    class FakeMouse:
        def click(self, x: int, y: int, **_kw: object) -> bool:
            mouse_clicks.append((x, y))
            center_x, center_y, _ = minimap_geometry(1282, 785, "auto")
            # yaw 0: click offsets decode as world (dx/2, -dy/2)
            state["x"] += round((x - center_x) / 2)
            state["y"] += round(-(y - center_y) / 2)
            return True

    logs: list[str] = []
    ok = webwalk.walk_to(
        (3260.0, 3268.0),
        mouse=FakeMouse(),
        get_rect=lambda: (0, 0, 1282, 785),
        read_feed=FakeFeed().read,
        stop=lambda: False,
        sleep=lambda seconds: clock.sleep(seconds) or True,
        log=logs.append,
        focus_ok=lambda: True,
        timeout=30.0,
        tolerance=2.0,
    )
    assert ok is True
    assert mouse_clicks and any("arrived" in line for line in logs)
    assert len(mouse_clicks) == 1  # one far click for a clear 10-tile route
    assert abs(state["x"] - 3260) <= 2 and abs(state["y"] - 3268) <= 1


def test_webwalk_opens_nearby_door_before_continuing(monkeypatch) -> None:
    clock = _FakeClock()
    monkeypatch.setattr(webwalk, "time", clock)
    door = FeedObject(
        obj_id=1558,
        name="Large door",
        kind="game",
        world_x=3213,
        world_y=3221,
        plane=0,
        distance=3,
        category="door",
        actions=("Open",),
        screen_hit=(711, 558),
        reachable=True,
    )
    clicks: list[tuple[int, int]] = []

    class FakeMouse:
        def click(self, x: int, y: int, **_kw: object) -> bool:
            clicks.append((x, y))
            return True

    class FakeFeed:
        def read(self) -> FeedSnapshot:
            return _snapshot(objects=(door,))

    opened = webwalk._open_nearby_door(
        (3217.0, 3219.0),
        (3208.0, 3220.0),
        mouse=FakeMouse(),
        read_feed=FakeFeed().read,
        sleep=lambda seconds: clock.sleep(seconds) or True,
        stop=lambda: False,
        log=lambda _m: None,
    )
    assert opened is True
    assert clicks == [(711, 558)]


class _LootMouse:
    def __init__(self) -> None:
        self.hovered: list[tuple[int, int]] = []
        self.buttons: list[str] = []
        self.clicks: list[tuple[int, int, str]] = []

    def hover(self, x: int, y: int, *, speed: float | None = None) -> bool:
        self.hovered.append((x, y))
        return True

    def click_current(self, button: str = "left", **_kw: object) -> bool:
        self.buttons.append(button)
        return True

    def click(self, x: int, y: int, *, button: str = "left", **_kw: object) -> bool:
        self.clicks.append((x, y, button))
        return True


def _cowhide(
    owner: int, *, world: tuple[int, int], screen: tuple[int, int]
) -> FeedItem:
    return FeedItem(
        item_id=1739,
        name="Cowhide",
        quantity=1,
        owner=owner,
        world_x=world[0],
        world_y=world[1],
        plane=0,
        distance=3,
        hit=screen,
        screen_hit=screen,
    )


def _make_loot_bot(snapshot: FeedSnapshot, mouse: _LootMouse) -> GoblinBot:
    class FakeFeed:
        def read(self) -> FeedSnapshot:
            return snapshot

    bot = object.__new__(GoblinBot)
    bot.pickup_loot = True
    bot.wait_for_loot = True
    bot.monster = "any"
    bot.loot_mode = "valuable"
    bot.loot_items = ("Cowhide",)
    bot._loot_keys = frozenset({"cowhide"})
    bot._loot_db_path = DEFAULT_LOOT_DB
    bot._loot_logged_missing = False
    bot.use_plugin_feed = True
    bot.feed = FakeFeed()
    bot.layout = "resizable"
    bot.kill_radius = 8.0
    bot._start_world = None
    bot._refresh_offset = lambda: (290, 156, 1282, 785)
    bot._focus_ok = lambda: True
    bot._stopping = lambda: False
    bot.rng = random.Random(2)
    bot.mouse = mouse
    bot.stats = BotStats()
    bot.policy = AntibanPolicy()
    bot.scanner = type("S", (), {"probe_speed": 1.2})()
    bot._sleep = lambda _seconds: True
    logs: list[str] = []
    bot.log = logs.append
    bot.logs = logs  # type: ignore[attr-defined]
    return bot


def test_loot_skips_other_players_drops_and_selects_plugin_menu_row() -> None:
    other = _cowhide(2, world=(3251, 3261), screen=(900, 600))
    ours = _cowhide(1, world=(3253, 3261), screen=(918, 661))
    # Array order is bottom-to-top: Raw beef is the top displayed row,
    # Cowhide is display row 2.  The bot must not pick row 0.
    menu = FeedMenu(
        x=470,
        y=470,
        width=130,
        height=80,
        entries=(
            FeedMenuEntry("Cancel", "", 0),
            FeedMenuEntry("Take", "Cowhide", 1739),
            FeedMenuEntry("Take", "Bones", 526),
            FeedMenuEntry("Take", "Raw beef", 2132),
        ),
    )
    snapshot = _snapshot(items=(other, ours), menu=menu)
    mouse = _LootMouse()
    bot = _make_loot_bot(snapshot, mouse)
    bot._verify_loot_picked = lambda item, timeout=1.4: True  # type: ignore[method-assign]
    bot._try_loot_with_items(snapshot, 628, 505, 290, 156, 1282, 785)
    assert mouse.hovered == [(918, 661)]
    assert mouse.buttons == ["right"]
    assert len(mouse.clicks) == 1
    click_x, click_y, button = mouse.clicks[0]
    assert button == "left"
    # Menu canvas origin (294, 183) + menu y 470 + row 2 center (26 + 30) = 709
    assert 690 <= click_y <= 730
    assert 294 + 470 + 8 <= click_x <= 294 + 470 + 125
    assert bot.stats.loots == 1


def test_loot_pickup_must_disappear_from_fresh_feed() -> None:
    item = _cowhide(1, world=(3253, 3261), screen=(918, 661))
    snapshots = iter(
        [
            _snapshot(items=(item,)),
            _snapshot(items=()),
        ]
    )
    last = {"value": _snapshot(items=(item,))}

    class FakeFeed:
        def read(self) -> FeedSnapshot:
            try:
                last["value"] = next(snapshots)
            except StopIteration:
                pass
            return last["value"]

    bot = object.__new__(GoblinBot)
    bot.feed = FakeFeed()
    bot._stopping = lambda: False
    bot._sleep = lambda _seconds: True
    assert bot._verify_loot_picked(item, timeout=0.05) is True
    # If the item never disappears / shrinks the click is not counted.
    persistent = _snapshot(items=(item,))

    class StuckFeed:
        def read(self) -> FeedSnapshot:
            return persistent

    bot.feed = StuckFeed()
    assert bot._verify_loot_picked(item, timeout=0.05) is False
