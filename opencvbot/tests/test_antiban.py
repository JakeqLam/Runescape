"""Tests for opencvbot.antiban (WindMouse, timing policy, break scheduler)."""

from __future__ import annotations

import math
import random

from opencvbot.antiban import (
    AntibanPolicy,
    BreakScheduler,
    HumanMouse,
    wind_path,
    windmouse_params,
)


def test_wind_path_reaches_target_with_bounded_steps() -> None:
    rng = random.Random(7)
    start, end = (100.0, 100.0), (640.0, 420.0)
    params = windmouse_params(rng, 1.0)
    points = list(wind_path(start, end, rng, **params))
    assert len(points) > 5
    assert points[-1][0] == end[0] and points[-1][1] == end[1]
    previous = start
    for x, y, sleep_for in points:
        step = math.hypot(x - previous[0], y - previous[1])
        assert step <= params["max_step"] * 1.2 + 2.0
        assert sleep_for > 0
        previous = (x, y)


def test_wind_path_curves_are_deterministic_per_seed_and_not_straight() -> None:
    a = list(wind_path((0.0, 0.0), (400.0, 200.0), random.Random(1)))
    b = list(wind_path((0.0, 0.0), (400.0, 200.0), random.Random(1)))
    c = list(wind_path((0.0, 0.0), (400.0, 200.0), random.Random(2)))
    assert a == b
    assert a != c
    # curved: at least one interior point deviates noticeably from the straight line
    off_line = max(abs(y - x / 2.0) for x, y, _ in a[2:-2])
    assert off_line > 3.0


def test_wind_path_handles_short_moves_and_zero_move() -> None:
    rng = random.Random(3)
    short = list(
        wind_path((10.0, 10.0), (12.0, 12.0), rng, max_step=4.0, target_area=4.0)
    )
    assert short[-1][:2] == (12.0, 12.0)
    same = list(wind_path((5.0, 5.0), (5.0, 5.0), rng))
    assert same == [(5.0, 5.0, 0.004)]


def test_antiban_policy_produces_values_inside_configured_ranges() -> None:
    rng = random.Random(11)
    policy = AntibanPolicy()
    for _ in range(20):
        assert policy.reaction[0] <= policy.reaction_delay(rng) <= policy.reaction[1]
        pause = policy.between_kills(rng)
        assert (
            policy.post_kill[0] <= pause <= policy.post_kill[1]
            or policy.long_pause[0] <= pause <= policy.long_pause[1]
        )
    long_policy = AntibanPolicy(long_pause_chance=1.0)
    assert (
        long_policy.long_pause[0]
        <= long_policy.between_kills(rng)
        <= long_policy.long_pause[1]
    )
    never_long = AntibanPolicy(long_pause_chance=0.0)
    assert (
        never_long.post_kill[0]
        <= never_long.between_kills(rng)
        <= never_long.post_kill[1]
    )


def test_action_pause_delay_is_occasional_and_configurable() -> None:
    rng = random.Random(4)
    never = AntibanPolicy(long_pause_chance=0.0)
    assert all(never.action_pause_delay(rng) == 0.0 for _ in range(20))
    always = AntibanPolicy(long_pause_chance=1.0, long_pause=(2.0, 6.5))
    values = [always.action_pause_delay(rng) for _ in range(20)]
    assert all(2.0 <= value <= 6.5 for value in values)
    default = AntibanPolicy()
    hits = [default.action_pause_delay(rng) for _ in range(300)]
    pauses = [value for value in hits if value > 0.0]
    assert 0 < len(pauses) < len(hits)
    assert all(
        default.long_pause[0] <= value <= default.long_pause[1] for value in pauses
    )
    assert default.long_pause[0] >= 2.0
    zero_range = AntibanPolicy(long_pause_chance=1.0, long_pause=(0.0, 0.0))
    assert zero_range.action_pause_delay(rng) == 0.0


