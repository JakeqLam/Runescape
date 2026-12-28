"""Read-only pixel login/world screen observer.

The observer delegates detection and state mapping to the shared
``opencvbot.session`` infrastructure used by the OpenCVBot login handler.  It
only adapts the shared :class:`SessionState` into the QH-002
``WorldObservation`` contract; indeterminate states remain unavailable so
QH-001 keeps the world unknown instead of guessing logged-in status.
"""

from __future__ import annotations

from time import perf_counter
from typing import Any

import numpy as np

from opencvbot.session import (
    LOGGED_IN_STATES,
    LOGGED_OUT_STATES,
    SessionState,
    detect_session_state,
)

from .contracts import ProviderEvidence, WorldObservation, sha256_frame

PROVIDER_NAME = "opencvbot_session_state"
PROVIDER_VERSION = "qh002-world-2.0.0"


class WorldObserver:
    """Classify login/in-game state from a real client frame with abstention."""

    def observe(
        self,
        frame: np.ndarray,
        *,
        snapshot: Any | None = None,
        captured_at_ms: int | None = None,
        frame_sha256: str | None = None,
    ) -> WorldObservation:
        started = perf_counter()
        if not isinstance(frame, np.ndarray) or frame.ndim != 3 or frame.shape[2] != 3:
            raise ValueError("frame must be a BGR numpy array of shape (h, w, 3)")
        session_state: SessionState = detect_session_state(frame, snapshot=snapshot)
        if session_state.logged_in is True:
            game_state: str | None = "logged_in"
        elif session_state.logged_in is False:
            game_state = session_state.effective_state
        else:
            game_state = None
        evidence = ProviderEvidence(
            provider=PROVIDER_NAME,
            provider_version=PROVIDER_VERSION,
            frame_sha256=frame_sha256 or sha256_frame(frame),
            captured_at_ms=captured_at_ms,
            metadata={
                "session_state": session_state.to_dict(),
                "mapping": {
                    "logged_in_states": sorted(LOGGED_IN_STATES),
                    "logged_out_states": sorted(LOGGED_OUT_STATES),
                },
            },
        )
        return WorldObservation(
            available=session_state.logged_in is not None,
            logged_in=session_state.logged_in,
            game_state=game_state,
            visual_state=session_state.effective_state,
            confidence=session_state.confidence,
            evidence=evidence,
            latency_ms=(perf_counter() - started) * 1000.0,
            diagnostics=session_state.diagnostics,
        )
