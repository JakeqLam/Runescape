"""Tests for dynamic banking, web walking and the new menu-aware looting."""

from __future__ import annotations

import itertools
import math
import random
import time
from types import SimpleNamespace

import numpy as np
import pytest

from opencvbot import webwalk
from opencvbot.antiban import AntibanPolicy
from opencvbot.banking import (
    AUTO_BANKS,
    DRAYNOR_BANK,
    GRAND_EXCHANGE_BANK,
    bank_close_point,
    bank_deposit_point,
    bank_grid_changed,
    bank_grid_image,
    bank_icon_template,
    bank_interface_open,
    bank_quantity_point,
    bank_scroll_point,
    bank_visible_rows,
    find_bank_booth,
    find_bank_interior_box,
    match_bank_icon,
    nearest_bank,
)
from opencvbot.bot import BotStats, GoblinBot
from opencvbot.layout import minimap_geometry
from opencvbot.loot import DEFAULT_LOOT_DB
from opencvbot.plugin_feed import (
    FeedInventory,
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
    menu_supported: bool = False,
    inventory: FeedInventory | None = None,
    player: FeedPlayer | None = None,
    yaw: int = 15090,
    reach: object | None = None,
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
        menu_supported=menu_supported,
        reach=reach,  # type: ignore[arg-type]
        inventory=inventory,
    )


def test_parse_snapshot_resized_flag() -> None:
    now_ms = int(time.time() * 1000)
    base = {
        "plugin": "target-lens",
        "ts": now_ms,
        "game_state": "LOGGED_IN",
        "canvas": {"w": 765, "h": 503, "resized": False, "screen_x": 1, "screen_y": 2},
        "player": {"name": "Qwilogo", "world": [3031, 3305], "plane": 0},
        "npcs": [],
        "objects": [],
        "items": [],
    }
    snap = parse_snapshot(base)
    assert snap is not None and snap.is_resized is False
    resized = dict(base, canvas=dict(base["canvas"], resized=True))
    snap2 = parse_snapshot(resized)
    assert snap2 is not None and snap2.is_resized is True
    no_flag = dict(base, canvas={"w": 765, "h": 503})
    snap3 = parse_snapshot(no_flag)
    assert snap3 is not None and snap3.is_resized is None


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
    assert snapshot.menu_supported is True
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


def test_best_route_skips_unreachable_goal_node() -> None:
    # Draynor bank back to a chopping spot whose nearest web node sits behind a
    # fence/wall (unreachable in the collision grid) while the goal tile and a
    # slightly farther web node are reachable: route via the reachable goal
    # connection instead of failing with "no walkable route".
    start = (3092.0, 3242.0)
    goal = (3084.0, 3268.0)
    blocked_goal_node = (3088.375, 3269.625)

    def reachable(x: float, y: float) -> bool:
        return not (
            abs(x - blocked_goal_node[0]) < 0.5 and abs(y - blocked_goal_node[1]) < 0.5
        )

    route, start_node = webwalk._best_route(
        start, goal, set(), tile_reachable=reachable
    )
    assert start_node is not None
    assert route and route[0] == start and route[-1] == goal
    assert all(
        math.hypot(p[0] - blocked_goal_node[0], p[1] - blocked_goal_node[1]) > 1.0
        for p in route
    )


def test_clear_selected_item_presses_escape_in_cursor_mode(monkeypatch) -> None:
    import random

    from opencvbot import bot as bot_module

    presses: list[tuple[int, float]] = []
    monkeypatch.setattr(
        bot_module.wininput,
        "press_key",
        lambda vk, hold=0.08: presses.append((vk, hold)),
    )
    bot = object.__new__(GoblinBot)
    bot.rng = random.Random(1)
    bot.require_foreground = True
    bot._focus_ok = lambda: True
    bot._stopping = lambda: False
    bot.hwnd = 123
    assert bot._clear_selected_item() is True
    assert presses and presses[0][0] == bot_module.wininput.VK_ESCAPE


def test_auto_deposit_clicks_button_twice_after_settle() -> None:
    import random
    from types import SimpleNamespace

    clicks: list[tuple[int, int]] = []
    sleeps: list[float] = []
    frame = np.full((785, 1282, 3), 110, dtype=np.uint8)
    frame[200:492, 400:876] = (52, 62, 72)  # 476x292 bank interior
    bot = object.__new__(GoblinBot)
    bot.rng = random.Random(1)
    bot.feed = type("F", (), {"read": staticmethod(lambda: _snapshot())})()
    bot._refresh_offset = lambda: (0, 0, 1282, 785)
    bot.capture = SimpleNamespace(grab=lambda: frame)
    bot._sleep = lambda seconds: sleeps.append(seconds) or True  # type: ignore[method-assign]
    bot.mouse = SimpleNamespace(click=lambda x, y, **_kw: clicks.append((x, y)) or True)
    logs: list[str] = []
    bot.log = logs.append
    assert bot._auto_deposit_inventory() is True
    expected = (400 + 415, 200 + 292 - 14)
    assert clicks == [expected, expected]
    assert sum(sleeps) >= 1.0
    assert any("Deposit inventory" in line for line in logs)


def test_auto_deposit_uses_detected_bank_box_at_any_resolution() -> None:
    import random
    from types import SimpleNamespace

    clicks: list[tuple[int, int]] = []
    sleeps: list[float] = []
    # Resized client frame 839x607 with the bank window at a shifted position.
    frame = np.full((607, 839, 3), 110, dtype=np.uint8)
    frame[66:358, 100:576] = (52, 62, 72)
    bot = object.__new__(GoblinBot)
    bot.rng = random.Random(2)
    snap = FeedSnapshot(
        timestamp=time.time(),
        game_state="LOGGED_IN",
        canvas_w=765,
        canvas_h=593,
        canvas_screen=(1129, 37),
        is_resized=True,
        inventory=FeedInventory(0, 28),
    )
    bot.feed = SimpleNamespace(read=lambda: snap)
    bot._refresh_offset = lambda: (100, 20, 839, 607)
    bot.capture = SimpleNamespace(grab=lambda: frame)
    bot._sleep = lambda seconds: sleeps.append(seconds) or True
    bot.mouse = SimpleNamespace(click=lambda x, y, **_kw: clicks.append((x, y)) or True)
    bot.log = lambda _message: None
    assert bot._auto_deposit_inventory() is True
    # interior point (100+415, 66+292-14) in frame + client origin (100, 20)
    assert clicks == [(100 + 515, 20 + 344)]
    assert sum(sleeps) >= 0.3


def test_bank_interface_detection_and_booth_selection() -> None:
    closed = np.full((785, 1282, 3), 110, dtype=np.uint8)
    assert not bank_interface_open(closed, (4, 27))
    opened = closed.copy()
    opened[200:492, 400:876] = (52, 62, 72)
    assert bank_interface_open(opened, (4, 27))
    assert find_bank_interior_box(opened) == (400, 200, 476, 292)
    box = find_bank_interior_box(opened)
    assert box is not None
    assert bank_deposit_point(box) == (815, 478)
    assert bank_close_point(box) == (864, 180)
    assert not bank_interface_open(None, (4, 27))
    assert not bank_interface_open(closed, None)

    # Same bank at a different resized resolution/position.
    resized = np.full((607, 839, 3), 110, dtype=np.uint8)
    resized[66:476, 329:805] = (52, 62, 72)  # taller bank panel, 476x410
    resized_box = find_bank_interior_box(resized)
    assert resized_box == (329, 66, 476, 410)
    assert bank_deposit_point(resized_box) == (744, 462)
    assert bank_close_point(resized_box) == (793, 46)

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


