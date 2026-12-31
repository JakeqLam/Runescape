"""Tests for the clean-room questing engine, definitions, live adapter and bot."""

from __future__ import annotations

import random
import threading
import time
from typing import Any

import cv2
import numpy as np

from opencvbot.antiban import AntibanPolicy
from opencvbot.bots.base import BotRunContext
from opencvbot.bots.questing import SPEC, run
from opencvbot.plugin_feed import (
    FeedInventory,
    FeedInventoryItem,
    FeedItem,
    FeedNpc,
    FeedObject,
    FeedPlayer,
    FeedSnapshot,
    FeedWidget,
    parse_snapshot,
)
from opencvbot.questing import (
    ERNEST_THE_CHICKEN,
    QUESTS,
    ROMEO_AND_JULIET,
    TUTORIAL_ISLAND,
    QuestDefinition,
    QuestEngine,
    StepKind,
    get_quest_definition,
    list_quests,
    quest_choices,
    step,
)
from opencvbot.questing.live import LiveQuestEnvironment


class FakeEnv:
    def __init__(self, checks: dict[str, Any] | None = None) -> None:
        self.executed: list[str] = []
        self.checks: list[Any] = []
        self.logs: list[str] = []
        self.sleeps: list[float] = []
        self.check_values = dict(checks or {})
        self.execute_result: Any = True

    def execute(self, step_obj: Any) -> bool:
        self.executed.append(step_obj.id)
        if callable(self.execute_result):
            return bool(self.execute_result(step_obj))
        return bool(self.execute_result)

    def check(self, condition: Any) -> Any:
        self.checks.append(condition)
        if callable(condition):
            return condition(self)
        if condition in self.check_values:
            value = self.check_values[condition]
            if callable(value):
                return value()
            if isinstance(value, list):
                return value.pop(0) if value else None
            return value
        return None

    def sleep(self, seconds: float) -> bool:
        self.sleeps.append(seconds)
        return True

    def log(self, message: str) -> None:
        self.logs.append(message)


def test_step_label_and_builder() -> None:
    built = step(
        "talk",
        "talk",
        target="Veronica",
        action="Talk-to",
        options=[1, 2],
        world=(3110, 3330, 0),
        verify="dialogue",
    )
    assert built.kind is StepKind.TALK
    assert built.options == (1, 2)
    assert built.label() == "talk (talk: Veronica)"
    walk = step("walk", StepKind.WALK, world=(3100, 3200, 0))
    assert walk.label() == "walk (walk: 3100,3200)"
    wait = step("wait", StepKind.WAIT)
    assert wait.label() == "wait (wait)"


def test_engine_runs_steps_in_order_and_skips_already_complete() -> None:
    quest = QuestDefinition(
        id="q",
        name="Q",
        description="d",
        steps=(
            step("done", StepKind.WAIT, verify="already"),
            step("one", StepKind.TALK),
            step("two", StepKind.INTERACT_OBJECT, verify="two_ok"),
        ),
    )
    env = FakeEnv({"already": True, "two_ok": [False, True]})
    outcomes: list[tuple[int, str, str]] = []
    engine = QuestEngine(
        quest,
        env,
        rng=random.Random(1),
        on_step=lambda index, st, outcome: outcomes.append((index, st.id, outcome)),
        wait_after=0.0,
        retry_delay=(0.0, 0.0),
    )
    result = engine.run()
    assert result.status == "completed"
    assert result.completed is True
    assert result.completed_steps == ["done", "one", "two"]
    assert result.skipped_steps == []
    assert env.executed == ["one", "two"]
    assert result.total_actions == 2
    assert outcomes == [
        (0, "done", "already_complete"),
        (1, "one", "completed"),
        (2, "two", "completed"),
    ]


def test_engine_retries_and_reports_failed_step() -> None:
    attempts: list[str] = []

    def execute(step_obj: Any) -> bool:
        attempts.append(step_obj.id)
        return bool(step_obj.id != "bad" and len(attempts) < 99)

    quest = QuestDefinition(
        id="q",
        name="Q",
        description="d",
        steps=(step("bad", StepKind.TALK, max_attempts=2),),
    )
    env = FakeEnv()
    env.execute_result = execute
    engine = QuestEngine(quest, env, wait_after=0.0, retry_delay=(0.0, 0.0))
    result = engine.run()
    assert result.status == "failed"
    assert result.failed_step == "bad"
    assert attempts == ["bad", "bad", "bad"]
    assert any("retrying step bad" in line for line in env.logs)


