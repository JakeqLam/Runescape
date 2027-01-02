"""Selectable bots: shared plumbing for the multi-bot control panel.

Each bot (combat, woodcutting, city travel) is described by a
:class:`BotSpec` - name, description, option fields for the GUI and a
``runner(options, ctx)`` callable.  The runner builds its own input backend
(cursor SendInput or posted background messages) and returns a stats object
whose ``summary()`` is shown in the UI and log.
"""

from __future__ import annotations

import os
import random
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from opencvbot import win32
from opencvbot.antiban import AntibanPolicy, HumanMouse, RunTimer
from opencvbot.background import BackgroundMouse
from opencvbot.hover import ANY_MONSTER, DEFAULT_HOVER_DIR, HoverVerifier

Logger = Callable[[str], None]

#: Specific woodcutting tree types offered in the GUI picker (matched against
#: Target Lens object names like "Oak tree", "Willow tree", "Arctic pine
#: tree"; "any" in the picker accepts every species).
TREE_SPECIES_WORDS: tuple[str, ...] = (
    "oak",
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
)
TREE_WORDS = frozenset({"tree", *TREE_SPECIES_WORDS})

#: Hover word labels that are not monsters (used to build the combat picker).
NON_MONSTER_WORDS = frozenset(
    {
        "attack",  # generic action word, offered via ANY_MONSTER instead
        "coins",
        "chop",
        "bank",
        "deposit",
        "logs",
        "log",
        *TREE_WORDS,
    }
)
#: Tree name tooltips match each other a bit ("Chop down Tree" vs "Oak tree"
#: vs "Dead tree"), so they use a slightly stricter threshold than monsters.
#: The generic ``chop`` template is the shared "Chop down" prefix of every tree
#: tooltip (Oak, Willow, Maple, Yew, Magic, ...), used by the "any" option so
#: the screen-CV fallback can verify all tree types.
TREE_WORD_THRESHOLDS: dict[str, float] = {"tree": 0.66, "oak": 0.66, "chop": 0.66}


@dataclass(frozen=True)
class OptionField:
    """One configurable option of a bot, rendered by the GUI."""

    key: str
    label: str
    kind: str = "text"  # "text" | "int" | "float" | "bool" | "choice"
    default: Any = ""
    choices: Any = None  # list[str] or callable() -> list[str]
    help: str = ""
    width: int = 20

    def resolved_choices(self) -> list[str]:
        raw = self.choices() if callable(self.choices) else self.choices
        if raw is None:
            return []
        return [str(v) for v in raw]


MOUSE_ANNOTATION = "[antiban] moving mouse a little."
MOUSE_SMALL_MOVE_PX = 55.0


