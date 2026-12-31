"""Tests for the woodcutting bot: axe protection, banking and startup camera."""

from __future__ import annotations

import random
import threading
import time

import numpy as np

from opencvbot.antiban import AntibanPolicy
from opencvbot.banking import AutoBank, bank_deposit_point
from opencvbot.bots import get_spec
from opencvbot.bots.base import BotRunContext
from opencvbot.bots.woodcutting import (
    _tree_labels,
    _WoodcuttingRunner,
    feed_tree_candidates,
    is_woodcutting_tool_item,
)
from opencvbot.plugin_feed import (
    FeedInventory,
    FeedInventoryItem,
    FeedPlayer,
    FeedSnapshot,
)


def _snapshot(
    *,
    used: int = 0,
    items: tuple[FeedInventoryItem, ...] = (),
    canvas_screen: tuple[int, int] | None = (0, 0),
    camera_pitch: int | None = None,
) -> FeedSnapshot:
    return FeedSnapshot(
        timestamp=time.time(),
        game_state="LOGGED_IN",
        canvas_w=765,
        canvas_h=503,
        canvas_screen=canvas_screen,
        player=FeedPlayer(name="Qwilogo", world_x=3092, world_y=3242, plane=0),
        camera_pitch=camera_pitch,
        inventory=FeedInventory(used=used, slots=28, items=items),
    )


class _FakeFeed:
    def __init__(self, snapshot: FeedSnapshot) -> None:
        self.snapshot = snapshot

    def read(self) -> FeedSnapshot:
        return self.snapshot


class _FakeMouse:
    def __init__(self) -> None:
        self.clicks: list[tuple[int, int, str]] = []
        self.on_click = None

    def click(self, x: int, y: int, *, button: str = "left", **_kwargs) -> bool:
        self.clicks.append((int(x), int(y), button))
        if self.on_click is not None:
            self.on_click()
        return True

    def drift(self, **_kwargs) -> bool:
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


class _FakeVerifier:
    pass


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
    capture=None,
    window_rect=None,
    tree_word: str = "any",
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
    feed = _FakeFeed(snapshot)
    mouse = _FakeMouse()
    runner = _WoodcuttingRunner(
        {
            "tree_word": tree_word,
            "search_radius": "30",
            "bank_when_full": True,
            "rotate_camera_start": True,
        },
        ctx,
        mouse=mouse,
        capture=capture if capture is not None else object(),
        transform=_FakeTransform(snapshot.canvas_screen or (0, 0)),
        feed=feed,
        verifier=_FakeVerifier(),  # type: ignore[arg-type]
        labels=("oak",),
        require_foreground=False,
    )
    runner._focus_ok = lambda: True  # type: ignore[method-assign]
    runner._inventory_tab_next_at = float("inf")
    if window_rect is not None:
        runner._logical_rect = lambda: window_rect  # type: ignore[method-assign]
    return runner, ctx, mouse, logs, feed


def test_woodcutting_tool_detection_axes_only() -> None:
    def item(item_id: int, name: str) -> FeedInventoryItem:
        return FeedInventoryItem(slot=0, item_id=item_id, name=name)

    assert is_woodcutting_tool_item(item(1351, "Bronze axe")) is True
    assert is_woodcutting_tool_item(item(1359, "Rune axe")) is True
    assert is_woodcutting_tool_item(item(6739, "Dragon axe")) is True
    assert is_woodcutting_tool_item(item(0, "Dragon axe (or)")) is True
    assert is_woodcutting_tool_item(item(0, "Crystal axe")) is True
    assert is_woodcutting_tool_item(item(0, "3rd age axe")) is True
    assert is_woodcutting_tool_item(item(0, "Pickaxe")) is False
    assert is_woodcutting_tool_item(item(0, "Battleaxe")) is False
    assert is_woodcutting_tool_item(item(1511, "Logs")) is False
    assert is_woodcutting_tool_item(item(317, "Raw shrimps")) is False