def test_engine_skips_optional_step_and_continues() -> None:
    quest = QuestDefinition(
        id="q",
        name="Q",
        description="d",
        steps=(
            step("maybe", StepKind.INTERACT_OBJECT, optional=True, max_attempts=1),
            step("next", StepKind.WAIT),
        ),
    )
    env = FakeEnv()
    env.execute_result = lambda st: st.id == "next"
    engine = QuestEngine(quest, env, wait_after=0.0, retry_delay=(0.0, 0.0))
    result = engine.run()
    assert result.status == "completed"
    assert result.skipped_steps == ["maybe"]
    assert result.completed_steps == ["next"]


def test_engine_retries_when_verification_times_out() -> None:
    quest = QuestDefinition(
        id="q",
        name="Q",
        description="d",
        steps=(
            step("verify", StepKind.TALK, verify="never", timeout=0.0, max_attempts=1),
        ),
    )
    env = FakeEnv({"never": False})
    engine = QuestEngine(quest, env, wait_after=0.0, retry_delay=(0.0, 0.0))
    result = engine.run()
    assert result.status == "failed"
    assert result.failed_step == "verify"
    assert env.executed == ["verify", "verify"]


def test_engine_final_verify_states() -> None:
    def make(final: Any, value: Any) -> Any:
        quest = QuestDefinition(
            id="q",
            name="Q",
            description="d",
            steps=(step("one", StepKind.WAIT),),
            final_verify=final,
        )
        env = FakeEnv({final: value} if final else {})
        return QuestEngine(quest, env, wait_after=0.0, retry_delay=(0.0, 0.0)).run()

    assert make("reward", True).status == "completed"
    assert make("reward", None).status == "completed_unverified"
    assert make("reward", None).completed is True
    failed = make("reward", False)
    assert failed.status == "failed"
    assert failed.failed_step is None


def test_engine_skips_ahead_unverified_steps_when_next_state_is_true() -> None:
    # User already completed a talk/conversation/door sequence and is one or
    # more unverified steps ahead (e.g. already has the quest item).
    quest = QuestDefinition(
        id="q",
        name="Q",
        description="d",
        steps=(
            step("talk", StepKind.TALK, verify="dialogue"),
            step("conversation", StepKind.CONVERSATION, verify="not_dialogue"),
            step("door", StepKind.INTERACT_OBJECT),
            step("pickup", StepKind.LOOT, verify="item:key"),
            step("after", StepKind.WAIT, verify="item:key"),
        ),
    )
    env = FakeEnv({"dialogue": False, "not_dialogue": True, "item:key": True})
    outcomes: list[tuple[str, str]] = []
    engine = QuestEngine(
        quest,
        env,
        on_step=lambda _index, st, outcome: outcomes.append((st.id, outcome)),
        wait_after=0.0,
        retry_delay=(0.0, 0.0),
    )
    result = engine.run()
    assert result.status == "completed"
    assert env.executed == []
    assert result.ahead_steps == ["talk", "conversation", "door"]
    assert result.completed_steps == ["pickup", "after"]
    assert ("talk", "ahead") in outcomes
    assert ("pickup", "already_complete") in outcomes


def test_engine_ahead_check_runs_after_failed_action_and_stops_at_unmet_state() -> None:
    checks: dict[str, Any] = {
        # top-of-step look-ahead False, post-failure look-ahead True, then
        # pre-check of the target step True.
        "item:ball": [False, True, True],
        "item:later": True,
    }
    env = FakeEnv(checks)
    env.execute_result = False
    quest = QuestDefinition(
        id="q",
        name="Q",
        description="d",
        steps=(
            step("talk", StepKind.TALK),
            step("ball", StepKind.LOOT, verify="item:ball"),
            step("later", StepKind.WAIT, verify="item:later"),
        ),
    )
    engine = QuestEngine(quest, env, wait_after=0.0, retry_delay=(0.0, 0.0))
    result = engine.run()
    assert result.status == "completed"
    # First look-ahead sees item:ball False; execute fails; second look-ahead
    # sees item:ball True and jumps to it.
    assert env.executed == ["talk"]
    assert result.ahead_steps == ["talk"]
    assert result.completed_steps == ["ball", "later"]


