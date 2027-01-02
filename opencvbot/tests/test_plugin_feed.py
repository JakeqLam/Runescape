import json
import random
import time
from pathlib import Path

import numpy as np
import pytest

from opencvbot.antiban import AntibanPolicy
from opencvbot.bot import BotStats, GoblinBot
from opencvbot.hover import ATTACK_LABEL
from opencvbot.plugin_feed import (
    FeedInventoryItem,
    FeedNpc,
    FeedPlayer,
    FeedSnapshot,
    TargetFeed,
    parse_snapshot,
    target_lens_inactive_warning,
)


def _npc(
    index: int = 1,
    *,
    name: str = "Goblin",
    screen_hit: tuple[int, int] | None = (700, 500),
    dead: bool = False,
    attackable: bool = True,
    distance: int = 3,
    reachable: bool = True,
    world_x: int = 3222,
    world_y: int = 3218,
) -> FeedNpc:
    return FeedNpc(
        index=index,
        npc_id=100,
        name=name,
        combat_level=2,
        world_x=world_x,
        world_y=world_y,
        plane=0,
        distance=distance,
        health_ratio=12,
        health_scale=255,
        dead=dead,
        targeting_me=False,
        attackable=attackable,
        actions=("Attack",),
        hull=(690, 470, 20, 40),
        tile=(700, 520),
        hit=(700, 490),
        screen_hit=screen_hit,
        minimap=(1170, 110),
        animation=618,
        reachable=reachable,
    )


def _snapshot(
    npcs: tuple[FeedNpc, ...] = (),
    *,
    player_screen: tuple[int, int] | None = (600, 450),
) -> FeedSnapshot:
    now = time.time()
    return FeedSnapshot(
        timestamp=now,
        game_state="LOGGED_IN",
        canvas_w=1243,
        canvas_h=781,
        canvas_screen=(642, 224),
        player=FeedPlayer(
            name="Qwilogo",
            world_x=3222,
            world_y=3219,
            screen_hit=player_screen,
            hit=None
            if player_screen is None
            else (player_screen[0] - 642, player_screen[1] - 224),
        ),
        npcs=npcs,
        read_at=time.monotonic(),
    )


def test_parse_snapshot_reads_plugin_json(tmp_path: Path) -> None:
    payload = {
        "plugin": "target-lens",
        "version": 1,
        "ts": time.time() * 1000.0,
        "game_state": "LOGGED_IN",
        "canvas": {
            "w": 1243,
            "h": 781,
            "screen_x": 642,
            "screen_y": 224,
            "viewport_x": 0,
            "viewport_y": 0,
            "camera_yaw": 128,
            "camera_pitch": 100,
            "tick": 42,
        },
        "player": {
            "name": "Qwilogo",
            "world": [3222, 3219],
            "plane": 0,
            "hp": 250,
            "hps": 255,
            "targeting": 7,
            "anim": 123,
            "hull": [620, 360, 25, 55],
            "tile": [632, 430],
            "hit": [632, 388],
            "screen_hit": [1274, 612],
        },
        "objects": [
            {
                "id": 1276,
                "kind": "game",
                "name": "Oak",
                "category": "tree",
                "world": [3221, 3218],
                "plane": 0,
                "dist": 2,
                "actions": ["Chop down"],
                "hull": [640, 350, 40, 55],
                "tile": [660, 420],
                "hit": [660, 378],
                "screen_hit": [1302, 602],
            }
        ],
        "items": [
            {
                "id": 995,
                "name": "Coins",
                "qty": 12,
                "owner": 1,
                "world": [3221, 3217],
                "plane": 0,
                "dist": 1,
                "tile": [670, 430],
                "hit": [670, 430],
                "screen_hit": [1312, 654],
            }
        ],
        "npcs": [
            {
                "index": 7,
                "id": 100,
                "name": "Goblin",
                "category": "enemy",
                "level": 2,
                "world": [3220, 3216],
                "plane": 0,
                "dist": 4,
                "hp": 12,
                "hps": 255,
                "dead": False,
                "targeting_me": True,
                "attackable": True,
                "anim": 618,
                "actions": ["Attack"],
                "hull": [690, 470, 22, 42],
                "tile": [700, 520],
                "hit": [700, 490],
                "screen_hit": [1342, 714],
                "minimap": [1160, 96],
            }
        ],
    }
    path = tmp_path / "targets.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    snapshot = TargetFeed(path).read()
    assert snapshot is not None
    assert snapshot.logged_in
    assert snapshot.canvas_screen == (642, 224)
    assert snapshot.player is not None
    assert snapshot.player.name == "Qwilogo"
    assert snapshot.player.screen_hit == (1274, 612)
    assert snapshot.player.targeting_index == 7
    assert snapshot.player.animation == 123
    assert snapshot.camera_yaw == 128
    assert snapshot.camera_pitch == 100
    assert len(snapshot.npcs) == 1
    npc = snapshot.npcs[0]
    assert npc.index == 7 and npc.name == "Goblin"
    assert npc.world_x == 3220 and npc.world_y == 3216
    assert npc.screen_hit == (1342, 714)
    assert npc.hull == (690, 470, 22, 42)
    assert npc.actions == ("Attack",)
    assert npc.targeting_me is True
    assert npc.category == "enemy"
    assert len(snapshot.objects) == 1
    obj = snapshot.objects[0]
    assert obj.obj_id == 1276 and obj.name == "Oak"
    assert obj.category == "tree"
    assert obj.actions == ("Chop down",)
    assert obj.screen_hit == (1302, 602)
    assert len(snapshot.items) == 1
    item = snapshot.items[0]
    assert item.item_id == 995 and item.name == "Coins" and item.quantity == 12
    assert item.owner == 1 and item.screen_hit == (1312, 654)


