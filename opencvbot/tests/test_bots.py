"""Tests for opencvbot.bots (registry, option choices, tree candidates)."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pytest

from opencvbot.bots import get_spec, list_specs
from opencvbot.bots.base import (
    TREE_WORDS,
    monster_word_choices,
    tree_word_choices,
)
from opencvbot.bots.woodcutting import tree_candidates

FIXTURES = Path(__file__).parent / "fixtures"


def test_registry_lists_the_bots_and_their_options() -> None:
    specs = list_specs()
    assert [spec.id for spec in specs] == [
        "combat",
        "woodcutting",
        "fishing",
        "travel",
        "questing",
    ]
    assert get_spec("combat") is specs[0]
    combat = get_spec("combat")
    assert combat.name == "Combat Fighter"
    combat_keys = {field.key for field in combat.options}
    wood_keys = {field.key for field in get_spec("woodcutting").options}
    fishing_keys = {field.key for field in get_spec("fishing").options}
    travel_keys = {field.key for field in get_spec("travel").options}
    assert combat_keys == {
        "monster",
        "pickup_loot",
        "loot_items",
        "wait_for_loot",
        "loot_wait_seconds",
        "bank_after_kills",
        "kill_radius",
        "rotate_camera_start",
    }
    radius = next(f for f in get_spec("combat").options if f.key == "kill_radius")
    assert radius.default == "8"
    monster = next(f for f in get_spec("combat").options if f.key == "monster")
    assert monster.kind == "text" and monster.default == "goblin"
    assert "bank_macro" not in combat_keys
    bank_after_kills = next(
        f for f in get_spec("combat").options if f.key == "bank_after_kills"
    )
    assert bank_after_kills.default == "25"
    assert "loot_mode" not in combat_keys
    assert wood_keys == {
        "tree_word",
        "search_radius",
        "bank_when_full",
        "rotate_camera_start",
    }
    assert fishing_keys == {"spot_action", "bank_when_full", "rotate_camera_start"}
    assert travel_keys == {"route", "repeat"}
    for spec in specs:
        assert spec.name and spec.tagline and spec.description and callable(spec.runner)
        for field in spec.options:
            if field.kind == "choice":
                assert isinstance(field.resolved_choices(), list)


def test_run_timer_tracks_active_and_antiban_time() -> None:
    from opencvbot.antiban import RunTimer
    from opencvbot.bot import BotStats
    from opencvbot.bots.base import Tally

    timer = RunTimer()
    assert timer.start(now=100.0) == 100.0
    assert timer.times(now=105.0) == (5.0, 5.0, 0.0)
    timer.begin_pause(now=106.0)
    timer.begin_pause(now=108.0)  # nested pause (e.g. break around login)
    assert timer.times(now=110.0) == (10.0, 6.0, 4.0)
    assert timer.end_pause(now=112.0) == 0.0
    assert timer.times(now=112.0) == (12.0, 6.0, 6.0)
    assert timer.end_pause(now=115.0) == 9.0
    assert timer.times(now=120.0) == (20.0, 11.0, 9.0)
    assert timer.elapsed(now=120.0) == 20.0
    assert timer.active(now=120.0) == 11.0
    assert timer.antiban(now=120.0) == 9.0

    stats_summary = BotStats(attacks=2, timer=timer).summary(now=120.0)
    assert "elapsed=20.0s active=11.0s antiban=9.0s" in stats_summary
    tally_summary = Tally(label="chops", actions=3, timer=timer).summary(now=120.0)
    assert "elapsed=20.0s active=11.0s antiban=9.0s" in tally_summary

    # Scheduled-break countdown is exposed by the shared timer.
    assert timer.break_remaining(now=120.0) is None
    timer.begin_break(90.0, now=120.0)
    assert timer.break_remaining(now=120.0) == 90.0
    assert timer.break_remaining(now=150.0) == 60.0
    assert timer.break_remaining(now=220.0) == 0.0
    timer.end_break()
    assert timer.break_remaining(now=220.0) is None
    timer.begin_break(30.0, now=220.0)
    timer.start(now=300.0)
    assert timer.break_remaining(now=300.0) is None


def test_normal_sleeps_stay_active_while_explicit_antiban_sleep_is_inactive(
    monkeypatch,
) -> None:
    import random
    import threading

    import opencvbot.bots.base as base_mod
    from opencvbot.antiban import AntibanPolicy, RunTimer
    from opencvbot.bot import GoblinBot
    from opencvbot.bots.base import BotRunContext

    clock = {"now": 100.0}
    monkeypatch.setattr(base_mod.time, "monotonic", lambda: clock["now"])
    monkeypatch.setattr(
        base_mod.time,
        "sleep",
        lambda seconds: clock.__setitem__(
            "now", clock["now"] + max(0.0, float(seconds))
        ),
    )
    timer = RunTimer()
    timer.start(now=100.0)
    ctx = BotRunContext(
        hwnd=1,
        background=True,
        stop_event=threading.Event(),
        log=lambda _message: None,
        rng=random.Random(1),
        policy=AntibanPolicy(),
        timer=timer,
    )
    ctx.stopping = lambda: False  # type: ignore[method-assign]
    assert ctx.sleep(2.0) is True
    elapsed, active, antiban = timer.times(now=clock["now"])
    assert (elapsed, active, antiban) == pytest.approx((2.0, 2.0, 0.0))
    assert ctx.antiban_sleep(3.0) is True
    elapsed, active, antiban = timer.times(now=clock["now"])
    assert (elapsed, active, antiban) == pytest.approx((5.0, 2.0, 3.0))

    bot = object.__new__(GoblinBot)
    bot.timer = timer
    bot._stopping = lambda: False  # type: ignore[method-assign]
    assert bot._sleep(1.0) is True
    assert timer.times(now=clock["now"]) == pytest.approx((6.0, 3.0, 3.0))
    assert bot._antiban_sleep(2.0) is True
    assert timer.times(now=clock["now"]) == pytest.approx((8.0, 3.0, 5.0))


def test_progress_callbacks_forward_meaningful_work_without_changing_stats() -> None:
    import random
    import threading

    from opencvbot.antiban import AntibanPolicy
    from opencvbot.bot import BotStats, GoblinBot
    from opencvbot.bots.base import BotRunContext

    calls: list[tuple[str, dict[str, object]]] = []
    ctx = BotRunContext(
        hwnd=1,
        background=False,
        stop_event=threading.Event(),
        log=lambda _message: None,
        rng=random.Random(1),
        policy=AntibanPolicy(),
        progress=lambda note, fields: calls.append((note, dict(fields))),
    )
    ctx.record_progress("chop", {"chops": 2})
    assert calls == [("chop", {"chops": 2})]

    bot = object.__new__(GoblinBot)
    bot.stats = BotStats(attacks=1)
    bot._kills_since_bank = 0
    bot._progress_callback = ctx.record_progress
    bot._record_kill()
    assert bot.stats.kills == 1
    assert calls[-1] == ("kill", {"kills": 1, "attacks": 1})

    def broken_progress(_note: str, _fields: object) -> None:
        raise RuntimeError("telemetry down")

    bot._progress_callback = broken_progress
    bot._record_kill()
    assert bot.stats.kills == 2


def test_combat_runner_passes_bound_feed_to_bot(monkeypatch) -> None:
    import random
    import threading
    import types

    import opencvbot.bots.combat as combat_mod
    from opencvbot.antiban import AntibanPolicy
    from opencvbot.bot import BotStats
    from opencvbot.bots.base import BotRunContext
    from opencvbot.hover import ATTACK_LABEL

    captured: dict[str, object] = {}

    class FakeCapture:
        def __enter__(self):
            return self

        def __exit__(self, *_exc: object) -> bool:
            return False

        def grab(self):
            raise AssertionError("not grabbing in this test")

    class FakeMouse:
        pass

    class FakeBot:
        def __init__(self, **kwargs: object) -> None:
            captured.update(kwargs)

        def run(self, **_kwargs: object) -> BotStats:
            return BotStats(attacks=1, kills=1)

    monkeypatch.setattr(combat_mod, "GoblinBot", FakeBot)
    monkeypatch.setattr(combat_mod, "make_input", lambda _ctx: (FakeMouse(), False))
    monkeypatch.setattr(combat_mod.win32, "WindowCapture", lambda _hwnd: FakeCapture())
    monkeypatch.setattr(
        combat_mod.win32, "get_client_rect", lambda _hwnd: (0, 0, 765, 503)
    )
    monkeypatch.setattr(
        combat_mod,
        "HoverVerifier",
        lambda *a, **k: types.SimpleNamespace(labels=lambda: {ATTACK_LABEL}),
    )
    monkeypatch.setattr(combat_mod, "GoblinVision", lambda *a, **k: object())
    monkeypatch.setattr(combat_mod, "monster_loot_names", lambda _monster: [])
    sentinel = object()
    ctx = BotRunContext(
        hwnd=123,
        background=True,
        stop_event=threading.Event(),
        log=lambda _message: None,
        rng=random.Random(1),
        policy=AntibanPolicy(),
        feed=sentinel,
    )
    stats = combat_mod.run(
        {
            "monster": "goblin",
            "pickup_loot": False,
            "wait_for_loot": False,
            "bank_after_kills": "0",
            "kill_radius": "8",
            "rotate_camera_start": False,
        },
        ctx,
    )
    assert captured["target_feed"] is sentinel
    assert stats.kills == 1


def test_hover_word_choices_are_categorised() -> None:
    from opencvbot.hover import ANY_MONSTER

    monsters = monster_word_choices()
    trees = tree_word_choices()
    assert monsters[0] == ANY_MONSTER
    assert "goblin" in monsters
    assert "attack" not in monsters
    assert "oak" not in monsters and "tree" not in monsters and "coins" not in monsters
    assert "chop" not in monsters and "chop" not in trees
    assert {"oak", "tree"} <= set(trees)
    assert {
        "willow",
        "maple",
        "yew",
        "magic",
        "redwood",
        "teak",
        "mahogany",
        "arctic pine",
        "blisterwood",
        "jungle",
    } <= set(trees)
    assert "goblin" not in trees
    assert set(trees) <= TREE_WORDS | {w for w in trees if "tree" in w}


def test_run_context_long_break_forwards_login_logout_cycle(monkeypatch) -> None:
    import random
    import threading

    import opencvbot.login as login_module
    from opencvbot.antiban import AntibanPolicy
    from opencvbot.bots.base import BotRunContext

    calls: dict[str, object] = {}
    break_state: dict[str, object] = {}

    def fake_break(hwnd: int, seconds: float, **kwargs: object) -> bool:
        calls.update({"hwnd": hwnd, "seconds": seconds, "kwargs": kwargs})
        break_state["remaining"] = ctx.timer.break_remaining()
        return True

    monkeypatch.setattr(login_module, "logout_login_break", fake_break)
    ctx = BotRunContext(
        hwnd=4321,
        background=True,
        stop_event=threading.Event(),
        log=lambda _message: None,
        rng=random.Random(1),
        policy=AntibanPolicy(),
    )
    assert ctx.long_break(90.0, feed="FEED") is True
    assert calls["hwnd"] == 4321 and calls["seconds"] == 90.0
    assert isinstance(break_state["remaining"], float)
    assert 0.0 < float(break_state["remaining"]) <= 90.0
    assert ctx.timer.break_remaining() is None
    kwargs = calls["kwargs"]
    assert isinstance(kwargs, dict)
    assert kwargs["sleep"] == ctx.sleep
    assert kwargs["background"] is True
    assert kwargs["feed"] == "FEED"
    assert kwargs["stop_event"] is ctx.stop_event
    assert kwargs["stop_fn"] == ctx.stopping


def test_combat_long_break_uses_shared_logout_login_helper(monkeypatch) -> None:
    import random
    import threading

    import opencvbot.login as login_module
    from opencvbot.antiban import AntibanPolicy
    from opencvbot.bot import GoblinBot

    calls: dict[str, object] = {}

    def fake_break(hwnd: int, seconds: float, **kwargs: object) -> bool:
        calls.update({"hwnd": hwnd, "seconds": seconds, "kwargs": kwargs})
        return True

    monkeypatch.setattr(login_module, "logout_login_break", fake_break)
    bot = object.__new__(GoblinBot)
    bot.hwnd = 4321
    bot.require_foreground = False  # background input mode
    bot.feed = "FEED"
    bot.rng = random.Random(1)
    bot.policy = AntibanPolicy()
    bot.stop_event = threading.Event()
    bot._stopping = lambda: False
    bot._sleep = lambda _seconds: True
    bot.log = lambda _message: None
    assert bot._take_long_break(45.0) is True
    assert calls["hwnd"] == 4321 and calls["seconds"] == 45.0
    kwargs = calls["kwargs"]
    assert isinstance(kwargs, dict)
    assert kwargs["sleep"] == bot._sleep
    assert kwargs["background"] is True
    assert kwargs["feed"] == "FEED"
    assert kwargs["stop_event"] is bot.stop_event
    assert kwargs["stop_fn"] == bot._stopping

    bot._last_combat_at = 100.0
    quiet = type("Snap", (), {"logged_in": True, "player": None, "npcs": ()})()
    assert bot._long_break_blocked(quiet, now=105.0) is True
    assert bot._long_break_blocked(quiet, now=119.0) is True
    assert bot._long_break_blocked(quiet, now=121.0) is False
    fighting = type(
        "Snap",
        (),
        {
            "logged_in": True,
            "player": type("P", (), {"targeting_index": 7})(),
            "npcs": (),
        },
    )()
    assert bot._long_break_blocked(fighting, now=121.0) is True


def test_combat_auto_bank_runs_after_configured_kills() -> None:
    import random

    from opencvbot.banking import DRAYNOR_BANK
    from opencvbot.bot import BotStats, GoblinBot

    calls: list[object] = []
    logs: list[str] = []
    bot = object.__new__(GoblinBot)
    bot.bank_after_kills = 2
    bot._kills_since_bank = 0
    bot._bank_disabled = False
    bot._bank_retry_at = 0.0
    bot.stats = BotStats()
    bot._focus_ok = lambda: True
    bot._stopping = lambda: False
    bot.rng = random.Random(1)
    bot.log = logs.append
    bot.feed = type("F", (), {"read": staticmethod(lambda: None)})()
    bot._choose_bank = lambda _snapshot: (DRAYNOR_BANK, 189.5)  # type: ignore[method-assign]
    bot._try_auto_bank = lambda bank: calls.append(bank) or True  # type: ignore[method-assign]

    assert bot._bank_due() is False
    bot._record_kill()
    assert bot.stats.kills == 1 and bot._kills_since_bank == 1
    assert bot._try_bank() is False and calls == []
    bot._record_kill()
    assert bot._bank_due() is True
    assert bot._try_bank() is True
    assert calls == [DRAYNOR_BANK]
    assert bot._kills_since_bank == 0
    assert any(
        "banking: 2/2 kills reached - nearest bank Draynor" in line for line in logs
    )
    assert any("dynamic trip" in line for line in logs)
    assert bot._try_bank() is False

    # 0 disables automatic banking.
    bot.bank_after_kills = 0
    bot._kills_since_bank = 5
    assert bot._bank_due() is False


def test_combat_window_move_refreshes_mouse_and_resets_caches() -> None:
    from opencvbot.bot import GoblinBot

    refreshed: list[bool] = []
    logs: list[str] = []
    bot = object.__new__(GoblinBot)
    bot.mouse = type(
        "M", (), {"refresh_geometry": lambda self: refreshed.append(True)}
    )()
    bot.log = logs.append
    bot._unreachable = [(1.0, 2.0, 99.0)]
    bot._rejected = [(3.0, 4.0, 99.0)]
    bot._last_window_rect = None

    assert bot._note_window_geometry((8, 3, 1046, 534)) is False
    assert bot._note_window_geometry((8, 3, 1046, 534)) is False
    assert refreshed == [] and logs == []
    assert bot._note_window_geometry((2563, 1291, 804, 534)) is True
    assert refreshed == [True]
    assert bot._unreachable == [] and bot._rejected == []
    assert any(
        "window geometry changed to 804x534 at (2563,1291)" in line for line in logs
    )
    assert bot._note_window_geometry((2563, 1291, 804, 534)) is False


def test_combat_fixed_layout_disables_auto_banking_once() -> None:
    from opencvbot.bot import GoblinBot

    logs: list[str] = []
    bank_calls: list[object] = []
    bot = object.__new__(GoblinBot)
    bot.bank_after_kills = 2
    bot._kills_since_bank = 2
    bot._bank_disabled = False
    bot._bank_retry_at = 0.0
    bot.hwnd = 123
    bot.layout = "auto"
    bot._focus_ok = lambda: True
    bot._refresh_offset = lambda: (0, 0, 804, 534)  # classic fixed client
    bot.log = logs.append
    bot._choose_bank = lambda _snap: bank_calls.append("choose")  # type: ignore[method-assign]

    assert bot._try_bank() is False
    assert bot._bank_disabled is True
    assert bank_calls == []
    assert bot._bank_due() is False
    disabled = [line for line in logs if line.startswith("banking: disabled")]
    assert len(disabled) == 1
    assert "resizable layout, got 'fixed'" in disabled[0]
    assert "bank_after_kills = 0" in disabled[0]
    logs.clear()
    assert bot._try_bank() is False and logs == [] and bank_calls == []


def test_combat_wait_for_loot_and_right_click_take(monkeypatch) -> None:
    import random
    import time

    from opencvbot.antiban import AntibanPolicy
    from opencvbot.bot import BotStats, GoblinBot

    class FakeMouse:
        def __init__(self) -> None:
            self.buttons: list[str] = []
            self.clicks: list[tuple[int, int, str]] = []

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

    bot = object.__new__(GoblinBot)
    bot.policy = AntibanPolicy()
    bot.rng = random.Random(3)
    bot.mouse = FakeMouse()
    bot.wait_for_loot = True
    bot.pickup_loot = True
    bot.loot_wait_seconds = 4.0
    bot.stats = BotStats()
    bot._sleep = lambda _seconds: True
    bot._stopping = lambda: False
    assert bot._click_loot_at(500, 300, 100, 50, 1000, 700) is True
    assert bot.mouse.buttons == ["right"]
    assert len(bot.mouse.clicks) == 1
    mx, my, button = bot.mouse.clicks[0]
    assert button == "left" and 512 <= mx <= 522 and 323 <= my <= 331

    # Waiting for loot polls until drops appear, then checks once more and exits.
    calls: list[int] = []

    def fake_loot(_kx: int, _ky: int, _w: int, _h: int) -> None:
        calls.append(1)
        if len(calls) == 3:
            bot.stats.loots += 1

    bot._try_loot = fake_loot
    bot.loot_wait_seconds = 0.25
    started = time.monotonic()
    bot._wait_and_loot(100, 100, 800, 600)
    assert len(calls) >= 4 and bot.stats.loots == 1
    assert time.monotonic() - started < 2.0
    # Options parse/save checked by registry and GUI tests; default timeout 5 s.
    assert bot.loot_wait_seconds >= 0


def test_typed_monster_uses_generic_attack_hover_word() -> None:
    from opencvbot.bot import GoblinBot
    from opencvbot.hover import ATTACK_LABEL, DEFAULT_HOVER_DIR, HoverVerifier

    verifier = HoverVerifier(DEFAULT_HOVER_DIR)

    def make_bot(monster: str) -> GoblinBot:
        return GoblinBot(
            hwnd=1,
            capture=None,  # type: ignore[arg-type]
            mouse=None,  # type: ignore[arg-type]
            vision=None,  # type: ignore[arg-type]
            verifier=verifier,
            scanner=None,  # type: ignore[arg-type]
            monster=monster,
            pickup_loot=False,
            use_plugin_feed=False,
        )

    typed = make_bot("Cow")
    assert typed.monster == "cow"
    assert typed.target_label == "cow"  # feed name filter keeps the typed NPC
    assert typed.hover_label == ATTACK_LABEL  # no cow.png -> generic Attack word
    assert typed._verify_labels() == (ATTACK_LABEL,)

    dedicated = make_bot("goblin")
    assert dedicated.hover_label == "goblin"
    assert dedicated._verify_labels() == ("goblin",)

    any_bot = make_bot("any attackable monster")
    assert any_bot.target_label == ATTACK_LABEL
    assert any_bot.hover_label == ATTACK_LABEL


def test_occasional_camera_rotation_uses_arrow_keys_no_pitch(monkeypatch) -> None:
    import random as _random
    import time as _time

    import opencvbot.bot as bot_module
    from opencvbot import input as wininput
    from opencvbot.bot import (
        OCCASIONAL_CAMERA_INTERVAL,
        OCCASIONAL_CAMERA_MAX_ROTATION_DEG,
        BotStats,
        GoblinBot,
    )

    state = {"yaw": 15000, "fg": 999}
    key_events: list[tuple[str, int]] = []
    key_down_at: dict[int, float] = {}
    units_per_deg = 16384.0 / 360.0

    def fake_key_down(key: int) -> None:
        key_events.append(("down", key))
        key_down_at[key] = _time.monotonic()

    def fake_key_up(key: int) -> None:
        key_events.append(("up", key))
        held = max(0.0, _time.monotonic() - key_down_at.get(key, _time.monotonic()))
        # Live-calibrated arrow-key turn speed is ~100 deg/s; right arrow
        # increases the 14-bit camera yaw, left decreases it.
        delta = held * 100.0 * units_per_deg
        if key == wininput.VK_RIGHT:
            state["yaw"] = round((state["yaw"] + delta) % 16384.0)
        elif key == wininput.VK_LEFT:
            state["yaw"] = round((state["yaw"] - delta) % 16384.0)
        else:
            raise AssertionError(f"unexpected key {key}")

    def fake_focus(hwnd: int) -> bool:
        state["fg"] = int(hwnd)
        return True

    monkeypatch.setattr(bot_module.wininput, "key_down", fake_key_down)
    monkeypatch.setattr(bot_module.wininput, "key_up", fake_key_up)
    monkeypatch.setattr(bot_module.win32, "foreground_window", lambda: state["fg"])
    monkeypatch.setattr(
        bot_module.win32, "is_foreground", lambda hwnd: state["fg"] == int(hwnd)
    )
    monkeypatch.setattr(bot_module.win32, "focus_window", fake_focus)

    logs: list[str] = []
    bot = object.__new__(GoblinBot)
    bot.hwnd = 123
    bot.occasional_camera_rotation = True
    bot._startup_camera_done = True
    bot._camera_rotation_next_at = 0.0
    bot.rng = _random.Random(2)
    bot.stats = BotStats()
    bot.log = logs.append
    bot._focus_ok = lambda: True
    bot._sleep = lambda _seconds: True
    bot._stopping = lambda: False
    bot._current_camera_yaw = lambda: state["yaw"]

    def fail_tilt(*_args: object, **_kwargs: object) -> bool:
        raise AssertionError("occasional rotation must not tilt pitch")

    bot._send_camera_tilt = fail_tilt
    before = _time.monotonic()
    assert bot._maybe_occasional_camera_rotation() is True
    # One continuous key-down/key-up pair (no chunks/gaps = smooth turn).
    assert [phase for phase, _key in key_events] == ["down", "up"]
    keys = {key for _phase, key in key_events}
    assert keys in ({wininput.VK_LEFT}, {wininput.VK_RIGHT})
    # Background mode temporarily focused the game for the key hold and
    # restored the previous foreground window afterwards.
    assert state["fg"] == 999
    direction = 1 if next(iter(keys)) == wininput.VK_RIGHT else -1
    moved = ((state["yaw"] - 15000 + 8192) % 16384) - 8192
    assert moved * direction > 0
    assert abs(moved) / units_per_deg <= OCCASIONAL_CAMERA_MAX_ROTATION_DEG + 5.0
    assert logs and "occasional rotation" in logs[-1]
    assert "arrow key" in logs[-1] and "pitch" not in logs[-1]
    # Re-scheduled far enough in the future for human-like pacing.
    delay = bot._camera_rotation_next_at - _time.monotonic()
    assert OCCASIONAL_CAMERA_INTERVAL[0] - 1.0 <= delay <= OCCASIONAL_CAMERA_INTERVAL[1]
    count = len(key_events)
    assert bot._maybe_occasional_camera_rotation() is False
    assert len(key_events) == count
    assert bot._camera_rotation_next_at - before > 0.0

    # Unchecked option and pre-startup states never press keys.
    bot.occasional_camera_rotation = False
    bot._camera_rotation_next_at = 0.0
    assert bot._maybe_occasional_camera_rotation() is False
    bot.occasional_camera_rotation = True
    bot._startup_camera_done = False
    assert bot._maybe_occasional_camera_rotation() is False
    assert len(key_events) == count


def test_robot_camera_turn_and_patrol_helpers() -> None:
    import random as _random
    import time as _time

    from opencvbot.antiban import AntibanPolicy
    from opencvbot.bot import BotStats, GoblinBot
    from opencvbot.pathing import SearchPath

    calls: list[tuple[int, float]] = []

    class FakeMouse:
        def rotate_camera(self, direction: int, degrees: float) -> bool:
            calls.append((direction, round(degrees, 1)))
            return True

    bot = object.__new__(GoblinBot)
    bot.require_foreground = False  # background mode: posted middle-drag
    bot.mouse = FakeMouse()
    bot._focus_ok = lambda: True
    assert bot._send_camera_turn(1, 0.4) is True
    assert calls == [(1, 40.0)]
    assert bot._send_camera_turn(0, 0.4) is False
    assert bot._send_camera_turn(1, 0.0) is False
    # A paused bot (cursor over the game window) must not post camera drags.
    bot._focus_ok = lambda: False
    assert bot._send_camera_turn(1, 0.4) is False
    assert calls == [(1, 40.0)]

    # Patrol turns gently (~22-36 deg per step), sweeps 12 steps one way then
    # reverses, so a full circle is covered before looking back.
    bot.path = SearchPath(_random.Random(3), policy=AntibanPolicy())
    bot._patrol_step = 0
    bot._empty_looks = 4
    bot._last_steer_log = _time.monotonic()
    bot.rng = _random.Random(2)
    bot.stats = BotStats()
    bot.log = lambda _message: None
    turns: list[tuple[int, float]] = []
    bot._send_camera_turn = lambda d, h: turns.append((d, h)) or True
    for _ in range(13):
        assert bot._patrol_camera() is True
    directions = [d for d, _h in turns]
    base = bot.path.direction or 1
    assert all(0.22 <= h <= 0.36 for _d, h in turns)
    assert directions[:12] == [base] * 12
    assert directions[12] == -base
    assert bot.stats.steers == 13

    # One-time startup ~45 deg player-view camera: 2048 JAU14 (~45 deg,
    # +/- 3 deg = +/-136.5 units), closed-loop in both directions.
    import random as _random
    import re as _re
    import time as _time

    from opencvbot.bot import (
        CAMERA_PITCH_UNITS_PER_DRAG_PX,
        BotStats,
        GoblinBot,
    )
    from opencvbot.plugin_feed import FeedPlayer, FeedSnapshot

    class PitchFeed:
        def __init__(self, pitch: int = 2104) -> None:
            self.pitch = pitch

        def read(self) -> FeedSnapshot:
            return FeedSnapshot(
                timestamp=_time.time(),
                game_state="LOGGED_IN",
                canvas_w=1243,
                canvas_h=781,
                player=FeedPlayer(),
                camera_pitch=self.pitch,
            )

    logs: list[str] = []
    start_drags: list[float] = []
    start_bot = object.__new__(GoblinBot)
    start_bot.rotate_camera_start = True
    start_bot._startup_camera_done = False
    start_bot.rng = _random.Random(5)
    start_bot.stats = BotStats()
    start_bot.require_foreground = True
    start_bot.log = logs.append
    start_bot.feed = PitchFeed(1400)
    start_bot._sleep = lambda _seconds: True

    def fake_tilt(px: float) -> bool:
        start_drags.append(px)
        start_bot.feed.pitch = max(
            160,
            min(
                4160, round(start_bot.feed.pitch + px * CAMERA_PITCH_UNITS_PER_DRAG_PX)
            ),
        )
        return True

    start_bot._send_camera_tilt = fake_tilt
    assert start_bot._rotate_camera_at_start() is True
    match = _re.search(r"target (\d+)", logs[0])
    assert match is not None
    target = int(match.group(1))
    assert 1912 <= target <= 2184  # 2048 +/- 3 degrees (136.5 units)
    assert start_drags and start_drags[0] > 0  # raise from 1400 toward 45 deg
    assert abs(start_bot.feed.pitch - target) <= 60
    assert start_bot.stats.steers == 1
    assert "startup" in logs[0] and "45 deg" in logs[0]
    assert start_bot._startup_camera_done is True
    calls = len(start_drags)
    assert start_bot._rotate_camera_at_start() is False
    assert len(start_drags) == calls

    # A top-down/high camera is lowered back to the ~45 deg player view.
    high_bot = object.__new__(GoblinBot)
    high_bot.rotate_camera_start = True
    high_bot._startup_camera_done = False
    high_bot.rng = _random.Random(5)
    high_bot.stats = BotStats()
    high_bot.require_foreground = True
    high_logs: list[str] = []
    high_bot.log = high_logs.append
    high_bot.feed = PitchFeed(3900)
    high_bot._sleep = lambda _seconds: True
    high_drags: list[float] = []

    def high_tilt(px: float) -> bool:
        high_drags.append(px)
        high_bot.feed.pitch = max(
            160,
            min(
                4160,
                round(high_bot.feed.pitch + px * CAMERA_PITCH_UNITS_PER_DRAG_PX),
            ),
        )
        return True

    high_bot._send_camera_tilt = high_tilt
    assert high_bot._rotate_camera_at_start() is True
    assert high_drags and high_drags[0] < 0
    assert 1912 <= high_bot.feed.pitch <= 2184
    assert "~45 deg" in high_logs[0]

    # Without feed telemetry: only raise (positive drag), never clamp down.
    fallback_drags: list[float] = []
    fallback_bot = object.__new__(GoblinBot)
    fallback_bot.rotate_camera_start = True
    fallback_bot._startup_camera_done = False
    fallback_bot.rng = _random.Random(7)
    fallback_bot.stats = BotStats()
    fallback_bot.require_foreground = True
    fallback_bot.log = lambda _m: None
    fallback_bot._sleep = lambda _seconds: True
    fallback_bot._send_camera_tilt = lambda px: fallback_drags.append(px) or True
    assert fallback_bot._rotate_camera_at_start() is True
    assert len(fallback_drags) == 1 and fallback_drags[0] > 0
    assert 50.0 <= fallback_drags[0] <= 70.0

    # Disabled option never tilts.
    off_bot = object.__new__(GoblinBot)
    off_bot.rotate_camera_start = False
    off_bot._startup_camera_done = True
    off_bot._send_camera_tilt = lambda px: pytest.fail("must not tilt")
    assert off_bot._rotate_camera_at_start() is False
    # A failed tilt (e.g. focus lost) is retried later, not marked done.
    fail_bot = object.__new__(GoblinBot)
    fail_bot.rotate_camera_start = True
    fail_bot._startup_camera_done = False
    fail_bot.rng = _random.Random(6)
    fail_bot.stats = BotStats()
    fail_bot.require_foreground = True
    fail_bot.log = lambda _m: None
    fail_bot._send_camera_tilt = lambda px: False
    assert fail_bot._rotate_camera_at_start() is False
    assert fail_bot._startup_camera_done is False

    # Camera tilt dispatch: background posts down/up tilts; cursor mode does
    # real middle drags from inside the viewport (dy > 0 down, dy < 0 up).
    class TiltMouse:
        def __init__(self) -> None:
            self.tilts: list[tuple[int, float]] = []
            self.drags: list[tuple[int, int, int, int]] = []

        def tilt_camera(self, direction: int, pixels: float) -> bool:
            self.tilts.append((direction, pixels))
            return True

        def middle_drag(self, x: int, y: int, dx: int, dy: int) -> bool:
            self.drags.append((x, y, dx, dy))
            return True

    bg_bot = object.__new__(GoblinBot)
    bg_bot.require_foreground = False
    bg_bot.mouse = TiltMouse()
    bg_bot._focus_ok = lambda: True
    assert bg_bot._send_camera_tilt(120.0) is True
    assert bg_bot._send_camera_tilt(-90.0) is True
    assert bg_bot.mouse.tilts == [(1, 120.0), (-1, 90.0)]
    assert bg_bot._send_camera_tilt(0.0) is False

    fg_bot = object.__new__(GoblinBot)
    fg_bot.require_foreground = True
    fg_bot.mouse = TiltMouse()
    fg_bot.rng = _random.Random(4)
    fg_bot._focus_ok = lambda: True
    fg_bot._refresh_offset = lambda: (100, 50, 1000, 800)
    assert fg_bot._send_camera_tilt(120.0) is True
    (x, y, dx, dy) = fg_bot.mouse.drags[0]
    assert dx == 0 and dy == 120
    assert 560 <= x <= 660 and 194 <= y <= 266
    assert fg_bot._send_camera_tilt(-120.0) is True
    (x, y, dx, dy) = fg_bot.mouse.drags[1]
    assert dx == 0 and dy == -120
    assert 560 <= x <= 660 and 634 <= y <= 698
    fg_bot._focus_ok = lambda: False
    assert fg_bot._send_camera_tilt(120.0) is False
    assert len(fg_bot.mouse.drags) == 2


def test_robot_camera_turn_cursor_mode_uses_arrow_keys(monkeypatch) -> None:
    import opencvbot.bot as bot_mod
    from opencvbot.bot import GoblinBot

    presses: list[tuple[int, float]] = []
    monkeypatch.setattr(
        bot_mod.wininput,
        "press_key",
        lambda key, hold=0.08: presses.append((key, round(hold, 2))),
    )
    import random as _random

    bot = object.__new__(GoblinBot)
    bot.require_foreground = True
    bot.rng = _random.Random(1)
    bot._focus_ok = lambda: True
    assert bot._send_camera_turn(1, 0.30) is True
    assert bot._send_camera_turn(-1, 0.20) is True
    right = [h for k, h in presses if k == bot_mod.wininput.VK_RIGHT]
    left = [h for k, h in presses if k == bot_mod.wininput.VK_LEFT]
    # Eased arrow-key bursts: 4 short holds per turn summing to the whole turn.
    assert len(right) == 4 and len(left) == 4
    assert sum(right) == pytest.approx(0.30, abs=0.02)
    assert sum(left) == pytest.approx(0.20, abs=0.02)
    assert right[0] < max(right) and left[0] < max(left)
    count = len(presses)
    bot._focus_ok = lambda: False
    assert bot._send_camera_turn(1, 0.30) is False
    assert len(presses) == count


def test_background_mode_pauses_when_real_cursor_is_over_the_game(monkeypatch) -> None:
    import opencvbot.bot as bot_mod
    from opencvbot.bot import GoblinBot

    logs: list[str] = []
    bot = object.__new__(GoblinBot)
    bot.require_foreground = False
    bot.hwnd = 1234
    bot._last_focus_log = 0.0
    bot.log = logs.append
    monkeypatch.setattr(bot_mod.win32, "is_cursor_in_window", lambda _hwnd: True)
    assert bot._focus_ok() is False
    assert len(logs) == 1 and "cursor" in logs[0].lower()
    # Throttled: a second immediate check does not spam the log.
    assert bot._focus_ok() is False and len(logs) == 1
    monkeypatch.setattr(bot_mod.win32, "is_cursor_in_window", lambda _hwnd: False)
    assert bot._focus_ok() is True


def test_cursor_in_window_checks_what_is_under_the_cursor(monkeypatch) -> None:
    import types

    from opencvbot import win32

    if not win32.IS_WINDOWS:
        pytest.skip("Windows-only helper")
    monkeypatch.setattr(win32, "get_client_rect", lambda _hwnd: (100, 100, 400, 300))
    monkeypatch.setattr(win32, "cursor_position", lambda: (150, 150))
    state = {"under": 555, "roots": {555: 999, 777: 329336, 329336: 329336}}

    def window_from_point(_point):
        return state["under"]

    def get_ancestor(hwnd, _flag):
        return state["roots"][hwnd]

    fake_user32 = types.SimpleNamespace(
        WindowFromPoint=window_from_point, GetAncestor=get_ancestor
    )
    monkeypatch.setattr(
        win32.ctypes, "windll", types.SimpleNamespace(user32=fake_user32)
    )
    # Cursor over a covering full-screen app (different root) -> not ours.
    assert win32.is_cursor_in_window(329336) is False
    # Cursor over RuneLite's own window -> ours -> background bot pauses.
    state["under"] = 777
    assert win32.is_cursor_in_window(329336) is True
    # Outside the client rectangle at all.
    monkeypatch.setattr(win32, "cursor_position", lambda: (900, 900))
    assert win32.is_cursor_in_window(329336) is False


def test_tree_candidates_find_canopies_in_real_scene() -> None:
    frame = cv2.imread(str(FIXTURES / "woodcutting_scene.jpg"), cv2.IMREAD_COLOR)
    assert frame is not None and frame.shape == (1032, 1920, 3)
    candidates = tree_candidates(frame)
    assert 3 <= len(candidates) <= 16
    assert all(c.source == "tree" and c.score > 0 for c in candidates)
    # The big oak (verified live with "Chop down Oak tree") and the smaller
    # "Tree" canopy should both be proposed.
    assert any(abs(c.x - 1020) <= 25 and abs(c.y - 320) <= 25 for c in candidates)
    assert any(abs(c.x - 1229) <= 25 and abs(c.y - 738) <= 25 for c in candidates)
    # A blank frame yields nothing; bad input raises.
    assert tree_candidates(np.zeros((200, 300, 3), dtype=np.uint8)) == []
    with pytest.raises(ValueError):
        tree_candidates(cv2.cvtColor(frame[:50, :50], cv2.COLOR_BGR2GRAY))


def test_kill_radius_is_anchored_at_start_position() -> None:
    import time

    from opencvbot.bot import GoblinBot
    from opencvbot.plugin_feed import FeedPlayer, FeedSnapshot

    def snap(px: int, py: int) -> FeedSnapshot:
        return FeedSnapshot(
            timestamp=time.time(),
            game_state="LOGGED_IN",
            canvas_w=1243,
            canvas_h=781,
            player=FeedPlayer(world_x=px, world_y=py),
        )

    bot = object.__new__(GoblinBot)
    bot.kill_radius = 5.0
    bot._start_world = None
    start = snap(3200, 3200)
    assert bot._within_kill_radius(start, 3204, 3203, 0)  # exactly 5 tiles
    assert not bot._within_kill_radius(start, 3206, 3200, 0)
    assert not bot._within_kill_radius(start, 3200, 3200, 1)  # wrong plane
    # Player later strays away: still measured from the starting tile.
    moved = snap(3260, 3260)
    assert bot._within_kill_radius(moved, 3204, 3203, 0)
    assert not bot._within_kill_radius(moved, 3260, 3260, 0)
    bot.kill_radius = 0.0
    assert bot._within_kill_radius(moved, 3900, 3900, 0)  # 0 = unlimited


def test_startup_camera_stalls_instead_of_repeating_fixed_drags() -> None:
    import random
    import time

    from opencvbot.bot import BotStats, GoblinBot
    from opencvbot.plugin_feed import FeedPlayer, FeedSnapshot

    class StuckFeed:
        def read(self) -> FeedSnapshot:
            return FeedSnapshot(
                timestamp=time.time(),
                game_state="LOGGED_IN",
                canvas_w=765,
                canvas_h=503,
                player=FeedPlayer(),
                camera_pitch=2800,
            )

    bot = object.__new__(GoblinBot)
    bot.rotate_camera_start = True
    bot._startup_camera_done = False
    bot.rng = random.Random(11)
    bot.stats = BotStats()
    bot.require_foreground = False
    bot.feed = StuckFeed()
    sleeps: list[float] = []
    drags: list[float] = []
    logs: list[str] = []
    bot.log = logs.append
    bot._sleep = lambda seconds: sleeps.append(seconds) or True
    bot._send_camera_tilt = lambda px: drags.append(px) or True
    assert bot._rotate_camera_at_start() is True
    # Unresponsive camera: one pre-drag pause + two tries then stop (no
    # mechanical five-drag loop).
    assert len(drags) == 2
    assert len(sleeps) >= 3
    assert any("drag(s)" in line for line in logs)
    assert bot._startup_camera_done is True
