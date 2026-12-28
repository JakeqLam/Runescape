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


def _longest_mask_run(values: np.ndarray, threshold: float) -> tuple[int, int] | None:
    best: tuple[int, int] | None = None
    start: int | None = None
    previous = -1
    for index, value in enumerate(values):
        if value >= threshold:
            if start is None:
                start = index
            previous = index
        elif start is not None:
            if best is None or previous - start > best[1] - best[0]:
                best = (start, previous)
            start = None
    if start is not None and (best is None or previous - start > best[1] - best[0]):
        best = (start, previous)
    return best


def detect_dialogue_panel_rect(
    frame: np.ndarray, *, crop_mode: bool = False
) -> Rect | None:
    """Locate the parchment dialogue/chat panel rectangle in a frame.

    The detector uses colour runs rather than a fixed layout so it works for
    fixed-classic, resizable and sidebar-inclusive captures.  It searches only
    the lower-left viewport region and returns ``None`` when no plausible panel
    is visible (for example on a login screen).
    """
    if not isinstance(frame, np.ndarray) or frame.ndim != 3 or frame.shape[2] != 3:
        raise ValueError("frame must be a BGR numpy array of shape (h, w, 3)")
    height, width = frame.shape[:2]
    if height < 80 or width < 120:
        return None
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    mask = (
        (hsv[..., 0] >= 10)
        & (hsv[..., 0] <= 40)
        & (hsv[..., 1] >= 15)
        & (hsv[..., 1] <= 150)
        & (hsv[..., 2] >= 105)
    )
    if crop_mode:
        search_left, search_top, search_right, search_bottom = 0, 0, width, height
    else:
        # Restrict to the layout's chatbox zone so parchment-coloured world
        # terrain elsewhere cannot be mistaken for the dialogue panel.
        chat_left, chat_top, chat_right, chat_bottom = chat_region(
            width, height, "auto"
        )
        search_left = max(0, int(chat_left) - 4)
        search_top = max(0, int(chat_top) - 8)
        search_right = min(width, int(chat_right) + 8)
        search_bottom = min(height, int(chat_bottom) + 12)
    search = mask[search_top:search_bottom, search_left:search_right]
    search_height, search_width = search.shape[:2]
    if search_width <= 0 or search_height <= 0:
        return None
    row_threshold = max(12, int(search_width * 0.15))
    row_run = _longest_mask_run(search.sum(axis=1), row_threshold)
    if row_run is None:
        return None
    y1, y2 = row_run
    if y2 - y1 + 1 < max(24, int(search_height * 0.12)):
        return None
    column_threshold = max(8, int((y2 - y1 + 1) * 0.15))
    column_run = _longest_mask_run(search[y1 : y2 + 1].sum(axis=0), column_threshold)
    if column_run is None:
        return None
    x1, x2 = column_run
    if x2 - x1 + 1 < max(100, int(search_width * 0.25)):
        return None
    return Rect(
        int(x1 + search_left),
        int(y1 + search_top),
        int(x2 + 1 + search_left),
        int(y2 + 1 + search_top),
    )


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
        diagnostics: list[str] = [diagnostics_rect]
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
            is_dialogue_modal=None,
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
