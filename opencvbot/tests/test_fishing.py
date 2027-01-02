"""Tests for the fishing bot: spot selection, cast state, and banking flow."""

from __future__ import annotations

import random
import threading
import time
from dataclasses import replace

import numpy as np
import pytest

from opencvbot.antiban import AntibanPolicy
from opencvbot.banking import (
    AutoBank,
    bank_deposit_point,
    bank_quantity_point,
)
from opencvbot.bots.base import BotRunContext
from opencvbot.bots.fishing import (
    SPOT_ACTIONS,
    _FishingRunner,
    fishing_spot_candidates,
    fishing_spot_click_points,
    is_fishing_active,
    is_fishing_spot,
    is_fishing_tool_item,
    select_fishing_spot,
)
from opencvbot.plugin_feed import (
    FeedInventory,
    FeedInventoryItem,
    FeedNpc,
    FeedPlayer,
    FeedSnapshot,
)


def _npc(
    index: int = 1,
    *,
    name: str = "Fishing spot",
    category: str = "fishing",
    actions: tuple[str, ...] = ("Net",),
    reachable: bool = True,
    screen_hit: tuple[int, int] | None = (300, 200),
    hit: tuple[int, int] | None = (296, 173),
    distance: int = 3,
    animation: int = 0,
    world: tuple[int, int] = (3250, 3230),
    dead: bool = False,
    hull: tuple[int, int, int, int] | None = None,
) -> FeedNpc:
    return FeedNpc(
        index=index,
        npc_id=100 + index,
        name=name,
        combat_level=0,
        world_x=world[0],
        world_y=world[1],
        plane=0,
        distance=distance,
        health_ratio=-1,
        health_scale=-1,
        dead=dead,
        targeting_me=False,
        attackable=False,
        actions=actions,
        hull=hull,
        hit=hit,
        screen_hit=screen_hit,
        animation=animation,
        category=category,
        reachable=reachable,
    )


def _snapshot(
    *,
    npcs: tuple[FeedNpc, ...] = (),
    player: FeedPlayer | None = None,
    used: int = 0,
    slots: int = 28,
    canvas_screen: tuple[int, int] | None = (0, 0),
    yaw: int = 0,
    items: tuple[FeedInventoryItem, ...] = (),
    is_resized: bool = False,
    camera_pitch: int | None = None,
) -> FeedSnapshot:
    return FeedSnapshot(
        timestamp=time.time(),
        game_state="LOGGED_IN",
        canvas_w=765,
        canvas_h=503,
        canvas_screen=canvas_screen,
        player=player
        or FeedPlayer(name="Qwilogo", world_x=3250, world_y=3220, plane=0),
        npcs=npcs,
        camera_yaw=yaw,
        is_resized=is_resized,
        camera_pitch=camera_pitch,
        inventory=FeedInventory(used=used, slots=slots, items=items),
    )


class _FakeFeed:
    def __init__(self, snapshot: FeedSnapshot) -> None:
        self.snapshot = snapshot

    def read(self) -> FeedSnapshot:
        return self.snapshot


class _FakeMouse:
    def __init__(self, on_click=None) -> None:
        self.clicks: list[tuple[int, int, str]] = []
        self.on_click = on_click

    def click(self, x: int, y: int, *, button: str = "left", **_kwargs) -> bool:
        self.clicks.append((int(x), int(y), button))
        if self.on_click is not None:
            self.on_click()
        return True


class _FakeTransform:
    def __init__(self, origin: tuple[int, int] = (0, 0)) -> None:
        self._canvas_screen = origin

    def logical_client_rect(
        self, rect: tuple[int, int, int, int]
    ) -> tuple[int, int, int, int]:
        return rect


class _FakeCapture:
    def __init__(self, frame: np.ndarray) -> None:
        self.frame = frame

    def grab(self) -> np.ndarray:
        return self.frame


def _bank_frame(box: tuple[int, int, int, int] = (20, 20, 476, 288)) -> np.ndarray:
    frame = np.zeros((600, 700, 3), dtype=np.uint8)
    bx, by, bw, bh = box
    frame[by : by + bh, bx : bx + bw] = (52, 62, 72)
    return frame


