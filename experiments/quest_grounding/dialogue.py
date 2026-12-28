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


def detect_dialogue_panel_rect(
    frame: np.ndarray, *, crop_mode: bool = False
) -> Rect | None:
    """Locate the parchment dialogue/chat panel rectangle in a frame."""
    from opencvbot.chat import detect_chat_panel_rect

    rect = detect_chat_panel_rect(frame, crop_mode=crop_mode)
    return Rect(*rect) if rect is not None else None


def _has_chatbox_message_chrome(
    frame: np.ndarray, panel_rect: Rect, *, crop_mode: bool
) -> bool:
    """Return True when explicit normal-chatbox tabs/scrollbar chrome is visible.

    NPC dialogue modals replace the normal chatbox without the chat filter tab
    bar/scrollbar.  Detecting the chrome lets normal player/system chat
    messages be marked non-modal rather than treated as active NPC dialogue.
    Unknown/modal layouts are left unclassified (caller keeps ``None``).
    """
    height, width = frame.shape[:2]
    x1, y1, x2, y2 = (
        panel_rect.x1,
        panel_rect.y1,
        panel_rect.x2,
        panel_rect.y2,
    )
    if not crop_mode:
        strip_top = max(0, min(height, y2))
        strip_bottom = max(strip_top, min(height, y2 + 28))
        if strip_bottom - strip_top >= 8 and x2 > x1:
            strip = frame[strip_top:strip_bottom, x1:x2]
            hsv = cv2.cvtColor(strip, cv2.COLOR_BGR2HSV)
            dark_fraction = float((hsv[..., 2] < 100).mean())
            if dark_fraction >= 0.60:
                return True
    # Normal chatbox scrollbar: a dark vertical strip immediately right of the
    # parchment panel.  Dialogue modals do not show this scrollbar.
    right_left = max(0, min(width, x2))
    right_right = max(right_left, min(width, x2 + 32))
    if right_right - right_left >= 8 and y2 > y1:
        strip = frame[y1:y2, right_left:right_right]
        hsv = cv2.cvtColor(strip, cv2.COLOR_BGR2HSV)
        dark_fraction = float((hsv[..., 2] < 100).mean())
        if dark_fraction >= 0.40:
            return True
    return False


class DialogueObserver:
    """Detect chatbox panel/known chat templates and abstain on dialogue semantics."""

    def __init__(
        self,
        *,
        panel_min_parchment_fraction: float = 0.18,
        ocr: object | None = None,
    ) -> None:
        self.watcher = ChatWatcher()
        self.panel_min_parchment_fraction = float(panel_min_parchment_fraction)
        self.ocr = ocr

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
        panel_rect = detect_dialogue_panel_rect(frame, crop_mode=crop_mode)
        panel_present = (
            panel_rect is not None and parchment >= self.panel_min_parchment_fraction
        )
        if panel_present:
            diagnostics_rect = f"panel_rect={panel_rect.to_list()}"
        else:
            diagnostics_rect = "panel_rect_not_detected"
        is_dialogue_modal = (
            False
            if panel_present
            and panel_rect is not None
            and _has_chatbox_message_chrome(frame, panel_rect, crop_mode=crop_mode)
            else None
        )
        diagnostics: list[str] = [
            diagnostics_rect,
            (
                "chatbox_message_chrome_detected"
                if is_dialogue_modal is False
                else "dialogue_modal_status_unknown"
            ),
        ]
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
        # General dialogue text/choice transcription uses an optional validated
        # OCR provider; without one, or when it abstains, fail closed.
        ocr_lines: tuple[str, ...] = ()
        ocr_abstained = True
        confidence = clamp_confidence(
            0.85 if matched_templates else (0.65 if panel_present else 0.0)
        )
        if panel_present and self.ocr is not None:
            try:
                ocr_result = self.ocr.recognize_frame(
                    frame,
                    crop_mode=crop_mode,
                    panel_rect=(
                        panel_rect.x1,
                        panel_rect.y1,
                        panel_rect.x2,
                        panel_rect.y2,
                    )
                    if panel_rect is not None
                    else None,
                )
                diagnostics.extend(str(item) for item in ocr_result.diagnostics)
                if not ocr_result.abstained and ocr_result.lines:
                    ocr_lines = tuple(
                        line.text for line in ocr_result.lines if line.text
                    )
                    if ocr_lines:
                        ocr_abstained = False
                        confidence = clamp_confidence(
                            max(confidence, float(ocr_result.confidence))
                        )
            except Exception as exc:  # noqa: BLE001 - optional OCR must not crash observer
                diagnostics.append(f"ocr_error={type(exc).__name__}")
        if panel_present and not ocr_abstained:
            abstention_reason = None
            recognized_messages = tuple(recognized_messages) + ocr_lines
        elif panel_present:
            abstention_reason = (
                "dialogue_transcript_and_choice_ocr_not_available"
                if self.ocr is None
                else "dialogue_ocr_unavailable_or_abstained"
            )
        else:
            abstention_reason = "chatbox_panel_not_detected"
        return DialogueObservation(
            available=bool(panel_present),
            panel_present=bool(panel_present),
            is_dialogue_modal=is_dialogue_modal,
            text_available=bool(recognized_messages) or bool(ocr_lines),
            recognized_messages=tuple(recognized_messages),
            matched_templates=tuple(matched_templates),
            lines=ocr_lines,
            options=(),
            speaker=None,
            abstained=ocr_abstained,
            abstention_reason=abstention_reason,
            confidence=confidence,
            panel_rect=panel_rect if panel_present else None,
            evidence=evidence,
            latency_ms=(perf_counter() - started) * 1000.0,
            diagnostics=tuple(diagnostics),
        )
