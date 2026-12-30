"""World-coordinate web walking using the WaspLib/Simba OSR web graph.

The bot already knows the exact player position, camera yaw and closed
gates/doors from the Target Lens feed.  This module turns that telemetry into
minimap clicks toward real world waypoints:

* the bundled ``assets/waspweb.graph`` (WaspLib's compressed world web) is
  decoded once and searched with A*;
* a route starts at the player's current world tile and ends at the requested
  world tile, with intermediate web nodes every few tiles;
* each click is placed near the minimap edge toward a far point along the
  route, rotated by the live camera yaw and scaled to the resizable minimap
  zoom, so one click covers a long human-like walking stretch instead of many
  short clicks;
* progress is measured against the route itself (not frame jitter).  When the
  player stops making progress next to a closed gate/door exported by the
  plugin, the walker waits for the object cache to refresh, clicks the door
  once and retries, or reroutes from the current tile.

Only stdlib + existing project modules are used.  The graph data is loaded
lazily so the bot still starts when the asset is unavailable.
"""

from __future__ import annotations

import base64
import functools
import heapq
import itertools
import math
import random
import re
import time
import zlib
from collections.abc import Callable
from pathlib import Path
from typing import Any

from opencvbot.layout import (
    minimap_geometry,
    minimap_geometry_in_canvas,
    resolve_layout,
)

GRAPH_PATH = Path(__file__).resolve().parent / "assets" / "waspweb.graph"

#: WaspWeb / WaspLib walker map pixel coordinates are 4 px per world tile.
#: Calibrated against the live Target Lens gate export: the two gate tiles at
#: world (3253, 3266)/(3253, 3267) occupy map columns/rows around
#: (8404..8407, 3378..3385).
_MAP_X_OFFSET = 4607.5
_MAP_Y_OFFSET = 16447.5
_MAP_PX_PER_TILE = 4.0

#: Minimap zoom in pixels per world tile.  Fixed - Classic is 2x more zoomed
#: than resizable; verified live against Target Lens NPC minimap positions
#: (fixed: 4.01 px/tile, centre 639,82) and a direct click-displacement test.
_PX_PER_TILE_RESIZABLE = 2.0
_PX_PER_TILE_FIXED = 4.0
_MINIMAP_RADIUS_RESIZABLE = 63.0
_MINIMAP_RADIUS_FIXED = 70.0
_YAW_UNITS = 16384.0

#: Human-like minimap click cadence: always aim well past the minimap edge so
#: each click lands as close to the edge as the map disc allows (maximizing
#: walking distance per click), with a small random route lookahead.
_LOOKAHEAD_TILES = (36.0, 48.0)
_TARGET_REACHED_TILES = 1.2


@functools.lru_cache(maxsize=2)
def load_web_graph(
    path: str | Path = GRAPH_PATH,
) -> tuple[tuple[tuple[int, int], ...], tuple[tuple[int, ...], ...]]:
    """Decode the WaspLib ``.graph`` file into (map-pixel nodes, adjacency)."""
    text = Path(path).read_text(encoding="utf-8", errors="ignore")

    def decode(field: str) -> str:
        match = re.search(r"Load" + field + r"FromString\('([^']+)", text)
        if match is None:
            raise ValueError(f"web graph has no {field} payload")
        raw = base64.b64decode(match.group(1))
        # WaspLib/Simba's CompressString writes a 4-byte length prefix before
        # the zlib stream.
        return zlib.decompress(raw[4:]).decode("utf-8", "replace")

    nodes = tuple(
        tuple(map(int, chunk.split()))
        for chunk in re.findall(r"\[([^\]]+)\]", decode("Nodes"))
    )
    adjacency = tuple(
        tuple(map(int, chunk.split())) if chunk.strip() else ()
        for chunk in re.findall(r"\[([^\]]*)\]", decode("Paths"))
    )
    if not nodes or len(adjacency) != len(nodes):
        raise ValueError("web graph nodes/paths are inconsistent")
    return nodes, adjacency


def world_to_map(world_x: float, world_y: float) -> tuple[float, float]:
    return (
        _MAP_PX_PER_TILE * float(world_x) - _MAP_X_OFFSET,
        _MAP_Y_OFFSET - _MAP_PX_PER_TILE * float(world_y),
    )


def map_to_world(map_x: float, map_y: float) -> tuple[float, float]:
    return (
        (float(map_x) + _MAP_X_OFFSET) / _MAP_PX_PER_TILE,
        (_MAP_Y_OFFSET - float(map_y)) / _MAP_PX_PER_TILE,
    )


def _nearest_node(wx: float, wy: float, world_nodes: list[tuple[float, float]]) -> int:
    best = 0
    best_distance = float("inf")
    for index, (nx, ny) in enumerate(world_nodes):
        distance = (nx - wx) ** 2 + (ny - wy) ** 2
        if distance < best_distance:
            best_distance = distance
            best = index
    return best


def world_route(
    start_xy: tuple[float, float],
    goal_xy: tuple[float, float],
    *,
    graph_path: str | Path = GRAPH_PATH,
    start_node: int | None = None,
    goal_node: int | None = None,
    avoid_nodes: set[int] | None = None,
    tile_reachable: Callable[[float, float], bool | None] | None = None,
    required: bool = False,
) -> list[tuple[float, float]]:
    """Shortest world-tile route between two points via the web graph.

    ``start_node`` / ``goal_node`` optionally force the first/last web node
    (used to try other nearby nodes when the nearest one sits across a
    fence/river).  When ``tile_reachable`` is supplied, graph nodes whose tile
    is known to be unreachable collide with a closed gate/fence/wall and are
    skipped; with ``required=True`` an unreachable goal returns an empty list
    instead of a direct-line fallback.
    """
    start = (float(start_xy[0]), float(start_xy[1]))
    goal = (float(goal_xy[0]), float(goal_xy[1]))
    try:
        nodes, adjacency = load_web_graph(graph_path)
    except (OSError, ValueError, zlib.error):
        return [start, goal]
    world_nodes = _world_nodes(graph_path)
    if start_node is None or not (0 <= int(start_node) < len(nodes)):
        first_node = _nearest_node(start[0], start[1], world_nodes)
    else:
        first_node = int(start_node)
    if goal_node is None or not (0 <= int(goal_node) < len(nodes)):
        last_node = _nearest_node(goal[0], goal[1], world_nodes)
    else:
        last_node = int(goal_node)
    blocked = set(avoid_nodes or ())
    blocked.discard(first_node)
    blocked.discard(last_node)
    distances = {first_node: 0.0}
    previous: dict[int, int] = {}
    queue: list[tuple[float, int]] = [(0.0, first_node)]
    while queue:
        distance, node = heapq.heappop(queue)
        if node == last_node:
            break
        if distance > distances.get(node, float("inf")):
            continue
        ux, uy = world_nodes[node]
        for neighbour in adjacency[node]:
            if neighbour in blocked:
                continue
            vx, vy = world_nodes[neighbour]
            if tile_reachable is not None and tile_reachable(vx, vy) is False:
                continue  # inside local scene and cut off by a closed gate/fence
            candidate = distance + math.hypot(vx - ux, vy - uy)
            if candidate < distances.get(neighbour, float("inf")):
                distances[neighbour] = candidate
                previous[neighbour] = node
                heapq.heappush(queue, (candidate, neighbour))
    if last_node not in distances:
        return [] if required else [start, goal]
    indices = [last_node]
    while indices[-1] != first_node:
        indices.append(previous[indices[-1]])
    indices.reverse()
    points = [start, *(world_nodes[index] for index in indices), goal]
    # Only filter graph waypoint tiles.  A straight line between two reachable
    # waypoints may cross a building corner while OSRS pathfinding walks around
    # it; sampling that line would falsely reject valid village routes.
    if tile_reachable is not None and tile_reachable(*goal) is False:
        return [] if required else [start, goal]
    route = [points[0]]
    for point in points[1:]:
        if math.hypot(point[0] - route[-1][0], point[1] - route[-1][1]) > 0.25:
            route.append(point)
    return route


@functools.lru_cache(maxsize=2)
def _world_nodes(
    graph_path: str | Path = GRAPH_PATH,
) -> tuple[tuple[float, float], ...]:
    nodes, _adjacency = load_web_graph(graph_path)
    return tuple(map_to_world(x, y) for x, y in nodes)


def _polyline_length(route: list[tuple[float, float]]) -> float:
    total = 0.0
    for a, b in itertools.pairwise(route):
        total += math.hypot(b[0] - a[0], b[1] - a[1])
    return total