def test_break_scheduler_turns_due_and_reschedules() -> None:
    rng = random.Random(5)
    policy = AntibanPolicy(break_after=(100.0, 100.0), break_length=(10.0, 10.0))
    scheduler = BreakScheduler(rng, policy, now=0.0)
    assert scheduler.next_at == 100.0
    assert not scheduler.due(99.9)
    assert scheduler.due(100.0)
    assert scheduler.take(now=100.0) == 10.0
    assert scheduler.next_at == 210.0
    assert not scheduler.due(209.0)
    assert scheduler.due(210.0)


def test_world_hop_scheduler_fixed_timer_and_disabled() -> None:
    from opencvbot.antiban import WorldHopScheduler

    off = WorldHopScheduler(0.0, now=0.0)
    assert off.enabled is False and off.next_at == float("inf")
    assert off.due(9999.0) is False and off.take(9999.0) == 0.0

    scheduler = WorldHopScheduler(2.0, now=0.0)
    assert scheduler.enabled is True and scheduler.next_at == 120.0
    assert scheduler.due(119.9) is False
    assert scheduler.due(120.0) is True
    assert scheduler.take(now=120.0) == 120.0
    assert scheduler.next_at == 240.0
    # Negative/garbage intervals disable the timer instead of firing.
    assert WorldHopScheduler(-5.0, now=0.0).enabled is False
    assert WorldHopScheduler("bad", now=0.0).enabled is False


def test_human_mouse_callbacks_report_positions_and_completion(monkeypatch) -> None:
    import random as _random

    from opencvbot import antiban

    positions: list[tuple[int, int]] = []
    completed: list[tuple[float, str]] = []
    monkeypatch.setattr(
        antiban, "human_path", lambda *a, **k: iter([(50.0, 50.0, 0.0)])
    )
    monkeypatch.setattr(antiban.wininput, "cursor_pos", lambda: (0, 0))
    monkeypatch.setattr(
        antiban.wininput,
        "move_absolute",
        lambda x, y: positions.append((int(x), int(y))),
    )
    mouse = HumanMouse(
        guard=lambda: True,
        rng=_random.Random(1),
        on_move=lambda x, y: positions.append((x, y)),
        on_move_complete=lambda distance, kind: completed.append((distance, kind)),
    )
    assert mouse.move_to(50, 50) is True
    assert positions[-1] == (50, 50)
    assert completed and completed[-1][1] == "move"
    assert abs(completed[-1][0] - 70.71) < 0.1

    positions.clear()
    completed.clear()
    monkeypatch.setattr(antiban, "human_path", lambda *a, **k: iter([(4.0, 3.0, 0.0)]))
    assert mouse.move_to(4, 3, kind="drift") is True
    assert completed[-1][1] == "drift"


def test_loot_timing_defaults_are_human_paced() -> None:
    policy = AntibanPolicy()
    assert policy.loot_hover_speed[1] <= 1.0
    assert policy.loot_delay[0] >= 0.4
    assert policy.loot_hover_settle[0] >= 0.15
    assert policy.loot_click_dwell[0] >= 0.08
    # Context menus auto-close quickly under posted background input, so the
    # right-click press is a quick human tap (50-100 ms) and the Take row is
    # clicked immediately after the menu export is seen.
    assert policy.loot_right_click_hold[0] >= 0.05
    assert policy.loot_right_click_hold[1] <= 0.12
    assert policy.loot_menu_delay[0] >= 0.15
    assert policy.loot_menu_select_delay[0] >= 0.14
    assert policy.loot_failed_retry[0] >= 0.25
    assert policy.post_loot[0] >= 0.5
    assert policy.loot_pause_chance > 0.1 and policy.loot_pause[0] >= 0.8


def test_human_mouse_accepts_policy_and_guard() -> None:
    policy = AntibanPolicy()
    mouse = HumanMouse(guard=lambda: False, rng=random.Random(1), policy=policy)
    assert mouse.policy is policy
    assert mouse.hover(100, 100) is False
    assert mouse.click_current() is False
    assert mouse.drift() is False


