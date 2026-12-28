"""Read-only pixel login/world screen observer.

The observer reuses the existing colour-region login screen classifier and maps
its explicit visual states onto the QH-001 ``world`` block.  Indeterminate
states (``connecting``/``unknown``) remain unavailable so QH-001 keeps the world
unknown instead of guessing logged-in status.
"""

from __future__ import annotations

from time import perf_counter

import numpy as np

from opencvbot.login import detect_auth_state, screen_features

from .contracts import ProviderEvidence, WorldObservation, sha256_frame

PROVIDER_NAME = "opencvbot_login_screen_state"
PROVIDER_VERSION = "qh002-world-1.0.0"

LOGGED_IN_STATES = frozenset({"in_game", "logout_panel"})
LOGGED_OUT_STATES = frozenset({"play_now", "disconnected", "lobby", "login_choice"})


class WorldObserver:
    """Classify login/in-game state from a real client frame with abstention."""

    def observe(
        self,
        frame: np.ndarray,
        *,
        captured_at_ms: int | None = None,
        frame_sha256: str | None = None,
    ) -> WorldObservation:
        started = perf_counter()
        if not isinstance(frame, np.ndarray) or frame.ndim != 3 or frame.shape[2] != 3:
            raise ValueError("frame must be a BGR numpy array of shape (h, w, 3)")
        visual_state = detect_auth_state(frame)
        features = screen_features(frame)
        if visual_state in LOGGED_IN_STATES:
            logged_in: bool | None = True
            game_state: str | None = "logged_in"
            confidence = 0.9 if visual_state == "in_game" else 0.8
        elif visual_state in LOGGED_OUT_STATES:
            logged_in = False
            game_state = visual_state
            confidence = 0.9 if visual_state in {"play_now", "lobby"} else 0.75
        else:
            logged_in = None
            game_state = None
            confidence = 0.0
        evidence = ProviderEvidence(
            provider=PROVIDER_NAME,
            provider_version=PROVIDER_VERSION,
            frame_sha256=frame_sha256 or sha256_frame(frame),
            captured_at_ms=captured_at_ms,
            metadata={
                "visual_state": visual_state,
                "canvas_width": features.get("canvas_width"),
                "mean_brightness": features.get("mean_brightness"),
                "mapping": {
                    "logged_in_states": sorted(LOGGED_IN_STATES),
                    "logged_out_states": sorted(LOGGED_OUT_STATES),
                },
            },
        )
        return WorldObservation(
            available=logged_in is not None,
            logged_in=logged_in,
            game_state=game_state,
            visual_state=visual_state,
            confidence=confidence,
            evidence=evidence,
            latency_ms=(perf_counter() - started) * 1000.0,
            diagnostics=(
                f"visual_state={visual_state}",
                "indeterminate_state_abstained"
                if logged_in is None
                else "state_mapped_from_pixel_regions",
            ),
        )