def _best_route(
    start: tuple[float, float],
    goal: tuple[float, float],
    blocked: set[int],
    *,
    max_candidates: int = 12,
    tile_reachable: Callable[[float, float], bool | None] | None = None,
    rng: random.Random | None = None,
) -> tuple[list[tuple[float, float]], int | None]:
    """Plan via the nearby web node with the shortest complete route.

    The Euclidean-nearest web node can sit across a fence, wall or river
    (e.g. the Lumbridge toll fence); A* from it may be valid on paper yet
    approach the player's side only after a huge detour.  Comparing total
    route lengths steers to the same-side connection; the collision
    reachability grid (when available) and blocking failed nodes handle the
    rest.
    """
    try:
        load_web_graph()
    except (OSError, ValueError, zlib.error):
        return [start, goal], None
    world_nodes = _world_nodes()
    # The nearest web node to the goal can sit behind a fence/wall (e.g. a
    # yard node just north of the player's chopping spot) even though the goal
    # tile itself is reachable.  Only when the goal tile is confirmed reachable
    # in the local grid, filter goal connection nodes by the same grid and fall
    # back to the next reachable node instead of failing every route with "no
    # walkable route".  When the goal itself is unreachable/unknown keep the
    # single nearest node so the closed-gate/guide-route logic is unchanged.
    goal_candidates: list[int | None] = [None]
    if tile_reachable is not None and tile_reachable(*goal) is True:
        filtered: list[int | None] = []
        for goal_id in nearest_nodes(goal[0], goal[1], max_candidates * 2):
            node_xy = world_nodes[goal_id]
            if math.hypot(node_xy[0] - goal[0], node_xy[1] - goal[1]) > 24.0:
                continue
            if tile_reachable(*node_xy) is False:
                continue
            filtered.append(goal_id)
            if len(filtered) >= 8:
                break
        if filtered:
            goal_candidates = filtered
    candidates = nearest_nodes(start[0], start[1], max_candidates * 3)
    ranked: list[tuple[float, list[tuple[float, float]], int]] = []
    tried = 0
    for candidate in candidates:
        if candidate in blocked:
            continue
        node_xy = world_nodes[candidate]
        if math.hypot(node_xy[0] - start[0], node_xy[1] - start[1]) > 24.0:
            continue
        if tile_reachable is not None and tile_reachable(*node_xy) is False:
            continue  # nearest node is across a wall/fence/closed gate
        tried += 1
        if tried > max_candidates:
            break
        route: list[tuple[float, float]] = []
        for goal_id in goal_candidates:
            candidate_route = world_route(
                start,
                goal,
                start_node=candidate,
                goal_node=goal_id,
                avoid_nodes=blocked,
                tile_reachable=tile_reachable,
                required=True,
            )
            if len(candidate_route) < 3:
                continue
            if (
                math.hypot(
                    candidate_route[1][0] - node_xy[0],
                    candidate_route[1][1] - node_xy[1],
                )
                > 0.4
            ):
                continue  # A* failed and fell back to a direct line
            route = candidate_route
            break
        if len(route) < 3:
            continue
        length = _polyline_length(route)
        direct = math.hypot(node_xy[0] - start[0], node_xy[1] - start[1])
        # Weight the initial walk to the connection node extra so a node
        # across a nearby fence (short direct line, long forbidden shortcut)
        # does not beat the reachable node on our side.
        score = length + 4.0 * direct
        ranked.append((score, route, candidate))
    if not ranked:
        return (
            world_route(
                start,
                goal,
                avoid_nodes=blocked,
                tile_reachable=tile_reachable,
                required=True,
            ),
            None,
        )
    ranked.sort(key=lambda item: item[0])
    chosen = ranked[0]
    # Slight anti-pattern variation: occasionally take an alternative nearby
    # connection whose full route is almost as short, so repeated bank trips
    # do not replay the exact same start node every time.
    if rng is not None and len(ranked) > 1 and rng.random() < 0.30:
        best_score = ranked[0][0]
        alternatives = [item for item in ranked if item[0] <= best_score + 10.0]
        if alternatives:
            chosen = rng.choice(alternatives)
    return chosen[1], chosen[2]


def _local_reachability(
    tile_reachable: Callable[[float, float], bool | None] | None,
    center_xy: tuple[float, float],
    radius: float = 30.0,
) -> Callable[[float, float], bool | None] | None:
    """Only trust the reachability grid where nearby gates/doors are exported.

    The grid covers the whole local scene (~104 tiles) while the plugin exports
    navigation gates/doors within ~32 tiles.  If the grid were applied further
    out, a closed gate outside export range would block every route without
    giving the walker a gate to open.  Beyond ``radius`` the reachability is
    treated as unknown so the walker approaches the obstacle, then replans
    locally with the gate available.
    """
    if tile_reachable is None:
        return None
    cx, cy = float(center_xy[0]), float(center_xy[1])

    def check(x: float, y: float) -> bool | None:
        if math.hypot(x - cx, y - cy) > radius:
            return None
        return tile_reachable(x, y)

    return check


def _blocked_route_point(
    tile_reachable: Callable[[float, float], bool | None] | None,
    center_xy: tuple[float, float],
    points: list[tuple[float, float]],
) -> tuple[float, float] | None:
    """Return the first route point whose path crosses a blocked nearby tile.

    Route planning can happen with a stale or out-of-grid reachability window
    (for example right after crossing a chunk boundary), and a graph edge may
    jump over a fence even when its far endpoint is beyond the local gate
    export radius.  Sampling each upcoming segment against the fresh snapshot
    catches a path that would otherwise keep clicking through a closed fence
    until the player visibly stalls against it.
    """
    local = _local_reachability(tile_reachable, center_xy)
    if local is None:
        return None
    for point in points:
        if local(float(point[0]), float(point[1])) is False:
            return point
    return None


def _route_clear_of_blocked(
    tile_reachable: Callable[[float, float], bool | None] | None,
    start_xy: tuple[float, float],
    route: list[tuple[float, float]],
) -> bool:
    """True when nearby route segments do not cross a blocked tile.

    Graph nodes can lie on reachable tiles while the straight edge between
    them cuts through a closed fence; only reject segments inside the local
    reachability trust radius so routes far outside the loaded scene still
    follow the guide graph normally.
    """
    if tile_reachable is None or len(route) < 2:
        return True
    local = _local_reachability(tile_reachable, start_xy)
    previous = route[0]
    for point in route[1:]:
        span = math.hypot(point[0] - previous[0], point[1] - previous[1])
        steps = max(1, math.ceil(span / 0.35))
        for step in range(1, steps + 1):
            fraction = step / steps
            sx = previous[0] + (point[0] - previous[0]) * fraction
            sy = previous[1] + (point[1] - previous[1]) * fraction
            if local(sx, sy) is False:
                return False
        previous = point
    return True