def test_parse_snapshot_inventory_export() -> None:
    snapshot = parse_snapshot(
        {
            "plugin": "target-lens",
            "ts": int(time.time() * 1000),
            "game_state": "LOGGED_IN",
            "canvas": {"w": 1243, "h": 754},
            "inventory": {"used": 28, "slots": 28},
            "player": {"name": "Qwilogo", "world": [3040, 3307], "plane": 0},
            "npcs": [],
            "objects": [],
            "items": [],
        }
    )
    assert snapshot is not None and snapshot.inventory is not None
    assert snapshot.inventory.used == 28 and snapshot.inventory.slots == 28
    assert snapshot.inventory.free == 0 and snapshot.inventory.full is True

    # Truncated containers from older plugin builds (getItems().length) are
    # normalized to the standard 28-slot backpack instead of looking full.
    truncated = parse_snapshot(
        {
            "plugin": "target-lens",
            "ts": int(time.time() * 1000),
            "game_state": "LOGGED_IN",
            "canvas": {"w": 1243, "h": 754},
            "inventory": {"used": 1, "slots": 1},
            "player": {"name": "Qwilogo", "world": [3040, 3307], "plane": 0},
            "npcs": [],
            "objects": [],
            "items": [],
        }
    )
    assert truncated is not None and truncated.inventory is not None
    assert truncated.inventory.used == 1
    assert truncated.inventory.slots == 28
    assert truncated.inventory.full is False


def test_bank_due_when_inventory_is_full_below_kill_threshold() -> None:
    calls: list[object] = []
    logs: list[str] = []
    snapshot = _snapshot(
        inventory=FeedInventory(28, 28),
        player=_player(3040, 3307),
    )
    bot = object.__new__(GoblinBot)
    bot.bank_after_kills = 25
    bot._kills_since_bank = 3
    bot._bank_disabled = False
    bot._bank_retry_at = 0.0
    bot.stats = BotStats()
    bot._focus_ok = lambda: True
    bot.log = logs.append
    bot.feed = type("F", (), {"read": staticmethod(lambda: snapshot)})()
    bot._choose_bank = lambda _snapshot: (DRAYNOR_BANK, 82.0)  # type: ignore[method-assign]
    bot._try_auto_bank = lambda bank: calls.append(bank) or True  # type: ignore[method-assign]
    assert bot._bank_due(snapshot) is True
    assert bot._try_bank() is True
    assert calls == [DRAYNOR_BANK]
    assert any(
        "inventory full (28/28 slots)" in line and "nearest bank Draynor" in line
        for line in logs
    )


def test_world_route_respects_reachability_and_routes_to_gate() -> None:
    # Inside the Draynor-Manor-side cow field: the east shortcut is cut off
    # by a fence; route filtering blocks it and the gate detour walks to the
    # west Gate object instead.
    gate = FeedObject(
        obj_id=12964,
        name="Gate",
        kind="wall",
        world_x=3031,
        world_y=3313,
        plane=0,
        distance=10,
        category="gate",
        actions=("Open",),
        reachable=True,
    )
    snapshot = _snapshot(objects=(gate,), player=_player(3040, 3307))

    def reachable(x: float, y: float) -> bool | None:
        return (3035.5 <= x <= 3045.0 and 3300.0 <= y <= 3312.0) or (
            3030.0 <= x <= 3035.5 and 3305.0 <= y <= 3313.5
        )

    assert (
        webwalk._best_route(
            (3040.0, 3307.0),
            (3093.4, 3242.9),
            set(),
            tile_reachable=reachable,
        )[0]
        == []
    )
    detour = webwalk._gate_detour_route(
        (3040.0, 3307.0),
        (3093.4, 3242.9),
        snapshot=snapshot,
        blocked=set(),
        tile_reachable=reachable,
    )
    assert detour is not None
    assert detour[0] == (3031.0, 3313.0)
    assert len(detour[1]) >= 3


def test_blocked_route_point_checks_fresh_reach_within_local_radius() -> None:
    def reach(x: float, y: float) -> bool:
        return x >= 3045.0

    points = [(3046.0, 3316.0), (3040.0, 3310.0), (3000.0, 3310.0)]
    assert webwalk._blocked_route_point(reach, (3050.0, 3317.0), points) == (
        3040.0,
        3310.0,
    )

    # Beyond the local gate-export radius the grid is treated as unknown.
    def far_block(x: float, y: float) -> bool:
        return x >= 2990.0

    assert (
        webwalk._blocked_route_point(far_block, (3050.0, 3317.0), [(2950.0, 3310.0)])
        is None
    )
    assert webwalk._blocked_route_point(None, (3050.0, 3317.0), points) is None


def test_graph_route_rejects_edge_crossing_fence_outside_local_radius() -> None:
    start = (3032.0, 3307.0)
    goal = (3093.4, 3242.9)

    def field_only(x: float, y: float) -> bool:
        return 3020.0 <= x <= 3043.0 and 3297.0 <= y <= 3313.0

    local = webwalk._local_reachability(field_only, start)
    # The far graph node across the east fence is outside the 18-tile local
    # trust radius (unknown), but the edge midpoint crosses the closed fence.
    assert local is not None
    route, _node = webwalk._best_route(start, goal, set(), tile_reachable=local)
    assert route == []


def test_gate_detour_prefers_gate_over_nearby_house_door_when_field_fence_blocks() -> (
    None
):
    doors = [
        FeedObject(
            obj_id=1000 + idx,
            name=name,
            kind="game",
            world_x=x,
            world_y=y,
            plane=0,
            distance=10,
            category="door" if name == "Door" else "gate",
            actions=("Open",),
            reachable=True,
        )
        for idx, (name, x, y) in enumerate(
            [
                ("Door", 3039, 3297),
                ("Door", 3022, 3296),
                ("Gate", 3031, 3313),
                ("Gate", 3032, 3313),
            ]
        )
    ]
    snapshot = _snapshot(objects=tuple(doors), player=_player(3033, 3305, yaw=0), yaw=0)

    def field_only(x: float, y: float) -> bool:
        return 3020.0 <= x <= 3043.0 and 3297.0 <= y <= 3313.0

    local = webwalk._local_reachability(field_only, (3033.0, 3305.0))
    detour = webwalk._gate_detour_route(
        (3033.0, 3305.0),
        (3093.4, 3242.9),
        snapshot=snapshot,
        blocked=set(),
        tile_reachable=local,
    )
    assert detour is not None
    # The north field gates are the proper exits; the farm/house doors on the
    # south edge sit closer to the blocked east-fence route point but are not
    # the route the bot should take out of the cow pen.
    assert detour[0] in {(3031.0, 3313.0), (3032.0, 3313.0)}


def test_gate_detour_ignores_gate_behind_start() -> None:
    behind = FeedObject(
        obj_id=99,
        name="Door",
        kind="game",
        world_x=3068,
        world_y=3325,
        plane=0,
        distance=15,
        category="door",
        actions=("Open",),
        reachable=True,
    )
    snapshot = _snapshot(objects=(behind,), player=_player(3050, 3317, yaw=0), yaw=0)
    detour = webwalk._gate_detour_route(
        (3050.0, 3317.0),
        (3035.0, 3310.0),
        snapshot=snapshot,
        blocked=set(),
        tile_reachable=lambda _x, _y: True,
    )
    assert detour is None