@dataclass
class BotRunContext:
    """Everything a bot runner needs besides its own options."""

    hwnd: int
    background: bool
    stop_event: threading.Event
    log: Logger
    rng: random.Random
    policy: AntibanPolicy
    duration: float = 0.0
    max_actions: int = 0
    max_probes: int = 16
    max_candidates: int = 20
    probe_speed: float = 1.35
    layout: str = "auto"
    break_after_range: tuple[float, float] = (0.0, 0.0)
    break_for_range: tuple[float, float] = (0.0, 0.0)
    break_schedule_callback: (
        Callable[[float | None, float | None, float | None], None] | None
    ) = None
    occasional_camera_rotation: bool = True
    mouse_speed: float = 1.0
    timer: RunTimer = field(default_factory=RunTimer)
    feed: Any | None = None
    progress: Callable[[str, Mapping[str, Any]], None] | None = None
    world_hop_after_break: bool = False
    world_hop_timer_minutes: float = 0.0
    mouse_position_callback: Callable[[int, int], None] | None = None
    _death_failsafe: Any | None = field(default=None, init=False, repr=False)
    _mouse_log_at: float = field(default=0.0, init=False, repr=False)

    def stopping(self) -> bool:
        if self.stop_event.is_set():
            return True
        return bool(win32.is_key_down(win32.VK_F12))

    def mouse_position(self, x: int, y: int) -> None:
        """Thread-safe visual feedback hook for the bot's virtual mouse."""
        callback = self.mouse_position_callback
        if callback is None:
            return
        try:
            callback(int(x), int(y))
        except Exception:  # noqa: BLE001, S110 - feedback must not break bots
            pass

    def mouse_moved(self, distance: float, kind: str = "move") -> None:
        """Annotate small/drift mouse moves in the session log (throttled)."""
        try:
            travelled = float(distance)
        except (TypeError, ValueError):
            travelled = 0.0
        if kind != "drift" and not (0.0 < travelled <= MOUSE_SMALL_MOVE_PX):
            return
        now = time.monotonic()
        if now - self._mouse_log_at < 0.75:
            return
        self._mouse_log_at = now
        self.log(MOUSE_ANNOTATION)

    def death_failsafe(self) -> Any:
        if self._death_failsafe is None:
            from opencvbot.login import logout_after_death
            from opencvbot.safety import DeathFailsafe

            def _logout() -> bool:
                return logout_after_death(
                    self.hwnd,
                    background=self.background,
                    feed=self.feed,
                    rng=self.rng,
                    policy=self.policy,
                    log=self.log,
                    on_move=self.mouse_position,
                    on_move_complete=self.mouse_moved,
                )

            self._death_failsafe = DeathFailsafe(
                stop_event=self.stop_event,
                log=self.log,
                logout=_logout,
            )
        return self._death_failsafe

    def check_death(self, snapshot: Any | None) -> bool:
        """Check the feed for player death; log out and stop the session."""
        return bool(self.death_failsafe().check(snapshot))

    def world_hop(
        self, *, feed: Any | None = None, timeout_s: float = 25.0
    ) -> int | None:
        """Switch to a different safe world; returns the new world id or None."""
        from opencvbot.login import world_hop_window

        self.timer.begin_pause()
        try:
            return world_hop_window(
                self.hwnd,
                timeout_s=timeout_s,
                log=self.log,
                background=self.background,
                feed=feed if feed is not None else self.feed,
                rng=self.rng,
                policy=self.policy,
                stop_event=self.stop_event,
                stop_fn=self.stopping,
                guard=lambda: not self.stopping(),
                on_move=self.mouse_position,
                on_move_complete=self.mouse_moved,
            )
        except Exception as exc:  # noqa: BLE001 - hop failure must not crash bots
            self.log(f"world hop failed: {exc}")
            return None
        finally:
            self.timer.end_pause()

    def sleep(self, seconds: float) -> bool:
        """Interruptible sleep; False when stopping.

        Ordinary bot waits (fight waits, scans, loot/reaction/bank delays) are
        part of active session time; only explicit breaks and pauses use
        :meth:`antiban_sleep`.
        """
        deadline = time.monotonic() + max(0.0, float(seconds))
        while time.monotonic() < deadline:
            if self.stopping():
                return False
            time.sleep(min(0.04, max(0.0, deadline - time.monotonic())))
        return not self.stopping()

    def antiban_sleep(self, seconds: float) -> bool:
        """Interruptible sleep counted as antiban/inactive time."""
        self.timer.begin_pause()
        try:
            return self.sleep(seconds)
        finally:
            self.timer.end_pause()

    def record_progress(
        self,
        note: str,
        fields: Mapping[str, Any] | None = None,
        **extra: Any,
    ) -> None:
        """Report explicit meaningful forward progress (no-op by default)."""
        callback = self.progress
        if callback is None:
            return
        payload = dict(fields or {})
        payload.update(extra)
        try:
            callback(note, payload)
        except Exception:  # noqa: BLE001 - telemetry hooks must not affect bots
            return

    def long_break(self, seconds: float, *, feed: Any | None = None) -> bool:
        """Take a scheduled long break with logout before and login after."""
        from opencvbot.login import logout_login_break

        self.timer.begin_pause()
        self.timer.begin_break(seconds)
        try:
            return logout_login_break(
                self.hwnd,
                seconds,
                sleep=self.sleep,
                background=self.background,
                feed=feed,
                rng=self.rng,
                policy=self.policy,
                stop_event=self.stop_event,
                stop_fn=self.stopping,
                guard=lambda: not self.stopping(),
                log=self.log,
                on_move=self.mouse_position,
                on_move_complete=self.mouse_moved,
            )
        finally:
            self.timer.end_break()
            self.timer.end_pause()