def _icon_template(seed: int = 7) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return rng.integers(0, 255, (27, 31, 3), dtype=np.uint8)


def _draw_icon(
    frame: np.ndarray, center: tuple[int, int], template: np.ndarray
) -> None:
    x0 = int(center[0]) - 15
    y0 = int(center[1]) - 13
    frame[y0 : y0 + 27, x0 : x0 + 31] = template


def _erase_icon(
    frame: np.ndarray,
    center: tuple[int, int],
    color: tuple[int, int, int] = (58, 66, 75),
) -> None:
    x0 = int(center[0]) - 15
    y0 = int(center[1]) - 13
    frame[y0 : y0 + 27, x0 : x0 + 31] = color


def _runner(
    snapshot: FeedSnapshot,
    *,
    feed: _FakeFeed | None = None,
    capture: object | None = None,
    window_rect: tuple[int, int, int, int] | None = None,
):
    stop = threading.Event()
    logs: list[str] = []
    ctx = BotRunContext(
        hwnd=1,
        background=True,
        stop_event=stop,
        log=logs.append,
        rng=random.Random(3),
        policy=AntibanPolicy(),
    )
    ctx.sleep = lambda _seconds: True  # type: ignore[method-assign]
    fake_feed = feed or _FakeFeed(snapshot)
    mouse = _FakeMouse()
    runner = _FishingRunner(
        {"spot_action": "any", "bank_when_full": True},
        ctx,
        mouse=mouse,
        capture=capture if capture is not None else object(),
        transform=_FakeTransform(snapshot.canvas_screen or (0, 0)),
        feed=fake_feed,
    )
    runner._focus_ok = lambda: True  # type: ignore[method-assign]
    runner._inventory_tab_next_at = float("inf")
    if window_rect is not None:
        runner._logical_rect = lambda: window_rect  # type: ignore[method-assign]
    return runner, ctx, mouse, logs, fake_feed


def test_fishing_spot_detection_supports_all_spot_types_and_action_filter() -> None:
    assert "any" in SPOT_ACTIONS and "Small net" in SPOT_ACTIONS
    assert "Harpoon" in SPOT_ACTIONS
    assert is_fishing_spot(_npc(category="fishing", actions=()))
    assert is_fishing_spot(_npc(category="", actions=("Harpoon",)))
    assert is_fishing_spot(_npc(name="Fishing spot", category="", actions=()))
    assert not is_fishing_spot(_npc(name="Cow", category="enemy", actions=("Attack",)))
    snapshot = _snapshot(
        npcs=(
            _npc(1, actions=("Small Net",), screen_hit=(300, 200)),
            _npc(2, actions=("Big net",), screen_hit=(320, 210)),
            _npc(3, actions=("Harpoon",), reachable=False),
            _npc(4, actions=("Lure",), screen_hit=None, hit=None),
        )
    )
    assert {n.index for n, _ in fishing_spot_candidates(snapshot, "any")} == {1, 2}
    # The old short "Net" option and OSRS's real "Small net" action are aliases.
    assert {n.index for n, _ in fishing_spot_candidates(snapshot, "Net")} == {1}
    assert {n.index for n, _ in fishing_spot_candidates(snapshot, "Small net")} == {1}
    assert {n.index for n, _ in fishing_spot_candidates(snapshot, "Big net")} == {2}

    # Fishing spots sit on water tiles: a spot whose own tile is unreachable
    # is still fishable when an adjacent shore tile is reachable.
    class _ShoreReach:
        def tile_reachable(self, x: float, y: float) -> bool | None:
            return (round(x), round(y)) == (11, 1)

    spot = _npc(
        9,
        actions=("Small Net",),
        reachable=False,
        world=(10, 0),
        screen_hit=(300, 200),
    )
    with_shore = replace(snapshot, npcs=(spot,), reach=_ShoreReach())
    assert [n.index for n, _ in fishing_spot_candidates(with_shore, "any")] == [9]
    no_shore = replace(snapshot, npcs=(spot,), reach=None)
    assert fishing_spot_candidates(no_shore, "any") == []