def test_parse_snapshot_reads_inventory_item_slots() -> None:
    payload = {
        "plugin": "target-lens",
        "version": 1,
        "ts": time.time() * 1000.0,
        "game_state": "LOGGED_IN",
        "canvas": {
            "w": 765,
            "h": 503,
            "resized": False,
            "screen_x": 731,
            "screen_y": 38,
        },
        "inventory": {
            "used": 2,
            "slots": 28,
            "items": [
                {"slot": 0, "id": 303, "qty": 1, "name": "Small fishing net"},
                {"slot": 1, "id": 317, "qty": 5, "name": "Raw shrimps"},
            ],
        },
    }
    snapshot = parse_snapshot(payload)
    assert snapshot is not None and snapshot.inventory is not None
    assert snapshot.inventory.used == 2 and snapshot.inventory.slots == 28
    assert snapshot.inventory.items == (
        FeedInventoryItem(0, 303, "Small fishing net", 1),
        FeedInventoryItem(1, 317, "Raw shrimps", 5),
    )


def test_target_lens_inactive_warning_mentions_plugin_and_consequence() -> None:
    warning = target_lens_inactive_warning("bot is waiting for the feed")
    assert warning.startswith("WARNING: Target Lens plugin is not active")
    assert "RuneLite" in warning and "bot is waiting for the feed" in warning
    assert target_lens_inactive_warning() == (
        "WARNING: Target Lens plugin is not active - enable the Target Lens "
        "plugin in RuneLite (close and reopen RuneLite after plugin updates "
        "so the updated jar loads)"
    )


def test_parse_snapshot_accepts_negative_secondary_monitor_canvas_screen() -> None:
    payload = {
        "plugin": "target-lens",
        "version": 1,
        "ts": time.time() * 1000.0,
        "game_state": "LOGGED_IN",
        "canvas": {
            "w": 765,
            "h": 503,
            "resized": False,
            "screen_x": -1839,
            "screen_y": -5,
        },
    }
    snapshot = parse_snapshot(payload)
    assert snapshot is not None
    assert snapshot.canvas_screen == (-1839, -5)
    # (-1, -1) stays the plugin's "canvas screen position unavailable" sentinel.
    payload["canvas"]["screen_x"] = -1
    payload["canvas"]["screen_y"] = -1
    unavailable = parse_snapshot(payload)
    assert unavailable is not None
    assert unavailable.canvas_screen is None


def test_parse_snapshot_reachability_flags() -> None:
    now = time.time()
    payload = {
        "plugin": "target-lens",
        "version": 1,
        "ts": now * 1000.0,
        "game_state": "LOGGED_IN",
        "canvas": {"w": 1243, "h": 781, "screen_x": 0, "screen_y": 0},
        "player": {"name": "Qwilogo", "world": [3222, 3219], "plane": 0},
        "npcs": [
            {
                "index": 1,
                "id": 100,
                "name": "Goblin",
                "world": [3220, 3218],
                "plane": 0,
                "dist": 3,
                "attackable": True,
                "reachable": False,
            },
            {
                "index": 2,
                "id": 100,
                "name": "Goblin",
                "world": [3221, 3218],
                "plane": 0,
                "dist": 2,
                "attackable": True,
            },
        ],
        "objects": [
            {
                "id": 1276,
                "name": "Oak",
                "world": [3220, 3218],
                "plane": 0,
                "dist": 3,
                "reachable": False,
            }
        ],
        "items": [
            {
                "id": 995,
                "name": "Coins",
                "qty": 5,
                "world": [3220, 3218],
                "plane": 0,
                "dist": 2,
                "reachable": False,
            }
        ],
    }
    snapshot = parse_snapshot(payload)
    assert snapshot is not None
    assert [npc.reachable for npc in snapshot.npcs] == [False, True]
    assert snapshot.objects[0].reachable is False
    assert snapshot.items[0].reachable is False
    assert snapshot.player is not None and snapshot.logged_in
    assert snapshot.player.targeting_index is None  # old feeds lack the field
    assert snapshot.camera_pitch is None and snapshot.camera_yaw is None


def test_feed_rejects_missing_stale_foreign_and_broken_files(tmp_path: Path) -> None:
    feed = TargetFeed(tmp_path / "missing.json")
    assert feed.read() is None

    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    assert TargetFeed(bad).read() is None

    foreign = tmp_path / "foreign.json"
    foreign.write_text(
        json.dumps({"plugin": "something-else", "ts": time.time() * 1000}),
        encoding="utf-8",
    )
    assert TargetFeed(foreign).read() is None

    stale = tmp_path / "stale.json"
    stale.write_text(
        json.dumps(
            {
                "plugin": "target-lens",
                "ts": (time.time() - 10.0) * 1000.0,
                "game_state": "LOGGED_IN",
                "canvas": {"w": 100, "h": 100},
                "npcs": [],
            }
        ),
        encoding="utf-8",
    )
    assert TargetFeed(stale, max_age=1.0).read() is None

    not_logged_in = parse_snapshot(
        {
            "plugin": "target-lens",
            "ts": time.time() * 1000.0,
            "game_state": "LOGIN_SCREEN",
            "canvas": {"w": 100, "h": 100},
            "player": None,
            "npcs": [],
        }
    )
    assert not_logged_in is not None
    assert not not_logged_in.logged_in


