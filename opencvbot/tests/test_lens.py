"""Tests for vision detection of Target Lens boxes and the new anti-ban pieces."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from opencvbot.antiban import (
    LongBreakScheduler,
)
from opencvbot.lens import detect_enemy_boxes
from opencvbot.playersense import (
    TRAIT_RANGES,
    load_player_sense,
    reroll_player_sense,
    save_player_sense,
)


def _draw_box(
    frame: np.ndarray,
    x: int,
    y: int,
    w: int,
    h: int,
    color: tuple[int, int, int],
    *,
    cross: bool = True,
    thickness: int = 1,
) -> None:
    cv2.rectangle(frame, (x, y), (x + w, y + h), color, thickness)
    if cross:
        cx, cy = x + w // 2, y + h // 2
        cv2.line(frame, (cx - 4, cy), (cx + 4, cy), color, max(1, thickness))
        cv2.line(frame, (cx, cy - 4), (cx, cy + 4), color, max(1, thickness))


def test_detect_enemy_boxes_cyan_orange_with_cross() -> None:
    frame = np.full((420, 720, 3), 45, dtype=np.uint8)
    cyan = (255, 235, 0)  # BGR for RGB(0,235,255)
    orange = (60, 120, 255)  # BGR for RGB(255,120,60)
    green = (90, 235, 110)  # tree box - ignored by enemy detector
    yellow = (70, 220, 255)  # drops - ignored
    _draw_box(frame, 80, 70, 70, 60, cyan, thickness=1)
    _draw_box(frame, 300, 200, 60, 80, orange, thickness=2)
    _draw_box(frame, 480, 80, 60, 60, green, thickness=1)
    _draw_box(frame, 480, 240, 50, 50, yellow, thickness=1)
    boxes = detect_enemy_boxes(frame)
    colors = {box.color for box in boxes}
    assert len(boxes) == 2
    assert colors == {"cyan", "orange"}
    cyan_box = next(box for box in boxes if box.color == "cyan")
    orange_box = next(box for box in boxes if box.color == "orange")
    assert abs(cyan_box.center_x - 115) <= 2 and abs(cyan_box.center_y - 100) <= 2
    assert abs(orange_box.center_x - 330) <= 2 and abs(orange_box.center_y - 240) <= 2
    # All boxes inside an excluded zone disappear.
    excluded = detect_enemy_boxes(frame, exclude=[(60, 50, 200, 160)])
    assert [box.color for box in excluded] == ["orange"]


def test_detect_enemy_boxes_requires_crosshair_and_hollow_rectangle() -> None:
    frame = np.full((300, 500, 3), 40, dtype=np.uint8)
    cyan = (255, 235, 0)
    _draw_box(frame, 60, 60, 70, 70, cyan, cross=False)
    # Solid cyan rectangle (not a hollow target box).
    cv2.rectangle(frame, (250, 80), (330, 150), cyan, -1)
    assert detect_enemy_boxes(frame) == []


def test_randomized_break_minutes_and_long_scheduler() -> None:
    import random

    from opencvbot.antiban import range_break_minutes

    rng = random.Random(7)
    assert range_break_minutes(0.0, 0.0, rng) == 0.0
    values = [range_break_minutes(30.0, 60.0, rng) for _ in range(200)]
    assert all(30.0 <= value <= 60.0 for value in values)
    assert max(values) - min(values) > 10.0
    values_small = [range_break_minutes(0.5, 2.0, rng) for _ in range(200)]
    assert all(1.0 <= value <= 2.0 for value in values_small)

    disabled = LongBreakScheduler(random.Random(1), (0.0, 0.0), (10.0, 15.0), now=0.0)
    assert not disabled.enabled and not disabled.due(now=99999.0)
    sched = LongBreakScheduler(random.Random(2), (30.0, 60.0), (5.0, 15.0), now=0.0)
    assert sched.enabled
    assert 30 * 60.0 <= sched.next_at <= 60 * 60.0
    assert not sched.due(now=sched.next_at - 1.0)
    assert sched.due(now=sched.next_at)
    old_next = sched.next_at
    length = sched.take(now=old_next)
    assert 5 * 60.0 <= length <= 15 * 60.0
    assert sched.next_at >= old_next + length + 30 * 60.0 - 1e-6
    assert sched.next_at <= old_next + length + 60 * 60.0 + 1e-6


def test_player_sense_persistent_profile_and_tuned_policy(tmp_path: Path) -> None:
    from opencvbot.antiban import AntibanPolicy

    sense = load_player_sense("Qwilogo", data_dir=tmp_path)
    assert len(sense.key) >= 32
    assert sense.account == "qwilogo"
    assert sense.traits
    again = load_player_sense("Qwilogo", data_dir=tmp_path)
    assert again.key == sense.key
    assert again.traits == sense.traits
    other = load_player_sense("OtherAccount", data_dir=tmp_path)
    assert other.key != sense.key
    assert (tmp_path / "player_sense.json").is_file()
    base = AntibanPolicy()
    tuned = sense.tuned_policy(base)
    assert tuned.reaction != base.reaction or tuned.dwell != base.dwell
    # Always within sensible bounds around the base policy.
    assert 0.05 <= tuned.reaction[0] <= tuned.reaction[1]
    assert tuned.dwell[0] >= 0.02 and tuned.hold[0] >= 0.02
    assert sense.summary().startswith("PlayerSense")
    assert sense.rng("same").random() == sense.rng("same").random()


def test_player_sense_edit_clamp_reroll_and_disabled_idle_breaks(
    tmp_path: Path,
) -> None:
    import random

    from opencvbot.antiban import AntibanPolicy, BreakScheduler

    base = load_player_sense("Qwilogo", data_dir=tmp_path)
    edited = save_player_sense(
        "Qwilogo",
        {"reaction_bias": 1.01, "hold_bias": 99.0, "not_a_trait": 2.0},
        data_dir=tmp_path,
    )
    assert edited.key == base.key
    assert edited.trait("reaction_bias") == 1.01
    assert edited.trait("hold_bias") == TRAIT_RANGES["hold_bias"][1]
    assert edited.trait("dwell_bias") == base.trait("dwell_bias")
    reloaded = load_player_sense("Qwilogo", data_dir=tmp_path)
    assert reloaded.traits == edited.traits

    # Zero break ranges stay disabled through PlayerSense policy tuning.
    no_idle = AntibanPolicy(break_after=(0.0, 0.0), break_length=(0.0, 0.0))
    tuned_zero = edited.tuned_policy(no_idle)
    assert tuned_zero.break_after == (0.0, 0.0)
    assert tuned_zero.break_length == (0.0, 0.0)
    sched = BreakScheduler(random.Random(1), tuned_zero, now=0.0)
    assert sched.enabled is False
    assert sched.due(now=10_000.0) is False
    assert sched.take(now=10_000.0) == 0.0

    rerolled = reroll_player_sense("Qwilogo", data_dir=tmp_path)
    assert rerolled.key != base.key
    assert load_player_sense("Qwilogo", data_dir=tmp_path).key == rerolled.key
    assert load_player_sense("Qwilogo", data_dir=tmp_path).traits == rerolled.traits


def test_bot_lens_vision_clicks_reachable_box_plus() -> None:
    import random
    import time

    from opencvbot.bot import GoblinBot
    from opencvbot.hover import ATTACK_LABEL
    from opencvbot.plugin_feed import FeedNpc, FeedPlayer, FeedSnapshot

    frame = np.full((720, 1280, 3), 45, dtype=np.uint8)
    cyan = (255, 235, 0)
    _draw_box(frame, 100, 80, 70, 60, cyan, thickness=2)

    class FakeMouse:
        def __init__(self) -> None:
            self.hovers: list[tuple[int, int]] = []

        def hover(self, x: int, y: int, *, speed: float | None = None) -> bool:
            self.hovers.append((x, y))
            return True

    class FakeCapture:
        def grab(self) -> np.ndarray:
            return frame

    class FakeVerifier:
        def verify(self, frame_arg: np.ndarray, *, labels: tuple[str, ...]):
            class Result:
                matched = True
                label = labels[0]
                score = 0.92

            return Result()

    class FakeScanner:
        settle = (0.0, 0.0)
        probe_speed = 1.2
        probes = 0
        verified = 0

    npc = FeedNpc(
        index=7,
        npc_id=3031,
        name="Goblin",
        combat_level=2,
        world_x=3220,
        world_y=3218,
        plane=0,
        distance=3,
        health_ratio=12,
        health_scale=255,
        dead=False,
        targeting_me=False,
        attackable=True,
        actions=("Attack",),
        hit=(127, 110),
        screen_hit=(127, 110),
        category="enemy",
    )
    snapshot = FeedSnapshot(
        timestamp=time.time(),
        game_state="LOGGED_IN",
        canvas_w=1243,
        canvas_h=781,
        canvas_screen=(0, 0),
        player=FeedPlayer(
            name="Qwilogo",
            world_x=3222,
            world_y=3219,
            screen_hit=(300, 300),
            hit=(300, 300),
        ),
        npcs=(npc,),
    )

    class FakeFeed:
        def read(self) -> FeedSnapshot:
            return snapshot

    bot = object.__new__(GoblinBot)
    bot.feed = FakeFeed()
    bot._focus_ok = lambda: True
    bot._refresh_offset = lambda: (0, 0, 1280, 720)
    bot.layout = "resizable"
    bot.kill_radius = 8.0
    bot._start_world = None
    bot._unreachable = []
    bot._rejected = []
    bot._feed_motion = {}
    bot.rng = random.Random(1)
    bot.scanner = FakeScanner()
    bot.mouse = FakeMouse()
    bot.capture = FakeCapture()
    bot.verifier = FakeVerifier()
    bot.target_label = ATTACK_LABEL
    bot._stopping = lambda: False
    bot._sleep = lambda _seconds: True
    target, boxes_seen = bot._find_target_from_lens_boxes(4)
    assert boxes_seen is True
    assert target is not None
    assert target.source == "lensbox"
    assert target.npc_index == 7
    # Hovered near the feed's exact + point (matched to the visible box), not
    # the 8 px-offset window-frame box centre, with a small random click offset.
    assert len(bot.mouse.hovers) == 1
    hx, hy = bot.mouse.hovers[0]
    assert abs(hx - 127) <= 5 and abs(hy - 110) <= 4
    assert (target.x, target.y) == (hx, hy)

    # Outside the starting-position kill radius -> box seen, no hover/click.
    far_snapshot = FeedSnapshot(
        timestamp=time.time(),
        game_state="LOGGED_IN",
        canvas_w=1243,
        canvas_h=781,
        canvas_screen=(0, 0),
        player=FeedPlayer(
            name="Qwilogo",
            world_x=3222,
            world_y=3219,
            screen_hit=(900, 600),
            hit=(900, 600),
        ),
        npcs=(npc,),
    )

    class FarFeed:
        def read(self) -> FeedSnapshot:
            return far_snapshot

    bot.feed = FarFeed()
    bot.mouse = FakeMouse()
    bot.kill_radius = 1.0
    target, boxes_seen = bot._find_target_from_lens_boxes(4)
    assert target is None and boxes_seen is True
    assert bot.mouse.hovers == []

    # Plugin marks the NPC unreachable: the visible cyan box is ignored.
    from dataclasses import replace as _replace

    unreachable_npc = _replace(npc, reachable=False)
    unreachable_snapshot = FeedSnapshot(
        timestamp=time.time(),
        game_state="LOGGED_IN",
        canvas_w=1243,
        canvas_h=781,
        canvas_screen=(0, 0),
        player=FeedPlayer(
            name="Qwilogo",
            world_x=3222,
            world_y=3219,
            screen_hit=(300, 300),
            hit=(300, 300),
        ),
        npcs=(unreachable_npc,),
    )

    class UnreachableFeed:
        def read(self) -> FeedSnapshot:
            return unreachable_snapshot

    bot.feed = UnreachableFeed()
    bot.mouse = FakeMouse()
    bot.kill_radius = 8.0
    target, boxes_seen = bot._find_target_from_lens_boxes(4)
    assert target is None and boxes_seen is True
    assert bot.mouse.hovers == []

    # Mixed-map safety: a visible Goblin box must not be selected when the
    # configured monster is Cow, and unrelated boxes must not count as a
    # matching target (which caused endless Escape retries on wrong maps).
    bot.feed = FakeFeed()
    bot.kill_radius = 8.0
    bot.target_label = "cow"
    target, boxes_seen = bot._find_target_from_lens_boxes(4)
    assert target is None and boxes_seen is True
    assert bot._last_lens_target_seen is False
    assert bot.mouse.hovers == []
    bot.target_label = "goblin"
    target, boxes_seen = bot._find_target_from_lens_boxes(4)
    assert target is not None and target.npc_index == 7
    assert bot._last_lens_target_seen is True


def test_handle_target_skips_click_when_npc_became_unreachable() -> None:
    import random
    import time

    from opencvbot.antiban import AntibanPolicy
    from opencvbot.bot import BotStats, GoblinBot
    from opencvbot.plugin_feed import FeedNpc, FeedPlayer, FeedSnapshot
    from opencvbot.probe import VerifiedTarget

    npc = FeedNpc(
        index=9,
        npc_id=3031,
        name="Goblin",
        combat_level=2,
        world_x=3220,
        world_y=3218,
        plane=0,
        distance=3,
        health_ratio=12,
        health_scale=255,
        dead=False,
        targeting_me=False,
        attackable=True,
        reachable=False,
    )
    snapshot = FeedSnapshot(
        timestamp=time.time(),
        game_state="LOGGED_IN",
        canvas_w=1243,
        canvas_h=781,
        canvas_screen=(0, 0),
        player=FeedPlayer(
            name="Qwilogo",
            world_x=3222,
            world_y=3219,
            screen_hit=(300, 300),
            hit=(300, 300),
        ),
        npcs=(npc,),
    )

    class FakeFeed:
        def read(self) -> FeedSnapshot:
            return snapshot

    class NeverClickMouse:
        def click_current(self, *args: object, **kwargs: object) -> bool:
            raise AssertionError("must not click an unreachable NPC")

    bot = object.__new__(GoblinBot)
    bot.source = "lensbox"
    bot.rng = random.Random(1)
    bot.policy = AntibanPolicy()
    bot.use_plugin_feed = True
    bot.feed = FakeFeed()
    bot.target_label = "goblin"
    bot._focus_ok = lambda: True
    bot._sleep = lambda _seconds: True
    bot.mouse = NeverClickMouse()
    bot.stats = BotStats()
    logs: list[str] = []
    bot.log = logs.append
    target = VerifiedTarget(
        label="goblin",
        x=100,
        y=100,
        source="lensbox",
        candidate_score=1.0,
        hover_score=0.9,
        probes=1,
        npc_index=9,
    )
    assert bot._handle_target(target, 1280, 720) is False
    assert any("unreachable" in line and "skipping click" in line for line in logs)
    assert bot.stats.attacks == 0


def test_handle_target_follows_moved_monster_and_clicks() -> None:
    import random
    import time

    from opencvbot.antiban import AntibanPolicy
    from opencvbot.bot import BotStats, GoblinBot
    from opencvbot.plugin_feed import FeedNpc, FeedPlayer, FeedSnapshot
    from opencvbot.probe import VerifiedTarget

    class FakeMouse:
        def __init__(self) -> None:
            self.hovers: list[tuple[int, int]] = []
            self.clicks = 0

        def hover(self, x: int, y: int, *, speed: float | None = None) -> bool:
            self.hovers.append((x, y))
            return True

        def click_current(self, button: str = "left", **_kw: object) -> bool:
            self.clicks += 1
            return True

    class FakeCapture:
        def grab(self) -> np.ndarray:
            return np.zeros((720, 1280, 3), dtype=np.uint8)

    class FakeVerifier:
        def verify(self, frame: np.ndarray, *, labels: tuple[str, ...]):
            class Result:
                matched = True
                label = labels[0]
                score = 0.9

            return Result()

    class FakeChat:
        def reach_fail_counts(self, frame: np.ndarray, layout: str) -> int:
            return 0

        def new_reach_failure(self, before: int, after: int) -> bool:
            return False

    npc = FeedNpc(
        index=9,
        npc_id=3031,
        name="Goblin",
        combat_level=2,
        world_x=3220,
        world_y=3218,
        plane=0,
        distance=1,
        health_ratio=12,
        health_scale=255,
        dead=False,
        targeting_me=False,
        attackable=True,
        screen_hit=(140, 140),
        hit=(140, 140),
        reachable=True,
    )
    snapshot = FeedSnapshot(
        timestamp=time.time(),
        game_state="LOGGED_IN",
        canvas_w=1243,
        canvas_h=781,
        canvas_screen=(0, 0),
        player=FeedPlayer(
            name="Qwilogo",
            world_x=3222,
            world_y=3219,
            screen_hit=(300, 300),
            hit=(300, 300),
        ),
        npcs=(npc,),
    )

    class FakeFeed:
        def read(self) -> FeedSnapshot:
            return snapshot

    bot = object.__new__(GoblinBot)
    bot.rng = random.Random(1)
    bot.policy = AntibanPolicy()
    bot.use_plugin_feed = True
    bot.feed = FakeFeed()
    bot.target_label = "goblin"
    bot._focus_ok = lambda: True
    bot._refresh_offset = lambda: (0, 0, 1280, 720)
    bot.layout = "resizable"
    bot.scanner = type("S", (), {"probe_speed": 1.2})()
    bot.mouse = FakeMouse()
    bot.capture = FakeCapture()
    bot.verifier = FakeVerifier()
    bot.chat_watcher = FakeChat()
    bot._sleep = lambda _seconds: True
    bot.stats = BotStats()
    bot.monster_display = "goblin"
    logs: list[str] = []
    bot.log = logs.append
    fights: list[tuple[int, int, int, int, int | None]] = []
    bot._fight_and_loot = lambda kx, ky, w, h, npc_index=None: fights.append(
        (kx, ky, w, h, npc_index)
    )
    target = VerifiedTarget(
        label="goblin",
        x=100,
        y=120,
        source="lensbox",
        candidate_score=1.0,
        hover_score=0.9,
        probes=1,
        npc_index=9,
    )
    assert bot._handle_target(target, 1280, 720) is True
    assert bot.mouse.hovers == [(140, 140)]  # followed to the fresh feed point
    assert bot.mouse.clicks == 1
    assert bot.stats.attacks == 1
    assert fights == [(140, 140, 1280, 720, 9)]
    assert not any("moved before click" in line for line in logs)


def test_handle_target_retries_same_monster_after_preclick_hover_miss() -> None:
    import random
    import time

    from opencvbot.antiban import AntibanPolicy
    from opencvbot.bot import BotStats, GoblinBot
    from opencvbot.plugin_feed import FeedNpc, FeedPlayer, FeedSnapshot
    from opencvbot.probe import VerifiedTarget

    class FakeMouse:
        def __init__(self) -> None:
            self.hovers: list[tuple[int, int]] = []
            self.clicks = 0

        def hover(self, x: int, y: int, *, speed: float | None = None) -> bool:
            self.hovers.append((x, y))
            return True

        def click_current(self, button: str = "left", **_kw: object) -> bool:
            self.clicks += 1
            return True

    class FakeCapture:
        def grab(self) -> np.ndarray:
            return np.zeros((720, 1280, 3), dtype=np.uint8)

    class FakeVerifier:
        def __init__(self) -> None:
            self.calls = 0

        def verify(self, frame: np.ndarray, *, labels: tuple[str, ...]):
            self.calls += 1
            # First pre-click check (and its late re-check) misses because the
            # monster stepped away; the retry follows it and succeeds.
            matched = self.calls > 2

            class Result:
                pass

            result = Result()
            result.matched = matched
            result.label = labels[0] if matched else None
            result.score = 0.9
            return result

    class FakeChat:
        def reach_fail_counts(self, frame: np.ndarray, layout: str) -> int:
            return 0

        def new_reach_failure(self, before: int, after: int) -> bool:
            return False

    npc = FeedNpc(
        index=9,
        npc_id=3031,
        name="Goblin",
        combat_level=2,
        world_x=3220,
        world_y=3218,
        plane=0,
        distance=1,
        health_ratio=12,
        health_scale=255,
        dead=False,
        targeting_me=False,
        attackable=True,
        screen_hit=(104, 123),
        hit=(104, 123),
        reachable=True,
    )
    snapshot = FeedSnapshot(
        timestamp=time.time(),
        game_state="LOGGED_IN",
        canvas_w=1243,
        canvas_h=781,
        canvas_screen=(0, 0),
        player=FeedPlayer(
            name="Qwilogo",
            world_x=3222,
            world_y=3219,
            screen_hit=(300, 300),
            hit=(300, 300),
        ),
        npcs=(npc,),
    )

    class FakeFeed:
        def read(self) -> FeedSnapshot:
            return snapshot

    bot = object.__new__(GoblinBot)
    bot.rng = random.Random(1)
    bot.policy = AntibanPolicy()
    bot.use_plugin_feed = True
    bot.feed = FakeFeed()
    bot.target_label = "goblin"
    bot._focus_ok = lambda: True
    bot._refresh_offset = lambda: (0, 0, 1280, 720)
    bot.layout = "resizable"
    bot.scanner = type("S", (), {"probe_speed": 1.2})()
    bot.mouse = FakeMouse()
    bot.capture = FakeCapture()
    bot.verifier = FakeVerifier()
    bot.chat_watcher = FakeChat()
    bot._sleep = lambda _seconds: True
    bot.stats = BotStats()
    bot.monster_display = "goblin"
    logs: list[str] = []
    bot.log = logs.append
    fights: list[tuple[int, int, int, int, int | None]] = []
    bot._fight_and_loot = lambda kx, ky, w, h, npc_index=None: fights.append(
        (kx, ky, w, h, npc_index)
    )
    bot._target_lock_index = 9
    bot._target_lock_fails = 0
    target = VerifiedTarget(
        label="goblin",
        x=100,
        y=120,
        source="lensbox",
        candidate_score=1.0,
        hover_score=0.9,
        probes=1,
        npc_index=9,
    )
    assert bot._handle_target(target, 1280, 720) is True
    assert bot.verifier.calls == 3
    # Retry re-hovers the same monster's fresh point instead of switching.
    assert bot.mouse.hovers
    assert all(abs(hx - 104) <= 1 and abs(hy - 123) <= 1 for hx, hy in bot.mouse.hovers)
    assert bot.mouse.clicks == 1
    assert bot.stats.attacks == 1
    assert fights == [(104, 123, 1280, 720, 9)]
    assert not any("re-acquiring" in line for line in logs)


def test_lens_boxes_stay_on_locked_target_until_failure_limit() -> None:
    import random
    import time

    from opencvbot.bot import GoblinBot
    from opencvbot.plugin_feed import FeedNpc, FeedPlayer, FeedSnapshot

    frame = np.full((720, 1280, 3), 45, dtype=np.uint8)
    cyan = (255, 235, 0)
    _draw_box(frame, 100, 80, 70, 60, cyan, thickness=2)
    _draw_box(frame, 300, 80, 70, 60, cyan, thickness=2)

    class FakeMouse:
        def __init__(self) -> None:
            self.hovers: list[tuple[int, int]] = []

        def hover(self, x: int, y: int, *, speed: float | None = None) -> bool:
            self.hovers.append((x, y))
            return True

    class FakeCapture:
        def grab(self) -> np.ndarray:
            return frame

    class FakeVerifier:
        def verify(self, frame_arg: np.ndarray, *, labels: tuple[str, ...]):
            class Result:
                matched = True
                label = labels[0]
                score = 0.92

            return Result()

    class FakeScanner:
        settle = (0.0, 0.0)
        probe_speed = 1.2
        probes = 0
        verified = 0

    def npc(index: int, hit: tuple[int, int]) -> FeedNpc:
        return FeedNpc(
            index=index,
            npc_id=3031,
            name="Cow",
            combat_level=2,
            world_x=3220 + index,
            world_y=3218,
            plane=0,
            distance=2,
            health_ratio=12,
            health_scale=255,
            dead=False,
            targeting_me=False,
            attackable=True,
            actions=("Attack",),
            hit=hit,
            screen_hit=hit,
            category="enemy",
            reachable=True,
        )

    snapshot = FeedSnapshot(
        timestamp=time.time(),
        game_state="LOGGED_IN",
        canvas_w=1243,
        canvas_h=781,
        canvas_screen=(0, 0),
        player=FeedPlayer(
            name="Qwilogo",
            world_x=3222,
            world_y=3219,
            screen_hit=(300, 300),
            hit=(300, 300),
        ),
        npcs=(npc(1, (127, 110)), npc(2, (327, 110))),
    )

    class FakeFeed:
        def read(self) -> FeedSnapshot:
            return snapshot

    bot = object.__new__(GoblinBot)
    bot.feed = FakeFeed()
    bot._focus_ok = lambda: True
    bot._refresh_offset = lambda: (0, 0, 1280, 720)
    bot.layout = "resizable"
    bot.kill_radius = 0.0
    bot._start_world = None
    bot._unreachable = []
    bot._rejected = []
    bot._feed_motion = {}
    bot.rng = random.Random(1)
    bot.scanner = FakeScanner()
    bot.mouse = FakeMouse()
    bot.capture = FakeCapture()
    bot.verifier = FakeVerifier()
    bot.target_label = "cow"
    bot._stopping = lambda: False
    bot._sleep = lambda _seconds: True
    bot._target_lock_index = 2
    bot._target_lock_fails = 0

    target, boxes_seen = bot._find_target_from_lens_boxes(4)
    assert boxes_seen is True
    assert target is not None and target.npc_index == 2
    assert bot._target_lock_index == 2
    # Only the locked cow was hovered, not the other viable box.
    assert len(bot.mouse.hovers) == 1
    assert abs(bot.mouse.hovers[0][0] - 327) <= 5

    for _ in range(5):
        bot._fail_target_lock(2)
    assert bot._target_lock_index == 2
    bot._fail_target_lock(2)
    assert bot._target_lock_index is None


def test_try_loot_custom_list_uses_lens_item_names_and_any_monster() -> None:
    import random
    import time

    from opencvbot.bot import BotStats, GoblinBot
    from opencvbot.loot import DEFAULT_LOOT_DB
    from opencvbot.plugin_feed import FeedItem, FeedPlayer, FeedSnapshot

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

    def item(name: str, x: int) -> FeedItem:
        return FeedItem(
            item_id=1,
            name=name,
            quantity=1,
            owner=0,
            world_x=3220,
            world_y=3218,
            plane=0,
            distance=2,
            hit=(x, 300),
            screen_hit=(x, 300),
        )

    snapshot = FeedSnapshot(
        timestamp=time.time(),
        game_state="LOGGED_IN",
        canvas_w=1243,
        canvas_h=781,
        canvas_screen=(0, 0),
        player=FeedPlayer(
            name="Qwilogo",
            world_x=3220,
            world_y=3218,
            screen_hit=(400, 400),
            hit=(400, 400),
        ),
        items=(item("Bones", 480), item("Iron dagger", 500)),
    )

    class FakeFeed:
        def read(self) -> FeedSnapshot:
            return snapshot

    bot = object.__new__(GoblinBot)
    bot.pickup_loot = True
    bot.monster = "any"
    bot.loot_mode = "valuable"
    bot.loot_items = ("Iron dagger",)
    bot._loot_keys = frozenset({"iron dagger"})
    bot._loot_db_path = DEFAULT_LOOT_DB
    bot._loot_logged_missing = False
    bot.use_plugin_feed = True
    bot.feed = FakeFeed()
    bot.layout = "resizable"
    bot.kill_radius = 8.0
    bot._start_world = None
    bot._refresh_offset = lambda: (0, 0, 1280, 720)
    bot._focus_ok = lambda: True
    bot._stopping = lambda: False
    bot.rng = random.Random(2)
    bot.mouse = FakeMouse()
    bot.stats = BotStats()
    from opencvbot.antiban import AntibanPolicy

    bot.policy = AntibanPolicy()
    bot.scanner = type("S", (), {"probe_speed": 1.2})()
    bot._sleep = lambda _seconds: True
    logs: list[str] = []
    bot.log = logs.append
    bot._verify_loot_picked = lambda item, timeout=1.4: True
    bot._try_loot(510, 310, 1280, 720)
    assert len(bot.mouse.hovered) == 1
    hx, hy = bot.mouse.hovered[0]
    assert abs(hx - 500) <= 2 and abs(hy - 300) <= 2  # jittered hover
    assert bot.mouse.clicks == 1
    assert bot.stats.loots == 1
    assert any(
        "looted Iron dagger" in line and "[lensitem, lootlist]" in line for line in logs
    )


def test_try_loot_with_item_lens_clicks_matching_drop() -> None:
    import random
    import time

    from opencvbot.bot import BotStats, GoblinBot
    from opencvbot.loot import DEFAULT_LOOT_DB
    from opencvbot.plugin_feed import FeedItem, FeedPlayer, FeedSnapshot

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

    item_ok = FeedItem(
        item_id=995,
        name="Coins",
        quantity=15,
        owner=1,
        world_x=3220,
        world_y=3218,
        plane=0,
        distance=2,
        hit=(500, 300),
        screen_hit=(500, 300),
    )
    item_far = FeedItem(
        item_id=526,
        name="Bones",
        quantity=1,
        owner=1,
        world_x=3230,
        world_y=3218,
        plane=0,
        distance=12,
        hit=(900, 300),
        screen_hit=(900, 300),
    )
    item_other = FeedItem(
        item_id=995,
        name="Coins",
        quantity=5,
        owner=0,
        world_x=3220,
        world_y=3218,
        plane=0,
        distance=2,
        hit=(700, 300),
        screen_hit=(700, 300),
    )
    item_unreachable = FeedItem(
        item_id=995,
        name="Coins",
        quantity=9,
        owner=1,
        world_x=3220,
        world_y=3218,
        plane=0,
        distance=2,
        hit=(480, 300),
        screen_hit=(480, 300),
        reachable=False,
    )
    snapshot = FeedSnapshot(
        timestamp=time.time(),
        game_state="LOGGED_IN",
        canvas_w=1243,
        canvas_h=781,
        canvas_screen=(0, 0),
        player=FeedPlayer(
            name="Qwilogo",
            world_x=3220,
            world_y=3218,
            screen_hit=(400, 400),
            hit=(400, 400),
        ),
        items=(item_ok, item_far, item_other, item_unreachable),
    )

    class FakeFeed:
        def read(self) -> FeedSnapshot:
            return snapshot

    bot = object.__new__(GoblinBot)
    bot.pickup_loot = True
    bot.monster = "goblin"
    bot.loot_mode = "valuable"
    bot._loot_db_path = DEFAULT_LOOT_DB
    bot.use_plugin_feed = True
    bot.feed = FakeFeed()
    bot.layout = "resizable"
    bot.kill_radius = 8.0
    bot._start_world = None
    bot._refresh_offset = lambda: (0, 0, 1280, 720)
    bot._focus_ok = lambda: True
    bot._stopping = lambda: False
    bot.rng = random.Random(2)
    bot.mouse = FakeMouse()
    bot.stats = BotStats()
    from opencvbot.antiban import AntibanPolicy

    bot.policy = AntibanPolicy()
    bot.scanner = type("S", (), {"probe_speed": 1.2})()
    bot._sleep = lambda _seconds: True
    logs: list[str] = []
    bot.log = logs.append
    bot._verify_loot_picked = lambda item, timeout=1.4: True
    bot._try_loot(510, 310, 1280, 720)
    # Only the Coins stack near the kill point (within 140 px) and allowed by
    # the valuable loot mode is clicked; far/unrelated items are ignored.
    assert len(bot.mouse.hovered) == 1
    hx, hy = bot.mouse.hovered[0]
    assert abs(hx - 500) <= 2 and abs(hy - 300) <= 2  # jittered hover
    assert bot.mouse.clicks == 1
    assert bot.stats.loots == 1
    assert any("looted Coins x15" in line and "lensitem" in line for line in logs)