def test_select_fishing_spot_keeps_sticky_and_uses_fallback_origin() -> None:
    near = _npc(1, distance=2, screen_hit=(300, 200))
    far = _npc(2, distance=8, screen_hit=(340, 210))
    snapshot = _snapshot(npcs=(near, far))
    picked = select_fishing_spot(snapshot, "any", current_index=2)
    assert picked is not None and picked[0].index == 2
    picked = select_fishing_spot(snapshot, "any", rng=random.Random(1))
    assert picked is not None and picked[0].index == 1
    # No canvas_screen in the feed: fall back to the cached transform origin.
    no_screen = _npc(5, screen_hit=None, hit=(10, 20))
    snapped = _snapshot(npcs=(no_screen,), canvas_screen=None)
    point = select_fishing_spot(snapped, "any", fallback_origin=(100, 50))
    assert point is not None and point[1] == (110, 70)


def test_is_fishing_active_detects_targeting_and_animation_fallback() -> None:
    spot = _npc(7, category="fishing", actions=("Lure",))
    snapshot = _snapshot(
        npcs=(spot,),
        player=FeedPlayer(
            name="Qwilogo",
            world_x=3250,
            world_y=3220,
            targeting_index=7,
            animation=621,
        ),
    )
    assert is_fishing_active(snapshot) is True
    # Stale targeting after the fishing animation stops (level-up / spot move)
    # must not keep the bot thinking it is still fishing.
    stale = replace(
        snapshot,
        player=FeedPlayer(
            name="Qwilogo",
            world_x=3250,
            world_y=3220,
            targeting_index=7,
            animation=-1,
        ),
    )
    assert is_fishing_active(stale, selected_index=7) is False
    snapshot = _snapshot(
        npcs=(spot,),
        player=FeedPlayer(
            name="Qwilogo",
            world_x=3250,
            world_y=3220,
            targeting_index=None,
            animation=623,
        ),
    )
    assert is_fishing_active(snapshot, selected_index=7) is True
    assert is_fishing_active(snapshot, selected_index=99) is False


def test_click_spot_refreshes_feed_and_sets_awaiting_state() -> None:
    spot = _npc(3, screen_hit=(120, 220))
    snapshot = _snapshot(npcs=(spot,))
    runner, _ctx, mouse, logs, fake_feed = _runner(snapshot)
    assert runner._click_spot(snapshot, spot, (120, 220)) is True
    assert len(mouse.clicks) == 1
    x, y, button = mouse.clicks[0]
    assert button == "left" and abs(x - 120) <= 2 and abs(y - 220) <= 2
    assert runner.tally.actions == 1
    assert runner.selected_index == 3 and runner.awaiting_index == 3
    assert any("fishing cast #1" in line for line in logs)
    # Fresh feed shows the spot became unreachable -> no click.
    gone = _npc(3, screen_hit=(120, 220), reachable=False)
    fake_feed.snapshot = _snapshot(npcs=(gone,))
    assert runner._click_spot(snapshot, spot, (120, 220)) is False
    assert len(mouse.clicks) == 1


