"""Record and replay click macros for city travel and banking.

A macro is a sequence of recorded left clicks with the delay between them:

* clicks inside the minimap circle are stored relative to the minimap centre
  in units of its radius (``kind: "minimap"``, ``u``, ``v``) - replaying them
  walks the player in the same directions whether or not the client layout
  changed size;
* clicks elsewhere in the game are stored as fractions of the client
  width/height (``kind: "screen"``) - used for opening banks, clicking
  "Deposit inventory", closing interfaces, etc.

``MacroRecorder`` polls the real left mouse button and the cursor; it ignores
clicks made on our own UI windows.  ``play_macro`` replays the events with the
chosen mouse backend (WindMouse cursor or posted background messages),
jittering each recorded delay and stopping promptly when asked.

Recording is how routes and bank profiles are calibrated: walk the route once
with the real mouse, then let the bots replay it.
"""

from __future__ import annotations

import math
import os
import random
import time
from collections.abc import Callable
from typing import Any

from opencvbot import input as wininput
from opencvbot import win32
from opencvbot.layout import minimap_geometry
from opencvbot.storage import get_macro

VK_LBUTTON = 0x01
VK_F9 = 0x78

StopFn = Callable[[], bool]


def _sleep_interruptible(seconds: float, stop: StopFn) -> bool:
    """Sleep up to ``seconds`` in small slices; False if stopped."""
    deadline = time.perf_counter() + max(0.0, float(seconds))
    while time.perf_counter() < deadline:
        if stop():
            return False
        time.sleep(min(0.03, max(0.0, deadline - time.perf_counter())))
    return not stop()


