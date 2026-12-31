"""Tests for the death failsafe and mouse-movement feedback hooks."""

from __future__ import annotations

import random
import threading
import time

from opencvbot.antiban import AntibanPolicy
from opencvbot.bots.base import MOUSE_ANNOTATION, BotRunContext
from opencvbot.plugin_feed import FeedPlayer, FeedSkill, FeedSnapshot
from opencvbot.safety import DeathFailsafe, player_death_reason


def _snapshot(*, dead: bool = False, hp_ratio: int = -1, boosted: int = 10):
    return FeedSnapshot(
        timestamp=time.time(),
        game_state="LOGGED_IN",
        canvas_w=765,
        canvas_h=503,
        player=FeedPlayer(
            name="MisoHapi",
            dead=dead,
            health_ratio=hp_ratio,
            health_scale=100 if hp_ratio >= 0 else -1,
        ),
        skills=(FeedSkill(skill="hitpoints", xp=100, level=10, boosted=boosted),),
        read_at=time.monotonic(),
    )


def test_player_death_reason_detects_plugin_dead_flag_health_and_hitpoints() -> None:
    assert player_death_reason(None) is None
    assert player_death_reason(_snapshot()) is None
    assert "marked dead" in (player_death_reason(_snapshot(dead=True)) or "")
    assert "health reached 0" in (player_death_reason(_snapshot(hp_ratio=0)) or "")
    assert "hitpoints reached 0" in (player_death_reason(_snapshot(boosted=0)) or "")
    logged_out = FeedSnapshot(
        timestamp=time.time(),
        game_state="LOGIN_SCREEN",
        canvas_w=765,
        canvas_h=503,
        player=FeedPlayer(name="MisoHapi", dead=True),
    )
    assert player_death_reason(logged_out) is None


def test_death_failsafe_logs_out_stops_once_and_logs() -> None:
    stop = threading.Event()
    logs: list[str] = []
    calls: list[str] = []
    failsafe = DeathFailsafe(
        stop_event=stop,
        log=logs.append,
        logout=lambda: calls.append("logout") or True,
    )
    assert failsafe.check(_snapshot()) is False
    assert not stop.is_set() and calls == [] and logs == []

    assert failsafe.check(_snapshot(dead=True)) is True
    assert stop.is_set()
    assert calls == ["logout"]
    assert any("DEATH:" in line and "logging out" in line for line in logs)
    assert any("logged out; session stopped" in line for line in logs)

    # One-shot: later checks are no-ops and never repeat the logout.
    assert failsafe.check(_snapshot(dead=True)) is True
    assert calls == ["logout"]
    assert len([line for line in logs if "DEATH:" in line]) == 2


def test_death_failsafe_logs_failure_and_never_raises() -> None:
    logs: list[str] = []
    stop = threading.Event()

    def broken_logout() -> bool:
        raise RuntimeError("client gone")

    failsafe = DeathFailsafe(stop_event=stop, log=logs.append, logout=broken_logout)
    assert failsafe.check(_snapshot(dead=True)) is True
    assert stop.is_set()
    assert any("logout failed" in line for line in logs)
    assert any("not confirmed" in line for line in logs)


def test_bot_context_small_mouse_moves_annotate_log_and_report_position() -> None:
    logs: list[str] = []
    positions: list[tuple[int, int]] = []
    ctx = BotRunContext(
        hwnd=1,
        background=True,
        stop_event=threading.Event(),
        log=logs.append,
        rng=random.Random(1),
        policy=AntibanPolicy(),
        mouse_position_callback=lambda x, y: positions.append((x, y)),
    )
    ctx.mouse_position(123, 456)
    assert positions == [(123, 456)]
    assert logs == []

    ctx.mouse_moved(10.0, "move")
    assert logs == [MOUSE_ANNOTATION]
    # Large moves are not annotated; throttling coalesces rapid small moves.
    ctx.mouse_moved(400.0, "move")
    ctx.mouse_moved(5.0, "move")
    assert logs == [MOUSE_ANNOTATION]
    # A drift move is annotated again after the throttle interval.
    ctx._mouse_log_at = time.monotonic() - 5.0
    ctx.mouse_moved(20.0, "drift")
    assert logs == [MOUSE_ANNOTATION, MOUSE_ANNOTATION]


def test_bot_context_check_death_uses_logout_and_sets_stop_event(monkeypatch) -> None:
    import opencvbot.login as login_module

    calls: list[int] = []
    monkeypatch.setattr(
        login_module,
        "logout_after_death",
        lambda hwnd, **_kwargs: calls.append(int(hwnd)) or True,
    )
    logs: list[str] = []
    stop = threading.Event()
    ctx = BotRunContext(
        hwnd=77,
        background=True,
        stop_event=stop,
        log=logs.append,
        rng=random.Random(2),
        policy=AntibanPolicy(),
    )
    assert ctx.check_death(_snapshot()) is False
    assert ctx.check_death(_snapshot(dead=True)) is True
    assert stop.is_set()
    assert calls == [77]
    assert any("logged out; session stopped" in line for line in logs)