def _gate_detour_route(
    start: tuple[float, float],
    goal: tuple[float, float],
    *,
    snapshot: Any,
    blocked: set[int],
    tile_reachable: Callable[[float, float], bool | None] | None,
    rng: random.Random | None = None,
    exclude: set[tuple[int, int]] | None = None,
    require_blocked_point: bool = False,
) -> tuple[tuple[float, float], list[tuple[float, float]]] | None:
    """When a closed gate/fence disconnects the goal, route to a gate first.

    The reachability grid comes from the player and therefore marks tiles on
    the far side of a closed gate/chicken-wire fence unreachable.  Once the
    route is blocked, walk to a reachable openable gate/door object that is
    closest to the route direction, open it, then replan with fresh
    reachability.
    """
    skip = exclude or set()
    best: tuple[float, tuple[float, float], list[tuple[float, float]]] | None = None
    seen: set[tuple[int, int]] = set()
    gate_reachable = (
        getattr(getattr(snapshot, "reach", None), "tile_reachable", None)
        or tile_reachable
    )
    goal_dx = float(goal[0]) - float(start[0])
    goal_dy = float(goal[1]) - float(start[1])
    goal_span = math.hypot(goal_dx, goal_dy)
    guide_route, _guide_node = _best_route(start, goal, blocked, rng=None)
    guide_segments = (
        list(itertools.pairwise(guide_route)) if len(guide_route) >= 2 else []
    )
    blocked_point: tuple[float, float] | None = None
    if gate_reachable is not None and len(guide_route) >= 2:
        previous = guide_route[0]
        for point in guide_route[1:]:
            span = math.hypot(point[0] - previous[0], point[1] - previous[1])
            steps = max(1, math.ceil(span))
            for step in range(1, steps + 1):
                fraction = step / steps
                sx = previous[0] + (point[0] - previous[0]) * fraction
                sy = previous[1] + (point[1] - previous[1]) * fraction
                if gate_reachable(sx, sy) is False:
                    blocked_point = (sx, sy)
                    break
            if blocked_point is not None:
                break
            previous = point
    if require_blocked_point and blocked_point is None:
        return None
    for obj in getattr(snapshot, "objects", ()) or ():
        if not getattr(obj, "reachable", False) or not _is_openable(obj):
            continue
        gate = (float(obj.world_x), float(obj.world_y))
        key = (round(gate[0]), round(gate[1]))
        if key in seen or key in skip:
            continue
        seen.add(key)
        if max(abs(gate[0] - start[0]), abs(gate[1] - start[1])) > 40.0:
            continue
        if goal_span > 1e-6:
            # Do not walk far backwards to an unrelated off-screen door when
            # the player has stalled/drifted away from the goal direction.
            forward = (
                (gate[0] - start[0]) * goal_dx + (gate[1] - start[1]) * goal_dy
            ) / goal_span
            if forward < -12.0:
                continue
        guide_distance = 0.0
        if blocked_point is not None:
            # Prefer the openable entrance closest to the first place the
            # unconstrained route is cut off by a closed gate/fence.
            guide_distance = math.hypot(
                gate[0] - blocked_point[0], gate[1] - blocked_point[1]
            )
            if guide_distance > 42.0:
                continue
        elif guide_segments:
            guide_distance = min(
                _segment_distance(gate[0], gate[1], a[0], a[1], b[0], b[1])
                for a, b in guide_segments
            )
            # Ignore unrelated house doors; the useful entrance sits near the
            # unconstrained web route the player is trying to follow.
            if guide_distance > 22.0:
                continue
        for goal_node in nearest_nodes(gate[0], gate[1], 8):
            node_xy = _world_nodes()[goal_node]
            gate_to_node = math.hypot(node_xy[0] - gate[0], node_xy[1] - gate[1])
            if gate_to_node > 4.0:
                break
            if gate_reachable is not None and gate_reachable(*node_xy) is False:
                continue
            route, _node = _best_route(
                start,
                node_xy,
                blocked,
                tile_reachable=gate_reachable,
                rng=None,
            )
            if len(route) < 3:
                continue
            if math.hypot(route[-1][0] - node_xy[0], route[-1][1] - node_xy[1]) > 1.0:
                continue
            if not _route_clear_of_blocked(gate_reachable, start, route):
                continue
            # Fence/wall gates are the intended exits from pens and fields;
            # house/farm doors often sit near the same blocked route point
            # (or even inside the enclosure) and are far more fiddly to open
            # reliably.  Prefer a reachable gate when one is available.
            door_penalty = 0.0 if _is_gate(obj) else 45.0
            score = (
                _polyline_length(route)
                + math.hypot(goal[0] - gate[0], goal[1] - gate[1])
                + 1.25 * guide_distance
                + door_penalty
            )
            if best is None or score < best[0]:
                best = (score, gate, route)
            break
    if best is None:
        return None
    return best[1], best[2]


def nearest_nodes(
    wx: float,
    wy: float,
    amount: int = 10,
    *,
    graph_path: str | Path = GRAPH_PATH,
) -> list[int]:
    """Return indices of the web nodes nearest to a world tile."""
    try:
        load_web_graph(graph_path)
    except (OSError, ValueError, zlib.error):
        return []
    world_nodes = _world_nodes(graph_path)
    ranked = sorted(
        range(len(world_nodes)),
        key=lambda i: (world_nodes[i][0] - wx) ** 2 + (world_nodes[i][1] - wy) ** 2,
    )
    return ranked[: max(1, int(amount))]


def world_to_minimap_delta(
    dx_tiles: float, dy_tiles: float, yaw_units: float
) -> tuple[float, float]:
    """Rotate a world delta into minimap screen pixels for the camera yaw.

    The minimap rotates with the camera.  Screen/image axes are ``+x east``
    and ``+y south``; the client's 14-bit camera yaw uses 16384 units per
    turn.
    """
    east = float(dx_tiles)
    south = -float(dy_tiles)  # world +y is north, image +y is south
    angle = (float(yaw_units) / _YAW_UNITS) * 2.0 * math.pi
    cos_a, sin_a = math.cos(angle), math.sin(angle)
    return east * cos_a - south * sin_a, east * sin_a + south * cos_a


def _minimap_clicked_tile(
    click_x: float,
    click_y: float,
    center_x: float,
    center_y: float,
    wx: float,
    wy: float,
    yaw_units: float,
    px_per_tile: float = 2.0,
) -> tuple[int, int]:
    """World tile OSRS resolves for a minimap pixel click.

    RuneLite's minimap is ~2 px per world tile in both layouts; a click pixel
    therefore has up to +/-0.5 tile quantization.  Converting the pixel back to
    a tile lets the walker reject clicks that would land on a blocked tile
    (the client then walks to the nearest reachable tile, which can be on the
    wrong side of a bank wall or fence).
    """
    dx_px = float(click_x) - float(center_x)
    dy_px = float(click_y) - float(center_y)
    angle = (float(yaw_units) / _YAW_UNITS) * 2.0 * math.pi
    cos_a, sin_a = math.cos(angle), math.sin(angle)
    east = (dx_px * cos_a + dy_px * sin_a) / px_per_tile
    south = (-dx_px * sin_a + dy_px * cos_a) / px_per_tile
    return round(float(wx) + east), round(float(wy) - south)


def _line_reachable(
    tile_reachable: Callable[[float, float], bool | None] | None,
    wx: float,
    wy: float,
    tx: float,
    ty: float,
) -> bool:
    """True when every sampled tile on the straight line is reachable."""
    if tile_reachable is None:
        return True
    distance = math.hypot(tx - wx, ty - wy)
    steps = max(1, math.ceil(distance / 0.35))
    for step in range(1, steps + 1):
        fraction = step / steps
        if (
            tile_reachable(
                wx + (tx - wx) * fraction,
                wy + (ty - wy) * fraction,
            )
            is False
        ):
            return False
    return True


def minimap_px_per_tile(
    width: int,
    height: int,
    layout: str = "auto",
    *,
    canvas_offset: tuple[int, int] | None = None,
    canvas_size: tuple[int, int] | None = None,
) -> float:
    """Minimap pixels per world tile for the resolved layout."""
    resolved = resolve_layout(width, height, layout).name
    if canvas_offset is not None and canvas_size is not None:
        canvas_w, canvas_h = int(canvas_size[0]), int(canvas_size[1])
        if canvas_w > 0 and canvas_h > 0 and str(layout).lower() == "auto":
            resolved = resolve_layout(canvas_w, canvas_h, "auto").name
    return _PX_PER_TILE_FIXED if resolved == "fixed" else _PX_PER_TILE_RESIZABLE


def minimap_click_point(
    player_xy: tuple[float, float],
    target_xy: tuple[float, float],
    yaw_units: float,
    width: int,
    height: int,
    *,
    layout: str = "auto",
    max_fraction: float = 0.96,
    canvas_offset: tuple[int, int] | None = None,
    canvas_size: tuple[int, int] | None = None,
) -> tuple[int, int]:
    """Client/frame pixel to click on the minimap toward ``target_xy``."""
    resolved = resolve_layout(width, height, layout).name
    center_x, center_y, layout_radius = minimap_geometry(width, height, layout)
    if canvas_offset is not None and canvas_size is not None:
        canvas_w, canvas_h = int(canvas_size[0]), int(canvas_size[1])
        if canvas_w > 0 and canvas_h > 0:
            if str(layout).lower() == "auto":
                resolved = resolve_layout(canvas_w, canvas_h, "auto").name
            ccx, ccy, cradius = minimap_geometry_in_canvas(
                canvas_w,
                canvas_h,
                (int(canvas_offset[0]), int(canvas_offset[1])),
                layout=layout,
            )
            if 0 <= ccx < width and 0 <= ccy < height:
                center_x, center_y = ccx, ccy
                layout_radius = cradius
    if resolved == "fixed":
        radius = min(float(layout_radius), _MINIMAP_RADIUS_FIXED)
        px_per_tile = _PX_PER_TILE_FIXED
    else:
        radius = min(float(layout_radius), _MINIMAP_RADIUS_RESIZABLE)
        px_per_tile = _PX_PER_TILE_RESIZABLE
    dx = float(target_xy[0]) - float(player_xy[0])
    dy = float(target_xy[1]) - float(player_xy[1])
    vx, vy = world_to_minimap_delta(dx, dy, yaw_units)
    vector_length = math.hypot(vx, vy)
    if vector_length < 1e-9:
        return center_x, center_y
    distance = math.hypot(dx, dy)
    click_distance = max(4.0, min(radius * max_fraction, distance * px_per_tile))
    click_x = center_x + vx / vector_length * click_distance
    click_y = center_y + vy / vector_length * click_distance
    # Keep comfortably inside the circular minimap (never onto the orbs/ring).
    ox, oy = click_x - center_x, click_y - center_y
    offset = math.hypot(ox, oy)
    limit = radius * max_fraction
    if offset > limit:
        click_x = center_x + ox / offset * limit
        click_y = center_y + oy / offset * limit
    return round(click_x), round(click_y)