def test_deposit_all_then_withdraw_fishing_gear_by_clicking_bank_icon() -> None:
    net = FeedInventoryItem(slot=0, item_id=303, name="Small fishing net")
    fish1 = FeedInventoryItem(slot=1, item_id=317, name="Raw shrimps")
    fish2 = FeedInventoryItem(slot=2, item_id=317, name="Raw shrimps")
    assert is_fishing_tool_item(net) is True
    assert is_fishing_tool_item(fish1) is False
    snapshot = _snapshot(used=3, items=(net, fish1, fish2))
    box = (20, 20, 476, 288)
    rect = (0, 0, 700, 600)
    # Fixed 765x503 inventory slot 0 centre in the canvas frame (slot 0 is at
    # canvas 578,230 and the frame's canvas origin is 0,0 here).
    inv_center = (578, 230)
    cell0 = (box[0] + 66, box[1] + 54)
    frame = _bank_frame(box)
    template = _icon_template()
    _draw_icon(frame, inv_center, template)
    capture = _FakeCapture(frame)
    runner, _ctx, mouse, logs, fake_feed = _runner(
        snapshot, capture=capture, window_rect=rect
    )
    deposit_pt = bank_deposit_point(box)

    def on_click() -> None:
        x, y, _button = mouse.clicks[-1]
        if (
            abs(x - (rect[0] + deposit_pt[0])) <= 2
            and abs(y - (rect[1] + deposit_pt[1])) <= 2
        ):
            _erase_icon(frame, inv_center, color=(58, 66, 75))
            _draw_icon(frame, cell0, template)
            fake_feed.snapshot = _snapshot(used=0, items=())
        elif abs(x - cell0[0]) <= 12 and abs(y - cell0[1]) <= 12:
            _erase_icon(frame, cell0, color=(52, 62, 72))
            fake_feed.snapshot = _snapshot(used=1, items=(net,))

    mouse.on_click = on_click
    assert runner._auto_deposit_inventory() is True
    assert mouse.clicks[0] == (
        rect[0] + deposit_pt[0],
        rect[1] + deposit_pt[1],
        "left",
    )
    # One click deposits everything; the second click withdraws the net from
    # its bank cell (no typing, no bank search button).
    assert len(mouse.clicks) == 2
    assert abs(mouse.clicks[1][0] - cell0[0]) <= 6
    assert abs(mouse.clicks[1][1] - cell0[1]) <= 4
    assert runner.last_used == 1
    assert any("deposited all 3 item(s)" in line for line in logs)
    assert any("fishing gear withdrawn: Small fishing net" in line for line in logs)


def test_deposit_all_restores_stack_supplies_by_clicking_bank_icons() -> None:
    rod = FeedInventoryItem(slot=0, item_id=309, name="Fly fishing rod")
    feathers = FeedInventoryItem(slot=1, item_id=314, name="Feather", quantity=250)
    snapshot = _snapshot(used=2, items=(rod, feathers))
    box = (20, 20, 476, 288)
    rect = (0, 0, 700, 600)
    inv_rod = (578, 230)
    inv_feathers = (620, 230)
    rod_cell = (box[0] + 66, box[1] + 54)
    feather_cell = (box[0] + 66 + 48, box[1] + 54)
    frame = _bank_frame(box)
    rod_template = _icon_template(1)
    feather_template = _icon_template(2)
    _draw_icon(frame, inv_rod, rod_template)
    _draw_icon(frame, inv_feathers, feather_template)
    capture = _FakeCapture(frame)
    runner, _ctx, mouse, logs, fake_feed = _runner(
        snapshot, capture=capture, window_rect=rect
    )
    deposit_pt = bank_deposit_point(box)
    state = {"all": False, "restored": []}

    def on_click() -> None:
        x, y, _button = mouse.clicks[-1]

        def near(point: tuple[int, int], tolerance: int) -> bool:
            return (
                abs(x - (rect[0] + point[0])) <= tolerance
                and abs(y - (rect[1] + point[1])) <= tolerance
            )

        if near(deposit_pt, 2):
            _erase_icon(frame, inv_rod, (58, 66, 75))
            _erase_icon(frame, inv_feathers, (58, 66, 75))
            _draw_icon(frame, rod_cell, rod_template)
            _draw_icon(frame, feather_cell, feather_template)
            fake_feed.snapshot = _snapshot(used=0, items=())
        elif near(bank_quantity_point(box, "all"), 2):
            state["all"] = True
        elif near(bank_quantity_point(box, "1"), 2):
            state["all"] = False
        elif near(rod_cell, 12):
            _erase_icon(frame, rod_cell, (52, 62, 72))
            restored = [rod] + [
                i for i in state["restored"] if i.item_id != rod.item_id
            ]
            state["restored"] = restored
            fake_feed.snapshot = _snapshot(used=len(restored), items=tuple(restored))
        elif near(feather_cell, 12):
            assert state["all"] is True  # stack supplies need All mode
            _erase_icon(frame, feather_cell, (52, 62, 72))
            restored = [
                i for i in state["restored"] if i.item_id != feathers.item_id
            ] + [feathers]
            state["restored"] = restored
            fake_feed.snapshot = _snapshot(used=len(restored), items=tuple(restored))

    mouse.on_click = on_click
    assert runner._auto_deposit_inventory() is True
    assert state["all"] is False  # quantity mode restored to "1"
    assert runner.last_used == 2
    # deposit, All mode, rod cell, feather cell, restore "1"
    assert len(mouse.clicks) == 5
    assert any(
        "fishing gear withdrawn: Fly fishing rod, Feather x250" in line for line in logs
    )