class MacroRecorder:
    """Poll the real mouse and record left clicks over the game client."""

    def __init__(
        self,
        hwnd: int,
        kind: str = "route",
        *,
        layout: str = "auto",
        ignore_rect: tuple[int, int, int, int] | None = None,
        feed: Any | None = None,
    ) -> None:
        self.hwnd = int(hwnd)
        self.kind = kind
        self.layout = layout
        self.ignore_rect = ignore_rect  # screen rect (x1, y1, x2, y2) of our UI
        self.feed = feed  # optional TargetFeed for semantic closed-gate clicks
        self.events: list[dict[str, Any]] = []
        self.started = time.perf_counter()
        self._last_click = self.started
        self._prev_down = False
        self._skipped_own_ui = 0

    @property
    def click_count(self) -> int:
        return len(self.events)

    def poll(self) -> int:
        """Check for a new real left click; returns the number of events."""
        if not win32.IS_WINDOWS:
            return len(self.events)
        down = bool(win32.user32.GetAsyncKeyState(VK_LBUTTON) & 0x8000)
        rising = down and not self._prev_down
        self._prev_down = down
        if not rising:
            return len(self.events)
        # Ignore clicks on our own windows (control panel, recorder dialog).
        foreground = win32.foreground_window()
        if foreground and win32.get_window_pid(foreground) == os.getpid():
            self._skipped_own_ui += 1
            return len(self.events)
        px, py = wininput.cursor_pos()
        if self.ignore_rect is not None:
            x1, y1, x2, y2 = self.ignore_rect
            if x1 <= px < x2 and y1 <= py < y2:
                self._skipped_own_ui += 1
                return len(self.events)
        rect = win32.get_client_rect(self.hwnd)
        if rect is None:
            return len(self.events)
        left, top, width, height = rect
        cx, cy = px - left, py - top
        if not (0 <= cx < width and 0 <= cy < height):
            return len(self.events)

        now = time.perf_counter()
        dt = max(0.0, now - self._last_click)
        self._last_click = now
        gate_event = self._gate_event_for_click(dt, px, py, cx, cy, width, height)
        if gate_event is not None:
            self.events.append(gate_event)
            return len(self.events)
        mx, my, mr = minimap_geometry(width, height, self.layout)
        if (cx - mx) ** 2 + (cy - my) ** 2 <= (mr * 1.05) ** 2:
            event = {
                "dt": round(dt, 3),
                "kind": "minimap",
                "u": round((cx - mx) / mr, 4),
                "v": round((cy - my) / mr, 4),
            }
        else:
            event = {
                "dt": round(dt, 3),
                "kind": "screen",
                "u": round(cx / width, 5),
                "v": round(cy / height, 5),
            }
        self.events.append(event)
        return len(self.events)

    def _gate_event_for_click(
        self,
        dt: float,
        px: int,
        py: int,
        cx: int,
        cy: int,
        width: int,
        height: int,
    ) -> dict[str, Any] | None:
        """Recognise a click on a closed Target Lens gate/door as a semantic event.

        Recording raw screen coordinates for a cow-pen gate breaks if the gate
        is open during replay (the click would close it).  Storing the gate's
        world position lets replay open it only when it is actually closed.
        """
        if self.feed is None:
            return None
        try:
            snapshot = self.feed.read()
        except Exception:  # noqa: BLE001 - optional feed must not break recording
            return None
        if snapshot is None or not getattr(snapshot, "logged_in", False):
            return None
        best = None
        best_distance = 32.0
        for obj in getattr(snapshot, "objects", ()) or ():
            name = str(getattr(obj, "name", "") or "")
            category = str(getattr(obj, "category", "") or "").lower()
            if category not in {"gate", "door"} and not (
                "gate" in name.lower() or "door" in name.lower()
            ):
                continue
            actions = getattr(obj, "actions", ()) or ()
            if not any(
                str(action).strip().lower() == "open"
                or str(action).strip().lower().startswith("open ")
                for action in actions
            ):
                continue
            point = getattr(obj, "screen_hit", None)
            if point is None:
                continue
            distance = math.hypot(px - float(point[0]), py - float(point[1]))
            if distance <= best_distance:
                best = obj
                best_distance = distance
        if best is None:
            return None
        return {
            "dt": round(dt, 3),
            "kind": "gate",
            "name": str(getattr(best, "name", "Gate")),
            "obj_id": int(getattr(best, "obj_id", -1)),
            "world": [
                int(getattr(best, "world_x", 0)),
                int(getattr(best, "world_y", 0)),
            ],
            "plane": int(getattr(best, "plane", 0)),
            "u": round(cx / width, 5),
            "v": round(cy / height, 5),
        }

    def finish(self) -> dict[str, Any]:
        """Return the macro payload (for :func:`opencvbot.storage.save_macro`)."""
        return {
            "kind": self.kind,
            "duration": round(time.perf_counter() - self.started, 2),
            "events": list(self.events),
        }


def event_to_client_point(
    event: dict[str, Any],
    width: int,
    height: int,
    layout: str = "auto",
) -> tuple[int, int]:
    """Convert a stored macro event to a client-frame pixel coordinate."""
    if event.get("kind") == "minimap":
        mx, my, mr = minimap_geometry(width, height, layout)
        x = mx + float(event.get("u", 0.0)) * mr
        y = my + float(event.get("v", 0.0)) * mr
        x = max(mx - mr * 1.03, min(mx + mr * 1.03, x))
        y = max(my - mr * 1.03, min(my + mr * 1.03, y))
        return round(x), round(y)
    x = float(event.get("u", 0.5)) * width
    y = float(event.get("v", 0.5)) * height
    return round(x), round(y)


