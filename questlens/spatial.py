"""Conservative current-scene connectivity analysis. Does not send input."""

from __future__ import annotations

import base64
import binascii
import struct
from collections import deque

from .observation import ObservationError, integer, source_ref, world

# Same cardinal movement masks as the repository's ReachabilityMap.
N, E, S, W = 2, 8, 32, 128
FULL = 256 | 262144 | 2097152
UNINITIALIZED = 0x1000000
DIRECTIONS = ((1, 0, E, W), (-1, 0, W, E), (0, 1, N, S), (0, -1, S, N))


class CollisionGrid:
    def __init__(self, raw):
        if not isinstance(raw, dict) or raw.get("encoding") != "u32le-yx":
            raise ObservationError("raw collision flags unavailable")
        self.width, self.height = raw.get("w"), raw.get("h")
        if not all(integer(i) and 1 <= i <= 256 for i in (self.width, self.height)):
            raise ObservationError("invalid collision dimensions")
        self.base, self.plane = raw.get("base"), raw.get("plane")
        if (
            not isinstance(self.base, list)
            or len(self.base) != 2
            or not all(integer(i) for i in self.base)
            or not integer(self.plane)
        ):
            raise ObservationError("invalid collision coordinate space")
        count = self.width * self.height
        try:
            flags = base64.b64decode(raw["flags"], validate=True)
            present = base64.b64decode(raw["present"], validate=True)
        except (KeyError, TypeError, ValueError, binascii.Error) as exc:
            raise ObservationError("invalid collision data") from exc
        if len(flags) != count * 4 or len(present) != (count + 7) // 8:
            raise ObservationError("collision data length mismatch")
        self.flags = struct.unpack(f"<{count}I", flags)
        self.present = present

    def index(self, p):
        x, y = p
        x -= self.base[0]
        y -= self.base[1]
        if 0 <= x < self.width and 0 <= y < self.height:
            return y * self.width + x
        return None

    def state(self, p):
        i = self.index(p)
        if (
            i is None
            or not self.present[i // 8] & (1 << (i % 8))
            or self.flags[i] & UNINITIALIZED
        ):
            return "unknown"
        return "blocked" if self.flags[i] & FULL else "free"

    def neighbors(self, p):
        if self.state(p) != "free":
            return
        here = self.flags[self.index(p)]
        for dx, dy, outgoing, incoming in DIRECTIONS:
            q = p[0] + dx, p[1] + dy
            if self.state(q) != "free":
                continue
            if not (here & outgoing or self.flags[self.index(q)] & incoming):
                yield q


def route(data, destination, *, adjacent=False):
    """Cardinal, same-plane route over observed open edges. Closed edges stay closed."""
    if not world(destination):
        raise ObservationError("destination must be [x,y,plane]")
    source = source_ref(data)

    def result(status, **kw):
        return {"source": source, "status": status, **kw}

    scene = data.get("scene")
    if not isinstance(scene, dict) or scene.get("instance") is not False:
        return result("unsupported_scene")
    start = data["player"]["world"]
    if destination[2] != start[2]:
        return result("floor_transition_required")
    try:
        grid = CollisionGrid(data.get("collision"))
    except ObservationError as exc:
        return result("unknown", reason=str(exc))
    base = scene.get("base")
    position = data["player"].get("scene")
    if (
        grid.plane != start[2]
        or base != grid.base
        or not isinstance(position, list)
        or len(position) != 2
        or not all(integer(i) for i in position)
        or [base[0] + position[0], base[1] + position[1]] != start[:2]
    ):
        return result("unknown", reason="inconsistent world/scene coordinates")
    origin, target = tuple(start[:2]), tuple(destination[:2])
    if grid.state(origin) != "free":
        return result("unknown", reason="origin collision state not reliably walkable")
    if grid.index(target) is None or grid.state(target) == "unknown":
        return result(
            "unknown", reason="destination outside observed collision coverage"
        )
    goals = {target}
    if adjacent:
        goals = {(target[0] + dx, target[1] + dy) for dx, dy, _, _ in DIRECTIONS}
    if not adjacent and grid.state(target) == "blocked":
        return result("blocked_tile", visited=0)
    parents = {origin: None}
    pending = deque([origin])
    reached = None
    while pending:
        current = pending.popleft()
        if current in goals:
            reached = current
            break
        for n in grid.neighbors(current):
            if n not in parents:
                parents[n] = current
                pending.append(n)
    if reached is None:
        # A failed conservative search does not prove every route is impossible.
        return result(
            "no_known_route",
            visited=len(parents),
            reason="closed edges, missing tiles, diagonal-only connectivity or unloaded routes may remain",
        )
    path = []
    while reached is not None:
        path.append([*reached, grid.plane])
        reached = parents[reached]
    path.reverse()
    return result(
        "route_found",
        steps=len(path) - 1,
        path=path,
        visited=len(parents),
        note="Cardinal route in one snapshot only. Adjacent does not prove interaction eligibility.",
    )