def test_bound_feed_ignores_other_clients_and_reuses_selected_snapshot(
    tmp_path: Path,
) -> None:
    path = tmp_path / "target-lens.json"

    def write(player_name: str, ts: float | None = None) -> None:
        payload = {
            "plugin": "target-lens",
            "version": 1,
            "ts": (time.time() if ts is None else ts) * 1000.0,
            "game_state": "LOGGED_IN",
            "canvas": {"w": 765, "h": 503},
            "player": {"name": player_name, "world": [3222, 3219], "plane": 0},
            "npcs": [],
        }
        path.write_text(json.dumps(payload), encoding="utf-8")

    write("AzDestroy0r")
    feed = TargetFeed(path, player_name="AzDestroy0r")
    first = feed.read()
    assert first is not None and first.player is not None
    assert first.player.name == "AzDestroy0r"

    # Another client overwrites the shared file: the bound feed keeps serving
    # the selected client's short-lived cached snapshot.
    write("OtherClient")
    cached = feed.read()
    assert cached is not None and cached.player is not None
    assert cached.player.name == "AzDestroy0r"

    write("AzDestroy0r")
    fresh = feed.read()
    assert fresh is not None and fresh.player is not None
    assert fresh.player.name == "AzDestroy0r"

    # Rebinding drops the old cache immediately.
    feed.set_player_name("OtherClient")
    write("OtherClient")
    other = feed.read()
    assert other is not None and other.player is not None
    assert other.player.name == "OtherClient"
    feed.set_player_name("AzDestroy0r")
    assert feed.read() is None  # file still belongs to OtherClient, cache cleared

    # A stale snapshot from the selected client is not usable.
    stale_path = tmp_path / "stale-bound.json"
    stale_payload = {
        "plugin": "target-lens",
        "version": 1,
        "ts": (time.time() - 10.0) * 1000.0,
        "game_state": "LOGGED_IN",
        "canvas": {"w": 765, "h": 503},
        "player": {"name": "AzDestroy0r", "world": [3222, 3219], "plane": 0},
        "npcs": [],
    }
    stale_path.write_text(json.dumps(stale_payload), encoding="utf-8")
    assert TargetFeed(stale_path, max_age=2.0, player_name="AzDestroy0r").read() is None

    # Jagex-account placeholder title labels ("#Player1971") are not real
    # character names and must not filter out the live feed.
    placeholder = TargetFeed(path, player_name="#Player1971")
    assert placeholder.player_name is None
    placeholder_snapshot = placeholder.read()
    assert placeholder_snapshot is not None
    assert placeholder_snapshot.player is not None


def test_feed_candidates_filter_and_order() -> None:
    bot = object.__new__(GoblinBot)
    bot.kill_radius = 8.0
    bot._start_world = None
    bot._unreachable = []
    bot._rejected = []
    bot.target_label = ATTACK_LABEL

    near = _npc(1, screen_hit=(660, 450))  # 60 px from player -> nearest
    farther = _npc(2, screen_hit=(800, 450))  # 200 px
    dead = _npc(3, screen_hit=(610, 450), dead=True)
    passive = _npc(4, screen_hit=(620, 450), attackable=False)
    too_far = _npc(5, screen_hit=(1400, 450), world_x=3240, world_y=3219)  # > 8 tiles
    excluded = _npc(6, screen_hit=(500, 900))  # frame (400,700): in excluded zone
    unreachable = _npc(7, screen_hit=(610, 460), reachable=False)
    snapshot = _snapshot(
        (farther, dead, passive, too_far, excluded, near, unreachable),
        player_screen=(600, 450),
    )
    exclude = [(0, 600, 900, 812)]
    candidates = bot._feed_candidates(snapshot, 100, 200, 1282, 812, exclude)
    assert [c[0].index for c in candidates] == [1, 2]  # unreachable #7 skipped
    npc, sx, sy, fx, fy = candidates[0]
    assert npc.index == 1
    assert (sx, sy) == (660, 450)
    assert (fx, fy) == (560, 250)
    # Re-trying the same frame spot within one look filters the nearest one.
    remaining = bot._feed_candidates(
        snapshot, 100, 200, 1282, 812, exclude, tried=[(560, 250)]
    )
    assert [c[0].index for c in remaining] == [2]
    # Rejected spots are cached and filtered out as well.
    bot._rejected = [(560.0, 250.0, time.monotonic() + 30.0)]
    remaining = bot._feed_candidates(snapshot, 100, 200, 1282, 812, exclude, tried=())
    assert [c[0].index for c in remaining] == [2]


def test_feed_canvas_mapping_scales_logical_coordinates_to_physical_canvas(
    monkeypatch,
) -> None:
    from dataclasses import replace

    from opencvbot import win32
    from opencvbot.plugin_feed import feed_canvas_mapping

    # Logical 765x518 canvas reported by Target Lens with a physical 1051x713
    # AWT canvas (115%+ scaling/stretched mode), like the live client.
    npc = replace(_npc(1, screen_hit=(545, 482)), hit=(400, 250))
    snapshot = FeedSnapshot(
        timestamp=time.time(),
        game_state="LOGGED_IN",
        canvas_w=765,
        canvas_h=518,
        canvas_screen=(145, 232),
        player=FeedPlayer(
            name="Qwilogo",
            world_x=3222,
            world_y=3219,
            hit=(300, 200),
            screen_hit=(445, 432),
        ),
        npcs=(npc,),
    )
    canvas = (16255822, 145, 232, 1051, 713)
    mapping = feed_canvas_mapping(
        snapshot, canvas_rect=canvas, client_rect=(141, 205, 1332, 744)
    )
    assert mapping.scale_x == pytest.approx(1051 / 765)
    assert mapping.scale_y == pytest.approx(713 / 518)
    assert mapping.screen_point(hit=(400, 250)) == (695, 576)
    assert mapping.screen_point(screen_hit=(545, 482)) == (695, 576)
    assert mapping.frame_point(hit=(400, 250)) == (554, 371)

    bot = object.__new__(GoblinBot)
    bot.hwnd = 0x1234
    bot.kill_radius = 8.0
    bot._start_world = None
    bot._unreachable = []
    bot._rejected = []
    bot.target_label = ATTACK_LABEL
    monkeypatch.setattr(win32, "find_game_canvas", lambda _hwnd: canvas)
    candidates = bot._feed_candidates(snapshot, 141, 205, 1332, 744, [])
    assert len(candidates) == 1
    _npc_out, sx, sy, fx, fy = candidates[0]
    assert (sx, sy) == (695, 576)
    assert (fx, fy) == (554, 371)


