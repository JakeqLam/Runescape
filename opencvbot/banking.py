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
