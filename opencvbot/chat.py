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
    width: int,
    height: int,
    layout: str = "auto",
    *,
    canvas_offset: tuple[int, int] | None = None,
    canvas_size: tuple[int, int] | None = None,
) -> tuple[int, int, int, int]:
    """Pixel rectangle of the chat message area (excluding the tab bar)."""
    if width <= 0 or height <= 0:
        raise ValueError("width and height must be positive")
    resolved = resolve_layout(width, height, layout).name
    ox = oy = 0
    cw, ch = width, height
    if (
        canvas_offset is not None
        and canvas_size is not None
        and int(canvas_size[0]) > 0
        and int(canvas_size[1]) > 0
    ):
        ox, oy = int(canvas_offset[0]), int(canvas_offset[1])
        cw, ch = int(canvas_size[0]), int(canvas_size[1])
    if resolved == "fixed":
        return (
            ox,
            oy + max(0, round(0.66 * ch)),
            ox + min(cw, round(0.70 * cw)),
            oy + ch,
        )
    # Resizable UI is fixed-pixel: chatbox is 535x212 anchored bottom-left
    # (measured on 1920x1032), tab/filter bar is the bottom ~28 px.
    x2 = min(cw, 535)
    y1 = max(0, ch - 212)
    y2 = max(y1 + 1, ch - 28)
    return ox, oy + y1, ox + max(1, x2), oy + y2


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


def detect_chat_panel_rect(
    frame: np.ndarray, *, crop_mode: bool = False
) -> tuple[int, int, int, int] | None:
    """Locate the parchment chatbox/dialogue panel as ``(x1, y1, x2, y2)``.

    Works for fixed-classic, resizable and sidebar-inclusive captures.  Full
    frames are first constrained to the layout's chatbox zone so parchment
    world terrain elsewhere cannot be mistaken for the panel.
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
    row_run = _longest_mask_run(search.sum(axis=1), max(12, int(search_width * 0.15)))
    if row_run is None:
        return None
    y1, y2 = row_run
    if y2 - y1 + 1 < max(24, int(search_height * 0.12)):
        return None
    column_run = _longest_mask_run(
        search[y1 : y2 + 1].sum(axis=0),
        max(8, int((y2 - y1 + 1) * 0.15)),
    )
    if column_run is None:
        return None
    x1, x2 = column_run
    if x2 - x1 + 1 < max(100, int(search_width * 0.25)):
        return None
    return (
        int(x1 + search_left),
        int(y1 + search_top),
        int(x2 + 1 + search_left),
        int(y2 + 1 + search_top),
    )


def newest_lines_region(
    width: int,
    height: int,
    layout: str = "auto",
    *,
    canvas_offset: tuple[int, int] | None = None,
    canvas_size: tuple[int, int] | None = None,
) -> tuple[int, int, int, int]:
    """Pixel rectangle covering roughly the latest two chat lines."""
    resolved = resolve_layout(width, height, layout).name
    ox = oy = 0
    cw, ch = width, height
    if (
        canvas_offset is not None
        and canvas_size is not None
        and int(canvas_size[0]) > 0
        and int(canvas_size[1]) > 0
    ):
        ox, oy = int(canvas_offset[0]), int(canvas_offset[1])
        cw, ch = int(canvas_size[0]), int(canvas_size[1])
    if resolved == "fixed":
        y1 = max(0, round(0.90 * ch))
        y2 = max(y1 + 1, min(ch, round(0.975 * ch)))
        return ox, oy + y1, ox + min(cw, round(0.68 * cw)), oy + y2
    y2 = max(1, ch - 30)
    y1 = max(0, y2 - 46)
    return ox, oy + y1, ox + min(cw, 470), oy + max(y1 + 1, y2)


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
        self,
        frame: np.ndarray,
        layout: str = "auto",
        *,
        canvas_offset: tuple[int, int] | None = None,
        canvas_size: tuple[int, int] | None = None,
    ) -> tuple[int, int]:
        """``(matches in the whole chatbox, matches in the newest lines)``."""
        name = "reach_fail"
        if name not in self.templates or not isinstance(frame, np.ndarray):
            return 0, 0
        height, width = frame.shape[:2]
        whole = self.count_in_region(
            frame,
            name,
            chat_region(
                width,
                height,
                layout,
                canvas_offset=canvas_offset,
                canvas_size=canvas_size,
            ),
        )
        latest = self.count_in_region(
            frame,
            name,
            newest_lines_region(
                width,
                height,
                layout,
                canvas_offset=canvas_offset,
                canvas_size=canvas_size,
            ),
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
