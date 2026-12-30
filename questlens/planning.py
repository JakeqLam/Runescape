"""Local connectivity, explicit floor transitions and compact web previews."""

from collections import deque
from math import dist

from .observation import ObservationError, source_ref, world
from .spatial import CollisionGrid, route


def graph_audit():
    from opencvbot.webwalk import load_web_graph

    nodes, edges = load_web_graph()
    connected = [set() for _ in nodes]
    for u, links in enumerate(edges):
        for v in links:
            if not 0 <= v < len(nodes):
                raise ObservationError("invalid graph endpoint")
            connected[u].add(v)
            connected[v].add(u)
    remaining = set(range(len(nodes)))
    sizes = []
    while remaining:
        queue = [remaining.pop()]
        size = 0
        while queue:
            i = queue.pop()
            size += 1
            for j in connected[i]:
                if j in remaining:
                    queue.append(j)
                    remaining.remove(j)
        sizes.append(size)
    return {
        "nodes": len(nodes),
        "directed_links": sum(map(len, edges)),
        "duplicate_links": sum(len(adj) - len(set(adj)) for adj in edges),
        "unique_undirected_edges": sum(map(len, connected)) // 2,
        "weak_components": len(sizes),
        "largest": max(sizes),
        "isolated": sizes.count(1),
    }


def component(data):
    start = data["player"]["world"]
    if route(data, start)["status"] != "route_found":
        raise ObservationError("no coherent local collision origin")
    grid = CollisionGrid(data["collision"])
    origin = tuple(start[:2])
    parents = {origin: None}
    queue = deque([origin])
    while queue:
        p = queue.popleft()
        for q in grid.neighbors(p):
            if q not in parents:
                parents[q] = p
                queue.append(q)
    return grid, parents


def transitions(data, parents):
    points = []
    start = data["player"]["world"]
    for row in data["objects"]:
        point = row.get("world")
        if not world(point) or point[2] != start[2]:
            continue
        actions = [
            v
            for v in row.get("actions") or []
            if v.casefold().startswith(
                ("climb", "ascend", "descend", "open", "enter", "exit")
            )
        ]
        if not actions:
            continue
        x, y, _ = point
        near = any(
            tile in parents
            for tile in [(x, y), (x - 1, y), (x + 1, y), (x, y + 1), (x, y - 1)]
        )
        points.append(
            {
                "world": point,
                "id": row.get("id"),
                "name": row.get("name"),
                "actions": actions,
                "reachable_neighborhood": near,
                "distance": round(dist(start, point), 1),
            }
        )
    return sorted(
        points, key=lambda r: (not r["reachable_neighborhood"], r["distance"])
    )


def plan(data, goal):
    """Web legs are estimates. Local paths use the observed cardinal edges."""
    if not world(goal):
        raise ObservationError("expected X Y PLANE")
    origin = data["player"]["world"]
    ui = data.get("interface") or {}
    blockers = [k for k in ("world_map", "quest_reward", "level_up") if ui.get(k)]
    if (data.get("menu") or {}).get("open"):
        blockers.append("menu")
    if (data.get("dialogue") or {}).get("widgets"):
        blockers.append("dialogue")
    result = {
        "source": source_ref(data),
        "goal": goal,
        "ui_observed": "visible_groups" in ui,
    }
    if blockers:
        return dict(result, status="ui_modal", blockers=blockers)
    local = route(data, goal)
    if local["status"] == "route_found":
        return dict(
            result, status="local", steps=local["steps"], preview=local["path"][:12]
        )
    if local["status"] == "unsupported_scene":
        return dict(result, status="unsupported_scene")
    try:
        grid, parents = component(data)
    except ObservationError as exc:
        return dict(result, status="unknown", reason=str(exc))
    options = transitions(data, parents)
    result.update(
        reachable_tiles=len(parents), passages=options[:8], passage_count=len(options)
    )
    if origin[2] != goal[2] or abs(origin[1] - goal[1]) > 4096:
        return dict(
            result,
            status="transition_required",
            reason="plane or distant coordinate region",
        )
    if grid.index(goal[:2]) is not None:
        return dict(
            result,
            status=local["status"],
            reason=local.get("reason", "local collision"),
        )
    if origin[2] != 0:
        return dict(result, status="outside_local_coverage")
    from opencvbot import webwalk

    def reachable(x, y):
        tile = (round(x), round(y))
        return None if grid.index(tile) is None else tile in parents

    path, node = webwalk._best_route(
        tuple(origin[:2]), tuple(goal[:2]), set(), tile_reachable=reachable
    )
    if node is None or len(path) < 2 or dist(path[-2], goal[:2]) > 24:
        return dict(result, status="no_web_connection")
    start_node = webwalk._world_nodes()[node]
    cursor = tuple(map(round, start_node))
    if cursor not in parents:
        return dict(result, status="unobserved_connector")
    leg = []
    while cursor is not None:
        leg.append([*cursor, origin[2]])
        cursor = parents[cursor]
    return dict(
        result,
        status="web_estimate",
        local_steps=len(leg) - 1,
        local_preview=leg[::-1][:12],
        connector=node,
        web_preview=path[1:7],
        estimated_length=round(webwalk._polyline_length(path), 2),
        note="Only the local approach is collision-checked. Re-evaluate at scene changes.",
    )


def transition_record(before, after):
    a, b = before["player"]["world"], after["player"]["world"]
    return {
        "from": a,
        "to": b,
        "plane_changed": a[2] != b[2],
        "coordinate_jump": dist(a[:2], b[:2]) > 64,
        "base_changed": (before.get("scene") or {}).get("base")
        != (after.get("scene") or {}).get("base"),
    }