def test_webwalk_prefers_gate_detour_when_fresh_reach_blocks_route(
    monkeypatch,
) -> None:
    clock = _FakeClock()
    monkeypatch.setattr(webwalk, "time", clock)
    detour_starts: list[tuple[float, float]] = []

    def fake_best(start, goal, blocked, **_kwargs):
        return [tuple(start), tuple(goal)], None

    def fake_detour(start, goal, **_kwargs):
        detour_starts.append((float(start[0]), float(start[1])))

    monkeypatch.setattr(webwalk, "_best_route", fake_best)
    monkeypatch.setattr(webwalk, "_gate_detour_route", fake_detour)

    class Reach:
        def tile_reachable(self, x: float, y: float) -> bool:
            return not (x <= 3043.0 and 3298.0 <= y <= 3313.0)

    class FakeFeed:
        def read(self) -> FeedSnapshot:
            return _snapshot(
                player=_player(3050, 3317, yaw=0),
                yaw=0,
                reach=Reach(),
            )

    class FakeMouse:
        def click(self, *_args: object, **_kwargs: object) -> bool:
            return True

    logs: list[str] = []
    ok = webwalk.walk_to(
        (3035.0, 3310.0),
        mouse=FakeMouse(),
        get_rect=lambda: (0, 0, 1282, 785),
        read_feed=FakeFeed().read,
        stop=lambda: False,
        sleep=lambda seconds: clock.sleep(seconds) or True,
        log=logs.append,
        focus_ok=lambda: True,
        timeout=15.0,
        tolerance=2.0,
    )
    assert ok is False
    assert detour_starts
    assert any("path blocked" in line for line in logs)


def test_webwalk_ignores_partial_reach_when_goal_outside_grid(monkeypatch) -> None:
    clock = _FakeClock()
    monkeypatch.setattr(webwalk, "time", clock)
    seen: list[object] = []

    class Reach:
        def tile_reachable(self, x: float, y: float) -> bool | None:
            if x <= 3033.0:
                return None
            return True

    def fake_best(start, goal, blocked, **kw):
        seen.append(kw.get("tile_reachable"))
        return [tuple(start), tuple(goal)], None

    monkeypatch.setattr(webwalk, "_best_route", fake_best)

    class FakeFeed:
        def read(self) -> FeedSnapshot:
            return _snapshot(
                player=_player(3050, 3317, yaw=0),
                yaw=0,
                reach=Reach(),
            )

    ok = webwalk.walk_to(
        (3033.0, 3305.0),
        mouse=type("M", (), {"click": lambda *a, **k: True})(),
        get_rect=lambda: (0, 0, 1282, 785),
        read_feed=FakeFeed().read,
        stop=lambda: bool(seen),
        sleep=lambda seconds: clock.sleep(seconds) or True,
        log=lambda _message: None,
        focus_ok=lambda: True,
        timeout=15.0,
    )
    assert ok is False
    assert seen and seen[0] is None


def test_gate_detour_prefers_known_gate_when_goal_outside_partial_grid() -> None:
    gate = FeedObject(
        obj_id=12964,
        name="Gate",
        kind="wall",
        world_x=3032,
        world_y=3313,
        plane=0,
        distance=17,
        category="gate",
        actions=("Open",),
        screen_hit=(500, 500),
        reachable=True,
    )

    class Reach:
        # Partial scene: goal/bank lies outside the grid (None), the cow pen
        # interior/outside is mapped, and the closed gate disconnects the pen.
        def tile_reachable(self, x: float, y: float) -> bool | None:
            if x > 3071.0:
                return None
            return x <= 3043.0 and 3297.0 <= y <= 3313.0

    snapshot = SimpleNamespace(
        objects=(gate,),
        reach=Reach(),
        logged_in=True,
        player=_player(3030, 3312, yaw=0),
        canvas_screen=(0, 0),
    )

    def local(x: float, y: float) -> bool | None:
        return Reach().tile_reachable(x, y)

    detour = webwalk._gate_detour_route(
        (3030.0, 3312.0),
        (3093.4, 3242.9),
        snapshot=snapshot,
        blocked=set(),
        tile_reachable=local,
        require_blocked_point=True,
    )
    assert detour is not None
    assert detour[0] == (3032.0, 3313.0)


def test_lookahead_target_reports_target_waypoint_index() -> None:
    route = [(0.0, 0.0), (3.0, 0.0), (6.0, 0.0), (10.0, 0.0), (20.0, 0.0)]
    target, target_idx = webwalk._lookahead_target(route, 1, 0.0, 0.0, limit=12.0)
    assert target == (10.0, 0.0)
    assert target_idx == 3


def test_lookahead_supports_longer_humanlike_strides() -> None:
    route = [(float(x), 0.0) for x in range(0, 81, 10)]
    target, target_idx = webwalk._lookahead_target(route, 1, 0.0, 0.0, limit=38.0)
    assert target == (30.0, 0.0)
    assert target_idx == 3


def test_minimap_click_reaches_near_edge_for_long_clicks() -> None:
    center_x, center_y, _ = minimap_geometry(1282, 785, "auto")
    far_x, far_y = webwalk.minimap_click_point((0, 0), (0, 60), 0, 1282, 785)
    distance = ((far_x - center_x) ** 2 + (far_y - center_y) ** 2) ** 0.5
    # Resizable: radius 63 px * max_fraction 0.96 = 60.5 px (~30 tiles).
    assert 59.0 <= distance <= 61.5
    # Fixed - Classic: 4 px/tile, radius 70 * 0.96 = 67.2 px (~17 tiles).
    assert (
        webwalk.minimap_px_per_tile(
            804,
            684,
            "fixed",
            canvas_offset=(4, 27),
            canvas_size=(765, 503),
        )
        == 4.0
    )
    fixed_x, fixed_y = webwalk.minimap_click_point(
        (0, 0),
        (0, 60),
        0,
        804,
        684,
        layout="fixed",
        canvas_offset=(4, 27),
        canvas_size=(765, 503),
    )
    fixed_distance = ((fixed_x - 643) ** 2 + (fixed_y - 109) ** 2) ** 0.5
    assert 66.0 <= fixed_distance <= 68.5


def test_webwalk_sparse_long_route_clicks_far_without_stalling(monkeypatch) -> None:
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
            state["x"] += round((x - center_x) / 2)
            state["y"] += round(-(y - center_y) / 2)
            return True

    logs: list[str] = []
    ok = webwalk.walk_to(
        (3350.0, 3268.0),
        mouse=FakeMouse(),
        get_rect=lambda: (0, 0, 1282, 785),
        read_feed=FakeFeed().read,
        stop=lambda: False,
        sleep=lambda seconds: clock.sleep(seconds) or True,
        log=logs.append,
        focus_ok=lambda: True,
        timeout=120.0,
        tolerance=2.0,
    )
    assert ok is True
    # ~28 tiles per far minimap click instead of many short/dense waypoints.
    assert 3 <= len(mouse_clicks) <= 5