def test_engine_lookahead_stops_at_first_unmet_observable_step() -> None:
    # item:later is true, but item:ball (closer) is false.  From step "a" the
    # search stops at the unmet observable "ball" step instead of jumping all
    # the way to "later".  Once "a" is done, "later" proves "ball" was
    # already passed (e.g. its item was consumed) and only "ball" is skipped.
    env = FakeEnv({"item:ball": False, "item:later": True})
    quest = QuestDefinition(
        id="q",
        name="Q",
        description="d",
        steps=(
            step("a", StepKind.TALK),
            step("ball", StepKind.LOOT, verify="item:ball"),
            step("later", StepKind.WAIT, verify="item:later"),
        ),
    )
    env.execute_result = lambda st: st.id == "a"
    engine = QuestEngine(quest, env, wait_after=0.0, retry_delay=(0.0, 0.0))
    result = engine.run()
    assert result.status == "completed"
    assert result.ahead_steps == ["ball"]
    assert result.completed_steps == ["a", "later"]
    assert env.executed == ["a"]


def test_engine_lookahead_ignores_dialogue_and_negative_item_predicates() -> None:
    env = FakeEnv(
        {
            "not_dialogue": True,
            "not_item:logs": True,
            "dialogue": False,
            "item:logs": False,
        }
    )
    env.execute_result = True
    chop_quest = QuestDefinition(
        id="q1",
        name="Q1",
        description="d",
        steps=(
            step(
                "chop",
                StepKind.INTERACT_OBJECT,
                verify="item:logs",
                max_attempts=0,
                timeout=0.0,
            ),
            step("light", StepKind.COMBINE, verify="not_item:logs"),
        ),
    )
    result = QuestEngine(chop_quest, env, wait_after=0.0, retry_delay=(0.0, 0.0)).run()
    assert result.status == "failed"
    assert result.failed_step == "chop"
    assert env.executed == ["chop"]
    assert result.ahead_steps == []

    talk_env = FakeEnv({"not_dialogue": True, "dialogue": False})
    talk_quest = QuestDefinition(
        id="q2",
        name="Q2",
        description="d",
        steps=(
            step(
                "talk",
                StepKind.TALK,
                verify="dialogue",
                timeout=0.0,
                max_attempts=0,
            ),
            step("conversation", StepKind.CONVERSATION, verify="not_dialogue"),
        ),
    )
    result = QuestEngine(
        talk_quest, talk_env, wait_after=0.0, retry_delay=(0.0, 0.0)
    ).run()
    assert result.status == "failed"
    assert result.failed_step == "talk"
    assert talk_env.executed == ["talk"]
    assert result.ahead_steps == []


def test_engine_stops_between_and_during_steps() -> None:
    stop = {"value": False}

    class StoppingEnv(FakeEnv):
        def sleep(self, seconds: float) -> bool:
            self.sleeps.append(seconds)
            stop["value"] = True
            return False

    quest = QuestDefinition(
        id="q",
        name="Q",
        description="d",
        steps=(
            step("one", StepKind.TALK),
            step("two", StepKind.WAIT),
        ),
    )
    env = StoppingEnv()
    engine = QuestEngine(
        quest,
        env,
        stop=lambda: stop["value"],
        wait_after=0.0,
        retry_delay=(0.0, 0.0),
    )
    result = engine.run()
    assert result.status == "stopped"
    assert result.completed_steps == ["one"]