def _snapshot_player(snapshot: Any) -> tuple[float, float, int, int] | None:
    if snapshot is None or not getattr(snapshot, "logged_in", False):
        return None
    player = getattr(snapshot, "player", None)
    if player is None:
        return None
    yaw = getattr(snapshot, "camera_yaw", None)
    if yaw is None:
        return None
    return (
        float(player.world_x),
        float(player.world_y),
        int(yaw),
        int(getattr(player, "plane", 0)),
    )


def _lookahead_target(
    route: list[tuple[float, float]],
    idx: int,
    wx: float,
    wy: float,
    *,
    min_ahead: float = 3.0,
    limit: float = 48.0,
) -> tuple[tuple[float, float], int]:
    """Pick a walkable route waypoint ahead of the player and new idx."""
    idx = max(1, min(idx, len(route) - 1))
    while (
        idx < len(route) - 1
        and math.hypot(route[idx][0] - wx, route[idx][1] - wy) < min_ahead
    ):
        idx += 1
    target = route[idx]
    target_index = idx
    travelled = math.hypot(route[idx][0] - wx, route[idx][1] - wy)
    for position in range(idx + 1, len(route)):
        travelled += math.hypot(
            route[position][0] - route[position - 1][0],
            route[position][1] - route[position - 1][1],
        )
        if travelled > limit:
            break
        target = route[position]
        target_index = position
    return target, target_index


def _remaining_distance(
    route: list[tuple[float, float]], idx: int, wx: float, wy: float
) -> float:
    if idx >= len(route):
        return math.hypot(route[-1][0] - wx, route[-1][1] - wy)
    total = math.hypot(route[idx][0] - wx, route[idx][1] - wy)
    for position in range(idx, len(route) - 1):
        total += math.hypot(
            route[position + 1][0] - route[position][0],
            route[position + 1][1] - route[position][1],
        )
    return total


def _object_point(snapshot: Any, obj: Any) -> tuple[int, int] | None:
    point = getattr(obj, "screen_hit", None)
    if point is not None:
        return int(point[0]), int(point[1])
    hit = getattr(obj, "hit", None)
    canvas = getattr(snapshot, "canvas_screen", None)
    if hit is not None and canvas is not None:
        return int(hit[0]) + int(canvas[0]), int(hit[1]) + int(canvas[1])
    return None


def _is_gate(obj: Any) -> bool:
    name = str(getattr(obj, "name", "") or "").lower()
    category = str(getattr(obj, "category", "") or "").lower()
    return category == "gate" or "gate" in name


def _is_openable(obj: Any) -> bool:
    name = str(getattr(obj, "name", "") or "").lower()
    category = str(getattr(obj, "category", "") or "").lower()
    if category not in {"gate", "door"} and "gate" not in name and "door" not in name:
        return False
    for raw_action in getattr(obj, "actions", ()) or ():
        action = str(raw_action).strip().lower()
        if action == "open" or action.startswith("open "):
            return True
    return False


def _segment_distance(
    px: float,
    py: float,
    ax: float,
    ay: float,
    bx: float,
    by: float,
) -> float:
    dx, dy = bx - ax, by - ay
    length2 = dx * dx + dy * dy
    if length2 < 1e-9:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _open_nearby_door(
    world_xy: tuple[float, float],
    goal_xy: tuple[float, float],
    *,
    mouse: Any,
    read_feed: Callable[[], Any],
    sleep: Callable[[float], bool],
    stop: Callable[[], bool],
    log: Callable[[str], None],
    max_distance: float = 7.0,
    route: list[tuple[float, float]] | None = None,
    idx: int = 1,
    tried_doors: set[tuple[int, int, int]] | None = None,
) -> bool:
    """Click a closed reachable door/gate blocking the next route segment."""
    # Object snapshots are cached ~1 s in the plugin; let them refresh while
    # standing still so the screen_hit coordinate matches the player position.
    if not sleep(1.15) or stop():
        return False
    snapshot = read_feed()
    if snapshot is None or not getattr(snapshot, "logged_in", False):
        return False
    candidates: list[tuple[float, Any, tuple[int, int]]] = []
    goal_dx = float(goal_xy[0]) - world_xy[0]
    goal_dy = float(goal_xy[1]) - world_xy[1]
    goal_distance = math.hypot(goal_dx, goal_dy) or 1.0
    segments: list[tuple[tuple[float, float], tuple[float, float]]] = []
    if route is not None and len(route) > 1:
        start = max(0, min(idx, len(route) - 1) - 1)
        end = min(len(route) - 1, start + 4)
        segments = [(route[i], route[i + 1]) for i in range(start, end)]
    for obj in getattr(snapshot, "objects", ()) or ():
        if not getattr(obj, "reachable", True) or not _is_openable(obj):
            continue
        key = (int(getattr(obj, "obj_id", 0)), int(obj.world_x), int(obj.world_y))
        if tried_doors is not None and key in tried_doors:
            continue
        ox, oy = float(obj.world_x), float(obj.world_y)
        distance = math.hypot(ox - world_xy[0], oy - world_xy[1])
        if distance > max_distance:
            continue
        if segments:
            near_route = min(
                _segment_distance(ox, oy, a[0], a[1], b[0], b[1]) for a, b in segments
            )
            if near_route > 2.8:
                continue  # unrelated door (e.g. castle side door)
        point = _object_point(snapshot, obj)
        if point is None:
            continue
        toward = ((ox - world_xy[0]) * goal_dx + (oy - world_xy[1]) * goal_dy) / (
            max(distance, 0.1) * goal_distance
        )
        candidates.append((distance - 2.0 * toward, obj, point, key))
    if not candidates:
        return False
    candidates.sort(key=lambda item: item[0])
    _, obj, (sx, sy), key = candidates[0]
    if tried_doors is not None:
        tried_doors.add(key)
    log(
        f"webwalk: opening {getattr(obj, 'name', 'door')!r} at "
        f"({obj.world_x},{obj.world_y}) to continue route"
    )

    def still_open(snap: Any) -> Any | None:
        if snap is None or not getattr(snap, "logged_in", False):
            return None
        for other in getattr(snap, "objects", ()) or ():
            other_key = (
                int(getattr(other, "obj_id", 0)),
                int(other.world_x),
                int(other.world_y),
            )
            if other_key == key and _is_openable(other):
                return other
        return None

    for attempt in range(2):
        if attempt:
            fresh = None
            for _wait in range(4):
                if not sleep(0.3) or stop():
                    return False
                fresh = read_feed()
                if fresh is not None and getattr(fresh, "logged_in", False):
                    break
            if fresh is None or not getattr(fresh, "logged_in", False):
                return False
            other = still_open(fresh)
            if other is None:
                return True
            point = _object_point(fresh, other)
            if point is None:
                return False
            sx, sy = point
        try:
            mouse.click(int(sx), int(sy))
        except Exception as exc:  # noqa: BLE001 - report input failures, do not crash worker
            log(f"webwalk: gate/door click failed ({exc})")
            return False
        # The character has to walk to the gate/door before OSRS opens it;
        # the plugin's object scan also lags a few frames.  Poll rather than
        # declaring failure (or success) after a fixed short sleep.
        opened = False
        confirmed = False
        for _poll in range(12):
            if not sleep(0.3) or stop():
                return False
            fresh = read_feed()
            if fresh is None or not getattr(fresh, "logged_in", False):
                continue
            confirmed = True
            if still_open(fresh) is None:
                opened = True
                break
        if opened:
            return True
        if not confirmed:
            # Never treat a transient missing/stale feed as "opened".
            return False
    log(
        f"webwalk: {getattr(obj, 'name', 'door')!r} at "
        f"({obj.world_x},{obj.world_y}) is still closed after clicking"
    )
    return False