def test_minimap_click_decodes_back_to_world_tile() -> None:
    # yaw 0, 2 px/tile: 20 px east == 10 tiles east; 20 px up == 10 tiles north.
    assert webwalk._minimap_clicked_tile(120, 80, 100, 100, 10, 20, 0) == (20, 30)
    # A click 1 px (0.5 tile) from the centre rounds to the clicked tile.
    assert webwalk._minimap_clicked_tile(101, 100, 100, 100, 10, 20, 0) == (10, 20)


def test_webwalk_minimap_lookahead_never_clicks_across_bank_wall(
    monkeypatch,
) -> None:
    clock = _FakeClock()
    monkeypatch.setattr(webwalk, "time", clock)
    route = [
        (3009.0, 3350.0),
        (3008.0, 3356.0),
        (3009.0, 3359.0),
        (3011.0, 3359.0),
        (3013.0, 3358.0),
        (3013.0, 3355.0),
        (3011.1, 3355.1),
    ]
    monkeypatch.setattr(
        webwalk, "_best_route", lambda start, goal, blocked, **kw: (list(route), None)
    )

    def in_wall(x: float, y: float) -> bool:
        tx, ty = round(x), round(y)
        return ty == 3354 and 3009 <= tx <= 3022

    class Reach:
        def tile_reachable(self, x: float, y: float) -> bool:
            return not in_wall(x, y)

    state = {"x": 3009.0, "y": 3350.0, "crossed_wall": False}
    clicked_tiles: list[tuple[int, int]] = []

    class FakeFeed:
        def read(self) -> FeedSnapshot:
            return _snapshot(
                player=_player(round(state["x"]), round(state["y"]), yaw=0),
                yaw=0,
                reach=Reach(),
            )

    class FakeMouse:
        def click(self, x: int, y: int, **_kw: object) -> bool:
            center_x, center_y, _ = minimap_geometry(1282, 785, "auto")
            tx = round(state["x"] + (x - center_x) / 2.0)
            ty = round(state["y"] - (y - center_y) / 2.0)
            clicked_tiles.append((tx, ty))
            if not webwalk._line_reachable(
                Reach().tile_reachable, state["x"], state["y"], float(tx), float(ty)
            ):
                state["crossed_wall"] = True
            # Clicking a blocked wall tile makes OSRS walk to nearest reachable
            # tile on the wrong side; reachable tiles are walked to directly.
            if in_wall(tx, ty):
                state["x"], state["y"] = 3011.0, 3351.0
                state["crossed_wall"] = True
            else:
                state["x"], state["y"] = float(tx), float(ty)
            return True

    logs: list[str] = []
    ok = webwalk.walk_to(
        (3011.1, 3355.1),
        mouse=FakeMouse(),
        get_rect=lambda: (0, 0, 1282, 785),
        read_feed=FakeFeed().read,
        stop=lambda: False,
        sleep=lambda seconds: clock.sleep(seconds) or True,
        log=logs.append,
        focus_ok=lambda: True,
        timeout=30.0,
        tolerance=2.5,
        rng=random.Random(3),
    )
    assert ok, "\n".join(logs)
    assert clicked_tiles and not state["crossed_wall"]
    # First click stays on the player's side of the wall (route waypoint
    # around the corner), not the goal tile across the wall.
    assert clicked_tiles[0] != (3011, 3355)
    assert all(not in_wall(tx, ty) for tx, ty in clicked_tiles)
    assert not any("gate/door" in line for line in logs)


def test_webwalk_reachable_goal_never_takes_gate_detour_on_failed_plan(
    monkeypatch,
) -> None:
    clock = _FakeClock()
    monkeypatch.setattr(webwalk, "time", clock)
    detours: list[object] = []
    monkeypatch.setattr(
        webwalk,
        "_best_route",
        lambda start, goal, blocked, **kw: ([], None),
    )
    monkeypatch.setattr(
        webwalk,
        "_gate_detour_route",
        lambda *args, **kwargs: detours.append((args, kwargs)),
    )

    class Reach:
        def tile_reachable(self, x: float, y: float) -> bool:
            return True

    class FakeFeed:
        def read(self) -> FeedSnapshot:
            return _snapshot(player=_player(3030, 3320, yaw=0), yaw=0, reach=Reach())

    logs: list[str] = []
    ok = webwalk.walk_to(
        (3035.0, 3325.0),
        mouse=type("M", (), {"click": lambda *a, **k: True})(),
        get_rect=lambda: (0, 0, 1282, 785),
        read_feed=FakeFeed().read,
        stop=lambda: False,
        sleep=lambda seconds: clock.sleep(seconds) or True,
        log=logs.append,
        focus_ok=lambda: True,
        timeout=10.0,
    )
    assert ok is False
    assert detours == []
    assert not any("gate/door" in line for line in logs)


def test_webwalk_reachable_goal_stall_does_not_open_nearby_doors(
    monkeypatch,
) -> None:
    clock = _FakeClock()
    monkeypatch.setattr(webwalk, "time", clock)
    route = [(3030.0, 3320.0), (3036.0, 3320.0), (3040.0, 3320.0)]
    monkeypatch.setattr(
        webwalk, "_best_route", lambda start, goal, blocked, **kw: (list(route), None)
    )
    detours: list[object] = []
    monkeypatch.setattr(
        webwalk,
        "_gate_detour_route",
        lambda *args, **kwargs: detours.append((args, kwargs)),
    )
    door = FeedObject(
        obj_id=1558,
        name="Door",
        kind="game",
        world_x=3036,
        world_y=3321,
        plane=0,
        distance=1,
        category="door",
        actions=("Open",),
        screen_hit=(700, 500),
        reachable=True,
    )

    class Reach:
        def tile_reachable(self, x: float, y: float) -> bool:
            return True

    class FakeFeed:
        def read(self) -> FeedSnapshot:
            return _snapshot(
                player=_player(3030, 3320, yaw=0),
                objects=(door,),
                yaw=0,
                reach=Reach(),
            )

    logs: list[str] = []
    # Mouse never moves the character, so the walker stalls repeatedly.
    ok = webwalk.walk_to(
        (3040.0, 3320.0),
        mouse=type("M", (), {"click": lambda *a, **k: True})(),
        get_rect=lambda: (0, 0, 1282, 785),
        read_feed=FakeFeed().read,
        stop=lambda: False,
        sleep=lambda seconds: clock.sleep(seconds) or True,
        log=logs.append,
        focus_ok=lambda: True,
        timeout=40.0,
        tolerance=2.0,
    )
    assert ok is False
    assert detours == []
    assert not any("opening" in line or "gate/door" in line for line in logs)


def test_gate_detour_uses_off_screen_gate_metadata() -> None:
    # Off-screen gates arrive without a click box; the walker still needs
    # their world coordinates to route to the right entrance.
    gate = FeedObject(
        obj_id=12964,
        name="Gate",
        kind="wall",
        world_x=3031,
        world_y=3313,
        plane=0,
        distance=19,
        category="gate",
        actions=("Open",),
        screen_hit=None,
        reachable=True,
    )
    snapshot = _snapshot(objects=(gate,), player=_player(3050, 3317, yaw=0), yaw=0)

    def reachable(x: float, y: float) -> bool:
        return not (x <= 3043.0 and 3298.0 <= y <= 3313.0)

    assert (
        webwalk._best_route(
            (3050.0, 3317.0),
            (3035.0, 3310.0),
            set(),
            tile_reachable=reachable,
        )[0]
        == []
    )
    detour = webwalk._gate_detour_route(
        (3050.0, 3317.0),
        (3035.0, 3310.0),
        snapshot=snapshot,
        blocked=set(),
        tile_reachable=reachable,
    )
    assert detour is not None
    assert detour[0] == (3031.0, 3313.0)
    assert len(detour[1]) >= 3