def test_deposit_all_raises_when_gear_withdraw_fails() -> None:
    net = FeedInventoryItem(slot=0, item_id=303, name="Small fishing net")
    fish = FeedInventoryItem(slot=1, item_id=317, name="Raw shrimps")
    snapshot = _snapshot(used=2, items=(net, fish))
    box = (20, 20, 476, 288)
    rect = (0, 0, 700, 600)
    frame = _bank_frame(box)
    _draw_icon(frame, (578, 230), _icon_template())
    capture = _FakeCapture(frame)
    runner, _ctx, mouse, logs, fake_feed = _runner(
        snapshot, capture=capture, window_rect=rect
    )
    deposit_pt = bank_deposit_point(box)
    dx, dy = deposit_pt

    def on_click() -> None:
        x, y, _button = mouse.clicks[-1]
        if abs(x - (rect[0] + dx)) <= 2 and abs(y - (rect[1] + dy)) <= 2:
            fake_feed.snapshot = _snapshot(used=0, items=())

    mouse.on_click = on_click
    runner._withdraw_tools = lambda tools: False  # type: ignore[method-assign]
    with pytest.raises(RuntimeError, match="could not withdraw the fishing gear"):
        runner._auto_deposit_inventory()
    assert any("deposited all 2 item(s)" in line for line in logs)


def test_deposit_skips_when_inventory_icon_cannot_be_recorded() -> None:
    net = FeedInventoryItem(slot=0, item_id=303, name="Small fishing net")
    fish = FeedInventoryItem(slot=1, item_id=317, name="Raw shrimps")
    snapshot = _snapshot(used=2, items=(net, fish))
    box = (20, 20, 476, 288)
    rect = (0, 0, 700, 600)
    frame = _bank_frame(box)  # inventory slot is blank, so no icon template
    capture = _FakeCapture(frame)
    runner, _ctx, mouse, logs, _fake_feed = _runner(
        snapshot, capture=capture, window_rect=rect
    )
    assert runner._auto_deposit_inventory() is False
    assert mouse.clicks == []
    assert any(
        "could not record the bank icon for Small fishing net" in line for line in logs
    )


def test_locate_bank_tool_falls_back_to_scrollbar_sweep() -> None:
    runner, _ctx, _mouse, _logs, _feed = _runner(_snapshot(used=1))
    calls: list[str] = []
    runner._find_bank_tool = lambda _template: None  # type: ignore[method-assign]

    def scroll(template, direction, **_kwargs):
        calls.append(direction)
        return ("found",) if direction == "down" else None

    runner._scroll_bank_to_find = scroll  # type: ignore[method-assign]
    assert runner._locate_bank_tool("t") == ("found",)
    assert calls == ["up", "down"]


def test_scroll_bank_to_find_clicks_scrollbar_until_icon_visible() -> None:
    box = (20, 20, 476, 288)
    rect = (0, 0, 700, 600)
    frame_before = _bank_frame(box)
    frame_after = _bank_frame(box)
    template = _icon_template()
    cell0 = (box[0] + 66, box[1] + 54)
    _draw_icon(frame_after, cell0, template)
    capture = _FakeCapture(frame_before)
    runner, _ctx, mouse, logs, _feed = _runner(
        _snapshot(used=0), capture=capture, window_rect=rect
    )
    clicks: list[tuple[int, int]] = []
    down_arrow = (rect[0] + box[0] + 462, rect[1] + box[1] + box[3] - 51)

    def on_click() -> None:
        x, y, _button = mouse.clicks[-1]
        clicks.append((x, y))
        if abs(x - down_arrow[0]) <= 3 and abs(y - down_arrow[1]) <= 3:
            capture.frame = frame_after

    mouse.on_click = on_click
    found = runner._scroll_bank_to_find(template, "down")
    assert found is not None
    _rect, _box, _frame, center = found
    assert center == cell0
    assert len(clicks) == 1
    assert not any("type" in line or "search" in line.lower() for line in logs)