def test_quest_definitions_are_complete_and_well_formed() -> None:
    assert [q.id for q in list_quests()] == [
        "tutorial_island",
        "ernest_the_chicken",
        "romeo_and_juliet",
    ]
    assert quest_choices() == [
        "Tutorial Island",
        "Ernest the Chicken",
        "Romeo & Juliet",
    ]
    assert get_quest_definition("Romeo & Juliet") is ROMEO_AND_JULIET
    assert get_quest_definition("romeo") is ROMEO_AND_JULIET
    assert get_quest_definition("ernest the chicken") is ERNEST_THE_CHICKEN
    assert get_quest_definition("Tutorial Island") is TUTORIAL_ISLAND
    assert get_quest_definition("no such quest") is None
    assert set(QUESTS) == {TUTORIAL_ISLAND, ERNEST_THE_CHICKEN, ROMEO_AND_JULIET}
    for quest in QUESTS:
        assert quest.steps
        ids = [s.id for s in quest.steps]
        assert len(ids) == len(set(ids)), f"duplicate step id in {quest.id}"
        for st in quest.steps:
            assert st.kind in set(StepKind)
            assert st.max_attempts >= 0
            assert st.max_clicks >= 1
            assert st.timeout > 0
            for option in st.options:
                assert 0 < option <= 10
            if st.world is not None:
                x, y, plane = st.world
                assert 0 < x < 4000 and 0 < y < 20000
                assert 0 <= plane <= 3
            assert st.verify == "" or callable(st.verify) or isinstance(st.verify, str)
        assert any(s.verify for s in quest.steps)
    # Key quest targets/items are represented so a wiki-refresh check is obvious.
    romeo_text = " ".join(
        f"{s.target} {s.item} {s.item2} {s.verify}" for s in ROMEO_AND_JULIET.steps
    ).lower()
    for needle in ["romeo", "juliet", "father lawrence", "apothecary", "cadava"]:
        assert needle in romeo_text
    ernest_text = " ".join(
        f"{s.target} {s.item} {s.item2} {s.verify}" for s in ERNEST_THE_CHICKEN.steps
    ).lower()
    for needle in [
        "veronica",
        "professor oddenstein",
        "oil can",
        "pressure gauge",
        "rubber tube",
        "lever",
        "compost heap",
        "fountain",
    ]:
        assert needle in ernest_text
    tutorial_text = " ".join(
        f"{s.target} {s.item} {s.item2} {s.verify}" for s in TUTORIAL_ISLAND.steps
    ).lower()
    for needle in [
        "gielinor guide",
        "survival expert",
        "master chef",
        "quest guide",
        "mining instructor",
        "combat instructor",
        "magic instructor",
    ]:
        assert needle in tutorial_text


def _snapshot(**overrides: Any) -> FeedSnapshot:
    timestamp = overrides.pop("timestamp", time.time())
    player = overrides.pop(
        "player", FeedPlayer(name="Tester", world_x=3110, world_y=3330, plane=0)
    )
    values: dict[str, Any] = {
        "timestamp": timestamp,
        "game_state": "LOGGED_IN",
        "canvas_w": 765,
        "canvas_h": 503,
        "canvas_screen": (0, 0),
        "player": player,
        "is_resized": False,
        "npcs": (),
        "objects": (),
        "items": (),
        "inventory": FeedInventory(
            used=2,
            slots=28,
            items=(
                FeedInventoryItem(slot=0, item_id=1, name="Poison", quantity=1),
                FeedInventoryItem(slot=1, item_id=2, name="Fish food", quantity=1),
            ),
        ),
        "quest_npcs": (),
        "quest_objects": (),
        "menu_supported": False,
    }
    values.update(overrides)
    return FeedSnapshot(**values)


class FakeFeed:
    def __init__(
        self, snapshots: list[FeedSnapshot | None] | FeedSnapshot | None
    ) -> None:
        if isinstance(snapshots, list):
            self.snapshots = list(snapshots)
        else:
            self.snapshots = [snapshots]
        self.read_count = 0

    def read(self) -> FeedSnapshot | None:
        self.read_count += 1
        if len(self.snapshots) > 1:
            return self.snapshots.pop(0)
        return self.snapshots[0]


class FakeMouse:
    def __init__(self) -> None:
        self.clicks: list[tuple[int, int, str]] = []

    def click(self, x: int, y: int, *, button: str = "left", **_kwargs: Any) -> bool:
        self.clicks.append((int(x), int(y), button))
        return True

    def click_fast(
        self, x: int, y: int, *, button: str = "left", **_kwargs: Any
    ) -> bool:
        self.clicks.append((int(x), int(y), f"fast:{button}"))
        return True


class FakeCtx:
    def __init__(self, feed: Any, hwnd: int = 1234) -> None:
        self.feed = feed
        self.hwnd = hwnd
        self.rng = random.Random(7)
        self.logs: list[str] = []
        self.sleeps: list[float] = []
        self.stop_event = threading.Event()
        self.policy = AntibanPolicy()
        self.timer = None

    def log(self, message: str) -> None:
        self.logs.append(message)

    def sleep(self, seconds: float) -> bool:
        self.sleeps.append(seconds)
        return not self.stop_event.is_set()

    def stopping(self) -> bool:
        return self.stop_event.is_set()