def test_webwalk_detours_to_off_screen_gate_and_opens_it(monkeypatch) -> None:
    clock = _FakeClock()
    monkeypatch.setattr(webwalk, "time", clock)
    state = {"x": 3050.0, "y": 3317.0, "open": False}
    clicks: list[tuple[int, int]] = []

    class Reach:
        def tile_reachable(self, x: float, y: float) -> bool:
            if state["open"]:
                return True
            return not (x <= 3043.0 and 3298.0 <= y <= 3313.0)

    def gate() -> FeedObject:
        near = ((state["x"] - 3031.0) ** 2 + (state["y"] - 3313.0) ** 2) ** 0.5
        return FeedObject(
            obj_id=12964,
            name="Gate",
            kind="wall",
            world_x=3031,
            world_y=3313,
            plane=0,
            distance=max(1, round(near)),
            category="gate",
            actions=("Open",),
            screen_hit=(500, 500) if near <= 7.0 else None,
            reachable=True,
        )

    class FakeFeed:
        def read(self) -> FeedSnapshot:
            return _snapshot(
                objects=() if state["open"] else (gate(),),
                player=_player(round(state["x"]), round(state["y"]), yaw=0),
                yaw=0,
                reach=Reach(),
            )

    class FakeMouse:
        def click(self, x: int, y: int, **_kw: object) -> bool:
            clicks.append((x, y))
            if (x, y) == (500, 500):
                state["open"] = True
                return True
            center_x, center_y, _ = minimap_geometry(1282, 785, "auto")
            state["x"] += round((x - center_x) / 2)
            state["y"] += round(-(y - center_y) / 2)
            return True

    logs: list[str] = []
    ok = webwalk.walk_to(
        (3035.0, 3310.0),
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
    assert state["open"] is True
    assert any("walking to" in line and "to open it" in line for line in logs)
    assert any("opening" in line for line in logs)
    assert any("arrived" in line for line in logs)


def test_webwalk_follows_guide_until_partial_scene_exports_gate(monkeypatch) -> None:
    clock = _FakeClock()
    monkeypatch.setattr(webwalk, "time", clock)
    state = {"x": 3055.0, "y": 3281.0, "open": False}
    clicks: list[tuple[int, int]] = []

    def in_pen(x: float, y: float) -> bool:
        return 3021.0 <= x <= 3043.0 and 3297.0 <= y <= 3313.0

    class Reach:
        # Goal is inside the cow pen and marked unreachable while the gate is
        # closed, even though the entrance gate is still beyond export range.
        def tile_reachable(self, x: float, y: float) -> bool:
            if state["open"]:
                return True
            return not in_pen(round(x), round(y))

    def gate_visible() -> bool:
        return max(abs(state["x"] - 3032.0), abs(state["y"] - 3313.0)) <= 26.0

    def gate() -> FeedObject:
        near = ((state["x"] - 3032.0) ** 2 + (state["y"] - 3313.0) ** 2) ** 0.5
        return FeedObject(
            obj_id=12964,
            name="Gate",
            kind="wall",
            world_x=3032,
            world_y=3313,
            plane=0,
            distance=max(1, round(near)),
            category="gate",
            actions=("Open",),
            screen_hit=(500, 500) if near <= 7.0 else None,
            reachable=True,
        )

    class FakeFeed:
        def read(self) -> FeedSnapshot:
            objs = (gate(),) if gate_visible() and not state["open"] else ()
            return _snapshot(
                objects=objs,
                player=_player(round(state["x"]), round(state["y"]), yaw=0),
                yaw=0,
                reach=Reach(),
            )

    class FakeMouse:
        def click(self, x: int, y: int, **_kw: object) -> bool:
            clicks.append((x, y))
            if (x, y) == (500, 500):
                state["open"] = True
                return True
            center_x, center_y, _ = minimap_geometry(1282, 785, "auto")
            dx, dy = (x - center_x) / 2.0, -(y - center_y) / 2.0
            # Walk along the click direction (2 px/tile minimap), stopping at
            # the closed cow-pen fence instead of teleporting through it.
            steps = max(1, int(max(abs(dx), abs(dy)) / 0.25))
            for _ in range(steps):
                next_x = state["x"] + dx / steps
                next_y = state["y"] + dy / steps
                if not state["open"] and in_pen(round(next_x), round(next_y)):
                    break
                state["x"], state["y"] = next_x, next_y
            return True

    logs: list[str] = []
    ok = webwalk.walk_to(
        (3033.0, 3305.0),
        mouse=FakeMouse(),
        get_rect=lambda: (0, 0, 1282, 785),
        read_feed=FakeFeed().read,
        stop=lambda: False,
        sleep=lambda seconds: clock.sleep(seconds) or True,
        log=logs.append,
        focus_ok=lambda: True,
        timeout=90.0,
        tolerance=2.5,
        rng=random.Random(7),
    )
    assert ok, "\n".join(logs)
    assert state["open"] is True
    assert clicks
    assert any("following guide route" in line for line in logs)
    assert any("walking to" in line and "to open it" in line for line in logs)
    assert not any("no alternative route" in line for line in logs)


def test_gate_detour_route_validation_rejects_fence_crossing_segment() -> None:
    def reachable(x: float, y: float) -> bool:
        return x >= 3040.0 or x < 3030.0

    start = (3045.0, 3300.0)
    # Both endpoints are reachable tiles, but the straight edge cuts through
    # the blocked fence column 3030..3040.
    assert (
        webwalk._route_clear_of_blocked(reachable, start, [start, (3035.0, 3300.0)])
        is False
    )
    # A route staying on the walkable side is allowed.
    assert (
        webwalk._route_clear_of_blocked(reachable, start, [start, (3050.0, 3300.0)])
        is True
    )


def test_nearest_bank_uses_gate_detour_when_direct_routes_blocked(monkeypatch) -> None:
    from opencvbot import webwalk
    from opencvbot.plugin_feed import FeedObject, FeedPlayer

    gate = FeedObject(
        obj_id=12964,
        name="Gate",
        kind="wall",
        world_x=3253,
        world_y=3267,
        plane=0,
        distance=22,
        category="gate",
        actions=("Open",),
        reachable=True,
    )
    snapshot = SimpleNamespace(
        objects=(gate,),
        logged_in=True,
        player=FeedPlayer(name="Qwilogo", world_x=3244, world_y=3287),
        reach=SimpleNamespace(tile_reachable=lambda _x, _y: True),
    )

    def fake_best(start, goal, blocked, **kw):
        if kw.get("tile_reachable") is None:
            # Remaining route after opening the gate exits the pen.
            return [tuple(start), (3255.0, 3300.0), tuple(goal)], None
        # Direct routes are blocked by the closed cow-pen gate.
        return [], None

    seen_detour_goals: list[tuple[float, float]] = []

    def fake_detour(start, goal, *, snapshot, **kw):
        seen_detour_goals.append(tuple(goal))
        if goal == DRAYNOR_BANK.goal:
            return (3253.0, 3267.0), [
                tuple(start),
                (3250.0, 3270.0),
                (3253.0, 3267.0),
            ]
        return None

    monkeypatch.setattr(webwalk, "_best_route", fake_best)
    monkeypatch.setattr(webwalk, "_gate_detour_route", fake_detour)
    result = nearest_bank(
        (3244.0, 3287.0),
        tile_reachable=snapshot.reach.tile_reachable,
        snapshot=snapshot,
    )
    assert result is not None
    assert result[0] is DRAYNOR_BANK
    assert result[1] > 0
    assert DRAYNOR_BANK.goal in seen_detour_goals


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
    # RuneLite's minimap is anchored to the game canvas, not the outer window
    # (the right sidebar shifts the outer-window center by 8 px).
    canvas_x, canvas_y = webwalk.minimap_click_point(
        (0, 0),
        (0, 10),
        0,
        1282,
        785,
        canvas_offset=(4, 27),
        canvas_size=(1243, 754),
    )
    assert (canvas_x, canvas_y) == (1164, 90)
    # Fixed - Classic 765x503 canvas inside an 804x534 RuneLite client:
    # minimap centre is canvas (639, 82), 4 px/tile, click 10 tiles north.
    fixed_x, fixed_y = webwalk.minimap_click_point(
        (0, 0),
        (0, 10),
        0,
        804,
        534,
        layout="fixed",
        canvas_offset=(4, 27),
        canvas_size=(765, 503),
    )
    assert (fixed_x, fixed_y) == (643, 69)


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


def test_webwalk_timeout_pauses_while_window_is_minimized(monkeypatch) -> None:
    clock = _FakeClock()
    monkeypatch.setattr(webwalk, "time", clock)
    monkeypatch.setattr(
        webwalk,
        "world_route",
        lambda start, goal, **_kwargs: [tuple(start), tuple(goal)],
    )
    state = {"x": 3250.0, "y": 3268.0}

    class FakeFeed:
        def read(self) -> FeedSnapshot:
            return _snapshot(
                player=_player(round(state["x"]), round(state["y"]), yaw=0),
                yaw=0,
            )

    class FakeMouse:
        def click(self, x: int, y: int, **_kw: object) -> bool:
            center_x, center_y, _ = minimap_geometry(1282, 785, "auto")
            state["x"] += round((x - center_x) / 2)
            state["y"] += round(-(y - center_y) / 2)
            return True

    logs: list[str] = []
    # Minimised until t=20s with a 5s timeout: paused time must not count.
    ok = webwalk.walk_to(
        (3260.0, 3268.0),
        mouse=FakeMouse(),
        get_rect=lambda: (0, 0, 1282, 785),
        read_feed=FakeFeed().read,
        stop=lambda: False,
        sleep=lambda seconds: clock.sleep(seconds) or True,
        log=logs.append,
        focus_ok=lambda: clock.now >= 20.0,
        timeout=5.0,
        tolerance=2.0,
    )
    assert ok is True
    assert any("arrived" in line for line in logs)
    assert not any("timed out" in line for line in logs)


def test_failed_bank_return_home_retries_without_new_bank_trip(monkeypatch) -> None:
    import opencvbot.bot as bot_module

    snapshot = _snapshot(player=_player(3257, 3272))
    walk_calls: list[tuple[float, float]] = []
    logs: list[str] = []

    def fake_walk_to(goal, **_kwargs) -> bool:
        walk_calls.append((float(goal[0]), float(goal[1])))
        return len(walk_calls) > 1

    monkeypatch.setattr(bot_module, "webwalk_to", fake_walk_to)
    bot = object.__new__(GoblinBot)
    bot.bank_after_kills = 20
    bot._kills_since_bank = 0
    bot._bank_disabled = False
    bot._bank_retry_at = 0.0
    bot._bank_return_home = (3257.0, 3272.0)
    bot._focus_ok = lambda: True
    bot.feed = type("F", (), {"read": staticmethod(lambda: snapshot)})()
    bot.layout = "resizable"
    bot._refresh_offset = lambda: (0, 0, 1282, 785)
    bot._stopping = lambda: False
    bot._sleep = lambda _seconds: True
    bot.rng = random.Random(1)
    bot.mouse = object()
    bot.log = logs.append

    assert bot._try_bank() is False
    assert walk_calls == [(3257.0, 3272.0)]
    assert bot._bank_return_home == (3257.0, 3272.0)
    assert bot._bank_retry_at > time.monotonic()
    assert not any("nearest bank" in line for line in logs)

    bot._bank_retry_at = 0.0
    assert bot._try_bank() is True
    assert walk_calls == [(3257.0, 3272.0), (3257.0, 3272.0)]
    assert bot._bank_return_home is None
    assert any("resuming walk back to farming spot" in line for line in logs)
    assert any("back at the farming spot" in line for line in logs)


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
    state = {"open": False}

    class FakeMouse:
        def click(self, x: int, y: int, **_kw: object) -> bool:
            clicks.append((x, y))
            state["open"] = True
            return True

    class FakeFeed:
        def read(self) -> FeedSnapshot:
            return _snapshot(
                objects=() if state["open"] else (door,),
                player=_player(3217, 3219),
            )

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


def test_open_nearby_door_waits_while_walking_before_confirming(monkeypatch) -> None:
    clock = _FakeClock()
    monkeypatch.setattr(webwalk, "time", clock)
    door = FeedObject(
        obj_id=1558,
        name="Gate",
        kind="wall",
        world_x=3031,
        world_y=3313,
        plane=0,
        distance=4,
        category="gate",
        actions=("Open",),
        screen_hit=(1288, 446),
        reachable=True,
    )
    state = {"opened": False, "reads": 0}
    clicks: list[tuple[int, int]] = []

    class FakeMouse:
        def click(self, x: int, y: int, **_kw: object) -> bool:
            clicks.append((x, y))
            state["opened"] = True
            return True

    class FakeFeed:
        def read(self) -> FeedSnapshot:
            state["reads"] += 1
            # The plugin keeps exporting the closed gate for several samples
            # after the click while the character walks over and opens it.
            visible = not state["opened"] or state["reads"] < 8
            return _snapshot(
                objects=(door,) if visible else (),
                player=_player(3032, 3310),
            )

    opened = webwalk._open_nearby_door(
        (3032.0, 3310.0),
        (3093.0, 3243.0),
        mouse=FakeMouse(),
        read_feed=FakeFeed().read,
        sleep=lambda seconds: clock.sleep(seconds) or True,
        stop=lambda: False,
        log=lambda _m: None,
        route=[(3032.0, 3310.0), (3031.0, 3313.0)],
        idx=1,
    )
    assert opened is True
    assert clicks == [(1288, 446)]


def test_open_nearby_door_does_not_treat_missing_feed_as_opened() -> None:
    door = FeedObject(
        obj_id=1558,
        name="Gate",
        kind="wall",
        world_x=3031,
        world_y=3313,
        plane=0,
        distance=4,
        category="gate",
        actions=("Open",),
        screen_hit=(1288, 446),
        reachable=True,
    )
    state = {"clicked": False}
    clicks: list[tuple[int, int]] = []

    class FakeMouse:
        def click(self, x: int, y: int, **_kw: object) -> bool:
            clicks.append((x, y))
            state["clicked"] = True
            return True

    def read_feed() -> FeedSnapshot | None:
        if state["clicked"]:
            return None
        return _snapshot(objects=(door,), player=_player(3032, 3310))

    opened = webwalk._open_nearby_door(
        (3032.0, 3310.0),
        (3093.0, 3243.0),
        mouse=FakeMouse(),
        read_feed=read_feed,
        sleep=lambda _seconds: True,
        stop=lambda: False,
        log=lambda _m: None,
        route=[(3032.0, 3310.0), (3031.0, 3313.0)],
        idx=1,
    )
    assert opened is False
    assert clicks == [(1288, 446)]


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

    def click_fast(
        self, x: int, y: int, *, button: str = "left", **_kw: object
    ) -> bool:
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
    assert len(mouse.hovered) == 1
    hx, hy = mouse.hovered[0]
    assert 916 <= hx <= 920 and 659 <= hy <= 663  # jittered hover near item
    assert mouse.buttons == ["right"]
    assert len(mouse.clicks) == 1
    click_x, click_y, button = mouse.clicks[0]
    assert button == "left"
    # Menu canvas origin (294, 183) + menu y 470 + row 2 center (26 + 30) = 709
    assert 690 <= click_y <= 730
    assert 294 + 470 + 8 <= click_x <= 294 + 470 + 125
    assert bot.stats.loots == 1


def test_loot_picks_matching_drop_far_from_initial_kill_point() -> None:
    # Cows wander during a fight; the hide can land >140 px from the initial
    # click point while still inside the anchored kill radius.
    item = _cowhide(1, world=(3253, 3261), screen=(900, 650))
    menu = FeedMenu(
        x=700,
        y=600,
        width=130,
        height=80,
        entries=(
            FeedMenuEntry("Cancel", "", 0),
            FeedMenuEntry("Take", "Cowhide", 1739),
        ),
    )
    snapshot = _snapshot(items=(item,), menu=menu)
    mouse = _LootMouse()
    bot = _make_loot_bot(snapshot, mouse)
    bot._verify_loot_picked = lambda item, timeout=1.4: True  # type: ignore[method-assign]
    bot._try_loot_with_items(snapshot, 628, 505, 290, 156, 1282, 785)
    assert len(mouse.hovered) == 1
    assert mouse.buttons == ["right"] and len(mouse.clicks) == 1
    assert bot.stats.loots == 1


def test_loot_refreshes_item_screen_position_after_previous_pickup() -> None:
    first = _cowhide(1, world=(3253, 3261), screen=(918, 661))
    second = _cowhide(1, world=(3254, 3262), screen=(930, 670))
    second_shifted = _cowhide(1, world=(3254, 3262), screen=(990, 710))
    initial = _snapshot(items=(first, second))
    state = {"picked": False}

    class MovingFeed:
        def read(self) -> FeedSnapshot:
            if state["picked"]:
                return _snapshot(items=(second_shifted,))
            return initial

    mouse = _LootMouse()
    bot = _make_loot_bot(initial, mouse)
    bot.feed = MovingFeed()
    bot._start_world = (3253, 3261, 0)
    clicks: list[tuple[int, int]] = []

    def fake_click(hx: int, hy: int, *_args: object, **_kw: object) -> bool:
        clicks.append((hx, hy))
        state["picked"] = True
        return True

    bot._click_loot_at = fake_click  # type: ignore[method-assign]
    bot._try_loot_with_items(initial, 628, 505, 290, 156, 1282, 785)
    assert len(mouse.hovered) == 2
    first_x, first_y = mouse.hovered[0]
    assert 916 <= first_x <= 920 and 659 <= first_y <= 663
    # Second item's live screen point shifted to (990, 710); the hover must use
    # the refreshed position instead of the stale initial (930, 670).
    second_x, second_y = mouse.hovered[1]
    assert 988 <= second_x <= 992 and 708 <= second_y <= 712
    assert len(clicks) == 2


def test_loot_rechecks_menu_row_before_click_when_rows_shift() -> None:
    item = _cowhide(1, world=(3253, 3261), screen=(918, 661))
    menu_before = FeedMenu(
        x=470,
        y=470,
        width=130,
        height=80,
        entries=(
            FeedMenuEntry("Cancel", "", 0),
            FeedMenuEntry("Take", "Cowhide", 1739),
        ),
    )
    menu_after = FeedMenu(
        x=470,
        y=470,
        width=130,
        height=95,
        entries=(
            FeedMenuEntry("Cancel", "", 0),
            FeedMenuEntry("Take", "Cowhide", 1739),
            FeedMenuEntry("Attack", "Cow", 0),
        ),
    )
    snapshot_before = _snapshot(items=(item,), menu=menu_before, menu_supported=True)
    snapshot_after = _snapshot(items=(item,), menu=menu_after, menu_supported=True)
    reads = {"count": 0}

    class ShiftingFeed:
        def read(self) -> FeedSnapshot:
            reads["count"] += 1
            # Initial menu lookup sees the old top row; by the time the human
            # select delay passes, a cow added an Attack row above Take Cowhide.
            return snapshot_before if reads["count"] == 1 else snapshot_after

    mouse = _LootMouse()
    bot = _make_loot_bot(snapshot_before, mouse)
    bot.feed = ShiftingFeed()
    bot._verify_loot_picked = lambda item, timeout=2.0: True  # type: ignore[method-assign]
    assert bot._click_loot_at(918, 661, 290, 156, 1282, 785, item=item) is True
    assert len(mouse.clicks) == 1
    _cx, cy, button = mouse.clicks[0]
    assert button == "left"
    # Menu canvas y 183 + menu.y 470 + header 26 + shifted row 1 * 15 = 694.
    assert 692 <= cy <= 696


def test_loot_menu_export_missing_menu_does_not_blind_click() -> None:
    # Current plugin jar (menu_supported) but right-click produced no menu:
    # return False instead of blindly clicking the old fallback offset.
    item = _cowhide(1, world=(3253, 3261), screen=(918, 661))
    snapshot = _snapshot(items=(item,), menu=None, menu_supported=True)
    mouse = _LootMouse()
    bot = _make_loot_bot(snapshot, mouse)
    bot._verify_loot_picked = lambda item, timeout=2.0: True  # type: ignore[method-assign]
    assert bot._click_loot_at(918, 661, 290, 156, 1282, 785, item=item) is False
    assert mouse.buttons == ["right", "right", "right"]
    assert mouse.clicks == []


def test_loot_retries_right_click_when_menu_vanishes_before_click() -> None:
    item = _cowhide(1, world=(3253, 3261), screen=(918, 661))
    menu = FeedMenu(
        x=470,
        y=470,
        width=130,
        height=80,
        entries=(
            FeedMenuEntry("Cancel", "", 0),
            FeedMenuEntry("Take", "Cowhide", 1739),
        ),
    )
    open_snap = _snapshot(items=(item,), menu=menu, menu_supported=True)
    closed_snap = _snapshot(items=(item,), menu=None, menu_supported=True)
    mouse = _LootMouse()
    bot = _make_loot_bot(open_snap, mouse)
    reads = {"n": 0}

    class VanishingMenuFeed:
        def read(self) -> FeedSnapshot:
            reads["n"] += 1
            # Right-click menu is seen, then the game auto-closes it before the
            # fresh pre-click read; the second right-click stays open.
            if reads["n"] <= 2 or len(mouse.buttons) < 2:
                return open_snap if reads["n"] == 1 else closed_snap
            return open_snap

    bot.feed = VanishingMenuFeed()
    bot._verify_loot_picked = lambda item, timeout=2.0: True  # type: ignore[method-assign]
    assert bot._click_loot_at(918, 661, 290, 156, 1282, 785, item=item) is True
    assert mouse.buttons == ["right", "right"]
    assert len(mouse.clicks) == 1
    _cx, cy, button = mouse.clicks[0]
    assert button == "left"
    # Menu canvas origin (294, 183) + menu.y 470 + row 0 center (26).
    assert 677 <= cy <= 681


def test_loot_retries_when_menu_not_observed_on_first_right_click() -> None:
    item = _cowhide(1, world=(3253, 3261), screen=(918, 661))
    menu = FeedMenu(
        x=470,
        y=470,
        width=130,
        height=80,
        entries=(
            FeedMenuEntry("Cancel", "", 0),
            FeedMenuEntry("Take", "Cowhide", 1739),
        ),
    )
    open_snap = _snapshot(items=(item,), menu=menu, menu_supported=True)
    closed_snap = _snapshot(items=(item,), menu=None, menu_supported=True)
    mouse = _LootMouse()
    bot = _make_loot_bot(open_snap, mouse)

    class LateMenuFeed:
        def read(self) -> FeedSnapshot:
            if len(mouse.buttons) < 2:
                return closed_snap
            return open_snap

    bot.feed = LateMenuFeed()
    bot._verify_loot_picked = lambda item, timeout=2.0: True  # type: ignore[method-assign]
    assert bot._click_loot_at(918, 661, 290, 156, 1282, 785, item=item) is True
    assert mouse.buttons == ["right", "right"]
    assert len(mouse.clicks) == 1


def test_loot_verification_ignores_other_players_drop_on_same_tile() -> None:
    ours = _cowhide(1, world=(3253, 3261), screen=(918, 661))
    other = _cowhide(2, world=(3253, 3261), screen=(918, 661))
    snapshot = _snapshot(items=(other,))
    bot = object.__new__(GoblinBot)
    bot.feed = type("F", (), {"read": lambda self: snapshot})()
    bot._stopping = lambda: False
    bot._sleep = lambda _seconds: True
    assert bot._verify_loot_picked(ours, timeout=0.05) is True


def test_loot_verification_accepts_shrunk_stack_quantity() -> None:
    item = _cowhide(1, world=(3253, 3261), screen=(918, 661))
    stacked = FeedItem(
        item_id=item.item_id,
        name=item.name,
        quantity=2,
        owner=1,
        world_x=item.world_x,
        world_y=item.world_y,
        plane=0,
        distance=1,
        screen_hit=item.screen_hit,
    )
    left = FeedItem(
        item_id=item.item_id,
        name=item.name,
        quantity=1,
        owner=1,
        world_x=item.world_x,
        world_y=item.world_y,
        plane=0,
        distance=1,
        screen_hit=item.screen_hit,
    )
    snaps = iter([_snapshot(items=(stacked,)), _snapshot(items=(left,))])
    last = {"snap": _snapshot(items=(stacked,))}

    class StackFeed:
        def read(self) -> FeedSnapshot:
            try:
                last["snap"] = next(snaps)
            except StopIteration:
                pass
            return last["snap"]

    bot = object.__new__(GoblinBot)
    bot.feed = StackFeed()
    bot._stopping = lambda: False
    bot._sleep = lambda _seconds: True
    assert bot._verify_loot_picked(stacked, timeout=0.05) is True


def test_loot_menu_without_target_cancels_and_does_not_click_take() -> None:
    # A monster covers the drop: only Attack/Examine rows exist, no Take.
    item = _cowhide(1, world=(3253, 3261), screen=(918, 661))
    menu = FeedMenu(
        x=470,
        y=470,
        width=130,
        height=80,
        entries=(
            FeedMenuEntry("Cancel", "", 0),
            FeedMenuEntry("Attack", "Cow  (level-2)", 1362),
        ),
    )
    snapshot = _snapshot(items=(item,), menu=menu, menu_supported=True)
    mouse = _LootMouse()
    bot = _make_loot_bot(snapshot, mouse)
    bot._verify_loot_picked = lambda item, timeout=2.0: True  # type: ignore[method-assign]
    assert bot._click_loot_at(918, 661, 290, 156, 1282, 785, item=item) is False
    assert mouse.buttons == ["right"]
    assert len(mouse.clicks) == 1
    cx, cy, button = mouse.clicks[0]
    assert button == "left"
    # Cancel is display row 1 (below Attack Cow): y = 183 + 470 + 26 + 15.
    assert 692 <= cy <= 696
    assert 294 + 470 + 8 <= cx <= 294 + 470 + 125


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


def test_bank_controls_scroll_and_icon_matching_helpers() -> None:
    # Both boxes measured from real fixed 765x503 and resizable bank captures;
    # bank controls stay anchored to the detected interior rectangle.
    fixed = (31, 66, 476, 292)
    resizable = (229, 66, 476, 510)
    assert bank_quantity_point(fixed, "1") == (129, 339)
    assert bank_quantity_point(fixed, "all") == (277, 339)
    assert bank_scroll_point(fixed, "up") == (493, 109)
    assert bank_scroll_point(fixed, "down") == (493, 307)
    assert bank_quantity_point(resizable, "all") == (475, 557)
    assert bank_scroll_point(resizable, "down") == (691, 66 + 510 - 51)
    assert bank_visible_rows(fixed) == 6
    assert bank_visible_rows(resizable) == 12
    with pytest.raises(ValueError):
        bank_quantity_point(fixed, "all-in")
    with pytest.raises(ValueError):
        bank_scroll_point(fixed, "left")

    # Synthetic bank view: brown interior box with one random icon pasted in
    # the bank grid cell (row 5, col 7) plus the same icon 3 px lower (the
    # live bank icons render a few px below inventory icons).
    frame = np.zeros((400, 600, 3), dtype=np.uint8)
    frame[20 : 20 + 288, 20 : 20 + 476] = (52, 62, 72)
    rng = np.random.default_rng(3)
    template = rng.integers(0, 255, (27, 31, 3), dtype=np.uint8)
    cell_center = (
        20 + 66 + 7 * 48,
        20 + 54 + 5 * 36,
    )
    y0 = cell_center[1] + 3 - 13
    x0 = cell_center[0] - 15
    frame[y0 : y0 + 27, x0 : x0 + 31] = template
    detected = find_bank_interior_box(frame)
    assert detected is not None
    score, found = match_bank_icon(frame, detected, template)
    assert found == cell_center
    assert score > 0.95
    # A different item icon does not match anywhere.
    other = rng.integers(0, 255, (27, 31, 3), dtype=np.uint8)
    score, found = match_bank_icon(frame, detected, other)
    assert found is None and score < 0.72
    # Blank inventory cells cannot produce a template (deposit is skipped).
    blank = np.full_like(frame, (52, 62, 72))
    assert bank_icon_template(blank, (100, 100)) is None
    template_ok = bank_icon_template(frame, (cell_center[0], y0 + 13))
    assert template_ok is not None
    # Scroll-change detection on cropped visible grid images.
    grid_a = bank_grid_image(frame, detected)
    grid_b = bank_grid_image(frame.copy(), detected)
    assert not bank_grid_changed(grid_a, grid_b)
    shifted = np.roll(frame, 36, axis=0)
    assert bank_grid_changed(grid_a, bank_grid_image(shifted, detected))
