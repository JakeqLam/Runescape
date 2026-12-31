"""Session safety failsafes.

The death failsafe watches the Target Lens snapshot for a dead local player
(``player.dead``, a zero health ratio when the plugin supplies one, or a zero
boosted Hitpoints level) and, once triggered, logs out and stops the session.
It is deliberately one-shot and threadsafe: whichever bot loop observes death
first performs the logout and sets the shared stop event, and all other checks
become no-ops.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any


def player_death_reason(snapshot: Any | None) -> str | None:
    """Return why ``snapshot`` shows a dead player, or ``None`` if alive."""
    if snapshot is None:
        return None
    try:
        if not bool(getattr(snapshot, "logged_in", False)):
            return None
    except Exception:  # noqa: BLE001 - malformed snapshot is not death evidence
        return None
    player = getattr(snapshot, "player", None)
    if player is None:
        return None
    if bool(getattr(player, "dead", False)):
        return "player marked dead"
    raw_scale = getattr(player, "health_scale", -1)
    raw_ratio = getattr(player, "health_ratio", -1)
    try:
        health_scale = int(raw_scale) if raw_scale is not None else -1
        health_ratio = int(raw_ratio) if raw_ratio is not None else -1
    except (TypeError, ValueError):
        health_scale = health_ratio = -1
    if health_scale > 0 and health_ratio == 0:
        return "player health reached 0"
    for skill in getattr(snapshot, "skills", ()) or ():
        try:
            if str(getattr(skill, "skill", "")).lower() != "hitpoints":
                continue
            boosted = getattr(skill, "boosted", None)
            if boosted is not None and int(boosted) == 0:
                return "hitpoints reached 0"
        except (TypeError, ValueError):
            continue
    return None


class DeathFailsafe:
    """One-shot death detector: log out and stop the shared session."""

    def __init__(
        self,
        *,
        stop_event: Any | None = None,
        log: Callable[[str], None] | None = None,
        logout: Callable[[], bool] | None = None,
    ) -> None:
        self.stop_event = stop_event
        self.log: Callable[[str], None] = log or (lambda _message: None)
        self.logout = logout
        self.triggered = False
        self._lock = threading.Lock()

    def check(self, snapshot: Any | None) -> bool:
        reason = player_death_reason(snapshot)
        if reason is None:
            return False
        with self._lock:
            if self.triggered:
                return True
            self.triggered = True
        self.log(f"DEATH: {reason} - logging out and stopping the session")
        if self.stop_event is not None:
            try:
                self.stop_event.set()
            except Exception:  # noqa: BLE001, S110 - safety path must continue
                pass
        logged_out = False
        if self.logout is not None:
            try:
                logged_out = bool(self.logout())
            except Exception as exc:  # noqa: BLE001 - never crash the failsafe
                self.log(f"DEATH: logout failed: {exc}")
                logged_out = False
        if logged_out:
            self.log("DEATH: logged out; session stopped (failsafe)")
        else:
            self.log("DEATH: logout not confirmed; session stopped (failsafe)")
        return True