def test_live_check_predicates_and_entity_clicks() -> None:
    npc = FeedNpc(
        index=5,
        npc_id=1,
        name="Veronica",
        combat_level=0,
        world_x=3110,
        world_y=3330,
        plane=0,
        distance=1,
        health_ratio=-1,
        health_scale=-1,
        dead=False,
        targeting_me=False,
        attackable=False,
        actions=("Talk-to",),
        screen_hit=(120, 240),
        reachable=True,
        category="npc",
    )
    door_open = FeedObject(
        obj_id=10,
        name="Door",
        kind="game",
        world_x=3110,
        world_y=3330,
        plane=0,
        distance=1,
        actions=("Close",),
        screen_hit=(200, 300),
        category="door",
    )
    ground = FeedItem(
        item_id=3,
        name="Fish food",
        quantity=1,
        owner=0,
        world_x=3110,
        world_y=3330,
        plane=0,
        distance=1,
        screen_hit=(50, 60),
    )
    snap = _snapshot(
        quest_npcs=(npc,),
        quest_objects=(door_open,),
        items=(ground,),
    )
    feed = FakeFeed(snap)
    ctx = FakeCtx(feed)
    mouse = FakeMouse()
    env = LiveQuestEnvironment(ctx, feed=feed, mouse=mouse, log=ctx.log)

    assert env.check("item:poison") is True
    assert env.check("item:fish food>=1") is True
    assert env.check("item:fish food>=2") is False
    assert env.check("not_item:poison") is False
    assert env.check("pos:3110,3330,0") is True
    assert env.check("pos:3110,3330,0,0.5") is True
    assert env.check("pos:3110,3330,1") is False
    assert env.check("plane:0") is True
    assert env.check("plane:1") is False
    assert env.check("object_state:door=close") is True
    assert env.check("object_state:door=open") is False
    assert env.check("reward") is None

    talk = step(
        "talk",
        StepKind.TALK,
        target="Veronica",
        world=(3110, 3330, 0),
        tolerance=2.0,
    )
    assert env.execute(talk) is True
    assert mouse.clicks[-1] == (120, 240, "left")

    # An already open door matches Close and must not be clicked closed.
    before = len(mouse.clicks)
    already_open = step(
        "door",
        StepKind.INTERACT_OBJECT,
        target="Door",
        action="Open",
        world=(3110, 3330, 0),
        tolerance=2.0,
    )
    assert env.execute(already_open) is True
    assert len(mouse.clicks) == before

    loot = step(
        "loot",
        StepKind.LOOT,
        target="Fish food",
        world=(3110, 3330, 0),
        tolerance=2.0,
    )
    assert env.execute(loot) is True
    assert mouse.clicks[-1] == (50, 60, "left")


def test_live_inventory_click_uses_mouse_tab_and_slot() -> None:
    snap = _snapshot()
    feed = FakeFeed(snap)
    ctx = FakeCtx(feed)
    mouse = FakeMouse()
    env = LiveQuestEnvironment(ctx, feed=feed, mouse=mouse, log=ctx.log)
    item = step("use", StepKind.CLICK_ITEM, item="Poison")
    assert env.execute(item) is True
    # First click opens the inventory tab (fixed classic 639,181), then slot 0.
    assert mouse.clicks[0] == (639, 181, "left")
    assert len(mouse.clicks) == 2
    assert abs(mouse.clicks[1][0] - 578) <= 2
    assert abs(mouse.clicks[1][1] - 230) <= 2
    assert env._inventory_slot(snap, "fish") == 1


def test_blue_dialogue_rows_ignore_top_header_text() -> None:
    # Resizable Tutorial Island "Moving on" hint has a blue header near the
    # top of the panel but no clickable continue/choice row below it.
    frame = np.zeros((503, 765, 3), dtype=np.uint8)
    frame[400:503, 12:500] = (100, 160, 200)  # tall parchment panel
    cv2.line(frame, (200, 425), (330, 425), (255, 140, 0), 3)  # header
    ctx = FakeCtx(FakeFeed(_snapshot()))
    env = LiveQuestEnvironment(ctx, feed=ctx.feed, log=ctx.log)
    assert env._blue_option_rows(frame, (12, 405, 501, 503)) == []
    # A lower blue row (choice/Continue) is still detected.
    cv2.line(frame, (240, 485), (400, 485), (255, 140, 0), 3)
    rows = env._blue_option_rows(frame, (12, 405, 501, 503))
    assert rows
    assert abs(rows[0][1] - 485) <= 3


