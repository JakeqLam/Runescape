"""Chatbox message detection, used to spot failed ("I can't reach that!") attacks.

OSRS prints ``I can't reach that!`` in black text in the bottom-left chatbox
when a clicked target has no walkable path.  ``assets/chat/reach_fail.png`` is
that chat line cropped from a real 1920x1032 frame; the chat font is fixed
pixel size, so template matching works at any client window size.
"""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from opencvbot.layout import resolve_layout

DEFAULT_CHAT_DIR = Path(__file__).resolve().parent / "assets" / "chat"
DEFAULT_CHAT_THRESHOLD = 0.78


def chat_region(
    width: int, height: int, layout: str = "auto"
) -> tuple[int, int, int, int]:
    """Pixel rectangle of the chat message area (excluding the tab bar)."""
    if width <= 0 or height <= 0:
        raise ValueError("width and height must be positive")
    resolved = resolve_layout(width, height, layout).name
    if resolved == "fixed":
        return (
            0,
            max(0, round(0.66 * height)),
            min(width, round(0.70 * width)),
            height,
        )
    # Resizable UI is fixed-pixel: chatbox is 535x212 anchored bottom-left
    # (measured on 1920x1032), tab/filter bar is the bottom ~28 px.
    x2 = min(width, 535)
    y1 = max(0, height - 212)
    y2 = max(y1 + 1, height - 28)
    return 0, y1, max(1, x2), y2


def newest_lines_region(
    width: int, height: int, layout: str = "auto"
) -> tuple[int, int, int, int]:
    """Pixel rectangle covering roughly the latest two chat lines."""
    resolved = resolve_layout(width, height, layout).name
    if resolved == "fixed":
        y1 = max(0, round(0.90 * height))
        y2 = max(y1 + 1, min(height, round(0.975 * height)))
        return 0, y1, min(width, round(0.68 * width)), y2
    y2 = max(1, height - 30)
    y1 = max(0, y2 - 46)
    return 0, y1, min(width, 470), max(y1 + 1, y2)


class ChatWatcher:
    """Count occurrences of a chat message template in a frame's chatbox."""

    def __init__(
        self,
        chat_dir: Path | str = DEFAULT_CHAT_DIR,
        threshold: float = DEFAULT_CHAT_THRESHOLD,
    ) -> None:
        self.chat_dir = Path(chat_dir)
        self.threshold = float(threshold)
        self.templates: dict[str, np.ndarray] = {}
        if self.chat_dir.is_dir():
            for path in sorted(self.chat_dir.glob("*.png")):
                image = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
                if image is not None and image.size:
                    self.templates[path.stem] = image.astype(np.float32)

    def labels(self) -> list[str]:
        return sorted(self.templates)

    def count_in_region(
        self,
        frame: np.ndarray,
        name: str,
        region: tuple[int, int, int, int] | None,
        threshold: float | None = None,
    ) -> int:
        template = self.templates.get(name)
        if template is None or not isinstance(frame, np.ndarray) or frame.ndim != 3:
            return 0
        height, width = frame.shape[:2]
        if region is None:
            x1, y1, x2, y2 = chat_region(width, height)
        else:
            x1, y1, x2, y2 = region
            x1, x2 = max(0, min(width, x1)), max(0, min(width, x2))
            y1, y2 = max(0, min(height, y1)), max(0, min(height, y2))
        if x2 - x1 < template.shape[1] or y2 - y1 < template.shape[0]:
            return 0
        gray = cv2.cvtColor(frame[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY).astype(np.float32)
        result = cv2.matchTemplate(gray, template, cv2.TM_CCOEFF_NORMED)
        result = np.nan_to_num(result, nan=0.0)
        need = self.threshold if threshold is None else float(threshold)
        local_max = (result >= need) & (
            result >= cv2.dilate(result, np.ones((5, 5), np.uint8))
        )
        return int(np.count_nonzero(local_max))

    def reach_fail_counts(
        self, frame: np.ndarray, layout: str = "auto"
    ) -> tuple[int, int]:
        """``(matches in the whole chatbox, matches in the newest lines)``."""
        name = "reach_fail"
        if name not in self.templates or not isinstance(frame, np.ndarray):
            return 0, 0
        height, width = frame.shape[:2]
        whole = self.count_in_region(frame, name, chat_region(width, height, layout))
        latest = self.count_in_region(
            frame, name, newest_lines_region(width, height, layout)
        )
        return whole, latest

    def new_reach_failure(
        self,
        before: tuple[int, int] | None,
        after: tuple[int, int],
    ) -> bool:
        """True when ``after`` shows a newly appeared reach-failure message."""
        if after[0] <= 0 and after[1] <= 0:
            return False
        if before is None:
            return after[1] > 0
        return after[0] > before[0] or (after[1] > before[1])