def test_woodcutting_spec_matches_fishing_style_options() -> None:
    spec = get_spec("woodcutting")
    keys = {field.key for field in spec.options}
    assert keys == {
        "tree_word",
        "search_radius",
        "bank_when_full",
        "rotate_camera_start",
    }
    assert "bank_macro" not in keys and "chop_seconds" not in keys
    radius = next(field for field in spec.options if field.key == "search_radius")
    assert radius.default == "30"
    bank = next(field for field in spec.options if field.key == "bank_when_full")
    camera = next(field for field in spec.options if field.key == "rotate_camera_start")
    assert bank.default is True and camera.default is True
    details = " ".join(spec.antiban_details)
    assert "camera pitch" in details and "bank icon" in details


def test_feed_tree_candidates_radius_and_no_name_filter() -> None:
    from opencvbot.plugin_feed import FeedObject, FeedPlayer

    def tree(name: str, world: tuple[int, int], hit: tuple[int, int]) -> FeedObject:
        return FeedObject(
            1276,
            name,
            "game",
            world[0],
            world[1],
            0,
            5,
            actions=("Chop down",),
            category="tree",
            reachable=True,
            hit=hit,
        )

    snapshot = FeedSnapshot(
        timestamp=time.time(),
        game_state="LOGGED_IN",
        canvas_w=765,
        canvas_h=503,
        canvas_screen=(0, 0),
        player=FeedPlayer(name="Qwilogo", world_x=0, world_y=0, plane=0),
        objects=(
            tree("Oak", (10, 0), (50, 100)),
            tree("Willow", (30, 0), (80, 120)),
            tree("Oak", (60, 0), (120, 100)),
        ),
    )
    rng = random.Random(1)
    near = feed_tree_candidates(
        snapshot,
        0,
        0,
        765,
        503,
        (),
        ("tree",),
        rng,
        filter_names=False,
        center=(0.0, 0.0),
        radius=30.0,
    )
    assert sorted(c.x for c in near) == [50, 80]
    unlimited = feed_tree_candidates(
        snapshot,
        0,
        0,
        765,
        503,
        (),
        ("tree",),
        rng,
        filter_names=False,
        center=(0.0, 0.0),
        radius=0.0,
    )
    assert len(unlimited) == 3
    # With the old name prefilter, Oak/Willow are rejected for the generic
    # 'tree' tooltip word before hover verification can run.
    named = feed_tree_candidates(
        snapshot, 0, 0, 765, 503, (), ("tree",), rng, filter_names=True
    )
    assert named == []


