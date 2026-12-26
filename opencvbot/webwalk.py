"""World-coordinate web walking using the WaspLib/Simba OSR web graph.

The bot already knows the exact player position, camera yaw and closed
gates/doors from the Target Lens feed.  This module turns that telemetry into
minimap clicks toward real world waypoints:

* the bundled ``assets/waspweb.graph`` (WaspLib's compressed world web) is
  decoded once and searched with A*;
* a route starts at the player's current world tile and ends at the requested
  world tile, with intermediate web nodes every few tiles;
* each click is placed on the minimap toward a point a few tiles ahead along
  the route, rotated by the live camera yaw and scaled to the resizable
  minimap zoom;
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
import re
import time
import zlib
from collections.abc import Callable
from pathlib import Path
from typing import Any

from opencvbot.layout import minimap_geometry, resolve_layout

GRAPH_PATH = Path(__file__).resolve().parent / "assets" / "waspweb.graph"

#: WaspWeb / WaspLib walker map pixel coordinates are 4 px per world tile.
#: Calibrated against the live Target Lens gate export: the two gate tiles at
#: world (3253, 3266)/(3253, 3267) occupy map columns/rows around
#: (8404..8407, 3378..3385).
_MAP_X_OFFSET = 4607.5
_MAP_Y_OFFSET = 16447.5
_MAP_PX_PER_TILE = 4.0

#: Resizable RuneLite minimap zoom measured live by matching the fresh minimap
#: frame against the world map: 2.025 px/tile (2 px/tile), minimap circle
#: radius ~63 px, rotated by camera_yaw.  (The layout radius 82 includes the
#: surrounding orbs/compass, not the clickable map disc.)
_PX_PER_TILE_RESIZABLE = 2.0
_PX_PER_TILE_FIXED = 4.0
_MINIMAP_RADIUS_RESIZABLE = 63.0
_YAW_UNITS = 16384.0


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
) -> list[tuple[float, float]]:
    """Shortest world-tile route between two points via the web graph.

    ``start_node`` / ``goal_node`` optionally force the first/last web node
    (used to try other nearby nodes when the nearest one sits across a
    fence/river).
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
            candidate = distance + math.hypot(vx - ux, vy - uy)
            if candidate < distances.get(neighbour, float("inf")):
                distances[neighbour] = candidate
                previous[neighbour] = node
                heapq.heappush(queue, (candidate, neighbour))
    if last_node not in distances:
        return [start, goal]
    indices = [last_node]
    while indices[-1] != first_node:
        indices.append(previous[indices[-1]])
    indices.reverse()
    points = [start, *(world_nodes[index] for index in indices), goal]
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
    candidates = nearest_nodes(start[0], start[1], max_candidates * 3)
    best_route: list[tuple[float, float]] | None = None
    best_node: int | None = None
    best_length = float("inf")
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
        route = world_route(
            start,
            goal,
            start_node=candidate,
            avoid_nodes=blocked,
        )
        if len(route) < 3:
            continue
        if math.hypot(route[1][0] - node_xy[0], route[1][1] - node_xy[1]) > 0.4:
            continue  # A* failed and fell back to a direct line
        length = _polyline_length(route)
        direct = math.hypot(node_xy[0] - start[0], node_xy[1] - start[1])
        # Weight the initial walk to the connection node extra so a node
        # across a nearby fence (short direct line, long forbidden shortcut)
        # does not beat the reachable node on our side.
        score = length + 4.0 * direct
        if score < best_length:
            best_length = score
            best_route = route
            best_node = candidate
    if best_route is None:
        return world_route(start, goal, avoid_nodes=blocked), None
    return best_route, best_node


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


