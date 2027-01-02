"""Anti-ban layer: humanised mouse, timing policy and break scheduling.

Everything that makes the bot's input and pacing look less mechanical lives
here so the rest of the code only describes *what* to do:

* **WindMouse movement** - curved, organic cursor paths from wind fluctuation
  plus gravity towards the target with a speed cap, randomised per movement
  (gravity 7.2-10.8, wind 2.0-4.2, max step 9-15 px/tick, target area 6-12).
* **HumanMouse** - executes a WindMouse path as absolute mouse updates with
  jittered inter-step sleeps, occasional mid-path hesitation pauses, human
  dwell before clicks, randomised button hold times and post-click drift.
  A ``guard`` callable is checked throughout; if the game loses foreground or
  the stop key is down the current movement aborts immediately.
* **AntibanPolicy** - all timing ranges in one place: visual reaction delay,
  click dwell/hold, settle, fight wait, retry wait, post-kill pause, occasional
  longer human action pauses, breaks.
* **BreakScheduler** - schedules idle breaks after a random play period
  (default every 3-6 minutes for 10-25 s).

This reduces obvious patterns but cannot make automation safe.
"""

from __future__ import annotations

import math
import random
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

from opencvbot import input as wininput

Guard = Callable[[], bool]


@dataclass
class RunTimer:
    """Tracks total elapsed, active and antiban (break/pause) time for a run.

    ``antiban_seconds`` accumulates completed explicit pause intervals
    (scheduled/idle breaks, world hops, explicit human action pauses); a
    currently open pause is included live in :meth:`times`.  Ordinary bot
    sleeps are active unless wrapped in a pause by the caller.  Nested pause
    scopes are reference-counted so wrapping a long break around its own
    sleeps does not double-count time.  A lock keeps the GUI status loop safe
    while the worker thread updates the timer.
    """

    started_at: float = 0.0
    antiban_seconds: float = 0.0
    _pause_depth: int = field(default=0, repr=False)
    _pause_started_at: float | None = field(default=None, repr=False)
    _break_until: float | None = field(default=None, repr=False)
    _break_total_s: float = field(default=0.0, repr=False)
    _lock: threading.Lock = field(
        default_factory=threading.Lock, repr=False, compare=False
    )

    def start(self, now: float | None = None) -> float:
        """Start (or reset) a run timer and return its monotonic start time."""
        current = time.monotonic() if now is None else float(now)
        with self._lock:
            self.started_at = current
            self.antiban_seconds = 0.0
            self._pause_depth = 0
            self._pause_started_at = None
            self._break_until = None
            self._break_total_s = 0.0
            return current

    def begin_pause(self, now: float | None = None) -> None:
        """Mark the start of a break/pause (supports nested scopes)."""
        current = time.monotonic() if now is None else float(now)
        with self._lock:
            if self._pause_depth == 0:
                self._pause_started_at = current
            self._pause_depth += 1

    def end_pause(self, now: float | None = None) -> float:
        """Close the innermost pause; return time added at the outer close."""
        current = time.monotonic() if now is None else float(now)
        with self._lock:
            if self._pause_depth <= 0:
                return 0.0
            self._pause_depth -= 1
            if self._pause_depth == 0 and self._pause_started_at is not None:
                delta = max(0.0, current - self._pause_started_at)
                self.antiban_seconds += delta
                self._pause_started_at = None
                return delta
            return 0.0

    def _times_locked(self, current: float) -> tuple[float, float, float]:
        elapsed = max(0.0, current - self.started_at) if self.started_at else 0.0
        antiban = self.antiban_seconds
        if self._pause_depth > 0 and self._pause_started_at is not None:
            antiban += max(0.0, current - self._pause_started_at)
        antiban = max(0.0, min(elapsed, antiban))
        active = max(0.0, elapsed - antiban)
        return elapsed, active, antiban

    def times(self, now: float | None = None) -> tuple[float, float, float]:
        """Return ``(elapsed, active, antiban)`` seconds at ``now``."""
        current = time.monotonic() if now is None else float(now)
        with self._lock:
            return self._times_locked(current)

    def elapsed(self, now: float | None = None) -> float:
        return self.times(now)[0]

    def active(self, now: float | None = None) -> float:
        return self.times(now)[1]

    def antiban(self, now: float | None = None) -> float:
        return self.times(now)[2]

    def begin_break(self, seconds: float, now: float | None = None) -> None:
        """Start a live countdown for a scheduled long break."""
        current = time.monotonic() if now is None else float(now)
        duration = max(0.0, float(seconds))
        with self._lock:
            self._break_until = current + duration
            self._break_total_s = duration

    def end_break(self, now: float | None = None) -> None:
        """Clear the scheduled-break countdown."""
        _ = now
        with self._lock:
            self._break_until = None
            self._break_total_s = 0.0

    def break_remaining(self, now: float | None = None) -> float | None:
        """Remaining seconds in the active scheduled break, or None."""
        current = time.monotonic() if now is None else float(now)
        with self._lock:
            if self._break_until is None:
                return None
            return max(0.0, self._break_until - current)

    def break_progress(self, now: float | None = None) -> tuple[float, float] | None:
        """Return ``(remaining, total)`` seconds for the active break, or None."""
        current = time.monotonic() if now is None else float(now)
        with self._lock:
            if self._break_until is None:
                return None
            remaining = max(0.0, self._break_until - current)
            return remaining, max(0.0, self._break_total_s)