def test_woodcutting_deposit_all_then_withdraw_axe_by_clicking_bank_icon() -> None:
    axe = FeedInventoryItem(slot=0, item_id=1351, name="Bronze axe")
    logs = FeedInventoryItem(slot=1, item_id=1511, name="Logs", quantity=27)
    snapshot = _snapshot(used=2, items=(axe, logs))
    box = (20, 20, 476, 288)
    rect = (0, 0, 700, 600)
    inv_center = (578, 230)
    cell0 = (box[0] + 66, box[1] + 54)
    frame = _bank_frame(box)
    template = _icon_template()
    _draw_icon(frame, inv_center, template)
    capture = _FakeCapture(frame)
    runner, _ctx, mouse, logs_out, feed = _runner(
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
            feed.snapshot = _snapshot(used=0, items=())
        elif abs(x - cell0[0]) <= 12 and abs(y - cell0[1]) <= 12:
            _erase_icon(frame, cell0, color=(52, 62, 72))
            feed.snapshot = _snapshot(used=1, items=(axe,))

    mouse.on_click = on_click
    assert runner._auto_deposit_inventory() is True
    assert mouse.clicks[0] == (
        rect[0] + deposit_pt[0],
        rect[1] + deposit_pt[1],
        "left",
    )
    assert len(mouse.clicks) == 2  # deposit all + one click on the axe icon
    assert runner.last_used == 1
    assert any("deposited all 2 item(s)" in line for line in logs_out)
    assert any("axe withdrawn: Bronze axe" in line for line in logs_out)


def test_woodcutting_banks_when_inventory_full_and_respects_toggle() -> None:
    full = _snapshot(used=28, items=())
    runner, _ctx, _mouse, _logs, _feed = _runner(full)
    runner.home = (3092.0, 3242.0, 0)
    bank_calls: list[tuple[AutoBank, tuple[float, float]]] = []
    runner._run_bank_trip = lambda bank, home: (  # type: ignore[method-assign]
        bank_calls.append((bank, home)) or True
    )
    assert runner._try_bank(full) is True
    assert bank_calls and bank_calls[0][0].key in {
        "draynor",
        "falador_west",
        "falador_east",
    }
    assert bank_calls[0][1] == (3092.0, 3242.0)
    # Disabled banking never starts a trip even when full.
    runner.bank_when_full = False
    bank_calls.clear()
    assert runner._try_bank(full) is False
    assert not bank_calls
    # Not full -> no banking.
    runner.bank_when_full = True
    assert runner._try_bank(_snapshot(used=10, items=())) is False


def test_woodcutting_clicks_target_lens_tree_directly_without_tooltip() -> None:
    from opencvbot.plugin_feed import FeedObject

    tree = FeedObject(
        obj_id=1276,
        name="Tree",
        kind="game",
        world_x=3095,
        world_y=3244,
        plane=0,
        distance=3,
        category="tree",
        actions=("Chop down",),
        hit=(200, 150),
        reachable=True,
    )
    snapshot = FeedSnapshot(
        timestamp=time.time(),
        game_state="LOGGED_IN",
        canvas_w=765,
        canvas_h=503,
        canvas_screen=(0, 0),
        player=FeedPlayer(name="Qwilogo", world_x=3092, world_y=3242, plane=0),
        inventory=FeedInventory(used=2, slots=28, items=()),
        objects=(tree,),
    )
    runner, ctx, mouse, logs, _feed = _runner(
        snapshot,
        capture=_FakeCapture(np.zeros((503, 765, 3), dtype=np.uint8)),
        window_rect=(0, 0, 765, 503),
    )
    runner.rotate_camera_start = False
    runner._startup_camera_done = True
    runner.policy = AntibanPolicy(long_pause_chance=1.0, long_pause=(2.5, 2.5))
    mouse.on_click = ctx.stop_event.set
    runner.run()
    # Target Lens path clicks the exported hit point directly; the fake
    # verifier has no template methods, proving tooltips are not consulted.
    assert len(mouse.clicks) == 1
    x, y, button = mouse.clicks[0]
    assert button == "left"
    assert abs(x - 200) <= 2 and abs(y - 150) <= 2
    assert runner.tally.actions == 1
    assert runner.selected_tree == (1276, 3095, 3244, 0)
    assert any("via Target Lens" in line for line in logs)
    assert any(
        "human pause: waiting 2.5s before the next chop" in line for line in logs
    )


def test_woodcutting_tree_word_filters_target_lens_tree_objects() -> None:
    from opencvbot.plugin_feed import FeedObject

    def tree(obj_id: int, name: str, world: tuple[int, int], hit: tuple[int, int]):
        return FeedObject(
            obj_id=obj_id,
            name=name,
            kind="game",
            world_x=world[0],
            world_y=world[1],
            plane=0,
            distance=3,
            category="tree",
            actions=("Chop down",),
            hit=hit,
            reachable=True,
        )

    snapshot = FeedSnapshot(
        timestamp=time.time(),
        game_state="LOGGED_IN",
        canvas_w=765,
        canvas_h=503,
        canvas_screen=(0, 0),
        player=FeedPlayer(name="Qwilogo", world_x=3092, world_y=3242, plane=0),
        inventory=FeedInventory(used=2, slots=28, items=()),
        objects=(
            tree(1276, "Tree", (3094, 3243), (300, 200)),
            tree(10820, "Oak tree", (3093, 3242), (100, 100)),
            tree(10819, "Willow tree", (3091, 3242), (110, 110)),
            tree(10832, "Maple tree", (3090, 3242), (120, 120)),
            tree(10821, "Yew tree", (3089, 3242), (130, 130)),
            tree(10834, "Magic tree", (3088, 3242), (140, 140)),
            tree(10833, "Redwood tree", (3092, 3243), (150, 150)),
            tree(9036, "Teak tree", (3092, 3241), (160, 160)),
            tree(9037, "Mahogany tree", (3092, 3240), (170, 170)),
            tree(3037, "Arctic pine tree", (3092, 3239), (180, 180)),
            tree(31547, "Blisterwood tree", (3092, 3238), (190, 190)),
            tree(12995, "Jungle tree", (3092, 3237), (210, 210)),
        ),
    )
    anchor = (3092.0, 3242.0)
    all_names = sorted(obj.name for obj in snapshot.objects)
    expectations = {
        "tree": ["Tree"],
        "oak": ["Oak tree"],
        "willow": ["Willow tree"],
        "maple": ["Maple tree"],
        "yew": ["Yew tree"],
        "magic": ["Magic tree"],
        "redwood": ["Redwood tree"],
        "teak": ["Teak tree"],
        "mahogany": ["Mahogany tree"],
        "arctic pine": ["Arctic pine tree"],
        "blisterwood": ["Blisterwood tree"],
        "jungle": ["Jungle tree"],
        "any": all_names,
        "all": all_names,
    }
    for word, expected in expectations.items():
        runner, _ctx, _mouse, _logs, _feed = _runner(
            snapshot,
            capture=_FakeCapture(np.zeros((503, 765, 3), dtype=np.uint8)),
            window_rect=(0, 0, 765, 503),
            tree_word=word,
        )
        trees = runner._feed_trees(snapshot, 0, 0, 765, 503, (), anchor)
        assert sorted(t.obj.name for t in trees) == expected
    # End-to-end: with 'tree' selected the click targets the plain Tree's hit
    # point, not the Oak tree's.
    runner, ctx, mouse, _logs, _feed = _runner(
        snapshot,
        capture=_FakeCapture(np.zeros((503, 765, 3), dtype=np.uint8)),
        window_rect=(0, 0, 765, 503),
        tree_word="tree",
    )
    runner.rotate_camera_start = False
    runner._startup_camera_done = True
    mouse.on_click = ctx.stop_event.set
    runner.run()
    assert len(mouse.clicks) == 1
    x, y, button = mouse.clicks[0]
    assert button == "left"
    assert abs(x - 300) <= 2 and abs(y - 200) <= 2
    # A specific species without its own hover template (willow) still runs
    # through the Target Lens path and clicks only that species.
    runner, ctx, mouse, _logs, _feed = _runner(
        snapshot,
        capture=_FakeCapture(np.zeros((503, 765, 3), dtype=np.uint8)),
        window_rect=(0, 0, 765, 503),
        tree_word="willow",
    )
    runner.rotate_camera_start = False
    runner._startup_camera_done = True
    mouse.on_click = ctx.stop_event.set
    runner.run()
    assert len(mouse.clicks) == 1
    x, y, button = mouse.clicks[0]
    assert button == "left"
    assert abs(x - 110) <= 2 and abs(y - 110) <= 2


def test_any_tree_word_uses_generic_chop_template_for_all_species() -> None:
    from opencvbot.hover import DEFAULT_HOVER_DIR, HoverVerifier

    verifier = HoverVerifier(DEFAULT_HOVER_DIR)
    assert "chop" in _tree_labels(verifier, "any")
    assert "chop" in _tree_labels(verifier, "all")
    assert _tree_labels(verifier, "oak") == ["oak"]
    assert _tree_labels(verifier, "tree") == ["tree"]
    # Species without a dedicated tooltip template use the generic "Chop
    # down" prefix on the screen-CV fallback instead of aborting the run.
    for word in ("willow", "maple", "yew", "magic", "redwood", "arctic pine"):
        assert _tree_labels(verifier, word) == ["chop"]


def test_woodcutting_falls_back_to_hull_points_and_skips_unresponsive_tree() -> None:
    from opencvbot.bots import woodcutting as woodcutting_module
    from opencvbot.plugin_feed import FeedObject

    tree = FeedObject(
        obj_id=1276,
        name="Tree",
        kind="game",
        world_x=3095,
        world_y=3244,
        plane=0,
        distance=3,
        category="tree",
        actions=("Chop down",),
        hit=(200, 150),
        hull=(180, 120, 50, 60),
        reachable=True,
    )
    snapshot = FeedSnapshot(
        timestamp=time.time(),
        game_state="LOGGED_IN",
        canvas_w=765,
        canvas_h=503,
        canvas_screen=(0, 0),
        player=FeedPlayer(name="Qwilogo", world_x=3092, world_y=3242, plane=0),
        inventory=FeedInventory(used=2, slots=28, items=()),
        objects=(tree,),
    )
    points = woodcutting_module._tree_click_points(snapshot, tree, 0, 0, 765, 503, ())
    assert points[0] == (200, 150)
    assert len(points) >= 3
    assert any(abs(px - 200) > 2 or abs(py - 150) > 2 for px, py in points[1:])

    runner, _ctx, mouse, logs, _feed = _runner(
        snapshot,
        capture=_FakeCapture(np.zeros((503, 765, 3), dtype=np.uint8)),
        window_rect=(0, 0, 765, 503),
    )
    runner.rotate_camera_start = False
    runner._startup_camera_done = True
    key = woodcutting_module._tree_key(tree)
    anchor = (3092.0, 3242.0)
    # First miss rotates to the next hull point instead of re-clicking the hit.
    runner.tree_failures[key] = 1
    assert runner._click_feed_tree(key, 0, 0, 765, 503, (), anchor) is True
    assert len(mouse.clicks) == 1
    assert any("click point 2/" in line for line in logs)
    # Second miss skips the unresponsive tree temporarily.
    runner.selected_tree = key
    assert runner._record_tree_click_failure(key) is True
    assert key in runner.tree_skip_until
    assert runner.selected_tree is None
    assert runner._feed_trees(snapshot, 0, 0, 765, 503, (), anchor) == []
    # Once the cooldown expires the tree is considered again.
    runner.tree_skip_until[key] = time.monotonic() - 1.0
    trees = runner._feed_trees(snapshot, 0, 0, 765, 503, (), anchor)
    assert [t.key for t in trees] == [key]


def test_woodcutting_treks_back_to_start_spot_when_far_from_home() -> None:
    from opencvbot.banking import AUTO_BANKS

    runner, _ctx, _mouse, logs, _feed = _runner(_snapshot(used=1))
    runner.home = (3085.0, 3268.0, 0)
    walked: list[tuple[float, float]] = []
    runner._walk = lambda goal, _snap, **_kw: walked.append(goal) or True  # type: ignore[method-assign]
    assert runner._return_to_home(_snapshot(used=1), reason="no usable tree") is True
    assert walked == [(3085.0, 3268.0)]
    assert any("walking back to the chopping spot" in line for line in logs)
    assert any("back at the chopping spot" in line for line in logs)
    # Failed walk sets a retry cooldown so it does not loop immediately.
    runner.home_retry_at = 0.0
    failed: list[int] = []
    runner._walk = lambda *_a, **_k: failed.append(1) or False  # type: ignore[method-assign]
    assert runner._return_to_home(_snapshot(used=1), reason="no usable tree") is False
    assert runner.home_retry_at > time.monotonic()
    assert runner._return_to_home(_snapshot(used=1), reason="no usable tree") is False
    assert len(failed) == 1

    # After a failed Draynor booth the bank retry keeps the same bank instead
    # of selecting a far-away fallback bank.
    full = _snapshot(used=28, items=())
    runner, _ctx, _mouse, _logs, _feed = _runner(full)
    runner.home = (3092.0, 3242.0, 0)
    falador = next(bank for bank in AUTO_BANKS if bank.key == "falador_east")
    runner._retry_bank = falador
    bank_calls: list[tuple[object, tuple[float, float]]] = []
    runner._run_bank_trip = lambda bank, home: (  # type: ignore[method-assign]
        bank_calls.append((bank, home)) or True
    )
    assert runner._try_bank(full) is True
    assert bank_calls and bank_calls[0][0] is falador


def test_skilling_selects_inventory_tab_with_mouse_not_keybinds(monkeypatch) -> None:
    from opencvbot import input as wininput
    from opencvbot.layout import inventory_tab_center

    def forbidden(*_a: object, **_k: object) -> None:
        raise AssertionError("inventory tab must be selected with a mouse click")

    monkeypatch.setattr(wininput, "press_key", forbidden)
    monkeypatch.setattr(wininput, "key_down", forbidden)
    snapshot = _snapshot(used=1, canvas_screen=(100, 200))
    runner, _ctx, mouse, logs, _feed = _runner(
        snapshot,
        capture=_FakeCapture(np.zeros((503, 765, 3), dtype=np.uint8)),
        window_rect=(0, 0, 765, 503),
    )
    runner._inventory_tab_next_at = 0.0
    assert runner._maybe_select_inventory_tab(snapshot) is True
    assert len(mouse.clicks) == 1
    x, y, button = mouse.clicks[0]
    tx, ty = inventory_tab_center(765, 503, layout="fixed")
    assert button == "left"
    assert abs(x - (100 + tx)) <= 2 and abs(y - (200 + ty)) <= 2
    assert any("clicked inventory tab" in line for line in logs)
    # Not clicked again immediately; it refreshes only after the cooldown.
    assert runner._maybe_select_inventory_tab(snapshot) is False
    assert len(mouse.clicks) == 1


def test_woodcutting_warns_when_target_lens_feed_is_inactive() -> None:
    class _NoFeed:
        def read(self):
            return None

    frame = np.zeros((600, 700, 3), dtype=np.uint8)
    runner, ctx, _mouse, logs, _feed = _runner(
        _snapshot(used=1),
        capture=_FakeCapture(frame),
        window_rect=(0, 0, 700, 600),
    )
    runner.feed = _NoFeed()
    ctx.sleep = lambda _seconds: ctx.stop_event.set() or True  # type: ignore[method-assign]
    runner.run()
    assert any("WARNING: Target Lens plugin is not active" in line for line in logs)


def test_woodcutting_startup_camera_sets_mid_angle_pitch() -> None:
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

    pitch_feed = PitchFeed(1500)
    runner, _ctx, _mouse, logs, _feed = _runner(_snapshot(camera_pitch=1500))
    mouse = TiltMouse(pitch_feed)
    runner.mouse = mouse
    runner.feed = pitch_feed
    assert runner._rotate_camera_at_start() is True
    assert mouse.tilts and mouse.tilts[0][0] == 1
    assert 1912 <= pitch_feed.pitch <= 2184
    assert any("startup" in line and "45 deg" in line for line in logs)
    assert runner._startup_camera_done is True
    # A top-down/high camera is lowered back to the ~45 deg player view.
    high_feed = PitchFeed(3900)
    high_mouse = TiltMouse(high_feed)
    runner.mouse = high_mouse
    runner.feed = high_feed
    runner._startup_camera_done = False
    assert runner._rotate_camera_at_start() is True
    assert high_mouse.tilts and high_mouse.tilts[0][0] == -1
    assert 1912 <= high_feed.pitch <= 2184