def test_find_target_with_feed_tracks_moved_npc_and_verifies() -> None:
    class FakeMouse:
        def __init__(self) -> None:
            self.hovers: list[tuple[int, int]] = []

        def hover(self, x: int, y: int, *, speed: float | None = None) -> bool:
            self.hovers.append((x, y))
            return True

    class FakeCapture:
        def grab(self) -> np.ndarray:
            return np.zeros((812, 1282, 3), dtype=np.uint8)

    class FakeVerifier:
        def __init__(self, results: list[bool]) -> None:
            self.results = results

        def verify(self, frame: np.ndarray, *, labels: tuple[str, ...]):
            matched = self.results.pop(0)

            class Result:
                pass

            result = Result()
            result.matched = matched
            result.label = labels[0] if matched else None
            result.score = 0.9 if matched else 0.2
            return result

    class FakeScanner:
        def __init__(self) -> None:
            self.probes = 0
            self.verified = 0
            self.settle = (0.0, 0.0)
            self.probe_speed = 1.2
            self.max_probes = 18

    class FakeFeed:
        def __init__(self, snapshots: list[FeedSnapshot]) -> None:
            self.snapshots = snapshots

        def read(self) -> FeedSnapshot | None:
            if not self.snapshots:
                return None
            if len(self.snapshots) == 1:
                return self.snapshots[0]
            return self.snapshots.pop(0)

    bot = object.__new__(GoblinBot)
    bot.kill_radius = 8.0
    bot._start_world = None
    bot._unreachable = []
    bot._rejected = []
    bot.target_label = ATTACK_LABEL
    bot.layout = "resizable"
    bot.use_plugin_feed = True
    bot.rng = random.Random(1)
    bot.scanner = FakeScanner()
    bot.mouse = FakeMouse()
    bot.capture = FakeCapture()
    bot.verifier = FakeVerifier([False, True])
    first = _snapshot((_npc(5, screen_hit=(500, 500)),))
    second = _snapshot((_npc(5, screen_hit=(620, 510)),))
    bot.feed = FakeFeed([first, second])
    bot._refresh_offset = lambda: (100, 200, 1282, 812)
    bot._focus_ok = lambda: True
    bot._stopping = lambda: False
    bot._sleep = lambda _seconds: True

    target = bot._find_target_with_feed(4)
    assert target is not None
    assert target.source == "runelite"
    assert target.label == ATTACK_LABEL
    assert target.npc_index == 5
    assert target.probes == 2
    assert (target.x, target.y) == (520, 310)  # moved NPC: frame coords
    assert bot.mouse.hovers == [(500, 500), (620, 510)]
    assert bot.scanner.probes == 2
    assert bot.scanner.verified == 1
    assert bot._rejected == []  # feed misses must not poison the rejection cache


