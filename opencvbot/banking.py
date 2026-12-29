"""Dynamic banking helpers: bank destinations and bank-interface geometry.

Recorded bank macros are just click sequences; combat bank trips no longer use
them.  Banking after kills instead measures the bundled WaspLib web graph
route to every supported ground-floor bank, picks the nearest one and walks
there with live Target Lens telemetry, clicks a reachable bank booth, deposits
the inventory and walks back to the starting spot.

The open bank interface is located dynamically in each captured frame: its
large brown interior rectangle keeps a fixed width in the resized UI while
shifting horizontally with the viewport and stretching vertically with the
window, so the Deposit inventory and close controls are derived from that
detected box rather than fixed canvas coordinates.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np


@dataclass(frozen=True)
class AutoBank:
    """A supported ground-floor bank destination (goal near its booths)."""

    key: str
    name: str
    goal: tuple[float, float]
    tolerance: float = 2.5

    @property
    def label(self) -> str:
        return f"(auto) {self.name} bank"


#: Booths are WaspLib bank-booth map coordinates converted to world tiles and
#: offset onto the customer-side floor.  Coordinates were checked against the
#: bundled WaspLib map/graph; Lumbridge Castle bank is upstairs and Al Kharid
#: needs the toll gate, so neither is listed.
DRAYNOR_BANK = AutoBank("draynor", "Draynor", (3093.4, 3242.9))
FALADOR_WEST_BANK = AutoBank("falador_west", "Falador West", (2946.1, 3367.9))
FALADOR_EAST_BANK = AutoBank("falador_east", "Falador East", (3011.1, 3355.1))
VARROCK_WEST_BANK = AutoBank("varrock_west", "Varrock West", (3183.9, 3440.1))
VARROCK_EAST_BANK = AutoBank("varrock_east", "Varrock East", (3254.1, 3419.6))
EDGEVILLE_BANK = AutoBank("edgeville", "Edgeville", (3094.1, 3490.9))
GRAND_EXCHANGE_BANK = AutoBank("grand_exchange", "Grand Exchange", (3165.1, 3492.9))
SEERS_BANK = AutoBank("seers_village", "Seers' Village", (2724.6, 3492.9))
CATHERBY_BANK = AutoBank("catherby", "Catherby", (2808.9, 3440.9))

AUTO_BANKS: tuple[AutoBank, ...] = (
    DRAYNOR_BANK,
    FALADOR_WEST_BANK,
    FALADOR_EAST_BANK,
    VARROCK_WEST_BANK,
    VARROCK_EAST_BANK,
    EDGEVILLE_BANK,
    GRAND_EXCHANGE_BANK,
    SEERS_BANK,
    CATHERBY_BANK,
)


def nearest_bank(
    start_xy: tuple[float, float],
    *,
    banks: tuple[AutoBank, ...] = AUTO_BANKS,
    tile_reachable: Any | None = None,
    snapshot: Any | None = None,
) -> tuple[AutoBank, float] | None:
    """Return the supported bank with the shortest walkable route from here.

    Returns ``(bank, route_distance_tiles)``.  When the current reachability
    grid blocks every direct route (for example when standing inside a fenced
    cow pen with a closed gate), reachable gate/door detours are tried using
    the snapshot's exported objects so a bank behind a closed fence is not
    mistaken for the nearest one by straight-line distance.
    """
    from opencvbot import webwalk

    start = (float(start_xy[0]), float(start_xy[1]))
    local = (
        webwalk._local_reachability(tile_reachable, start)
        if tile_reachable is not None
        else None
    )
    best: tuple[AutoBank, float] | None = None
    for bank in banks:
        try:
            route, _node = webwalk._best_route(
                start,
                bank.goal,
                set(),
                tile_reachable=tile_reachable,
            )
        except Exception:  # noqa: BLE001 - graph errors must not break banking
            route = []
        distance: float | None = None
        if len(route) >= 3:
            distance = webwalk._polyline_length(route)
        elif snapshot is not None:
            try:
                detour = webwalk._gate_detour_route(
                    start,
                    bank.goal,
                    snapshot=snapshot,
                    blocked=set(),
                    tile_reachable=local or tile_reachable,
                    rng=None,
                    require_blocked_point=True,
                )
                tail: list[tuple[float, float]] = []
                if detour is not None:
                    gate_xy, detour_route = detour
                    tail, _tail_node = webwalk._best_route(
                        gate_xy,
                        bank.goal,
                        set(),
                        tile_reachable=None,
                    )
                if detour is not None and len(tail) >= 3:
                    distance = webwalk._polyline_length(
                        detour_route
                    ) + webwalk._polyline_length(tail[1:])
            except Exception:  # noqa: BLE001 - graph errors must not break banking
                distance = None
        if distance is None:
            continue
        if best is None or distance < best[1]:
            best = (bank, distance)
    if best is not None:
        return best
    if not banks:
        return None
    fallback = min(
        banks,
        key=lambda bank: math.hypot(bank.goal[0] - start[0], bank.goal[1] - start[1]),
    )
    distance = math.hypot(fallback.goal[0] - start[0], fallback.goal[1] - start[1])
    return fallback, distance


#: Bank interior fill colour (uniform dark brown in the classic UI).
_BANK_BROWN_BGR = (52, 62, 72)
_BROWN_TOLERANCE = 12

#: Offsets of the Deposit inventory (brown backpack + green arrow) and close
#: X controls relative to the detected bank-interior rectangle: deposit is
#: ``(x + 415, bottom - 14)`` and close is ``(x + 464, y - 20)``.
_BANK_DEPOSIT_OFFSET = (415, -14)
_BANK_CLOSE_OFFSET = (464, -20)
#: Bank bottom-row quantity mode buttons (1/5/10/X/All) at ``bottom - 19``.
_BANK_QUANTITY_OFFSETS: dict[str, tuple[int, int]] = {
    "1": (98, -19),
    "5": (135, -19),
    "10": (172, -19),
    "x": (209, -19),
    "all": (246, -19),
}
#: Bank vertical scrollbar arrows relative to the interior box (same offsets
#: in fixed and resizable captures): up is ``(x + 462, y + 43)`` from the top,
#: down is ``(x + 462, bottom - 51)``.
_BANK_SCROLL_UP_OFFSET = (462, 43)
_BANK_SCROLL_DOWN_OFFSET = (462, -51)
#: First bank item cell centre (top-left, reading order) and grid pitch,
#: measured from fixed/resizable bank captures relative to the interior box.
_BANK_FIRST_SLOT_OFFSET = (66, 54)
_BANK_SLOT_PITCH = (48, 36)
_BANK_COLUMNS = 8
#: Bank item icon template geometry: a 31x27 patch centred on the cell; the
#: top-left 18x14 quadrant holds quantity digits and is ignored when matching.
_BANK_ICON_HALF_W = 15
_BANK_ICON_HALF_H = 13
_BANK_ICON_MASK = np.ones(
    (2 * _BANK_ICON_HALF_H + 1, 2 * _BANK_ICON_HALF_W + 1), dtype=bool
)
_BANK_ICON_MASK[:14, :18] = False
_BANK_ICON_SEARCH_PX = 5
#: Masked normalized cross-correlation needed to trust an icon match (same
#: icon renders ~0.95-1.0, similar-looking items stay around 0.8 or below).
BANK_ICON_MATCH_THRESHOLD = 0.72


def find_bank_interior_box(
    frame: np.ndarray | None,
) -> tuple[int, int, int, int] | None:
    """Locate the open bank's large brown interior rectangle in a frame.

    The bank window keeps a fixed ~476 px interior width in the classic UI
    but its horizontal position follows the resizable viewport (and its
    height stretches with the window), so detect it from the brown fill
    instead of hardcoding canvas coordinates.  Returns frame coordinates
    ``(x, y, width, height)``.
    """
    if frame is None or getattr(frame, "ndim", 0) != 3 or frame.shape[2] < 3:
        return None
    target = np.array(_BANK_BROWN_BGR, dtype=np.int16)
    difference = np.abs(frame[:, :, :3].astype(np.int16) - target).max(axis=2)
    mask = (difference <= _BROWN_TOLERANCE).astype(np.uint8)
    count, _labels, stats, _centroids = cv2.connectedComponentsWithStats(mask, 8)
    best: tuple[int, int, int, int, int] | None = None
    for index in range(1, count):
        x, y, width, height, area = (int(v) for v in stats[index])
        if width < 350 or height < 180 or area < 60000:
            continue
        if best is None or area > best[4]:
            best = (x, y, width, height, area)
    if best is None:
        return None
    return best[0], best[1], best[2], best[3]


def bank_deposit_point(box: tuple[int, int, int, int]) -> tuple[int, int]:
    """Frame-pixel centre of Deposit inventory inside an interior box."""
    x, y, _width, height = box
    dx, dy = _BANK_DEPOSIT_OFFSET
    return x + dx, y + height + dy


def bank_close_point(box: tuple[int, int, int, int]) -> tuple[int, int]:
    """Frame-pixel centre of the bank close X inside an interior box."""
    x, y, _width, _height = box
    dx, dy = _BANK_CLOSE_OFFSET
    return x + dx, y + dy


def bank_quantity_point(box: tuple[int, int, int, int], mode: str) -> tuple[int, int]:
    """Frame-pixel centre of a bank withdraw-quantity button (1/5/10/X/All)."""
    key = str(mode).strip().lower()
    if key not in _BANK_QUANTITY_OFFSETS:
        raise ValueError(f"unknown quantity mode {mode!r}")
    x, y, _width, height = box
    dx, dy = _BANK_QUANTITY_OFFSETS[key]
    return x + dx, y + height + dy


def bank_scroll_point(
    box: tuple[int, int, int, int], direction: str
) -> tuple[int, int]:
    """Frame-pixel centre of the bank scrollbar up/down arrow button."""
    key = str(direction).strip().lower()
    x, y, _width, height = box
    if key == "up":
        dx, dy = _BANK_SCROLL_UP_OFFSET
        return x + dx, y + dy
    if key == "down":
        dx, dy = _BANK_SCROLL_DOWN_OFFSET
        return x + dx, y + height + dy
    raise ValueError(f"unknown scroll direction {direction!r}")


def bank_visible_rows(box: tuple[int, int, int, int]) -> int:
    """Number of full bank grid rows visible in the detected interior box."""
    rows = (int(box[3]) - 108) // _BANK_SLOT_PITCH[1] + 1
    return max(1, rows)


def bank_icon_template(
    frame: np.ndarray | None, center: tuple[int, int]
) -> np.ndarray | None:
    """Crop a 31x27 BGR icon template centred on an inventory cell.

    Returns ``None`` when the patch is outside the frame or looks blank (no
    item drawn), so a deposit is not attempted without a usable template.
    """
    if frame is None or getattr(frame, "ndim", 0) != 3 or frame.shape[2] < 3:
        return None
    cx, cy = int(center[0]), int(center[1])
    x0 = cx - _BANK_ICON_HALF_W
    x1 = cx + _BANK_ICON_HALF_W + 1
    y0 = cy - _BANK_ICON_HALF_H
    y1 = cy + _BANK_ICON_HALF_H + 1
    frame_h, frame_w = frame.shape[:2]
    if x0 < 0 or y0 < 0 or x1 > frame_w or y1 > frame_h:
        return None
    patch = np.ascontiguousarray(frame[y0:y1, x0:x1, :3]).copy()
    masked = patch[_BANK_ICON_MASK].astype(np.float32)
    # Spatial variation per channel: a flat cell background (no item icon)
    # has a constant BGR colour even though its channel values differ.
    if float(masked.std(axis=0).mean()) < 6.0:
        return None
    return patch


def match_bank_icon(
    frame: np.ndarray | None,
    box: tuple[int, int, int, int],
    template: np.ndarray | None,
    *,
    rows: int | None = None,
    search_px: int = _BANK_ICON_SEARCH_PX,
    threshold: float = BANK_ICON_MATCH_THRESHOLD,
) -> tuple[float, tuple[int, int] | None]:
    """Find ``template`` among the visible bank cells via masked NCC.

    Returns ``(best_score, cell_centre_frame)`` where ``cell_centre_frame`` is
    the centre of the best-matching bank cell when the score reaches
    ``threshold``, otherwise ``None``.
    """
    if (
        frame is None
        or template is None
        or getattr(frame, "ndim", 0) != 3
        or getattr(template, "ndim", 0) != 3
    ):
        return 0.0, None
    if template.shape[:2] != _BANK_ICON_MASK.shape:
        return 0.0, None
    bx, by, _bw, _bh = (int(value) for value in box)
    visible_rows = bank_visible_rows(box) if rows is None else max(1, int(rows))
    mask = _BANK_ICON_MASK
    wanted = template[:, :, :3][mask].astype(np.float32).reshape(-1)
    wanted = wanted - float(wanted.mean())
    wanted_norm = float(np.linalg.norm(wanted))
    if wanted_norm < 1e-3:
        return 0.0, None
    search = max(0, int(search_px))
    half_w, half_h = _BANK_ICON_HALF_W, _BANK_ICON_HALF_H
    patch_h = 2 * half_h + 1
    patch_w = 2 * half_w + 1
    frame_h, frame_w = frame.shape[:2]
    best_score = 0.0
    best_center: tuple[int, int] | None = None
    for row in range(visible_rows):
        for column in range(_BANK_COLUMNS):
            cx = bx + _BANK_FIRST_SLOT_OFFSET[0] + column * _BANK_SLOT_PITCH[0]
            cy = by + _BANK_FIRST_SLOT_OFFSET[1] + row * _BANK_SLOT_PITCH[1]
            x0 = cx - half_w - search
            x1 = cx + half_w + search + 1
            y0 = cy - half_h - search
            y1 = cy + half_h + search + 1
            if x0 < 0 or y0 < 0 or x1 > frame_w or y1 > frame_h:
                continue
            region = np.asarray(frame[y0:y1, x0:x1, :3], dtype=np.float32)
            windows = np.lib.stride_tricks.sliding_window_view(
                region, (patch_h, patch_w), axis=(0, 1)
            )
            # (dy, dx, 3, patch_h, patch_w) -> masked patch vectors.
            patches = windows.transpose(0, 1, 3, 4, 2)[:, :, mask, :]
            vectors = patches.reshape(-1, wanted.size)
            vectors = vectors - vectors.mean(axis=1, keepdims=True)
            norms = np.linalg.norm(vectors, axis=1)
            scores = np.zeros(vectors.shape[0], dtype=np.float32)
            valid = norms > 1e-3
            scores[valid] = (vectors[valid] @ wanted) / (norms[valid] * wanted_norm)
            score = float(scores.max())
            if score > best_score:
                best_score = score
                best_center = (cx, cy)
    if best_center is not None and best_score >= float(threshold):
        return best_score, best_center
    return best_score, None


def bank_grid_image(
    frame: np.ndarray | None, box: tuple[int, int, int, int]
) -> np.ndarray | None:
    """Crop the visible item grid area (used to detect scroll changes)."""
    if frame is None or getattr(frame, "ndim", 0) != 3:
        return None
    bx, by, bw, bh = (int(value) for value in box)
    rows = bank_visible_rows(box)
    x0 = max(0, bx + 40)
    x1 = min(frame.shape[1], bx + min(bw, 446))
    y0 = max(0, by + 36)
    y1 = min(frame.shape[0], by + 36 + rows * _BANK_SLOT_PITCH[1], by + max(1, bh) - 36)
    if x1 <= x0 or y1 <= y0:
        return None
    return np.ascontiguousarray(frame[y0:y1, x0:x1, :3]).astype(np.int16)


def bank_grid_changed(
    previous: np.ndarray | None, current: np.ndarray | None, threshold: float = 0.12
) -> bool:
    """True when two visible bank-grid crops differ (scrolling moved)."""
    if previous is None or current is None:
        return True
    if previous.shape != current.shape:
        return True
    return float(np.abs(current - previous).mean()) >= float(threshold)


def bank_interface_open(
    frame: np.ndarray | None,
    canvas_origin: tuple[int, int] | None = None,
    *,
    layout: str | None = None,
    canvas_size: tuple[int, int] | None = None,
) -> bool:
    """True when ``frame`` shows the full-bank interface open."""
    return find_bank_interior_box(frame) is not None


def find_bank_booth(snapshot: Any) -> Any | None:
    """Choose the nearest reachable full-bank object (not a deposit box)."""
    best = None
    best_key = None
    for obj in getattr(snapshot, "objects", ()) or ():
        if not getattr(obj, "reachable", True):
            continue
        if getattr(obj, "screen_hit", None) is None:
            continue
        category = str(getattr(obj, "category", "") or "").lower()
        if category != "bank":
            continue
        name = str(getattr(obj, "name", "") or "").lower()
        if "deposit" in name:
            # The deposit box opens a different, smaller interface without
            # the item grid/deposit-inventory buttons.
            continue
        actions = [
            str(action).strip().lower()
            for action in (getattr(obj, "actions", ()) or ())
        ]
        if actions and not any("bank" in action for action in actions):
            continue
        priority = 0 if ("booth" in name or "chest" in name) else 1
        key = (priority, int(getattr(obj, "distance", 0)))
        if best_key is None or key < best_key:
            best_key = key
            best = obj
    return best