def test_parser_reads_widget_export() -> None:
    snap = parse_snapshot(
        {
            "plugin": "target-lens",
            "ts": int(time.time() * 1000),
            "game_state": "LOGGED_IN",
            "canvas": {"w": 765, "h": 503, "resized": True},
            "widgets": [
                {
                    "id": 217,
                    "group": 217,
                    "child": 6,
                    "index": 0,
                    "text": "Click here to continue",
                    "bounds": [10, 400, 300, 20],
                }
            ],
        }
    )
    assert snap is not None
    assert snap.widgets is not None and len(snap.widgets) == 1
    widget = snap.widgets[0]
    assert widget.group == 217
    assert widget.text == "Click here to continue"
    assert widget.bounds == (10, 400, 300, 20)
    legacy = parse_snapshot(
        {
            "plugin": "target-lens",
            "ts": int(time.time() * 1000),
            "game_state": "LOGGED_IN",
            "canvas": {"w": 765, "h": 503},
        }
    )
    assert legacy is not None and legacy.widgets is None


def test_live_widget_dialogue_options_and_continue() -> None:
    npc_text = FeedWidget(
        widget_id=15138822,
        group=231,
        child=6,
        index=0,
        text="Welcome back. Click here to continue",
        bounds=(12, 520, 500, 120),
    )
    hint_only = FeedWidget(
        widget_id=12648450,
        group=193,
        child=2,
        index=0,
        text="Moving on It's time to meet your first instructor.",
        bounds=(12, 520, 500, 120),
    )
    snap = _snapshot(widgets=(npc_text,), player=FeedPlayer())
    ctx = FakeCtx(FakeFeed(snap))
    env = LiveQuestEnvironment(ctx, feed=ctx.feed, log=ctx.log)
    modal, rows = env._dialogue_state(np.zeros((503, 765, 3), dtype=np.uint8), snap)
    assert modal is True
    assert rows == [(262, 580)]
    assert env.check("widget_text:click here to continue") is True
    assert env.check("widget_text:survival instructor") is False

    hint_snap = _snapshot(widgets=(hint_only,), player=FeedPlayer())
    modal, rows = env._dialogue_state(
        np.zeros((503, 765, 3), dtype=np.uint8), hint_snap
    )
    assert modal is False
    assert rows == []

    option_a = FeedWidget(
        widget_id=1,
        group=219,
        child=1,
        index=1,
        text="Yes, I'll help.",
        bounds=(20, 560, 400, 18),
    )
    option_b = FeedWidget(
        widget_id=2,
        group=219,
        child=2,
        index=2,
        text="No thanks.",
        bounds=(20, 590, 400, 18),
    )
    option_snap = _snapshot(widgets=(npc_text, option_b, option_a), player=FeedPlayer())
    modal, rows = env._dialogue_state(
        np.zeros((503, 765, 3), dtype=np.uint8), option_snap
    )
    assert modal is True
    assert rows == [(220, 569), (220, 599)]


def test_live_dialogue_click_uses_widget_row_then_closes() -> None:
    npc = FeedWidget(
        widget_id=1,
        group=231,
        child=6,
        index=0,
        text="Hello there.",
        bounds=(12, 520, 500, 80),
    )
    cont = FeedWidget(
        widget_id=2,
        group=193,
        child=2,
        index=0,
        text="Click here to continue",
        bounds=(100, 600, 300, 20),
    )
    open_snap = _snapshot(widgets=(npc, cont), player=FeedPlayer())
    closed_snap = _snapshot(widgets=(), player=FeedPlayer())
    feed = FakeFeed([open_snap, open_snap, closed_snap, closed_snap])
    ctx = FakeCtx(feed)
    mouse = FakeMouse()
    env = LiveQuestEnvironment(ctx, feed=feed, mouse=mouse, log=ctx.log)
    env._grab = lambda: np.zeros((503, 765, 3), dtype=np.uint8)  # type: ignore[method-assign]
    converse = step(
        "conv", StepKind.CONVERSATION, options=(1,), max_clicks=4, timeout=2.0
    )
    assert env.execute(converse) is True
    assert mouse.clicks and mouse.clicks[0][0] == 250 and mouse.clicks[0][1] == 610