def test_deposit_inventory_aborts_without_item_details_to_protect_tools() -> None:
    snapshot = _snapshot(used=28)
    runner, _ctx, mouse, logs, _feed = _runner(snapshot)
    box = (17, 53, 476, 288)
    runner._bank_box = lambda: ((10, 20, 804, 684), box)  # type: ignore[method-assign]
    assert runner._auto_deposit_inventory() is False
    assert mouse.clicks == []
    assert any("no inventory item details" in line for line in logs)


def test_bank_trip_walks_bank_and_home_and_restores_pending_home() -> None:
    snapshot = _snapshot(used=28)
    runner, _ctx, _mouse, logs, fake_feed = _runner(snapshot)
    goals: list[tuple[tuple[float, float], float]] = []

    def fake_walk(goal, _snapshot, *, tolerance=2.5, timeout=180.0):
        goals.append((tuple(goal), tolerance))
        return True

    runner._walk = fake_walk  # type: ignore[method-assign]
    runner._auto_open_bank = lambda: True  # type: ignore[method-assign]
    runner._auto_deposit_inventory = lambda: True  # type: ignore[method-assign]
    runner._auto_close_bank = lambda: True  # type: ignore[method-assign]
    bank = AutoBank("testbank", "Testbank", (10.0, 20.0), tolerance=2.0)
    runner._walk_home = lambda home, snap: (  # type: ignore[method-assign]
        runner._walk(home, snap, tolerance=2.5, timeout=210.0)
    )
    assert runner._run_bank_trip(bank, (3250.0, 3220.0)) is True
    assert goals == [((10.0, 20.0), 2.0), ((3250.0, 3220.0), 2.5)]
    assert runner.bank_return_home is None
    assert any("resuming fishing" in line for line in logs)

    # If the return walk fails, the deposited trip remembers home and a later
    # non-full snapshot resumes only the walk home (no second bank trip).
    calls: list[tuple[tuple[float, float], float]] = []

    def fail_home_then_succeed(goal, _snapshot, *, tolerance=2.5, timeout=180.0):
        calls.append((tuple(goal), tolerance))
        return len(calls) != 2

    runner._walk = fail_home_then_succeed  # type: ignore[method-assign]
    runner._walk_home = lambda home, snap: runner._walk(  # type: ignore[method-assign]
        home, snap, tolerance=2.5, timeout=210.0
    )
    assert runner._run_bank_trip(bank, (3250.0, 3220.0)) is False
    assert runner.bank_return_home == (3250.0, 3220.0)
    fake_feed.snapshot = _snapshot(used=0)
    assert runner._try_bank(fake_feed.snapshot) is True
    assert runner.bank_return_home is None
    assert calls[-1][0] == (3250.0, 3220.0)


def test_try_bank_selects_nearest_bank_and_waits_when_inventory_not_full() -> None:
    snapshot = _snapshot(used=10)
    runner, _ctx, _mouse, _logs, _feed = _runner(snapshot)
    assert runner._try_bank(snapshot) is False
    full = _snapshot(
        used=28, player=FeedPlayer(name="Qwilogo", world_x=3092, world_y=3242)
    )
    runner.feed.snapshot = full  # type: ignore[attr-defined]
    bank_calls: list[AutoBank] = []
    runner._run_bank_trip = lambda bank, home: (  # type: ignore[method-assign]
        bank_calls.append(bank) or True
    )
    assert runner._try_bank(full) is True
    assert bank_calls and bank_calls[0].key in {
        "draynor",
        "falador_west",
        "falador_east",
    }


def test_fishing_runner_main_loop_casts_then_stops() -> None:
    spot = _npc(4, screen_hit=(200, 220))
    snapshot = _snapshot(npcs=(spot,))
    runner, ctx, mouse, logs, _feed = _runner(snapshot)
    mouse.on_click = ctx.stop_event.set
    tally = runner.run()
    assert tally.actions == 1
    assert len(mouse.clicks) == 1
    assert any("fishing cast #1" in line for line in logs)
    assert any("fishing stopped:" in line for line in logs)