def test_human_path_reaches_target_with_curves_and_plausible_timing() -> None:
    import random as _random

    from opencvbot.antiban import human_path

    rng = _random.Random(3)
    start, end = (100.0, 100.0), (600.0, 400.0)
    points = list(human_path(start, end, rng, speed=1.0))
    assert len(points) >= 8
    assert points[-1][0] == end[0] and points[-1][1] == end[1]
    total = sum(dt for _x, _y, dt in points)
    assert 0.35 <= total <= 1.6  # Fitts-like movement time for ~583 px
    prev = start
    max_deviation = 0.0
    for x, y, dt in points:
        assert dt >= 0.003
        step = math.hypot(x - prev[0], y - prev[1])
        assert step < 90.0
        # perpendicular distance from the straight start->end line
        t = (
            (x - start[0]) * (end[0] - start[0]) + (y - start[1]) * (end[1] - start[1])
        ) / ((end[0] - start[0]) ** 2 + (end[1] - start[1]) ** 2)
        dev = math.hypot(
            x - (start[0] + t * (end[0] - start[0])),
            y - (start[1] + t * (end[1] - start[1])),
        )
        max_deviation = max(max_deviation, dev)
        prev = (x, y)
    assert max_deviation > 1.0


def test_human_path_deterministic_overshoots_and_tiny_move() -> None:
    import random as _random

    from opencvbot.antiban import human_path

    a = list(human_path((0.0, 0.0), (300.0, 0.0), _random.Random(1)))
    b = list(human_path((0.0, 0.0), (300.0, 0.0), _random.Random(1)))
    assert a == b
    overshoots = 0
    for seed in range(25):
        pts = list(human_path((0.0, 0.0), (300.0, 0.0), _random.Random(seed)))
        if any(x > 300.5 for x, _y, _dt in pts[:-1]):
            overshoots += 1
        assert pts[-1][:2] == (300.0, 0.0)
    assert overshoots >= 3  # ~28% chance per move; deterministic with seeds
    tiny = list(human_path((5.0, 5.0), (5.8, 5.0), _random.Random(2)))
    assert tiny[-1][:2] == (5.8, 5.0)
    slow = sum(
        dt
        for _x, _y, dt in human_path(
            (0.0, 0.0), (400.0, 0.0), _random.Random(4), speed=1.0
        )
    )
    fast = sum(
        dt
        for _x, _y, dt in human_path(
            (0.0, 0.0), (400.0, 0.0), _random.Random(4), speed=2.0
        )
    )
    assert fast < slow


def test_human_mouse_middle_drag_moves_button_and_releases(monkeypatch) -> None:
    from opencvbot import antiban

    events: list[tuple[str, object]] = []
    monkeypatch.setattr(
        antiban.wininput,
        "move_absolute",
        lambda x, y: events.append(("move", (x, y))),
    )
    monkeypatch.setattr(
        antiban.wininput, "mouse_down", lambda b="left": events.append(("down", b))
    )
    monkeypatch.setattr(
        antiban.wininput, "mouse_up", lambda b="left": events.append(("up", b))
    )
    mouse = HumanMouse(rng=random.Random(3), guard=lambda: True)
    assert mouse.middle_drag(600, 350, 0, 100) is True
    assert events[0] == ("move", (600, 350))
    assert events[1] == ("down", "middle")
    assert events[-1] == ("up", "middle")
    moves = [value for kind, value in events if kind == "move"]
    assert moves[-1] == (600, 450) and all(x == 600 for x, _y in moves)
    ys = [y for _x, y in moves]
    import itertools

    assert all(b >= a for a, b in itertools.pairwise(ys))

    # Guard failing mid-drag still releases the middle button.
    state = {"calls": 0}

    def guard() -> bool:
        state["calls"] += 1
        return state["calls"] <= 3

    events.clear()
    aborted = HumanMouse(rng=random.Random(4), guard=guard)
    assert aborted.middle_drag(600, 350, 0, 100) is False
    assert events[0][0] == "move" and events[1] == ("down", "middle")
    assert events[-1] == ("up", "middle")
    # Guard false at start does nothing.
    events.clear()
    refused = HumanMouse(guard=lambda: False)
    assert refused.middle_drag(600, 350, 0, 100) is False
    assert events == []