def test_live_dialogue_state_prefers_blue_rows_over_chat_tab_chrome() -> None:
    # Regression: resizable RuneLite keeps a dark chat-tab strip below the
    # dialogue panel.  A blue "Click here to continue"/option row must still
    # classify the panel as active dialogue.
    frame = np.zeros((503, 765, 3), dtype=np.uint8)
    # Parchment panel (HSV hue ~20, sat ~60, val ~190) in the chat zone.
    parchment = (100, 160, 200)
    frame[310:450, 12:500] = parchment
    # Dark strip below the panel (like the chat tabs row).
    frame[455:490, 12:535] = (20, 20, 20)
    # Bright blue clickable row inside the panel.
    cv2.line(frame, (240, 420), (400, 420), (255, 140, 0), 3)
    ctx = FakeCtx(FakeFeed(_snapshot()))
    env = LiveQuestEnvironment(ctx, feed=ctx.feed, log=ctx.log)
    modal, rows = env._dialogue_state(frame, _snapshot())
    assert modal is True
    assert rows
    assert abs(rows[0][1] - 420) <= 3


def test_blue_dialogue_option_rows_are_detected_in_order() -> None:
    frame = np.zeros((503, 765, 3), dtype=np.uint8)
    # HSV hue ~93 (cyan-blue option text) passes the blue option mask.
    colour = (255, 140, 0)
    cv2.line(frame, (30, 380), (220, 380), colour, 3)
    cv2.line(frame, (30, 430), (220, 430), colour, 3)
    ctx = FakeCtx(FakeFeed(_snapshot()))
    env = LiveQuestEnvironment(ctx, feed=ctx.feed, log=ctx.log)
    rows = env._blue_option_rows(frame, (10, 300, 500, 480))
    assert len(rows) == 2
    assert rows[0][1] < rows[1][1]
    assert 360 <= rows[0][1] <= 400
    assert 410 <= rows[1][1] <= 450


def test_live_conversation_clicks_scripted_option_row() -> None:
    snap = _snapshot()
    feed = FakeFeed(snap)
    ctx = FakeCtx(feed)
    mouse = FakeMouse()
    env = LiveQuestEnvironment(ctx, feed=feed, mouse=mouse, log=ctx.log)
    frame = np.zeros((503, 765, 3), dtype=np.uint8)
    env._grab = lambda: frame  # type: ignore[method-assign]
    states = [(True, [(100, 350), (100, 390)]), (False, [])]

    def dialogue_state(
        _frame: Any, _snapshot: Any
    ) -> tuple[bool | None, list[tuple[int, int]]]:
        return states.pop(0)

    env._dialogue_state = dialogue_state  # type: ignore[method-assign]
    converse = step(
        "conv",
        StepKind.CONVERSATION,
        options=(2,),
        max_clicks=4,
    )
    assert env.execute(converse) is True
    assert mouse.clicks == [(100, 390, "left")]


def test_live_conversation_reports_failure_when_dialogue_sticks() -> None:
    snap = _snapshot()
    feed = FakeFeed(snap)
    ctx = FakeCtx(feed)
    mouse = FakeMouse()
    env = LiveQuestEnvironment(ctx, feed=feed, mouse=mouse, log=ctx.log)
    frame = np.zeros((503, 765, 3), dtype=np.uint8)
    env._grab = lambda: frame  # type: ignore[method-assign]
    env._dialogue_state = lambda _frame, _snapshot: (True, [(100, 350)])  # type: ignore[method-assign]
    converse = step(
        "conv", StepKind.CONVERSATION, options=(), max_clicks=2, timeout=0.01
    )
    assert env.execute(converse) is False
    assert any("still open" in line for line in ctx.logs)