def test_fishing_long_break_branch_calls_long_break_and_resumes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import opencvbot.bots.fishing as fishing_module

    class DueOnce:
        def __init__(self, *args, **kwargs) -> None:
            self.fired = False
            self.after_range = (30.0, 60.0)
            self.for_range = (5.0, 15.0)

        def due(self, now=None) -> bool:
            return not self.fired

        def take(self, now=None) -> float:
            self.fired = True
            return 10 * 60.0

    monkeypatch.setattr(fishing_module, "LongBreakScheduler", DueOnce)
    spot = _npc(4, screen_hit=(200, 220))
    snapshot = _snapshot(npcs=(spot,))
    runner, ctx, mouse, logs, _feed = _runner(snapshot)
    calls: list[tuple[float, object]] = []

    def fake_long_break(seconds: float, *, feed=None) -> bool:
        calls.append((seconds, feed))
        return True

    ctx.long_break = fake_long_break  # type: ignore[method-assign]
    mouse.on_click = ctx.stop_event.set
    tally = runner.run()
    assert calls and calls[0][0] == 600.0
    assert any(
        "taking a scheduled break for 10.0 min" in line
        and "configured 5-15 min" in line
        for line in logs
    )
    assert any("break finished - resuming" in line for line in logs)
    assert tally.items.get("breaks") == 1
    assert tally.actions == 1


def test_fishing_warns_when_target_lens_feed_is_inactive() -> None:
    class _NoFeed:
        def read(self):
            return None

    runner, ctx, _mouse, logs, _feed = _runner(_snapshot(npcs=()))
    runner.feed = _NoFeed()
    ctx.sleep = lambda _seconds: ctx.stop_event.set() or True  # type: ignore[method-assign]
    runner.run()
    assert any("WARNING: Target Lens plugin is not active" in line for line in logs)


def test_fishing_startup_camera_sets_mid_angle_pitch_like_combat() -> None:
    from opencvbot.camera import CAMERA_PITCH_UNITS_PER_DRAG_PX

    class PitchFeed:
        def __init__(self, pitch: int = 2104) -> None:
            self.pitch = pitch

        def read(self) -> FeedSnapshot:
            return _snapshot(camera_pitch=self.pitch)

    class TiltMouse:
        def __init__(self, feed: PitchFeed) -> None:
            self.feed = feed
            self.tilts: list[tuple[int, float]] = []
            self.drags: list[tuple[int, int, int, int]] = []

        def tilt_camera(self, direction: int, pixels: float) -> bool:
            self.tilts.append((direction, pixels))
            self.feed.pitch = max(
                160,
                min(
                    4160,
                    round(
                        self.feed.pitch
                        + direction * pixels * CAMERA_PITCH_UNITS_PER_DRAG_PX
                    ),
                ),
            )
            return True

        def middle_drag(self, x: int, y: int, dx: int, dy: int) -> bool:
            self.drags.append((x, y, dx, dy))
            return True

    pitch_feed = PitchFeed(1500)
    runner, ctx, _mouse, logs, _fake_feed = _runner(_snapshot(camera_pitch=1500))
    mouse = TiltMouse(pitch_feed)
    runner.mouse = mouse
    runner.feed = pitch_feed
    runner._logical_rect = lambda: (100, 200, 500, 300)  # type: ignore[method-assign]
    assert runner._rotate_camera_at_start() is True
    assert mouse.tilts and mouse.tilts[0][0] == 1  # raise pitch toward 45 deg
    assert any("startup" in line and "45 deg" in line for line in logs)
    assert runner._startup_camera_done is True
    # The pitch now sits at the randomised ~45 deg target (2048 +/- 3 deg).
    assert 1912 <= pitch_feed.pitch <= 2184
    calls = len(mouse.tilts)
    assert runner._rotate_camera_at_start() is False
    assert len(mouse.tilts) == calls

    # Background mode posts tilts through BackgroundMouse.tilt_camera.
    assert runner._send_camera_tilt(120.0) is True
    assert runner._send_camera_tilt(-90.0) is True
    assert mouse.tilts[-2:] == [(1, 120.0), (-1, 90.0)]
    assert runner._send_camera_tilt(0.0) is False

    # Cursor mode does real middle-button drags inside the logical viewport.
    ctx.background = False
    runner._focus_ok = lambda: True  # type: ignore[method-assign]
    assert runner._send_camera_tilt(120.0) is True
    assert runner._send_camera_tilt(-90.0) is True
    assert len(mouse.drags) == 2
    x, y, dx, dy = mouse.drags[0]
    assert 330 <= x <= 380 and 254 <= y <= 281 and dx == 0 and dy == 120
    _x, y2, _dx2, dy2 = mouse.drags[1]
    assert 419 <= y2 <= 443 and dy2 == -90

    # Disabled option never tilts.
    runner.ctx.background = True
    runner.rotate_camera_start = False
    runner._startup_camera_done = True
    before = len(mouse.tilts)
    assert runner._rotate_camera_at_start() is False
    assert len(mouse.tilts) == before


