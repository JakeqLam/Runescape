"""Dynamic banking helpers: bank destinations and bank-interface geometry.

Recorded bank macros are just click sequences; combat bank trips no longer use
them.  Banking after kills instead measures the bundled WaspLib web graph
route to every supported ground-floor bank, picks the nearest one and walks
there with live Target Lens telemetry, clicks a reachable bank booth, deposits
the inventory and walks back to the starting spot.

The bank interface in resizable RuneLite is a fixed pixel-size window at a
fixed canvas-relative position; the click targets below were measured on a
live 1282x785 client capture (canvas origin offset (4, 27) inside the client
frame).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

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
) -> tuple[AutoBank, float] | None:
    """Return the supported bank with the shortest web-graph route from here.

    Returns ``(bank, route_distance_tiles)``.  Falls back to straight-line
    distance only if the web graph has no usable route for any bank.
    """
    from opencvbot import webwalk

    start = (float(start_xy[0]), float(start_xy[1]))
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
        if len(route) < 3:
            continue
        distance = webwalk._polyline_length(route)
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


#: Canvas-relative bank-window interior used to recognise the open interface
#: (large uniform brown item area); the same patch on the game world has a
#: brown-pixel fraction around 0.02-0.04 instead of ~1.0.
_BANK_INTERIOR = (346, 223, 726, 493)
_BANK_BROWN_BGR = (52, 62, 72)
_BROWN_TOLERANCE = 12
_BROWN_FRACTION = 0.5

#: Canvas-relative clicks for the bank bottom row and close button.
DEPOSIT_INVENTORY_BUTTON = (677, 561)
BANK_CLOSE_BUTTON = (729, 18)


def bank_interface_open(
    frame: np.ndarray | None,
    canvas_origin: tuple[int, int] | None,
) -> bool:
    """True when ``frame`` shows the resizable full-bank interface open."""
    if frame is None or canvas_origin is None:
        return False
    if getattr(frame, "ndim", 0) != 3 or frame.shape[2] < 3:
        return False
    origin_x, origin_y = int(canvas_origin[0]), int(canvas_origin[1])
    x1 = origin_x + _BANK_INTERIOR[0]
    y1 = origin_y + _BANK_INTERIOR[1]
    x2 = origin_x + _BANK_INTERIOR[2]
    y2 = origin_y + _BANK_INTERIOR[3]
    height, width = frame.shape[:2]
    x1 = max(0, min(width, x1))
    x2 = max(0, min(width, x2))
    y1 = max(0, min(height, y1))
    y2 = max(0, min(height, y2))
    if x2 - x1 < 8 or y2 - y1 < 8:
        return False
    patch = frame[y1:y2, x1:x2, :3].astype(np.int16)
    target = np.array(_BANK_BROWN_BGR, dtype=np.int16)
    difference = np.abs(patch - target).max(axis=2)
    return float((difference <= _BROWN_TOLERANCE).mean()) > _BROWN_FRACTION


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