def test_wait_and_loot_skips_clicks_when_inventory_is_full() -> None:
    from types import SimpleNamespace

    from opencvbot.plugin_feed import FeedInventory

    snapshot = SimpleNamespace(inventory=FeedInventory(28, 28))
    bot = object.__new__(GoblinBot)
    bot.pickup_loot = True
    bot.wait_for_loot = True
    bot.loot_wait_seconds = 5.0
    bot._loot_full_logged = False
    logs: list[str] = []
    bot.log = logs.append

    def fail_try_loot(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("must not click loot with a full inventory")

    bot._try_loot = fail_try_loot
    bot._wait_and_loot(640, 400, 1282, 812, snapshot=snapshot)
    assert any("inventory full" in line for line in logs)


def test_fight_and_loot_uses_feed_npc_index() -> None:
    class FakeFeed:
        def __init__(self) -> None:
            self.calls = 0

        def read(self) -> FeedSnapshot | None:
            self.calls += 1
            if self.calls <= 2:
                return _snapshot((_npc(7),))
            return _snapshot(())

    bot = object.__new__(GoblinBot)
    bot.rng = random.Random(1)
    bot.policy = AntibanPolicy()
    bot.use_plugin_feed = True
    bot.feed = FakeFeed()
    bot.stats = BotStats()
    bot.monster_display = "any attackable monster"
    bot._sleep = lambda _seconds: True
    bot._stopping = lambda: False
    logs: list[str] = []
    loots: list[tuple[int, int, int, int]] = []
    bot.log = logs.append
    bot._try_loot = lambda kx, ky, width, height: loots.append((kx, ky, width, height))

    bot._fight_and_loot(640, 400, 1282, 812, npc_index=7)
    assert bot.stats.kills == 1
    assert loots == [(640, 400, 1282, 812)]
    assert any("runelite feed" in line for line in logs)


def test_fight_waits_while_target_is_still_alive_or_aggroed() -> None:
    from dataclasses import replace

    base = _snapshot(())
    targeting_seven = replace(base.player, targeting_index=7)
    snapshots = [
        replace(base, npcs=(_npc(7),), player=targeting_seven),
        # NPC temporarily missing from the feed export but player.targeting
        # still points at it -> must not count as a kill yet.
        replace(base, npcs=(), player=targeting_seven),
        replace(base, npcs=(), player=replace(base.player, targeting_index=-1)),
    ]

    class FakeFeed:
        def __init__(self) -> None:
            self.calls = 0

        def read(self) -> FeedSnapshot:
            snap = snapshots[min(self.calls, len(snapshots) - 1)]
            self.calls += 1
            return snap

    bot = object.__new__(GoblinBot)
    bot.rng = random.Random(2)
    bot.policy = AntibanPolicy()
    bot.use_plugin_feed = True
    bot.feed = FakeFeed()
    bot.stats = BotStats()
    bot.monster_display = "goblin"
    bot._sleep = lambda _seconds: True
    bot._stopping = lambda: False
    logs: list[str] = []
    loots: list[tuple[int, int, int, int]] = []
    bot.log = logs.append
    bot._try_loot = lambda kx, ky, width, height: loots.append((kx, ky, width, height))

    bot._fight_and_loot(640, 400, 1282, 812, npc_index=7)
    assert bot.feed.calls == 3
    assert bot.stats.kills == 1
    assert loots == [(640, 400, 1282, 812)]


def test_fight_tracks_actual_target_when_click_hits_other_monster() -> None:
    from dataclasses import replace

    base = _snapshot(())
    npc7 = _npc(7)
    npc9 = _npc(9)
    snapshots = [
        replace(
            base,
            npcs=(npc7, npc9),
            player=replace(base.player, targeting_index=9),
        ),
        replace(
            base,
            npcs=(npc7,),
            player=replace(base.player, targeting_index=-1),
        ),
    ]

    class FakeFeed:
        def __init__(self) -> None:
            self.calls = 0

        def read(self) -> FeedSnapshot:
            snap = snapshots[min(self.calls, len(snapshots) - 1)]
            self.calls += 1
            return snap

    clicks: list[int] = []
    bot = object.__new__(GoblinBot)
    bot.rng = random.Random(3)
    bot.policy = AntibanPolicy()
    bot.use_plugin_feed = True
    bot.feed = FakeFeed()
    bot.stats = BotStats()
    bot.monster_display = "goblin"
    bot._sleep = lambda _seconds: True
    bot._stopping = lambda: False
    logs: list[str] = []
    loots: list[tuple[int, int, int, int]] = []
    bot.log = logs.append
    bot._try_loot = lambda kx, ky, width, height: loots.append((kx, ky, width, height))
    bot._click_fresh_npc = lambda idx: (clicks.append(idx), (True, "Goblin"))[1]

    bot._fight_and_loot(640, 400, 1282, 812, npc_index=7)
    # Click actually engaged monster #9: follow #9 until it dies; never re-click
    # #7 while combat with #9 is active.
    assert clicks == []
    assert bot.stats.kills == 1
    assert bot.stats.attacks == 0
    assert any("tracking actual target Goblin #9" in line for line in logs)
    assert loots == [(640, 400, 1282, 812)]


def test_feed_combat_target_blocks_new_attacks_while_engaged() -> None:
    from dataclasses import replace

    base = _snapshot(())
    bot = object.__new__(GoblinBot)
    assert bot._feed_combat_target(base) is None  # targeting -1
    engaged = replace(
        base, player=replace(base.player, targeting_index=7), npcs=(_npc(7),)
    )
    assert bot._feed_combat_target(engaged) == 7
    dead = replace(
        base, player=replace(base.player, targeting_index=7), npcs=(_npc(7, dead=True),)
    )
    assert bot._feed_combat_target(dead) is None
    # Target temporarily absent from the export still counts as combat.
    missing = replace(base, player=replace(base.player, targeting_index=9))
    assert bot._feed_combat_target(missing) == 9


def test_feed_unusable_when_plugin_file_is_absent(tmp_path: Path) -> None:
    # TargetFeed never raises when the plugin has not written its file yet.
    feed = TargetFeed(tmp_path / "missing.json")
    assert feed.read() is None


def test_find_target_with_feed_picks_random_candidate() -> None:
    class FakeMouse:
        def __init__(self) -> None:
            self.hovers: list[tuple[int, int]] = []

        def hover(self, x: int, y: int, *, speed: float | None = None) -> bool:
            self.hovers.append((x, y))
            return True

    class FakeCapture:
        def grab(self) -> np.ndarray:
            return np.zeros((812, 1282, 3), dtype=np.uint8)

    class FakeVerifier:
        def verify(self, frame: np.ndarray, *, labels: tuple[str, ...]):
            class Result:
                matched = True
                label = labels[0]
                score = 0.9

            return Result()

    class FakeScanner:
        def __init__(self) -> None:
            self.probes = 0
            self.verified = 0
            self.settle = (0.0, 0.0)
            self.probe_speed = 1.2
            self.max_probes = 18

    class PickLastRng(random.Random):
        def randrange(self, stop: int) -> int:
            return stop - 1

        def uniform(self, a: float, b: float) -> float:
            return a

    class FakeFeed:
        def __init__(self, snapshot: FeedSnapshot) -> None:
            self.snapshot = snapshot

        def read(self) -> FeedSnapshot:
            return self.snapshot

    near = _npc(1, screen_hit=(620, 450))
    far = _npc(2, screen_hit=(800, 450))
    bot = object.__new__(GoblinBot)
    bot.kill_radius = 8.0
    bot._start_world = None
    bot._unreachable = []
    bot._rejected = []
    bot.target_label = ATTACK_LABEL
    bot.layout = "resizable"
    bot.use_plugin_feed = True
    bot.rng = PickLastRng(1)
    bot.scanner = FakeScanner()
    bot.mouse = FakeMouse()
    bot.capture = FakeCapture()
    bot.verifier = FakeVerifier()
    bot.feed = FakeFeed(_snapshot((near, far)))
    bot._refresh_offset = lambda: (100, 200, 1282, 812)
    bot._focus_ok = lambda: True
    bot._stopping = lambda: False
    bot._sleep = lambda _seconds: True

    target = bot._find_target_with_feed(4)
    assert target is not None
    assert target.npc_index == 2  # chosen randomly (stub picked the last item)
    assert bot.mouse.hovers == [(800, 450)]

    # A sticky lock overrides random selection and follows the same monster.
    bot.mouse.hovers.clear()
    bot._target_lock_index = 1
    bot._target_lock_fails = 0
    target = bot._find_target_with_feed(4)
    assert target is not None and target.npc_index == 1
    assert bot.mouse.hovers == [(620, 450)]


def test_feed_finds_nothing_without_moving_mouse() -> None:
    class NeverMouse:
        def __getattr__(self, name: str) -> object:
            raise AssertionError(f"mouse.{name} must not be called while idle")

    class FakeFeed:
        def read(self) -> FeedSnapshot:
            return _snapshot(())

    class FakeScanner:
        settle = (0.0, 0.0)
        probe_speed = 1.2
        max_probes = 18
        probes = 0
        verified = 0

    bot = object.__new__(GoblinBot)
    bot.kill_radius = 8.0
    bot._start_world = None
    bot._unreachable = []
    bot._rejected = []
    bot.target_label = ATTACK_LABEL
    bot.layout = "resizable"
    bot.rng = random.Random(1)
    bot.scanner = FakeScanner()
    bot.mouse = NeverMouse()
    bot.feed = FakeFeed()
    bot._refresh_offset = lambda: (100, 200, 1282, 812)
    bot._focus_ok = lambda: True
    bot._stopping = lambda: False
    assert bot._find_target_with_feed(4) is None
    sleeps: list[float] = []
    bot._sleep = lambda seconds: sleeps.append(seconds) or True

    class NoBreak:
        def due(self, _now: float) -> bool:
            return False

    bot.breaks = NoBreak()
    bot._empty_looks = 1
    bot.log = lambda _message: None
    bot._feed_idle_wait(1)
    assert sleeps and sleeps[0] > 0


def test_click_fresh_npc_hovers_verifies_and_clicks() -> None:
    class FakeMouse:
        def __init__(self) -> None:
            self.hovers: list[tuple[int, int]] = []
            self.clicks: list[str] = []

        def hover(self, x: int, y: int, *, speed: float | None = None) -> bool:
            self.hovers.append((x, y))
            return True

        def click_current(self, button: str = "left", **_kw: object) -> bool:
            self.clicks.append(button)
            return True

    class FakeCapture:
        def grab(self) -> np.ndarray:
            return np.zeros((812, 1282, 3), dtype=np.uint8)

    class FakeVerifier:
        def verify(self, frame: np.ndarray, *, labels: tuple[str, ...]):
            class Result:
                matched = True
                label = labels[0]
                score = 0.9

            return Result()

    class FakeFeed:
        def read(self) -> FeedSnapshot:
            return _snapshot((_npc(9, screen_hit=(700, 520)),))

    bot = object.__new__(GoblinBot)
    bot.feed = FakeFeed()
    bot._focus_ok = lambda: True
    bot._refresh_offset = lambda: (100, 200, 1282, 812)
    bot.layout = "resizable"
    bot.target_label = ATTACK_LABEL
    bot.rng = random.Random(3)
    bot.scanner = type("S", (), {"probe_speed": 1.2})()
    bot.mouse = FakeMouse()
    bot.capture = FakeCapture()
    bot.verifier = FakeVerifier()
    bot._sleep = lambda _seconds: True
    bot.policy = AntibanPolicy()
    clicked, name = bot._click_fresh_npc(9)
    assert clicked is True and name == "Goblin"
    assert len(bot.mouse.hovers) == 1
    hx, hy = bot.mouse.hovers[0]
    assert abs(hx - 700) <= 2 and abs(hy - 520) <= 2
    assert bot.mouse.clicks == ["left"]


def test_fight_and_loot_retries_click_that_did_not_engage(monkeypatch) -> None:
    import opencvbot.bot as bot_mod

    clock = [100.0]
    monkeypatch.setattr(bot_mod.time, "monotonic", lambda: clock[0])

    def fake_sleep(seconds: float) -> bool:
        clock[0] += max(float(seconds), 0.2)
        return True

    def make_snapshot(*, targeting: int | None, npcs: tuple[FeedNpc, ...]):
        now = time.time()
        return FeedSnapshot(
            timestamp=now,
            game_state="LOGGED_IN",
            canvas_w=1243,
            canvas_h=781,
            canvas_screen=(642, 224),
            player=FeedPlayer(
                name="Qwilogo",
                world_x=3222,
                world_y=3219,
                screen_hit=(600, 450),
                targeting_index=targeting,
            ),
            npcs=npcs,
        )

    npc = _npc(9)
    retry_clicked = {"done": False}
    after_click_reads = {"n": 0}

    class FakeFeed:
        def read(self) -> FeedSnapshot:
            if not retry_clicked["done"]:
                return make_snapshot(targeting=-1, npcs=(npc,))
            after_click_reads["n"] += 1
            if after_click_reads["n"] <= 2:
                return make_snapshot(targeting=9, npcs=(npc,))
            return make_snapshot(targeting=-1, npcs=())

    bot = object.__new__(GoblinBot)
    bot.rng = random.Random(4)
    bot.policy = AntibanPolicy()
    bot.use_plugin_feed = True
    bot.feed = FakeFeed()
    bot.stats = BotStats()
    bot.monster_display = "goblin"
    bot._sleep = fake_sleep
    bot._stopping = lambda: False
    logs: list[str] = []
    bot.log = logs.append
    loots: list[tuple[int, int, int, int]] = []
    bot._try_loot = lambda kx, ky, width, height: loots.append((kx, ky, width, height))

    def fake_retry(index: int):
        assert index == 9
        retry_clicked["done"] = True
        return True, "Goblin"

    bot._click_fresh_npc = fake_retry
    bot._fight_and_loot(640, 400, 1282, 812, npc_index=9)
    assert bot.stats.kills == 1
    assert bot.stats.attacks == 1  # retry attack counted
    assert loots == [(640, 400, 1282, 812)]
    assert any("attack retry #1" in line for line in logs)
    assert any("attack engaged on Goblin #9" in line for line in logs)
    assert any("gone after" in line for line in logs)


def test_try_open_gate_clicks_to_reach_unreachable_monster() -> None:
    import random
    import time

    from opencvbot.antiban import AntibanPolicy
    from opencvbot.bot import GoblinBot
    from opencvbot.hover import ATTACK_LABEL
    from opencvbot.plugin_feed import (
        FeedNpc,
        FeedObject,
        FeedPlayer,
        FeedSnapshot,
    )

    class FakeMouse:
        def __init__(self) -> None:
            self.hovered: list[tuple[int, int]] = []
            self.clicks = 0

        def hover(self, x: int, y: int, *, speed: float | None = None) -> bool:
            self.hovered.append((x, y))
            return True

        def click_current(self, button: str = "left", **_kw: object) -> bool:
            self.clicks += 1
            return True

    def make_snapshot(
        *,
        blocked_npc: bool = True,
        gate_actions: tuple[str, ...] = ("Open",),
        gate_reachable: bool = True,
    ) -> FeedSnapshot:
        npc = FeedNpc(
            index=1,
            npc_id=3031,
            name="Goblin",
            combat_level=2,
            world_x=3223,
            world_y=3218,
            plane=0,
            distance=3,
            health_ratio=255,
            health_scale=255,
            dead=False,
            targeting_me=False,
            attackable=True,
            reachable=not blocked_npc,
        )
        gate = FeedObject(
            obj_id=12964,
            name="Gate",
            kind="wall",
            world_x=3221,
            world_y=3218,
            plane=0,
            distance=1,
            category="gate",
            actions=gate_actions,
            screen_hit=(700, 400),
            reachable=gate_reachable,
        )
        return FeedSnapshot(
            timestamp=time.time(),
            game_state="LOGGED_IN",
            canvas_w=1243,
            canvas_h=781,
            canvas_screen=(100, 100),
            player=FeedPlayer(
                name="Qwilogo",
                world_x=3220,
                world_y=3218,
                plane=0,
                screen_hit=(400, 400),
            ),
            npcs=(npc,),
            objects=(gate,),
        )

    snapshot = make_snapshot()
    bot = object.__new__(GoblinBot)
    bot.kill_radius = 8.0
    bot._start_world = None
    bot.target_label = ATTACK_LABEL
    bot._gate_cooldowns = {}
    bot.rng = random.Random(2)
    bot.policy = AntibanPolicy()
    bot.feed = type("F", (), {"read": staticmethod(lambda: snapshot)})()
    bot.mouse = FakeMouse()
    bot.scanner = type("S", (), {"probe_speed": 1.2})()
    bot._focus_ok = lambda: True
    bot._stopping = lambda: False
    bot._sleep = lambda _seconds: True
    logs: list[str] = []
    bot.log = logs.append

    # Screen click point (700,400) -> frame (600,300) with client origin 100,100.
    assert bot._try_open_gate(snapshot, 100, 100, 1243, 781, []) is True
    assert bot.mouse.hovered == [(700, 400)] and bot.mouse.clicks == 1
    assert any("opened gate" in line and "Gate" in line for line in logs)
    # Cooldown prevents immediate repeated clicks on the same gate.
    assert bot._try_open_gate(snapshot, 100, 100, 1243, 781, []) is False
    assert bot.mouse.clicks == 1
    assert bot.mouse.hovered == [(700, 400)]

    # No blocked monster, closed/Open absent, or unreachable gate -> no click.
    for bad in (
        make_snapshot(blocked_npc=False),
        make_snapshot(gate_actions=("Close",)),
        make_snapshot(gate_reachable=False),
    ):
        bot2 = object.__new__(GoblinBot)
        bot2.kill_radius = 8.0
        bot2._start_world = None
        bot2.target_label = ATTACK_LABEL
        bot2._gate_cooldowns = {}
        bot2.rng = random.Random(2)
        bot2.policy = AntibanPolicy()
        bot2.feed = type("F", (), {"read": staticmethod(lambda snap=bad: snap)})()
        bot2.mouse = FakeMouse()
        bot2.scanner = type("S", (), {"probe_speed": 1.2})()
        bot2._focus_ok = lambda: True
        bot2._stopping = lambda: False
        bot2._sleep = lambda _seconds: True
        bot2.log = lambda _message: None
        assert bot2._try_open_gate(bad, 100, 100, 1243, 781, []) is False
        assert bot2.mouse.clicks == 0


def test_woodcutting_feed_tree_candidates() -> None:
    from opencvbot.bots.woodcutting import feed_tree_candidates
    from opencvbot.plugin_feed import FeedObject

    snapshot = FeedSnapshot(
        timestamp=time.time(),
        game_state="LOGGED_IN",
        canvas_w=1243,
        canvas_h=781,
        canvas_screen=(642, 224),
        objects=(
            FeedObject(
                1276,
                "Oak",
                "game",
                3220,
                3218,
                0,
                4,
                actions=("Chop down",),
                hull=(100, 100, 40, 50),
                hit=(120, 120),
                screen_hit=(742, 344),
            ),
            FeedObject(
                1278,
                "Willow",
                "game",
                3220,
                3219,
                0,
                5,
                actions=("Chop down",),
                hull=(100, 100, 80, 90),
                hit=(140, 140),
                screen_hit=(782, 364),
            ),
            FeedObject(
                10355,
                "Bank booth",
                "game",
                3221,
                3219,
                0,
                5,
                actions=("Bank",),
                hull=(100, 100, 80, 90),
                hit=(140, 140),
                screen_hit=(782, 364),
            ),
            FeedObject(
                1276,
                "Oak",
                "game",
                3220,
                3218,
                0,
                4,
                actions=("Chop down",),
                hull=(100, 100, 40, 50),
                hit=(120, 120),
                screen_hit=(742, 344),
            ),
            FeedObject(
                1276,
                "Oak",
                "game",
                3225,
                3225,
                0,
                4,
                actions=("Chop down",),
                hull=(900, 300, 40, 50),
                hit=(920, 320),
                screen_hit=(1542, 544),
                reachable=False,
            ),
        ),
    )
    import random

    rng = random.Random(3)
    candidates = feed_tree_candidates(
        snapshot, 100, 200, 1282, 812, [], ("oak", "tree"), rng
    )
    # Only reachable chop-action trees whose names match the tree word labels;
    # bank booth, unlabelled Willow and the unreachable Oak are filtered out.
    assert len(candidates) == 1
    assert (candidates[0].x, candidates[0].y) == (642, 144)
    assert candidates[0].source == "targetlens"
    # Named "oak" also matches Oak; exclusion zones drop it.
    assert (
        feed_tree_candidates(
            snapshot, 100, 200, 1282, 812, [(600, 100, 700, 200)], ("oak",), rng
        )
        == []
    )
    # Label list with "willow" (after capturing a willow template) includes it.
    willow = feed_tree_candidates(snapshot, 100, 200, 1282, 812, [], ("willow",), rng)
    assert len(willow) == 1 and (willow[0].x, willow[0].y) == (682, 164)


def test_parse_snapshot_reads_read_only_skill_telemetry() -> None:
    now_ms = time.time() * 1000.0
    payload = {
        "plugin": "target-lens",
        "version": 1,
        "ts": now_ms,
        "game_state": "LOGGED_IN",
        "canvas": {"w": 765, "h": 503},
        "player": {"name": "Qwilogo", "world": [3222, 3219], "plane": 0},
        "skills": {
            "ts": now_ms - 250.0,
            "entries": {
                "attack": {"xp": 123456, "level": 75, "boosted": 77},
                "woodcutting": {"xp": 1584, "level": 12, "boosted": 12},
                "bad_negative": {"xp": -5, "level": 1},
                "bad_type": {"xp": "nope", "level": 1},
                "no_xp": {"level": 4},
                "nan_xp": {"xp": float("nan")},
                "inf_xp": {"xp": float("inf")},
                "duplicate": {"xp": 1},
            },
        },
        "npcs": [],
        "objects": [],
        "items": [],
    }
    payload["skills"]["entries"]["duplicate"] = {"xp": 1}
    snapshot = parse_snapshot(payload)
    assert snapshot is not None
    assert snapshot.skills_supported is True
    assert snapshot.skills_timestamp is not None
    assert abs(snapshot.skills_timestamp - ((now_ms - 250.0) / 1000.0)) < 1e-6
    by_key = {entry.skill: entry for entry in snapshot.skills}
    assert set(by_key) == {"attack", "woodcutting", "duplicate"}
    assert (by_key["attack"].xp, by_key["attack"].level, by_key["attack"].boosted) == (
        123456,
        75,
        77,
    )
    assert by_key["woodcutting"].xp == 1584
    assert by_key["woodcutting"].level == 12


def test_parse_snapshot_reads_death_and_world_hop_metadata() -> None:
    now_ms = time.time() * 1000.0
    payload = {
        "plugin": "target-lens",
        "version": 1,
        "ts": now_ms,
        "game_state": "LOGGED_IN",
        "world": 301,
        "world_candidates": [302, 303, 302, -1, "bad"],
        "world_ui": {
            "switcher": [100, 200, 120, 24],
            "viewport": [560, 240, 160, 192],
            "rows": [
                {"world": 301, "bounds": [10, 20, 80, 18], "safe": True},
                {"world": 320, "bounds": [10, 40, 80, 18], "safe": False},
                {"world": 0, "bounds": [1, 2, 3, 4]},
                {"world": 302, "bounds": "bad"},
            ],
        },
        "canvas": {"w": 765, "h": 503, "screen_x": 44, "screen_y": 61},
        "player": {
            "name": "Qwilogo",
            "world": [3222, 3219],
            "plane": 0,
            "dead": True,
            "hp": 0,
            "hps": 100,
            "targeting": -1,
            "anim": 836,
        },
        "npcs": [],
        "objects": [],
        "items": [],
    }
    snapshot = parse_snapshot(payload)
    assert snapshot is not None
    assert snapshot.world == 301
    assert snapshot.world_supported is True
    assert snapshot.world_candidates == (302, 303)
    assert snapshot.world_ui is not None
    assert snapshot.world_ui.switcher == (100, 200, 120, 24)
    assert snapshot.world_ui.viewport == (560, 240, 160, 192)
    assert len(snapshot.world_ui.rows) == 2
    first, second = snapshot.world_ui.rows
    assert (first.world_id, first.bounds, first.safe) == (301, (10, 20, 80, 18), True)
    assert (second.world_id, second.safe) == (320, False)
    assert snapshot.player is not None
    assert snapshot.player.dead is True
    assert snapshot.player.health_ratio == 0
    assert snapshot.player.health_scale == 100

    old = parse_snapshot(
        {
            "plugin": "target-lens",
            "version": 1,
            "ts": now_ms,
            "game_state": "LOGGED_IN",
            "canvas": {"w": 765, "h": 503},
            "player": {"name": "Old", "world": [1, 2], "plane": 0},
            "npcs": [],
            "objects": [],
            "items": [],
        }
    )
    assert old is not None
    assert old.world == 0 and old.world_supported is False
    assert old.world_candidates == () and old.world_ui is None
    assert old.player is not None and old.player.dead is False


def test_parse_snapshot_skills_absent_or_null_is_backward_compatible() -> None:
    base = {
        "plugin": "target-lens",
        "version": 1,
        "ts": time.time() * 1000.0,
        "game_state": "LOGGED_IN",
        "canvas": {"w": 765, "h": 503},
    }
    old_feed = parse_snapshot(dict(base))
    assert old_feed is not None
    assert old_feed.skills_supported is False
    assert old_feed.skills == ()
    assert old_feed.skills_timestamp is None

    logged_out = parse_snapshot({**base, "game_state": "LOGIN_SCREEN", "skills": None})
    assert logged_out is not None
    assert logged_out.skills_supported is True
    assert logged_out.skills == ()
    assert logged_out.skills_timestamp is None

    malformed = parse_snapshot({**base, "skills": {"ts": "bad", "entries": []}})
    assert malformed is not None
    assert malformed.skills_supported is True
    assert malformed.skills == ()
    assert malformed.skills_timestamp is None