#: (min, max) seconds between cursor updates in the path loop.
_STEP_SLEEP = (0.004, 0.010)


def wind_path(
    start: tuple[float, float],
    end: tuple[float, float],
    rng: random.Random,
    *,
    gravity: float = 9.0,
    wind: float = 3.0,
    max_step: float = 12.0,
    target_area: float = 8.0,
    step_sleep: tuple[float, float] = _STEP_SLEEP,
    max_iterations: int = 2000,
) -> Iterator[tuple[float, float, float]]:
    """Yield ``(x, y, sleep_seconds)`` waypoints from ``start`` to ``end``.

    ``max_step`` is the maximum cursor speed in pixels per update; together
    with ``step_sleep`` it sets the effective speed (12 px / 7 ms ~ 1700 px/s).
    The generator always finishes with the exact target position.
    """
    sqrt3, sqrt5 = math.sqrt(3.0), math.sqrt(5.0)
    sx, sy = float(start[0]), float(start[1])
    ex, ey = float(end[0]), float(end[1])
    cx, cy = sx, sy
    vx = vy = wx = wy = 0.0
    step = float(max_step)
    lo, hi = step_sleep

    for _ in range(max_iterations):
        dist = math.hypot(ex - cx, ey - cy)
        if dist < 1.0:
            break
        wind_mag = min(wind, dist)
        if dist >= target_area:
            wx = wx / sqrt3 + (rng.random() * 2.0 - 1.0) * wind_mag / sqrt5
            wy = wy / sqrt3 + (rng.random() * 2.0 - 1.0) * wind_mag / sqrt5
        else:
            wx /= sqrt3
            wy /= sqrt3
            # Slow down and shrink steps around the target so we settle on it.
            step = max(2.5, step / sqrt5)

        vx += wx + gravity * (ex - cx) / dist
        vy += wy + gravity * (ey - cy) / dist
        speed = math.hypot(vx, vy)
        if speed > step:
            scale = step / speed
            vx *= scale
            vy *= scale
            speed = step

        nx, ny = cx + vx, cy + vy
        # Never run past the target on the final approach.
        remaining = math.hypot(ex - nx, ey - ny)
        if remaining > dist and dist < target_area * 2:
            nx, ny = ex, ey
            vx = vy = 0.0

        cx, cy = nx, ny
        if math.hypot(ex - cx, ey - cy) < 0.5:
            break
        sleep_for = lo + (hi - lo) * min(1.0, (speed / max(step, 1e-6)) ** 0.5)
        yield cx, cy, sleep_for

    yield ex, ey, lo


def windmouse_params(rng: random.Random, speed: float = 1.0) -> dict[str, float]:
    """Randomised WindMouse parameters for one movement."""
    return {
        "gravity": rng.uniform(7.2, 10.8),
        "wind": rng.uniform(2.0, 4.2),
        "max_step": rng.uniform(9.0, 15.0) * max(0.2, speed),
        "target_area": rng.uniform(6.0, 12.0),
        "step_sleep": (_STEP_SLEEP[0], _STEP_SLEEP[1]),
    }