def test_live_minimap_walk_uses_canvas_anchored_minimap_center() -> None:
    from opencvbot import webwalk

    snap = _snapshot(
        player=FeedPlayer(name="Tester", world_x=3098, world_y=3107, plane=0),
        canvas_w=765,
        canvas_h=651,
        canvas_screen=(-1769, -28),
        is_resized=True,
        camera_yaw=8015,
    )
    feed = FakeFeed(snap)
    ctx = FakeCtx(feed)
    mouse = FakeMouse()
    env = LiveQuestEnvironment(ctx, feed=feed, mouse=mouse, log=ctx.log)
    original_click = env._click_left

    def click_then_stop(x: int, y: int) -> bool:
        result = original_click(x, y)
        ctx.stop_event.set()
        return result

    env._click_left = click_then_stop  # type: ignore[method-assign]
    env._walk_minimap(3101, 3095, 0, 3.0, 5.0)
    assert len(mouse.clicks) == 1
    expected_x, expected_y = webwalk.minimap_click_point(
        (3098, 3107),
        (3101, 3095),
        8015,
        765,
        651,
        layout="resizable",
        canvas_offset=(0, 0),
        canvas_size=(765, 651),
    )
    assert mouse.clicks[0][:2] == (-1769 + expected_x, -28 + expected_y)
    # Old non-canvas-anchored geometry used (width-110, 110) and missed.
    old_x, old_y = webwalk.minimap_click_point(
        (3098, 3107), (3101, 3095), 8015, 765, 651, layout="resizable"
    )
    assert (expected_x, expected_y) != (old_x, old_y)


def test_live_visible_door_clicks_directly_without_stale_world_walk() -> None:
    door = FeedObject(
        obj_id=10,
        name="Door",
        kind="game",
        world_x=3098,
        world_y=3107,
        plane=0,
        distance=3,
        actions=("Open",),
        screen_hit=(500, 300),
        category="door",
    )
    snap = _snapshot(
        player=FeedPlayer(name="Tester", world_x=3094, world_y=3106, plane=0),
        objects=(door,),
    )
    feed = FakeFeed(snap)
    ctx = FakeCtx(feed)
    mouse = FakeMouse()
    env = LiveQuestEnvironment(ctx, feed=feed, mouse=mouse, log=ctx.log)
    walked: list[Any] = []
    env.walk_to = lambda *args, **kwargs: walked.append((args, kwargs)) or True  # type: ignore[method-assign]
    door_step = step(
        "door",
        StepKind.INTERACT_OBJECT,
        target="Door",
        action="Open",
        # Deliberately a stale/guessed coordinate far from the live door.
        world=(3095, 3101, 0),
        tolerance=2.0,
    )
    assert env.execute(door_step) is True
    assert walked == []
    assert mouse.clicks[-1] == (500, 300, "left")


def test_live_execute_walks_to_step_world_when_target_not_visible() -> None:
    snap = _snapshot()
    feed = FakeFeed(snap)
    ctx = FakeCtx(feed)
    mouse = FakeMouse()
    env = LiveQuestEnvironment(ctx, feed=feed, mouse=mouse, log=ctx.log)
    walked: list[tuple[Any, ...]] = []

    def walk_to(
        x: int, y: int, plane: int, *, tolerance: float, timeout: float
    ) -> bool:
        walked.append((x, y, plane, tolerance, timeout))
        return True

    env.walk_to = walk_to  # type: ignore[method-assign]
    talk = step(
        "talk",
        StepKind.TALK,
        target="Veronica",
        world=(3120, 3330, 0),
        tolerance=2.0,
        timeout=10.0,
    )
    assert env.execute(talk) is False
    assert walked and walked[0][:3] == (3120, 3330, 0)
    assert walked[0][4] >= 45.0
    assert mouse.clicks == []


def test_questing_runner_warns_and_stops_without_feed() -> None:
    logs: list[str] = []
    ctx = BotRunContext(
        hwnd=1,
        background=True,
        stop_event=threading.Event(),
        log=logs.append,
        rng=random.Random(1),
        policy=AntibanPolicy(),
        feed=FakeFeed(None),
    )
    tally = run({"quest": "Romeo & Juliet"}, ctx)
    assert tally.actions == 0
    assert any("Target Lens plugin is not active" in line for line in logs)
    assert any(
        "questing needs the live read-only Target Lens feed" in line for line in logs
    )

    logs.clear()
    tally = run({"quest": "not a quest"}, ctx)
    assert tally.actions == 0
    assert any("unknown quest" in line for line in logs)


def test_questing_spec_registers_quest_picker() -> None:
    assert SPEC.id == "questing"
    assert SPEC.name == "Questing"
    fields = {f.key: f for f in SPEC.options}
    assert fields["quest"].kind == "choice"
    assert fields["quest"].default == "Romeo & Juliet"
    assert fields["quest"].resolved_choices() == [
        "Tutorial Island",
        "Ernest the Chicken",
        "Romeo & Juliet",
    ]
    assert callable(SPEC.runner)
    assert SPEC.antiban_details