def minimap_click_point(
    player_xy: tuple[float, float],
    target_xy: tuple[float, float],
    yaw_units: float,
    width: int,
    height: int,
    *,
    layout: str = "auto",
    max_fraction: float = 0.86,
) -> tuple[int, int]:
    """Client/frame pixel to click on the minimap toward ``target_xy``."""
    resolved = resolve_layout(width, height, layout).name
    if resolved != "resizable":
        # Auto-banking/walking is calibrated for the resizable minimap; fixed
        # layout uses a different zoom and is handled by recorded macros.
        raise ValueError(f"web walking requires the resizable layout, got {resolved!r}")
    center_x, center_y, layout_radius = minimap_geometry(width, height, layout)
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
    limit: float = 26.0,
) -> tuple[tuple[float, float], int]:
    """Pick a walkable route waypoint ahead of the player and new idx."""
    idx = max(1, min(idx, len(route) - 1))
    while (
        idx < len(route) - 1
        and math.hypot(route[idx][0] - wx, route[idx][1] - wy) < min_ahead
    ):
        idx += 1
    target = route[idx]
    travelled = math.hypot(route[idx][0] - wx, route[idx][1] - wy)
    for position in range(idx + 1, len(route)):
        travelled += math.hypot(
            route[position][0] - route[position - 1][0],
            route[position][1] - route[position - 1][1],
        )
        if travelled > limit:
            break
        target = route[position]
    return target, idx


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
    mouse.click(int(sx), int(sy))
    return sleep(0.5)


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
) -> bool:
    """Walk to ``goal_xy`` (world tiles) using minimap clicks and live feedback.

    Returns True once the player is within ``tolerance`` tiles of the goal.
    The feed's player world position, camera yaw and the plugin's closed
    gates/doors drive every step; no recorded coordinates are replayed.
    """
    started = time.monotonic()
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
    tile_reachable = getattr(reach, "tile_reachable", None)
    blocked_nodes: set[int] = set()
    connection_attempts = 0
    no_progress_replans = 0
    try:
        route, _used_start = _best_route(
            current_xy, goal_xy, blocked_nodes, tile_reachable=tile_reachable
        )
    except Exception as exc:  # noqa: BLE001 - graph errors must not crash the bot
        log(f"webwalk: route failed ({exc})")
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
    last_moved_at = last_progress_at
    last_seen_xy = current_xy
    active_target: tuple[float, float] | None = None
    door_attempts = 0
    last_skip_at = 0.0
    last_log_at = 0.0
    tried_doors: set[tuple[int, int, int]] = set()
    skipped_nodes: list[int] = []
    while time.monotonic() - started < timeout:
        if stop():
            return False
        if focus_ok is not None and not focus_ok():
            if not sleep(0.3):
                return False
            continue
        rect = get_rect()
        if rect is None:
            if not sleep(0.2):
                return False
            continue
        left, top, width, height = rect
        snapshot = read_feed()
        player = _snapshot_player(snapshot)
        if player is None:
            if not sleep(0.1):
                return False
            continue
        wx, wy, yaw, plane = player
        if plane != 0:
            log(f"webwalk: left plane 0 for plane {plane}")
            return False
        now = time.monotonic()
        if math.hypot(wx - last_seen_xy[0], wy - last_seen_xy[1]) >= 0.4:
            last_seen_xy = (wx, wy)
            last_moved_at = now
        dist_goal = math.hypot(goal_xy[0] - wx, goal_xy[1] - wy)
        if dist_goal <= tolerance:
            log(
                f"webwalk: arrived at ({wx:.0f},{wy:.0f}) after "
                f"{time.monotonic() - started:.1f}s"
            )
            return True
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
            and math.hypot(active_target[0] - wx, active_target[1] - wy) > 3.0
        )
        if now - last_progress_at > 2.6 or stopped_short:
            failed_target = active_target
            active_target = None
            near_door = any(
                getattr(obj, "reachable", True)
                and _is_openable(obj)
                and math.hypot(float(obj.world_x) - wx, float(obj.world_y) - wy) <= 7.0
                for obj in (getattr(snapshot, "objects", ()) or ())
            )
            if open_doors and door_attempts < 5 and near_door:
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
                if ids and ids[0] not in blocked_nodes:
                    blocked_nodes.add(ids[0])
                    banned = True
            if not banned and len(route) > 2:
                for position in (idx, idx - 1, idx + 1):
                    if 1 <= position <= len(route) - 2:
                        node_xy = route[position]
                        ids = nearest_nodes(node_xy[0], node_xy[1], 1)
                        if ids and ids[0] not in blocked_nodes:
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
            tile_reachable = getattr(reach, "tile_reachable", None)
            route, _used_start = _best_route(
                (wx, wy), goal_xy, blocked_nodes, tile_reachable=tile_reachable
            )
            new_signature = (
                tuple(round(v, 1) for v in route[1]),
                tuple(round(v, 1) for v in route[-2]),
            )
            if not banned or new_signature == old_signature:
                no_progress_replans += 1
                if no_progress_replans >= 3:
                    log(
                        f"webwalk: no alternative route from "
                        f"({wx:.0f},{wy:.0f}) - giving up"
                    )
                    return False
            else:
                no_progress_replans = 0
            idx = 1
            last_remaining = _remaining_distance(route, idx, wx, wy)
            last_progress_at = time.monotonic()
            last_moved_at = last_progress_at
            last_click_at = 0.0
            active_target = None
            continue
        # A click sends the client walking to the chosen far waypoint; do not
        # click again while the character is still making progress toward it.
        # This keeps mouse activity natural (one minimap click per ~15-25
        # tiles) instead of resetting the path every second.
        if active_target is not None:
            to_target = math.hypot(active_target[0] - wx, active_target[1] - wy)
            if to_target <= 3.0:
                active_target = None
            else:
                time.sleep(0.06)
                continue
        if now - last_click_at < 0.35:
            time.sleep(0.05)
            continue
        target, idx = _lookahead_target(route, idx, wx, wy)
        dx = target[0] - wx
        dy = target[1] - wy
        target_distance = math.hypot(dx, dy)
        if target_distance < 0.4:
            idx = min(len(route) - 1, idx + 1)
            active_target = None
            continue
        try:
            click_x, click_y = minimap_click_point(
                (wx, wy), target, yaw, width, height, layout=layout
            )
        except ValueError as exc:
            log(f"webwalk: {exc}")
            return False
        # The minimap itself is inside the screen exclusions used for 3D
        # object clicks; minimap_click_point already keeps the point inside
        # the circular minimap, so do not nudge it toward the centre.
        if now - last_log_at > 8.0:
            last_log_at = now
            log(
                f"webwalk: ({wx:.0f},{wy:.0f}) -> goal {dist_goal:.0f} tiles "
                f"(clicking {target_distance:.0f} tiles ahead along route, "
                f"remaining {remaining:.0f})"
            )
        mouse.click(int(left + click_x), int(top + click_y))
        active_target = target
        last_click_at = time.monotonic()
        last_moved_at = last_click_at
        time.sleep(0.08)
    log(f"webwalk: timed out walking to ({goal_xy[0]:.0f},{goal_xy[1]:.0f})")
    return False