def test_fishing_failed_casts_vary_click_point_and_skip_spot() -> None:
    spot1 = _npc(
        1,
        actions=("Small Net",),
        screen_hit=(300, 200),
        hull=(270, 170, 60, 50),
        distance=2,
    )
    spot2 = _npc(
        2,
        actions=("Small Net",),
        screen_hit=(360, 210),
        hull=(330, 180, 60, 50),
        distance=4,
    )
    snapshot = _snapshot(npcs=(spot1, spot2))
    points = fishing_spot_click_points(snapshot, spot1)
    assert points[0] == (300, 200)
    assert len(points) >= 3
    for x, y in points[1:]:
        assert 270 <= x <= 330 and 170 <= y <= 220
    assert len(set(points)) == len(points)

    runner, _ctx, mouse, _logs, _feed = _runner(snapshot)
    assert runner._click_spot(snapshot, spot1, points[0]) is True
    x0, y0, _ = mouse.clicks[-1]
    assert abs(x0 - 300) <= 2 and abs(y0 - 200) <= 2
    # After one missed cast, the retry clicks another point inside the hull.
    runner.spot_failures[1] = 1
    assert runner._click_spot(snapshot, spot1, points[0]) is True
    x1, y1, _ = mouse.clicks[-1]
    assert abs(x1 - points[1][0]) <= 2 and abs(y1 - points[1][1]) <= 2
    assert (abs(x1 - x0) > 1) or (abs(y1 - y0) > 1)

    # Two failed casts temporarily ignore the spot and select the other one.
    runner.spot_failures[1] = 2
    runner.spot_fail_tiles[1] = (3250, 3230)
    runner.spot_skip_until[1] = time.monotonic() + 30.0
    ignored = runner._ignored_spot_indices(snapshot)
    assert ignored == {1}
    picked = select_fishing_spot(snapshot, "any", ignore_indices=ignored)
    assert picked is not None and picked[0].index == 2
    assert {n.index for n, _ in fishing_spot_candidates(snapshot, "any")} == {1, 2}
    assert {
        n.index for n, _ in fishing_spot_candidates(snapshot, "any", ignore_indices={1})
    } == {2}

    # A relocated spot gets a fresh try; an expired cooldown clears the skip.
    moved = _npc(
        1,
        actions=("Small Net",),
        screen_hit=(305, 205),
        hull=(275, 175, 60, 50),
        world=(3252, 3230),
    )
    moved_snapshot = _snapshot(npcs=(moved, spot2))
    assert runner._ignored_spot_indices(moved_snapshot) == set()
    assert 1 not in runner.spot_failures and 1 not in runner.spot_skip_until

    runner.spot_failures[1] = 2
    runner.spot_fail_tiles[1] = (3250, 3230)
    runner.spot_skip_until[1] = time.monotonic() - 1.0
    assert runner._ignored_spot_indices(snapshot) == set()
    assert 1 not in runner.spot_failures and 1 not in runner.spot_skip_until