def human_path(
    start: tuple[float, float],
    end: tuple[float, float],
    rng: random.Random,
    *,
    speed: float = 1.0,
    step_interval: tuple[float, float] = (0.008, 0.016),
    overshoot_chance: float = 0.28,
) -> Iterator[tuple[float, float, float]]:
    """Yield ``(x, y, sleep_seconds)`` along a human-like cursor trajectory.

    Models several properties of real hand/mouse movement:

    * **Fitts' law duration** - movement time grows logarithmically with
      distance relative to target width, randomised per movement and scaled
      by ``speed`` (a 500 px move takes roughly 0.55-0.9 s).
    * **Curved path + minimum-jerk velocity** - a cubic Bezier with randomised
      perpendicular control offsets (arc or S-curve) sampled with a
      minimum-jerk progress profile, so the cursor accelerates smoothly,
      peaks mid-move and decelerates near the target.
    * **Hand tremor** - low-frequency sinusoidal wobble that fades at the
      start/end of the move.
    * **Irregular event pacing** - each waypoint sleep is jittered (~60-125 Hz
      event stream, not a fixed timer).
    * **Overshoot & correction** - ~28% of longer moves (distance > 25 px) land
      a few pixels past the target along the approach direction and then make
      a short corrective submovement back.
    """
    sx, sy = float(start[0]), float(start[1])
    ex, ey = float(end[0]), float(end[1])
    dx, dy = ex - sx, ey - sy
    distance = math.hypot(dx, dy)
    speed = max(0.2, float(speed))
    if distance < 1.5:
        yield ex, ey, rng.uniform(*step_interval)
        return

    def curved(
        p0: tuple[float, float],
        p1: tuple[float, float],
        duration: float,
        steps: int,
        swing: float,
        tremor: float,
    ) -> Iterator[tuple[float, float, float]]:
        ddx, ddy = p1[0] - p0[0], p1[1] - p0[1]
        d = math.hypot(ddx, ddy)
        if d <= 1e-6 or steps <= 0:
            return
        nx, ny = -ddy / d, ddx / d
        sign = rng.choice((-1.0, 1.0))
        bend1 = swing * sign * rng.uniform(0.6, 1.0)
        sign2 = -sign if rng.random() < 0.35 else sign
        bend2 = swing * sign2 * rng.uniform(0.25, 0.85)
        c1 = (p0[0] + ddx * 0.32 + nx * d * bend1, p0[1] + ddy * 0.32 + ny * d * bend1)
        c2 = (p0[0] + ddx * 0.68 + nx * d * bend2, p0[1] + ddy * 0.68 + ny * d * bend2)
        phase = rng.uniform(0.0, 2.0 * math.pi)
        cycles = rng.uniform(1.2, 2.4)
        base_dt = duration / steps
        for i in range(1, steps + 1):
            t = i / steps
            e = t * t * t * (10.0 + t * (-15.0 + 6.0 * t))  # minimum-jerk
            w = 1.0 - e
            bx = (
                w**3 * p0[0]
                + 3 * w * w * e * c1[0]
                + 3 * w * e * e * c2[0]
                + e**3 * p1[0]
            )
            by = (
                w**3 * p0[1]
                + 3 * w * w * e * c1[1]
                + 3 * w * e * e * c2[1]
                + e**3 * p1[1]
            )
            tremor_now = (
                tremor
                * math.sin(phase + cycles * 2.0 * math.pi * e)
                * math.sin(math.pi * e)
            )
            px, py = bx + nx * tremor_now, by + ny * tremor_now
            dt = base_dt * rng.uniform(0.72, 1.32)
            yield px, py, max(0.003, dt)

    # Fitts' law movement time, modulated per movement.
    move_time = (0.14 + 0.105 * math.log2(distance / 14.0 + 1.0)) / speed
    move_time *= rng.uniform(0.85, 1.25)
    dt_mid = (step_interval[0] + step_interval[1]) * 0.5
    steps = max(6, min(110, round(move_time / dt_mid)))
    swing = rng.uniform(0.02, 0.10)
    tremor = rng.uniform(0.3, 1.1)

    if rng.random() < overshoot_chance and distance > 25.0:
        overshoot = rng.uniform(2.5, min(9.0, 0.10 * distance))
        tx = ex + dx / distance * overshoot + rng.uniform(-1.2, 1.2)
        ty = ey + dy / distance * overshoot + rng.uniform(-1.2, 1.2)
        yield from curved(
            (sx, sy),
            (tx, ty),
            move_time * rng.uniform(0.72, 0.85),
            steps,
            swing,
            tremor,
        )
        # short corrective submovement back onto the target
        corr_time = rng.uniform(0.07, 0.14) / speed
        yield from curved(
            (tx, ty),
            (ex, ey),
            corr_time,
            max(3, steps // 4),
            rng.uniform(0.0, 0.20),
            rng.uniform(0.1, 0.35),
        )
        yield ex, ey, rng.uniform(*step_interval)
        return

    yield from curved((sx, sy), (ex, ey), move_time, steps, swing, tremor)
    yield ex, ey, rng.uniform(*step_interval)


@dataclass(frozen=True)
class AntibanPolicy:
    """All timing ranges used by the bot loop (seconds unless noted)."""

    reaction: tuple[float, float] = (0.12, 0.32)
    dwell: tuple[float, float] = (0.05, 0.14)
    hold: tuple[float, float] = (0.045, 0.105)
    settle: tuple[float, float] = (0.035, 0.11)
    fight_wait: tuple[float, float] = (3.6, 4.9)
    retry_wait: tuple[float, float] = (1.1, 1.9)
    loot_delay: tuple[float, float] = (0.45, 0.95)
    loot_hover_speed: tuple[float, float] = (0.65, 0.90)
    loot_hover_settle: tuple[float, float] = (0.16, 0.32)
    loot_click_dwell: tuple[float, float] = (0.08, 0.16)
    loot_right_click_hold: tuple[float, float] = (0.05, 0.10)
    loot_menu_delay: tuple[float, float] = (0.16, 0.28)
    loot_menu_select_delay: tuple[float, float] = (0.14, 0.24)
    loot_failed_retry: tuple[float, float] = (0.30, 0.55)
    post_loot: tuple[float, float] = (0.55, 1.05)
    loot_pause_chance: float = 0.22
    loot_pause: tuple[float, float] = (0.9, 1.8)
    retry_hover_settle: tuple[float, float] = (0.08, 0.16)
    post_kill: tuple[float, float] = (0.35, 1.0)
    long_pause_chance: float = 0.12
    long_pause: tuple[float, float] = (2.0, 6.5)
    break_after: tuple[float, float] = (180.0, 360.0)
    break_length: tuple[float, float] = (10.0, 25.0)
    drift_radius: tuple[int, int] = (12, 22)

    def reaction_delay(self, rng: random.Random) -> float:
        return rng.uniform(*self.reaction)

    def action_pause_delay(self, rng: random.Random) -> float:
        """Occasional longer human pause in seconds (0 when not taken).

        Every action rolls ``long_pause_chance``; on a hit it adds a
        ``long_pause``-range distraction/hesitation pause before the next
        action (next tree, cast, fight, travel click).  Shared by all bots.
        """
        lo, hi = self.long_pause
        if hi <= 0.0 or lo <= 0.0:
            return 0.0
        chance = max(0.0, min(1.0, float(self.long_pause_chance)))
        if chance <= 0.0 or rng.random() >= chance:
            return 0.0
        return rng.uniform(lo, hi)

    def between_kills(self, rng: random.Random) -> float:
        pause = self.action_pause_delay(rng)
        if pause > 0.0:
            return pause
        return rng.uniform(*self.post_kill)


def _u(rng: random.Random, bounds: tuple[float, float]) -> float:
    return rng.uniform(*bounds)


class HumanMouse:
    """Cursor movement and clicking with human-like trajectories and timing."""

    def __init__(
        self,
        guard: Guard | None = None,
        rng: random.Random | None = None,
        speed: float = 1.0,
        guard_interval: float = 0.05,
        policy: AntibanPolicy | None = None,
        on_move: Callable[[int, int], None] | None = None,
        on_move_complete: Callable[[float, str], None] | None = None,
    ) -> None:
        self.guard: Guard = guard or (lambda: True)
        self.rng = rng or random.Random()
        self.speed = float(speed)
        self._guard_interval = max(0.0, float(guard_interval))
        self.policy = policy or AntibanPolicy()
        self.on_move = on_move
        self.on_move_complete = on_move_complete

    def _notify_position(self, x: float, y: float) -> None:
        callback = self.on_move
        if callback is None:
            return
        try:
            callback(round(x), round(y))
        except Exception:  # noqa: BLE001, S110 - feedback must not break input
            pass

    def _notify_complete(self, distance: float, kind: str) -> None:
        callback = self.on_move_complete
        if callback is None:
            return
        try:
            callback(float(distance), str(kind))
        except Exception:  # noqa: BLE001, S110 - feedback must not break input
            pass

    # ------------------------------------------------------------------ moving
    def move_to(
        self,
        x: int,
        y: int,
        *,
        speed: float | None = None,
        pause_chance: float = 0.12,
        kind: str = "move",
    ) -> bool:
        """Move the cursor to ``(x, y)``.  Returns False if the guard aborted."""
        if not self.guard():
            return False
        start = wininput.cursor_pos()
        distance = math.hypot(x - start[0], y - start[1])
        if distance < 1.5:
            return True

        effective_speed = self.speed if speed is None else float(speed)
        # Longer moves are a little faster, tiny corrections much slower.
        if distance > 350:
            effective_speed *= 1.12
        elif distance < 60:
            effective_speed *= 0.8

        pause_at: int | None = None
        pause_for = 0.0
        if distance > 140 and self.rng.random() < pause_chance:
            pause_at = self.rng.randint(2, 7)
            pause_for = self.rng.uniform(0.035, 0.14)

        last_guard = 0.0
        now = time.perf_counter()
        for index, (px, py, sleep_for) in enumerate(
            human_path(start, (x, y), self.rng, speed=effective_speed)
        ):
            if self._guard_interval:
                now = time.perf_counter()
            if not self._guard_interval or now - last_guard >= self._guard_interval:
                if not self.guard():
                    return False
                last_guard = now
            wininput.move_absolute(round(px), round(py))
            self._notify_position(px, py)
            if pause_at is not None and index == pause_at and pause_for > 0:
                deadline = time.perf_counter() + pause_for
                while time.perf_counter() < deadline:
                    if not self.guard():
                        return False
                    time.sleep(min(0.01, max(0.0, deadline - time.perf_counter())))
            time.sleep(sleep_for)

        # Paranoia: snap if rounding left us off by a pixel or two.
        actual = wininput.cursor_pos()
        if (actual[0], actual[1]) != (x, y) and math.hypot(
            actual[0] - x, actual[1] - y
        ) <= 4:
            if not self.guard():
                return False
            wininput.move_absolute(x, y)
            self._notify_position(x, y)
        self._notify_complete(distance, kind)
        return True

    # ------------------------------------------------------------- camera
    def middle_drag(self, x: int, y: int, dx: int, dy: int) -> bool:
        """Press the middle button at ``(x, y)``, drag smoothly, release.

        Used for camera tilt (vertical drag) in cursor mode.  The path follows
        a smoothstep curve paced in real time with guard checks, and the
        middle button is always released even when the guard aborts.
        """
        if not self.guard():
            return False
        wininput.move_absolute(x, y)
        self._notify_position(x, y)
        time.sleep(self.rng.uniform(0.04, 0.09))
        if not self.guard():
            return False
        wininput.mouse_down("middle")
        try:
            distance = math.hypot(dx, dy)
            if distance > 0:
                steps = max(10, min(80, round(distance / 3.0)))
                duration = self.rng.uniform(0.18, 0.26) + distance * self.rng.uniform(
                    0.0025, 0.0038
                )
                start = time.perf_counter()
                for step in range(1, steps + 1):
                    t = step / steps
                    pos = t * t * (3.0 - 2.0 * t)
                    deadline = start + duration * t
                    while time.perf_counter() < deadline:
                        if not self.guard():
                            return False
                        time.sleep(min(0.012, max(0.0, deadline - time.perf_counter())))
                    wininput.move_absolute(round(x + dx * pos), round(y + dy * pos))
                    self._notify_position(x + dx * pos, y + dy * pos)
                time.sleep(self.rng.uniform(0.015, 0.04))
            else:
                time.sleep(self.rng.uniform(0.03, 0.06))
            return self.guard()
        finally:
            wininput.mouse_up("middle")

    # ----------------------------------------------------------------- clicking
    def click_current(
        self,
        button: str = "left",
        dwell: tuple[float, float] | None = None,
        hold: tuple[float, float] | None = None,
    ) -> bool:
        """Click where the cursor already is (after a short human dwell)."""
        if not self.guard():
            return False
        time.sleep(_u(self.rng, dwell if dwell is not None else self.policy.dwell))
        if not self.guard():
            return False
        wininput.click(
            button, hold=_u(self.rng, hold if hold is not None else self.policy.hold)
        )
        return True

    def click_fast(
        self,
        x: int,
        y: int,
        *,
        button: str = "left",
        hold: tuple[float, float] = (0.03, 0.06),
    ) -> bool:
        """Jump to ``(x, y)`` and click immediately (for context-menu rows)."""
        if not self.guard():
            return False
        start = wininput.cursor_pos()
        wininput.move_absolute(int(x), int(y))
        self._notify_position(x, y)
        self._notify_complete(math.hypot(x - start[0], y - start[1]), "move")
        time.sleep(0.005)
        if not self.guard():
            return False
        wininput.click(button, hold=_u(self.rng, hold))
        return True

    def click(
        self,
        x: int,
        y: int,
        *,
        button: str = "left",
        speed: float | None = None,
        drift: bool = True,
    ) -> bool:
        """Move to ``(x, y)`` and click with human-like dwell and hold timing."""
        if not self.move_to(x, y, speed=speed):
            return False
        if not self.guard():
            return False
        time.sleep(_u(self.rng, self.policy.settle))  # settle before pressing
        if not self.guard():
            return False
        wininput.click(button, hold=_u(self.rng, self.policy.hold))
        if drift and self.rng.random() < 0.4:
            # Natural post-click drift of a few pixels.
            time.sleep(self.rng.uniform(0.05, 0.15))
            if self.guard():
                cx, cy = wininput.cursor_pos()
                nx = cx + self.rng.randint(-6, 6)
                ny = cy + self.rng.randint(-4, 4)
                wininput.move_absolute(nx, ny)
                self._notify_position(nx, ny)
                self._notify_complete(math.hypot(nx - cx, ny - cy), "drift")
        return True

    def drift(self, radius: int = 12) -> bool:
        """Small idle cursor movement (fidget / look-around)."""
        if not self.guard():
            return False
        cx, cy = wininput.cursor_pos()
        return self.move_to(
            cx + self.rng.randint(-radius, radius),
            cy + self.rng.randint(-radius, radius),
            speed=0.55,
            pause_chance=0.0,
            kind="drift",
        )

    def hover(self, x: int, y: int, *, speed: float | None = None) -> bool:
        """Move onto a target without clicking (used for tooltip probes)."""
        return self.move_to(x, y, speed=speed, pause_chance=0.0)

    def wheel(self, x: int, y: int, delta: int, *, speed: float | None = None) -> bool:
        """Move onto ``(x, y)`` and scroll the wheel by ``delta`` notches."""
        if not self.guard():
            return False
        if not self.hover(x, y, speed=speed):
            return False
        try:
            wininput.wheel(int(delta))
        except Exception:  # noqa: BLE001 - input failure must report False
            return False
        return self.guard()


class BreakScheduler:
    """Schedules idle breaks after random play periods."""

    def __init__(
        self,
        rng: random.Random,
        policy: AntibanPolicy | None = None,
        now: float | None = None,
    ) -> None:
        self.rng = rng
        self.policy = policy or AntibanPolicy()
        self.enabled = (
            self.policy.break_after[1] > 0.0 and self.policy.break_length[1] > 0.0
        )
        start = time.monotonic() if now is None else now
        self.next_at = (
            start + _u(rng, self.policy.break_after) if self.enabled else float("inf")
        )

    def due(self, now: float | None = None) -> bool:
        if not self.enabled:
            return False
        current = time.monotonic() if now is None else now
        return current >= self.next_at

    def take(self, now: float | None = None) -> float:
        """Return how long the next break lasts and schedule the following one."""
        if not self.enabled:
            return 0.0
        current = time.monotonic() if now is None else now
        length = _u(self.rng, self.policy.break_length)
        self.next_at = current + length + _u(self.rng, self.policy.break_after)
        return length


def range_break_minutes(low: float, high: float, rng: random.Random) -> float:
    """Pick a random break length in ``[low, high]`` minutes.

    ``low``/``high`` are clamped to at least 1 minute; a range ending at 0 or
    below disables the break and returns 0.
    """
    lo = max(0.0, float(low))
    hi = max(0.0, float(high))
    if lo > hi:
        lo, hi = hi, lo
    if hi <= 0.0:
        return 0.0
    return rng.uniform(max(1.0, lo), max(1.0, hi))


def normalize_minutes_range(value: object) -> tuple[float, float]:
    """Normalize a ``(min, max)`` minute range; ``(0, 0)`` means disabled."""
    try:
        if isinstance(value, (int, float)):
            low = high = float(value)
        else:
            low = float(value[0])  # type: ignore[index]
            high = float(value[1])  # type: ignore[index]
    except (TypeError, ValueError, IndexError):
        return (0.0, 0.0)
    if low > high:
        low, high = high, low
    low = max(0.0, low)
    high = max(0.0, high)
    if high <= 0.0:
        return (0.0, 0.0)
    return (max(1.0, low), max(1.0, high))


class LongBreakScheduler:
    """Scheduled minute-scale breaks with configurable min/max ranges.

    Each break waits a randomly chosen interval in ``break_after_range``
    minutes, then lasts a random duration in ``break_for_range`` minutes (both
    clamped to at least one minute), and schedules the following break.  Both
    ranges equal to ``(0, 0)`` disable the scheduler.
    """

    def __init__(
        self,
        rng: random.Random,
        break_after_range: tuple[float, float] = (0.0, 0.0),
        break_for_range: tuple[float, float] = (0.0, 0.0),
        now: float | None = None,
        on_schedule: Callable[[float | None, float | None, float | None], None]
        | None = None,
    ) -> None:
        self.rng = rng
        self.after_range = normalize_minutes_range(break_after_range)
        self.for_range = normalize_minutes_range(break_for_range)
        self.enabled = self.after_range[0] > 0.0 and self.for_range[0] > 0.0
        self._on_schedule = on_schedule
        start = time.monotonic() if now is None else float(now)
        if self.enabled:
            interval = self._next_interval_seconds()
            self._cycle_started_at: float | None = start
            self.next_at = start + interval
        else:
            self._cycle_started_at = None
            self.next_at = float("inf")
        self._report_schedule()

    def _report_schedule(self) -> None:
        callback = self._on_schedule
        if callback is None:
            return
        if not self.enabled or self._cycle_started_at is None:
            args: tuple[float | None, float | None, float | None] = (
                None,
                None,
                None,
            )
        else:
            interval = max(0.0, self.next_at - self._cycle_started_at)
            args = (self._cycle_started_at, self.next_at, interval)
        try:
            callback(*args)
        except Exception:  # noqa: BLE001, S110 - telemetry must not break the bot
            pass

    def _next_interval_seconds(self) -> float:
        return range_break_minutes(*self.after_range, self.rng) * 60.0

    def due(self, now: float | None = None) -> bool:
        if not self.enabled:
            return False
        current = time.monotonic() if now is None else float(now)
        return current >= self.next_at

    def take(self, now: float | None = None) -> float:
        """Return the break duration in seconds and schedule the next break."""
        current = time.monotonic() if now is None else float(now)
        length = max(1.0, range_break_minutes(*self.for_range, self.rng)) * 60.0
        self._cycle_started_at = current + length
        self.next_at = self._cycle_started_at + self._next_interval_seconds()
        self._report_schedule()
        return length


class WorldHopScheduler:
    """Fixed-interval timer for periodic world hopping (0 minutes = off)."""

    def __init__(self, interval_minutes: float = 0.0, now: float | None = None) -> None:
        try:
            minutes = float(interval_minutes)
        except (TypeError, ValueError):
            minutes = 0.0
        minutes = max(0.0, minutes)
        self.interval_seconds = minutes * 60.0
        self.enabled = self.interval_seconds > 0.0
        start = time.monotonic() if now is None else float(now)
        self.next_at = start + self.interval_seconds if self.enabled else float("inf")

    def due(self, now: float | None = None) -> bool:
        if not self.enabled:
            return False
        current = time.monotonic() if now is None else float(now)
        return current >= self.next_at

    def take(self, now: float | None = None) -> float:
        """Mark the timer due now consumed; return the next interval seconds."""
        if not self.enabled:
            return 0.0
        current = time.monotonic() if now is None else float(now)
        self.next_at = current + self.interval_seconds
        return self.interval_seconds