def walk_to(
    goal_xy: tuple[float, float],
    *,
    mouse: Any,
    get_rect: Callable[[], tuple[int, int, int, int] | None],
    read_feed: Callable[[], Any],
    stop: Callable[[], bool],
    sleep: Callable[[float], bool],
    log: Callable[[str], None] = lambda _message: None,
    focus_ok: Callable[[], bool] | None = None,
    layout: str = "auto",
    timeout: float = 180.0,
    tolerance: float = 2.0,
    open_doors: bool = True,
    rng: random.Random | None = None,
    rotate_towards: Callable[[float, float], bool] | None = None,
) -> bool:
    """Walk to ``goal_xy`` (world tiles) using minimap clicks and live feedback.

    Returns True once the player is within ``tolerance`` tiles of the goal.
    The feed's player world position, camera yaw and the plugin's closed
    gates/doors drive every step; no recorded coordinates are replayed.
    """
    started = time.monotonic()
    rng = rng if rng is not None else random.Random()
    snapshot = read_feed()
    player = _snapshot_player(snapshot)
    if player is None:
        log("webwalk: Target Lens feed unavailable")
        return False
    if player[3] != 0:
        log(f"webwalk: unsupported plane {player[3]}")
        return False
    # OSRS moves on 0.6 s ticks while walking; require ~1 s unchanged so we
    # do not mistake the pause between ticks for a stopped player.
    stable_count = 0
    last_position = (player[0], player[1])
    for _ in range(60):
        if stop():
            return False
        if not sleep(0.15):
            return False
        snapshot = read_feed()
        current = _snapshot_player(snapshot)
        if current is not None:
            moved = math.hypot(
                current[0] - last_position[0], current[1] - last_position[1]
            )
            if moved < 0.5:
                stable_count += 1
            else:
                stable_count = 0
            last_position = (current[0], current[1])
            player = current
        if stable_count >= 6:
            break
    current_xy = (player[0], player[1])
    reach = getattr(snapshot, "reach", None)
    raw_reachable = getattr(reach, "tile_reachable", None)
    tile_reachable = _local_reachability(raw_reachable, current_xy)
    blocked_nodes: set[int] = set()
    connection_attempts = 0
    no_progress_replans = 0
    gate_detour: tuple[float, float] | None = None
    tried_gates: set[tuple[int, int]] = set()
    gate_attempts = 0
    # True while following an unfiltered guide route because the local reach
    # grid cannot yet see the goal's entrance (goal outside the loaded scene,
    # or its gate/door is still outside scan/export range).
    grid_unverified = False
    last_unverified_gate_check = 0.0

    def plan_route(
        start_xy: tuple[float, float],
        snap: Any,
        reachable_fn: Callable[[float, float], bool | None] | None,
        blocked: set[int],
        *,
        prefer_gate: bool = False,
    ) -> list[tuple[float, float]]:
        nonlocal gate_detour, grid_unverified
        reach = getattr(snap, "reach", None)
        raw = getattr(reach, "tile_reachable", None)
        goal_raw = (
            raw(float(goal_xy[0]), float(goal_xy[1])) if raw is not None else None
        )
        if raw is not None and goal_raw is None:
            # The goal is outside the locally loaded scene/reachability grid
            # (it shifts as the player moves).  Tiles just across a fence that
            # is reachable around an open gate outside the grid would look
            # falsely unreachable; if the guide still crosses a known-blocked
            # tile and an entrance gate is already in range, route to that
            # gate first.  Otherwise follow the graph guide toward the goal
            # until the scene recenters and real reachability is available.
            detour = _gate_detour_route(
                start_xy,
                goal_xy,
                snapshot=snap,
                blocked=blocked,
                tile_reachable=reachable_fn,
                rng=rng,
                exclude=tried_gates,
                require_blocked_point=True,
            )
            if detour is None and blocked:
                detour = _gate_detour_route(
                    start_xy,
                    goal_xy,
                    snapshot=snap,
                    blocked=set(),
                    tile_reachable=reachable_fn,
                    rng=rng,
                    exclude=tried_gates,
                    require_blocked_point=True,
                )
            if detour is None:
                # The unconstrained guide may cut through a closed pen/fence
                # while an open gate/route exists.  Check the guide's first
                # local segment; if it is blocked, prefer a reachable
                # gate/door exit or a locally filtered route instead of
                # blindly clicking through the fence.
                guide, _guide_node = _best_route(
                    start_xy,
                    goal_xy,
                    blocked,
                    tile_reachable=None,
                    rng=rng,
                )
                if (
                    guide
                    and _blocked_route_point(raw, start_xy, list(guide[1:5]))
                    is not None
                ):
                    filtered, _used = _best_route(
                        start_xy,
                        goal_xy,
                        blocked,
                        tile_reachable=reachable_fn,
                        rng=rng,
                    )
                    if filtered:
                        gate_detour = None
                        grid_unverified = False
                        return filtered
                    detour = _gate_detour_route(
                        start_xy,
                        goal_xy,
                        snapshot=snap,
                        blocked=blocked,
                        tile_reachable=reachable_fn,
                        rng=rng,
                        exclude=tried_gates,
                        require_blocked_point=False,
                    )
            if detour is not None:
                gate_xy, gr = detour
                gate_detour = gate_xy
                grid_unverified = False
                log(
                    "webwalk: route blocked by a closed gate/door - walking to "
                    f"({gate_xy[0]:.0f},{gate_xy[1]:.0f}) to open it"
                )
                return gr
            reachable_fn = None
        if not prefer_gate:
            planned, _used = _best_route(
                start_xy,
                goal_xy,
                blocked,
                tile_reachable=reachable_fn,
                rng=rng,
            )
            if planned:
                gate_detour = None
                grid_unverified = raw is not None and goal_raw is None
                return planned
        if goal_raw is True:
            # The fresh reachability grid says the goal is walkable on foot.
            # A failed graph route or a graph segment clipping a wall corner is
            # not a closed gate: retry without stale blocked nodes, and never
            # detour to open unrelated doors around town.
            if blocked:
                planned, _used = _best_route(
                    start_xy,
                    goal_xy,
                    set(),
                    tile_reachable=reachable_fn,
                    rng=rng,
                )
                if planned:
                    gate_detour = None
                    grid_unverified = False
                    return planned
            gate_detour = None
            grid_unverified = False
            return []
        detour = _gate_detour_route(
            start_xy,
            goal_xy,
            snapshot=snap,
            blocked=blocked,
            tile_reachable=reachable_fn,
            rng=rng,
            exclude=tried_gates,
        )
        if detour is None and blocked:
            # A previously banned connection node may be required for the
            # gate approach itself; retry from a clean set before giving up.
            detour = _gate_detour_route(
                start_xy,
                goal_xy,
                snapshot=snap,
                blocked=set(),
                tile_reachable=reachable_fn,
                rng=rng,
                exclude=tried_gates,
            )
        if detour is None and tried_gates:
            tried_gates.clear()
            detour = _gate_detour_route(
                start_xy,
                goal_xy,
                snapshot=snap,
                blocked=blocked,
                tile_reachable=reachable_fn,
                rng=rng,
                exclude=tried_gates,
            )
        if detour is not None:
            gate_xy, gr = detour
            gate_detour = gate_xy
            grid_unverified = False
            log(
                "webwalk: route blocked by a closed gate/door - walking to "
                f"({gate_xy[0]:.0f},{gate_xy[1]:.0f}) to open it"
            )
            return gr
        if prefer_gate:
            planned, _used = _best_route(
                start_xy,
                goal_xy,
                blocked,
                tile_reachable=reachable_fn,
                rng=rng,
            )
            if planned:
                gate_detour = None
                grid_unverified = raw is not None and goal_raw is None
                return planned
        if raw is not None and goal_raw is False:
            # The goal is marked unreachable inside the local grid, but no
            # openable gate/door near the blocked route is in the feed yet
            # (a partially loaded scene can clip the entrance just outside
            # the grid, or the gate is still beyond the export radius).
            # Follow the unfiltered guide route toward the goal so the scene
            # recenters / the gate comes into range, then replan to open it.
            planned, _used = _best_route(
                start_xy,
                goal_xy,
                blocked,
                tile_reachable=None,
                rng=rng,
            )
            if planned:
                gate_detour = None
                grid_unverified = True
                log(
                    "webwalk: goal blocked in local grid with no gate/door in "
                    "range - following guide route toward goal"
                )
                return planned
        gate_detour = None
        grid_unverified = False
        return []

    def goal_is_blocked(snap: Any) -> bool:
        reach = getattr(snap, "reach", None)
        raw = getattr(reach, "tile_reachable", None)
        return bool(
            raw is not None and raw(float(goal_xy[0]), float(goal_xy[1])) is False
        )

    def node_is_near_goal(node_id: int, radius: float = 8.0) -> bool:
        world_nodes = _world_nodes()
        if not (0 <= int(node_id) < len(world_nodes)):
            return True
        nx, ny = world_nodes[int(node_id)]
        return math.hypot(nx - goal_xy[0], ny - goal_xy[1]) <= radius

    try:
        route = plan_route(
            current_xy,
            snapshot,
            tile_reachable,
            blocked_nodes,
            prefer_gate=goal_is_blocked(snapshot),
        )
    except Exception as exc:  # noqa: BLE001 - graph errors must not crash the bot
        log(f"webwalk: route failed ({exc})")
        return False
    if not route:
        log(
            f"webwalk: no walkable route from ({current_xy[0]:.0f},{current_xy[1]:.0f})"
        )
        return False
    log(
        f"webwalk: {len(route) - 1} waypoint(s) from "
        f"({current_xy[0]:.0f},{current_xy[1]:.0f}) to "
        f"({goal_xy[0]:.0f},{goal_xy[1]:.0f})"
    )
    idx = 1
    last_remaining = _remaining_distance(route, idx, current_xy[0], current_xy[1])
    last_progress_at = time.monotonic()
    last_click_at = 0.0
    min_click_gap = 0.35
    last_moved_at = last_progress_at
    last_seen_xy = current_xy
    active_target: tuple[float, float] | None = None
    stall_retries = 0
    door_attempts = 0
    last_skip_at = 0.0
    last_log_at = 0.0
    tried_doors: set[tuple[int, int, int]] = set()
    skipped_nodes: list[int] = []
    # Wall-clock deadline excludes time spent paused (minimised window, real
    # cursor over the client, or a temporarily unavailable feed/rect), so a
    # short pause during a long walk cannot turn into a permanent timeout.
    deadline = started + timeout
    while time.monotonic() < deadline:
        if stop():
            return False
        if focus_ok is not None and not focus_ok():
            paused_at = time.monotonic()
            if not sleep(0.3):
                return False
            deadline += max(0.0, time.monotonic() - paused_at)
            continue
        rect = get_rect()
        if rect is None:
            paused_at = time.monotonic()
            if not sleep(0.2):
                return False
            deadline += max(0.0, time.monotonic() - paused_at)
            continue
        left, top, width, height = rect
        snapshot = read_feed()
        player = _snapshot_player(snapshot)
        if player is None:
            paused_at = time.monotonic()
            if not sleep(0.1):
                return False
            deadline += max(0.0, time.monotonic() - paused_at)
            continue
        wx, wy, yaw, plane = player
        if plane != 0:
            log(f"webwalk: left plane 0 for plane {plane}")
            return False
        now = time.monotonic()
        if math.hypot(wx - last_seen_xy[0], wy - last_seen_xy[1]) >= 0.4:
            last_seen_xy = (wx, wy)
            last_moved_at = now
            stall_retries = 0
        reach = getattr(snapshot, "reach", None)
        raw_reachable = getattr(reach, "tile_reachable", None)
        grid_goal = (
            raw_reachable(float(goal_xy[0]), float(goal_xy[1]))
            if raw_reachable is not None
            else None
        )
        if grid_unverified and raw_reachable is not None:
            if grid_goal is True:
                grid_unverified = False
            elif grid_goal is False and now - last_unverified_gate_check >= 0.5:
                # The scene has recentered/loaded far enough to classify the
                # goal now; re-check whether an entrance gate is in range so
                # we can switch from the guide route to the real gate detour.
                last_unverified_gate_check = now
                local_unverified = _local_reachability(raw_reachable, (wx, wy))
                detour = _gate_detour_route(
                    (wx, wy),
                    goal_xy,
                    snapshot=snapshot,
                    blocked=blocked_nodes,
                    tile_reachable=local_unverified,
                    rng=rng,
                    exclude=tried_gates,
                )
                if detour is None and blocked_nodes:
                    detour = _gate_detour_route(
                        (wx, wy),
                        goal_xy,
                        snapshot=snapshot,
                        blocked=set(),
                        tile_reachable=local_unverified,
                        rng=rng,
                        exclude=tried_gates,
                    )
                if detour is not None:
                    gate_detour, route = detour
                    grid_unverified = False
                    idx = 1
                    active_target = None
                    skipped_nodes.clear()
                    last_remaining = _remaining_distance(route, 1, wx, wy)
                    last_progress_at = now
                    last_moved_at = now
                    last_click_at = 0.0
                    log(
                        "webwalk: route blocked by a closed gate/door - walking to "
                        f"({gate_detour[0]:.0f},{gate_detour[1]:.0f}) to open it"
                    )
                    continue
        upcoming = list(route[idx : min(len(route), idx + 4)])
        route_invalid = (
            not grid_unverified
            and _blocked_route_point(raw_reachable, (wx, wy), upcoming) is not None
        )
        dist_goal = math.hypot(goal_xy[0] - wx, goal_xy[1] - wy)
        if dist_goal <= tolerance:
            log(
                f"webwalk: arrived at ({wx:.0f},{wy:.0f}) after "
                f"{time.monotonic() - started:.1f}s"
            )
            return True
        if (
            gate_detour is not None
            and math.hypot(gate_detour[0] - wx, gate_detour[1] - wy) <= 4.5
        ):
            active_target = None
            gate_attempts += 1
            if gate_attempts > 8:
                log("webwalk: could not get through the closed gate/door - giving up")
                return False
            log(
                f"webwalk: opening gate/door near ({wx:.0f},{wy:.0f}) to continue route"
            )
            if rotate_towards is not None:
                gate_snapshot = read_feed()
                gate_object = None
                if gate_snapshot is not None and getattr(
                    gate_snapshot, "logged_in", False
                ):
                    for obj in getattr(gate_snapshot, "objects", ()) or ():
                        if not getattr(obj, "reachable", False) or not _is_openable(
                            obj
                        ):
                            continue
                        if (
                            math.hypot(
                                float(obj.world_x) - gate_detour[0],
                                float(obj.world_y) - gate_detour[1],
                            )
                            <= 2.0
                        ):
                            gate_object = obj
                            break
                if (
                    gate_object is not None
                    and _object_point(gate_snapshot, gate_object) is None
                ):
                    # The gate is nearby but behind the camera; turn toward it
                    # so Target Lens exports a fresh click point.
                    try:
                        rotated_gate = bool(
                            rotate_towards(gate_object.world_x, gate_object.world_y)
                        )
                    except Exception as exc:  # noqa: BLE001 - optional camera turn
                        rotated_gate = False
                        log(f"webwalk: camera turn to face gate failed ({exc})")
                    if rotated_gate and not sleep(0.45):
                        return False
            clicked = _open_nearby_door(
                (wx, wy),
                goal_xy,
                mouse=mouse,
                read_feed=read_feed,
                sleep=sleep,
                stop=stop,
                log=log,
                route=[(wx, wy), gate_detour],
                idx=1,
                tried_doors=None,
            )
            tried_gates.add((round(gate_detour[0]), round(gate_detour[1])))
            replanned = False
            if clicked:
                # Let the plugin refresh its collision/reachability grid after
                # the gate state change before planning past it; planning
                # against the just-opened old grid sends the character back
                # through the fence.
                for _settle in range(3):
                    if stop() or not sleep(0.35):
                        return False
                for _wait in range(8):
                    if stop():
                        return False
                    if not sleep(0.4):
                        return False
                    fresh = read_feed()
                    fresh_player = _snapshot_player(fresh)
                    if fresh_player is None:
                        continue
                    fx, fy, _, _ = fresh_player
                    fresh_reach = getattr(fresh, "reach", None)
                    fresh_raw = getattr(fresh_reach, "tile_reachable", None)
                    fresh_reachable = _local_reachability(fresh_raw, (fx, fy))
                    new_route, _start = _best_route(
                        (fx, fy),
                        goal_xy,
                        blocked_nodes,
                        tile_reachable=fresh_reachable,
                        rng=rng,
                    )
                    if new_route:
                        route = new_route
                        gate_detour = None
                        grid_unverified = False
                        tried_gates.clear()
                        gate_attempts = 0
                        idx = 1
                        last_remaining = _remaining_distance(route, 1, fx, fy)
                        last_progress_at = time.monotonic()
                        last_moved_at = last_progress_at
                        last_click_at = 0.0
                        active_target = None
                        skipped_nodes.clear()
                        log(
                            "webwalk: gate/door opened - continuing route "
                            f"({len(route) - 1} waypoints)"
                        )
                        replanned = True
                        break
            if not replanned:
                gate_detour = None
                last_progress_at = time.monotonic()
                last_moved_at = last_progress_at
                last_click_at = 0.0
            continue
        while (
            idx < len(route) - 1
            and math.hypot(route[idx][0] - wx, route[idx][1] - wy) <= 2.2
        ):
            idx += 1
        remaining = _remaining_distance(route, idx, wx, wy)
        if remaining < last_remaining - 0.8:
            if remaining < last_remaining - 2.5:
                skipped_nodes.clear()
            last_remaining = remaining
            last_progress_at = now
            door_attempts = 0
        # OSRS walking pauses ~0.6 s between ticks; stopping for >1.15 s means
        # the character really is blocked / arrived short of the click tile.
        stopped_short = (
            now - last_moved_at > 1.15
            and active_target is not None
            and math.hypot(active_target[0] - wx, active_target[1] - wy)
            > _TARGET_REACHED_TILES
        )
        # OSRS pathfinding may briefly walk away from the clicked tile to go
        # around a building/fence, so only treat missing route progress as
        # blocked once the character has actually stopped (or after a generous
        # in-motion backstop).
        stalled = (
            stopped_short
            or (now - last_progress_at > 2.6 and now - last_moved_at > 1.15)
            or now - last_progress_at > 12.0
        )
        if (
            stopped_short
            and active_target is not None
            and not route_invalid
            and stall_retries < 2
        ):
            # The minimap click may have been ignored/missed (focus, click
            # timing, UI overlap, or an awkward target pixel).  Before treating
            # the route as blocked, retry with a closer walkable tile along the
            # same bearing so the next click is small and unambiguous.
            tx, ty = active_target
            dist_target = math.hypot(tx - wx, ty - wy)
            retry_target: tuple[float, float] | None = None
            if dist_target > 4.0:
                for fraction in (0.5, 0.34, 0.25):
                    px = round(wx + (tx - wx) * fraction)
                    py = round(wy + (ty - wy) * fraction)
                    if (px, py) == (round(wx), round(wy)):
                        continue
                    if raw_reachable is not None and raw_reachable(px, py) is False:
                        continue
                    if raw_reachable is not None and not _line_reachable(
                        raw_reachable, wx, wy, float(px), float(py)
                    ):
                        continue
                    retry_target = (float(px), float(py))
                    break
            if retry_target is not None:
                retry_offset: tuple[int, int] | None = None
                retry_size: tuple[int, int] | None = None
                retry_canvas_screen = getattr(snapshot, "canvas_screen", None)
                retry_cw = int(getattr(snapshot, "canvas_w", 0) or 0)
                retry_ch = int(getattr(snapshot, "canvas_h", 0) or 0)
                if retry_canvas_screen is not None and retry_cw > 0 and retry_ch > 0:
                    rox = int(retry_canvas_screen[0]) - int(left)
                    roy = int(retry_canvas_screen[1]) - int(top)
                    if (
                        rox >= 0
                        and roy >= 0
                        and rox + retry_cw <= width
                        and roy + retry_ch <= height
                    ):
                        retry_offset = (rox, roy)
                        retry_size = (retry_cw, retry_ch)
                try:
                    retry_x, retry_y = minimap_click_point(
                        (wx, wy),
                        retry_target,
                        yaw,
                        width,
                        height,
                        layout=layout,
                        canvas_offset=retry_offset,
                        canvas_size=retry_size,
                    )
                except ValueError as exc:
                    log(f"webwalk: {exc}")
                    return False
                stall_retries += 1
                log(
                    "webwalk: minimap click did not move the player - retrying "
                    f"closer to ({retry_target[0]:.0f},{retry_target[1]:.0f})"
                )
                if mouse.click(int(left + retry_x), int(top + retry_y)):
                    active_target = retry_target
                    last_click_at = time.monotonic()
                    last_moved_at = last_click_at
                    continue
        if route_invalid or stalled:
            failed_target = active_target
            active_target = None
            stall_retries = 0
            if gate_detour is not None:
                # This gate detour could not be walked cleanly; do not pick
                # the same gate again on the next replan.
                tried_gates.add((round(gate_detour[0]), round(gate_detour[1])))
            near_door = any(
                getattr(obj, "reachable", True)
                and _is_openable(obj)
                and math.hypot(float(obj.world_x) - wx, float(obj.world_y) - wy) <= 7.0
                for obj in (getattr(snapshot, "objects", ()) or ())
            )
            if (
                open_doors
                and goal_is_blocked(snapshot)
                and door_attempts < 5
                and near_door
            ):
                if _open_nearby_door(
                    (wx, wy),
                    goal_xy,
                    mouse=mouse,
                    read_feed=read_feed,
                    sleep=sleep,
                    stop=stop,
                    log=log,
                    route=route,
                    idx=idx,
                    tried_doors=tried_doors,
                ):
                    door_attempts += 1
                    last_progress_at = time.monotonic()
                    last_moved_at = last_progress_at
                    last_remaining = _remaining_distance(route, idx, wx, wy)
                    last_click_at = 0.0
                    continue
                door_attempts += 1
            # The upcoming graph node can sit on a blocked tile (tree, fence
            # or slightly offset map pixel).  Clicking the following waypoint
            # often lets the client pathfinder route around it, so try that
            # once before banning nodes and replanning.
            if (
                idx + 1 <= len(route) - 1
                and now - last_skip_at > 4.0
                and math.hypot(route[idx][0] - wx, route[idx][1] - wy) <= 6.0
                and math.hypot(route[idx + 1][0] - wx, route[idx + 1][1] - wy) <= 15.0
            ):
                log(f"webwalk: skipping blocked waypoint near ({wx:.0f},{wy:.0f})")
                skip_ids = nearest_nodes(route[idx][0], route[idx][1], 1)
                if skip_ids:
                    skipped_nodes.append(skip_ids[0])
                idx += 1
                last_skip_at = now
                last_progress_at = now
                last_moved_at = now
                last_remaining = _remaining_distance(route, idx, wx, wy)
                last_click_at = 0.0
                active_target = None
                continue
            connection_attempts += 1
            if connection_attempts > 24:
                log(f"webwalk: stuck at ({wx:.0f},{wy:.0f}) - giving up")
                return False
            # Ban the unvisited graph node that could not be reached (e.g.
            # the nearest node sits across a fence/wall/river) and replan via
            # the reachable connection whose full route is shortest.
            old_signature = (
                tuple(round(v, 1) for v in route[1]),
                tuple(round(v, 1) for v in route[-2]),
            )
            banned = False
            if skipped_nodes:
                skip_id = skipped_nodes.pop(0)
                if skip_id not in blocked_nodes:
                    blocked_nodes.add(skip_id)
                    banned = True
            # The far click target itself may sit on an unreachable tile.
            if (
                not banned
                and failed_target is not None
                and math.hypot(
                    failed_target[0] - goal_xy[0], failed_target[1] - goal_xy[1]
                )
                > 3.5
            ):
                ids = nearest_nodes(failed_target[0], failed_target[1], 1)
                if (
                    ids
                    and ids[0] not in blocked_nodes
                    and not node_is_near_goal(ids[0])
                ):
                    blocked_nodes.add(ids[0])
                    banned = True
            if not banned and len(route) > 2:
                for position in (idx, idx - 1, idx + 1):
                    if 1 <= position <= len(route) - 2:
                        node_xy = route[position]
                        ids = nearest_nodes(node_xy[0], node_xy[1], 1)
                        if (
                            ids
                            and ids[0] not in blocked_nodes
                            and not node_is_near_goal(ids[0])
                        ):
                            blocked_nodes.add(ids[0])
                            banned = True
                            break
            if len(blocked_nodes) > 18:
                blocked_nodes.clear()
            log(
                f"webwalk: path blocked near ({wx:.0f},{wy:.0f}) - "
                f"replanning (attempt {connection_attempts})"
            )
            reach = getattr(snapshot, "reach", None)
            raw_reachable = getattr(reach, "tile_reachable", None)
            local_reachable = _local_reachability(raw_reachable, (wx, wy))
            # After a stall (or when fresh reachability marks the goal closed
            # off), prefer routing via the reachable gate/door nearest the
            # blocked route before falling back to a long detour.
            prefer_gate = goal_is_blocked(snapshot)
            new_route = plan_route(
                (wx, wy),
                snapshot,
                local_reachable,
                blocked_nodes,
                prefer_gate=prefer_gate,
            )
            if not new_route:
                log(
                    f"webwalk: no alternative route from ({wx:.0f},{wy:.0f}) - "
                    "giving up"
                )
                return False
            new_signature = (
                tuple(round(v, 1) for v in new_route[1]),
                tuple(round(v, 1) for v in new_route[-2]),
            )
            if gate_detour is not None or grid_unverified:
                no_progress_replans = 0
            elif not banned or new_signature == old_signature:
                no_progress_replans += 1
                if no_progress_replans >= 3:
                    log(
                        f"webwalk: no alternative route from "
                        f"({wx:.0f},{wy:.0f}) - giving up"
                    )
                    return False
            else:
                no_progress_replans = 0
            route = new_route
            idx = 1
            last_remaining = _remaining_distance(route, idx, wx, wy)
            last_progress_at = time.monotonic()
            last_moved_at = last_progress_at
            last_click_at = 0.0
            active_target = None
            stall_retries = 0
            continue
        # A click sends the client walking to the chosen far waypoint; do not
        # click again while the character is still making progress toward it.
        # This keeps mouse activity natural (one long minimap click per
        # ~25-30 tiles) instead of resetting the path every second.
        if active_target is not None:
            to_target = math.hypot(active_target[0] - wx, active_target[1] - wy)
            if to_target <= _TARGET_REACHED_TILES:
                active_target = None
            else:
                time.sleep(rng.uniform(0.045, 0.095))
                continue
        if now - last_click_at < min_click_gap:
            time.sleep(0.05)
            continue
        prev_idx = idx
        target, idx = _lookahead_target(
            route, idx, wx, wy, limit=rng.uniform(*_LOOKAHEAD_TILES)
        )
        # idx now tracks the clicked lookahead target itself so remaining/
        # progress and fresh-reach checks do not keep measuring against
        # waypoints the character skipped while cutting across open ground.
        canvas_offset: tuple[int, int] | None = None
        canvas_size: tuple[int, int] | None = None
        canvas_screen = getattr(snapshot, "canvas_screen", None)
        canvas_w = int(getattr(snapshot, "canvas_w", 0) or 0)
        canvas_h = int(getattr(snapshot, "canvas_h", 0) or 0)
        if canvas_screen is not None and canvas_w > 0 and canvas_h > 0:
            ox = int(canvas_screen[0]) - int(left)
            oy = int(canvas_screen[1]) - int(top)
            if (
                ox >= 0
                and oy >= 0
                and ox + canvas_w <= width
                and oy + canvas_h <= height
            ):
                canvas_offset = (ox, oy)
                canvas_size = (canvas_w, canvas_h)
        px_per_tile = minimap_px_per_tile(
            width,
            height,
            layout,
            canvas_offset=canvas_offset,
            canvas_size=canvas_size,
        )
        # Pick a lookahead target that is safe to click on the minimap:
        # * snap to a walkable tile centre instead of the raw map coordinate
        #   (the final bank point sits near a wall boundary);
        # * do not click across walls/obstacles (prefer an earlier route
        #   waypoint around the corner);
        # * reject a click pixel that decodes back onto a blocked tile, since
        #   OSRS would then walk to the nearest reachable tile on the wrong
        #   side of the wall/fence.
        raw_reach = getattr(getattr(snapshot, "reach", None), "tile_reachable", None)
        center_x: float | None = None
        center_y: float | None = None
        click_x: int | None = None
        click_y: int | None = None
        try:
            center_x, center_y = minimap_click_point(
                (wx, wy),
                (wx, wy),
                yaw,
                width,
                height,
                layout=layout,
                canvas_offset=canvas_offset,
                canvas_size=canvas_size,
            )
        except ValueError as exc:
            log(f"webwalk: {exc}")
            return False
        if raw_reach is not None:
            chosen: tuple[int, tuple[float, float], int, int] | None = None
            fallback: tuple[int, tuple[float, float], int, int] | None = None
            lowest = max(1, min(prev_idx, idx))
            for position in range(idx, lowest - 1, -1):
                point = route[position]
                tile_x, tile_y = round(point[0]), round(point[1])
                if raw_reach(tile_x, tile_y) is False:
                    continue
                center = (float(tile_x), float(tile_y))
                try:
                    base_x, base_y = minimap_click_point(
                        (wx, wy),
                        center,
                        yaw,
                        width,
                        height,
                        layout=layout,
                        canvas_offset=canvas_offset,
                        canvas_size=canvas_size,
                    )
                except ValueError:
                    continue
                hit = _minimap_clicked_tile(
                    base_x,
                    base_y,
                    center_x,
                    center_y,
                    wx,
                    wy,
                    yaw,
                    px_per_tile=px_per_tile,
                )
                if raw_reach(hit[0], hit[1]) is False:
                    continue
                # Keep the nearest valid fallback so a blocked line of sight
                # never clicks a far tile across a wall.
                fallback = (position, center, base_x, base_y)
                if _line_reachable(raw_reach, wx, wy, center[0], center[1]):
                    chosen = (position, center, base_x, base_y)
                    break
            if chosen is None:
                chosen = fallback
            if chosen is not None:
                idx, target, click_x, click_y = chosen
            else:
                idx = max(1, min(prev_idx, len(route) - 1))
                target = route[idx]
        dx = target[0] - wx
        dy = target[1] - wy
        target_distance = math.hypot(dx, dy)
        if target_distance < 0.4:
            idx = min(len(route) - 1, idx + 1)
            active_target = None
            continue
        if click_x is None or click_y is None:
            try:
                click_x, click_y = minimap_click_point(
                    (wx, wy),
                    target,
                    yaw,
                    width,
                    height,
                    layout=layout,
                    canvas_offset=canvas_offset,
                    canvas_size=canvas_size,
                )
            except ValueError as exc:
                log(f"webwalk: {exc}")
                return False
        # The minimap itself is inside the screen exclusions used for 3D
        # object clicks; minimap_click_point already keeps the point inside
        # the circular minimap, so do not nudge it toward the centre.
        if now - last_log_at > 8.0:
            last_log_at = now
            clicked_distance = target_distance
            if center_x is not None and center_y is not None:
                clicked_tx, clicked_ty = _minimap_clicked_tile(
                    click_x,
                    click_y,
                    center_x,
                    center_y,
                    wx,
                    wy,
                    yaw,
                    px_per_tile=px_per_tile,
                )
                clicked_distance = math.hypot(clicked_tx - wx, clicked_ty - wy)
            log(
                f"webwalk: ({wx:.0f},{wy:.0f}) -> goal {dist_goal:.0f} tiles "
                f"(clicking {clicked_distance:.0f} tiles ahead along route, "
                f"remaining {remaining:.0f})"
            )
        # Small pixel jitter so repeated clicks do not land on the exact same
        # minimap pixel for the same route; never let jitter push the click
        # onto a blocked tile.
        jitter_x = rng.randint(-1, 1)
        jitter_y = rng.randint(-1, 1)
        if raw_reach is not None and center_x is not None and center_y is not None:
            hit = _minimap_clicked_tile(
                click_x + jitter_x,
                click_y + jitter_y,
                center_x,
                center_y,
                wx,
                wy,
                yaw,
                px_per_tile=px_per_tile,
            )
            if raw_reach(hit[0], hit[1]) is not True:
                jitter_x = 0
                jitter_y = 0
        click_x += jitter_x
        click_y += jitter_y
        if not mouse.click(int(left + click_x), int(top + click_y)):
            log("webwalk: minimap click was not sent - retrying")
            time.sleep(rng.uniform(0.10, 0.18))
            continue
        active_target = target
        if center_x is not None and center_y is not None:
            clicked_tx, clicked_ty = _minimap_clicked_tile(
                click_x,
                click_y,
                center_x,
                center_y,
                wx,
                wy,
                yaw,
                px_per_tile=px_per_tile,
            )
            if math.hypot(clicked_tx - wx, clicked_ty - wy) >= 1.0:
                active_target = (float(clicked_tx), float(clicked_ty))
        stall_retries = 0
        last_click_at = time.monotonic()
        last_moved_at = last_click_at
        min_click_gap = rng.uniform(0.30, 0.55)
        time.sleep(rng.uniform(0.05, 0.11))
    log(f"webwalk: timed out walking to ({goal_xy[0]:.0f},{goal_xy[1]:.0f})")
    return False
