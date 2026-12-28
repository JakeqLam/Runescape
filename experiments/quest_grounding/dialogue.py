"""Read-only dialogue/chat interface observer with fail-closed abstention.

Existing project OCR/templates cover UpText glyphs and a small set of chat templates
(for example ``I can't reach that!``).  They do not provide general NPC dialogue or
choice transcription.  This observer detects the chatbox panel, extracts only template-
verified messages, and abstains on semantic dialogue transcript/options until a
validated OCR/choice provider and annotated real dialogue frames exist.
"""

from __future__ import annotations

from time import perf_counter

import cv2
import numpy as np

from opencvbot.chat import ChatWatcher, chat_region
from opencvbot.layout import resolve_layout

from .contracts import (
    DialogueObservation,
    ProviderEvidence,
    Rect,
    clamp_confidence,
    sha256_frame,
)

PROVIDER_NAME = "dialogue_chatbox_templates"
PROVIDER_VERSION = "qh002-dialogue-1.0.0"


def _region_for_frame(frame: np.ndarray, crop_mode: bool) -> Rect:
    height, width = frame.shape[:2]
    if crop_mode:
        return Rect(0, 0, width, height)
    x1, y1, x2, y2 = chat_region(width, height, "auto")
    return Rect(int(x1), int(y1), int(x2), int(y2))


def _parchment_fraction(frame: np.ndarray, region: Rect) -> float:
    crop = frame[region.y1 : region.y2, region.x1 : region.x2]
    if crop.size == 0:
        return 0.0
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    hue = hsv[..., 0]
    sat = hsv[..., 1]
    val = hsv[..., 2]
    mask = (hue >= 10) & (hue <= 40) & (sat >= 15) & (sat <= 150) & (val >= 105)
    return float(mask.mean())


class DialogueObserver:
    """Detect chatbox panel/known chat templates and abstain on dialogue semantics."""

    def __init__(self, *, panel_min_parchment_fraction: float = 0.18) -> None:
        self.watcher = ChatWatcher()
        self.panel_min_parchment_fraction = float(panel_min_parchment_fraction)

    def observe(
        self,
        frame: np.ndarray,
        *,
        crop_mode: bool = False,
        layout: str = "auto",
        captured_at_ms: int | None = None,
        frame_sha256: str | None = None,
    ) -> DialogueObservation:
        started = perf_counter()
        if not isinstance(frame, np.ndarray) or frame.ndim != 3 or frame.shape[2] != 3:
            raise ValueError("frame must be a BGR numpy array of shape (h, w, 3)")
        height, width = frame.shape[:2]
        evidence = ProviderEvidence(
            provider=PROVIDER_NAME,
            provider_version=PROVIDER_VERSION,
            frame_sha256=frame_sha256 or sha256_frame(frame),
            captured_at_ms=captured_at_ms,
            metadata={
                "crop_mode": bool(crop_mode),
                "layout": resolve_layout(
                    width, height, layout if not crop_mode else "none"
                ).name,
                "templates": self.watcher.labels(),
            },
        )
        region = _region_for_frame(frame, crop_mode)
        parchment = _parchment_fraction(frame, region)
        panel_present = parchment >= self.panel_min_parchment_fraction
        diagnostics: list[str] = []
        matched_templates: list[str] = []
        recognized_messages: list[str] = []
        if panel_present:
            counts = {
                label: self.watcher.count_in_region(
                    frame, label, (region.x1, region.y1, region.x2, region.y2)
                )
                for label in self.watcher.labels()
            }
            if counts.get("reach_fail", 0) > 0:
                matched_templates.append("reach_fail")
                recognized_messages.append("I can't reach that!")
            diagnostics.append(f"parchment_fraction={parchment:.3f}")
            diagnostics.append(
                "known_template_matches="
                + ",".join(f"{key}:{value}" for key, value in sorted(counts.items()))
            )
        else:
            diagnostics.append("chatbox_panel_not_detected")
        # General dialogue text/choice transcription is not implemented; fail closed.
        abstention_reason = (
            "dialogue_transcript_and_choice_ocr_not_available"
            if panel_present
            else "chatbox_panel_not_detected"
        )
        confidence = clamp_confidence(
            0.85 if matched_templates else (0.65 if panel_present else 0.0)
        )
        return DialogueObservation(
            available=bool(panel_present),
            panel_present=bool(panel_present),
            is_dialogue_modal=None,
            text_available=bool(recognized_messages),
            recognized_messages=tuple(recognized_messages),
            matched_templates=tuple(matched_templates),
            lines=(),
            options=(),
            speaker=None,
            abstained=True,
            abstention_reason=abstention_reason,
            confidence=confidence,
            evidence=evidence,
            latency_ms=(perf_counter() - started) * 1000.0,
            diagnostics=tuple(diagnostics),
        )