def play_macro(
    macro: dict[str, Any],
    *,
    mouse: Any,
    hwnd: int,
    stop: StopFn | None = None,
    rng: random.Random | None = None,
    layout: str = "auto",
    jitter: float = 0.12,
    initial_delay: tuple[float, float] = (0.20, 0.45),
    log: Callable[[str], None] | None = None,
    name: str | None = None,
    gate_opener: Callable[[dict[str, Any]], bool] | None = None,
    before_event: Callable[[], Any] | None = None,
    pause_fn: Callable[[], float] | None = None,
) -> int:
    """Replay recorded click events; returns how many clicks were played.

    ``mouse`` may be :class:`~opencvbot.antiban.HumanMouse` or
    :class:`~opencvbot.background.BackgroundMouse`; both accept screen pixel
    coordinates in ``click(x, y)``.  Semantic ``gate`` events call
    ``gate_opener(event)`` first (returning True skips the raw fallback click);
    ``before_event`` runs before every event so bank trips can open a closed
    gate that appears along the route.  ``pause_fn`` (optional) returns an
    extra longer human pause in seconds before each click (0 = no extra wait).
    """
    stop_fn: StopFn = stop or (lambda: False)
    rng = rng or random.Random()
    events = list(macro.get("events", []))
    rect = win32.get_client_rect(hwnd)
    if rect is None:
        raise RuntimeError("game window has no client area")
    left, top, width, height = rect
    label = name or "macro"
    if log is not None:
        log(f"replaying {label}: {len(events)} recorded click(s)")
    if not _sleep_interruptible(rng.uniform(*initial_delay), stop_fn):
        return 0
    played = 0
    for event in events:
        if stop_fn():
            break
        dt = max(0.0, float(event.get("dt", 0.25)))
        dt *= rng.uniform(1.0 - jitter, 1.0 + jitter)
        extra_pause = 0.0
        if pause_fn is not None:
            try:
                extra_pause = max(0.0, float(pause_fn()))
            except Exception:  # noqa: BLE001 - optional pause must not abort replay
                extra_pause = 0.0
        if extra_pause > 0.0 and log is not None:
            log(f"human pause: waiting {extra_pause:.1f}s before the next click")
        if not _sleep_interruptible(dt + extra_pause, stop_fn):
            break
        if before_event is not None:
            try:
                before_event()
            except Exception:  # noqa: BLE001, S110 - optional hook must not abort replay
                pass
            if stop_fn():
                break
        if event.get("kind") == "gate" and gate_opener is not None:
            handled = False
            try:
                handled = bool(gate_opener(event))
            except Exception:  # noqa: BLE001 - fall back to recorded click
                handled = False
            if handled:
                played += 1
                continue
        cx, cy = event_to_client_point(event, width, height, layout)
        # tiny humanised placement jitter
        cx += rng.randint(-2, 2)
        cy += rng.randint(-2, 2)
        cx = max(0, min(width - 1, cx))
        cy = max(0, min(height - 1, cy))
        if not mouse.click(left + cx, top + cy):
            break
        played += 1
    return played


def record_summary(events: list[dict[str, Any]], duration: float) -> str:
    """Short human-readable description of a recording."""
    minimap = sum(1 for e in events if e.get("kind") == "minimap")
    screen = sum(1 for e in events if e.get("kind") == "screen")
    gates = sum(1 for e in events if e.get("kind") == "gate")
    summary = f"{len(events)} clicks ({minimap} minimap, {screen} screen"
    if gates:
        summary += f", {gates} gate"
    return f"{summary}) over {duration:.1f}s"


def play_named_macro(
    name: str,
    *,
    mouse: Any,
    hwnd: int,
    stop: StopFn | None = None,
    rng: random.Random | None = None,
    layout: str = "auto",
    log: Callable[[str], None] | None = None,
    gate_opener: Callable[[dict[str, Any]], bool] | None = None,
    before_event: Callable[[], Any] | None = None,
) -> int:
    """Load ``name`` from user storage and replay it (0 if missing)."""
    macro = get_macro(name)
    if macro is None:
        if log is not None:
            log(f"macro {name!r} not found in user data")
        return 0
    return play_macro(
        macro,
        mouse=mouse,
        hwnd=hwnd,
        stop=stop,
        rng=rng,
        layout=layout,
        log=log,
        name=name,
        gate_opener=gate_opener,
        before_event=before_event,
    )