@dataclass(frozen=True)
class BotSpec:
    """Registry entry describing one selectable bot."""

    id: str
    name: str
    tagline: str
    description: str
    options: tuple[OptionField, ...]
    runner: Callable[[dict[str, Any], BotRunContext], Any]
    accent: str = "#3f9d63"
    #: Bullet points shown in the control panel's Antiban tab for this bot.
    antiban_details: tuple[str, ...] = ()


@dataclass
class Tally:
    """Generic stats for non-combat bots (chop clicks, bank trips, routes...)."""

    label: str = "actions"
    started_at: float = 0.0
    actions: int = 0
    items: dict[str, int] = field(default_factory=dict)
    timer: RunTimer | None = None

    def bump(self, key: str, count: int = 1) -> None:
        self.items[key] = self.items.get(key, 0) + int(count)

    def summary(self, now: float | None = None) -> str:
        current = time.monotonic() if now is None else float(now)
        if self.timer is not None:
            elapsed, active, antiban = self.timer.times(current)
        else:
            elapsed = current - self.started_at if self.started_at else 0.0
            active = elapsed
            antiban = 0.0
        parts = [
            f"elapsed={elapsed:.1f}s",
            f"active={active:.1f}s",
            f"antiban={antiban:.1f}s",
            f"{self.label}={self.actions}",
        ]
        parts.extend(f"{key}={value}" for key, value in self.items.items())
        return " ".join(parts)


def list_hover_words(hover_dir: Path | str = DEFAULT_HOVER_DIR) -> list[str]:
    """All hover word labels bundled/available in ``hover_dir``."""
    try:
        return HoverVerifier(hover_dir).labels()
    except (FileNotFoundError, ValueError):
        return []


def monster_word_choices() -> list[str]:
    from opencvbot.loot import loot_hover_words

    loot_words = loot_hover_words()
    names = [
        word
        for word in list_hover_words()
        if word not in NON_MONSTER_WORDS and word not in loot_words
    ]
    return [ANY_MONSTER, *names]


def tree_word_choices() -> list[str]:
    """Specific tree types for the woodcutting dropdown (plus 'any' in SPEC)."""
    return ["tree", *TREE_SPECIES_WORDS]


def make_input(
    ctx: BotRunContext, speed: float | None = None
) -> tuple[HumanMouse | BackgroundMouse, bool]:
    """Build the mouse backend for the chosen input mode.

    Returns ``(mouse, require_foreground)``.  Cursor mode uses ``SendInput``
    and requires the game window in front; background mode posts messages to
    the RuneLite canvas and leaves the real mouse alone.  ``speed`` defaults
    to the PlayerSense mouse-speed trait on the run context.
    """
    effective_speed = ctx.mouse_speed if speed is None else float(speed)
    if ctx.background:
        mouse = BackgroundMouse(
            ctx.hwnd,
            guard=lambda: not ctx.stopping(),
            rng=ctx.rng,
            speed=effective_speed,
            on_move=ctx.mouse_position,
            on_move_complete=ctx.mouse_moved,
        )
        return mouse, False
    mouse = HumanMouse(
        guard=lambda: (not ctx.stopping()) and win32.is_foreground(ctx.hwnd),
        rng=ctx.rng,
        speed=effective_speed,
        policy=ctx.policy,
        on_move=ctx.mouse_position,
        on_move_complete=ctx.mouse_moved,
    )
    return mouse, True


def focus_ready(hwnd: int, require_foreground: bool) -> bool:
    """True when input may be sent; refocuses the game unless our own panel is in front."""
    if not require_foreground:
        return True
    if win32.is_foreground(hwnd):
        return True
    foreground = win32.foreground_window()
    if foreground and win32.get_window_pid(foreground) == os.getpid():
        return False  # user is on our panel: pause without stealing focus
    win32.focus_window(hwnd)
    return win32.is_foreground(hwnd)
