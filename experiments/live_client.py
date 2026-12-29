"""Minimal direct live-client observation and interaction tool.

Reuses OpenCVBot window capture/session detection, player-filtered TargetFeed,
existing BackgroundMouse input and explicit canvas coordinates for spots the
plugin does not export (NPCs, tutorial objects, dialogue options).  Every
action is recorded with before/after environmental facts for feedback.
"""

from __future__ import annotations

import argparse
import json
import random
import time
from pathlib import Path
from typing import Any

import cv2

from opencvbot import win32
from opencvbot.background import BackgroundMouse
from opencvbot.layout import is_fixed_classic_snapshot
from opencvbot.plugin_feed import FeedSnapshot, TargetFeed
from opencvbot.webwalk import minimap_click_point
from tutorialisland.capture import capture_window_frame


def _select_client(pid: int | None, title_hint: str | None):
    from opencvbot import session

    clients = session.list_game_clients()
    if pid is not None:
        return session.select_game_client(clients, pid=pid)
    if title_hint:
        return session.select_game_client(clients, title_hint=title_hint)
    return session.select_game_client(clients)


def _read_feed(character: str | None, timeout_s: float = 1.5) -> FeedSnapshot | None:
    feed = TargetFeed(max_age=5.0, player_name=character)
    deadline = time.monotonic() + timeout_s
    snapshot = feed.read()
    while snapshot is None and time.monotonic() < deadline:
        time.sleep(0.05)
        snapshot = feed.read()
    if (
        snapshot is not None
        and character
        and (snapshot.player is None or snapshot.player.name != character)
    ):
        return None
    return snapshot


def _canvas_origin(hwnd: int) -> tuple[int, int, int, int]:
    canvas = win32.find_game_canvas(hwnd)
    if canvas is None:
        raise RuntimeError(f"no game canvas found for hwnd={hwnd}")
    _, left, top, width, height = canvas
    return int(left), int(top), int(width), int(height)


def _draw_grid(frame: Any) -> Any:
    grid = frame.copy()
    height, width = grid.shape[:2]
    for x in range(0, width, 50):
        cv2.line(grid, (x, 0), (x, height - 1), (255, 255, 0), 1)
        cv2.putText(
            grid,
            str(x),
            (x + 2, 12),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.32,
            (255, 255, 0),
            1,
            cv2.LINE_AA,
        )
    for y in range(0, height, 50):
        cv2.line(grid, (0, y), (width - 1, y), (255, 255, 0), 1)
        cv2.putText(
            grid,
            str(y),
            (2, y + 11),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.32,
            (255, 255, 0),
            1,
            cv2.LINE_AA,
        )
    return grid


def _feed_summary(
    snapshot: FeedSnapshot | None, canvas_left: int, canvas_top: int
) -> dict[str, Any]:
    if snapshot is None:
        return {"available": False}
    objects = []
    for obj in snapshot.objects:
        canvas_hit = None
        if obj.screen_hit is not None:
            canvas_hit = [
                int(obj.screen_hit[0]) - canvas_left,
                int(obj.screen_hit[1]) - canvas_top,
            ]
        objects.append(
            {
                "name": obj.name,
                "category": obj.category,
                "world": [obj.world_x, obj.world_y],
                "distance": obj.distance,
                "reachable": bool(obj.reachable),
                "actions": list(obj.actions),
                "screen_hit": list(obj.screen_hit) if obj.screen_hit else None,
                "canvas_hit": canvas_hit,
                "hull": list(obj.hull) if obj.hull else None,
            }
        )
    npcs = []
    for npc in snapshot.npcs:
        canvas_hit = None
        if npc.screen_hit is not None:
            canvas_hit = [
                int(npc.screen_hit[0]) - canvas_left,
                int(npc.screen_hit[1]) - canvas_top,
            ]
        npcs.append(
            {
                "name": npc.name,
                "category": npc.category,
                "world": [npc.world_x, npc.world_y],
                "distance": npc.distance,
                "reachable": bool(npc.reachable),
                "attackable": bool(npc.attackable),
                "actions": list(npc.actions),
                "screen_hit": list(npc.screen_hit) if npc.screen_hit else None,
                "canvas_hit": canvas_hit,
                "hull": list(npc.hull) if npc.hull else None,
            }
        )
    player = None
    if snapshot.player is not None:
        player = {
            "name": snapshot.player.name,
            "world": [snapshot.player.world_x, snapshot.player.world_y],
            "plane": snapshot.player.plane,
            "animation": snapshot.player.animation,
            "targeting_index": snapshot.player.targeting_index,
        }
    return {
        "available": True,
        "age_s": round(snapshot.age, 3),
        "game_state": snapshot.game_state,
        "player": player,
        "objects": objects,
        "npcs": npcs,
        "inventory": (
            {"used": snapshot.inventory.used, "slots": snapshot.inventory.slots}
            if snapshot.inventory is not None
            else None
        ),
    }


def observe(
    pid: int | None,
    title_hint: str | None,
    out_dir: Path,
    *,
    character: str | None = None,
) -> dict[str, Any]:
    client = _select_client(pid, title_hint)
    if client is None:
        raise RuntimeError(f"no client for pid={pid!r} title={title_hint!r}")
    captured = capture_window_frame(pid=client.pid, full_client=False)
    frame = captured["frame"]
    out_dir.mkdir(parents=True, exist_ok=True)
    frame_path = out_dir / "latest.png"
    grid_path = out_dir / "latest_grid.png"
    if not cv2.imwrite(str(frame_path), frame):
        raise RuntimeError(f"could not write screenshot {frame_path}")
    cv2.imwrite(str(grid_path), _draw_grid(frame))
    canvas_left, canvas_top, canvas_w, canvas_h = _canvas_origin(client.hwnd)
    feed = _feed_summary(
        _read_feed(character or client.character), canvas_left, canvas_top
    )
    return {
        "client": client.to_dict(),
        "session": captured["session_state"].to_dict(),
        "frame": {
            "path": str(frame_path),
            "grid_path": str(grid_path),
            "width": int(frame.shape[1]),
            "height": int(frame.shape[0]),
        },
        "canvas_origin": [canvas_left, canvas_top, canvas_w, canvas_h],
        "feed": feed,
    }


def _append_log(out_dir: Path, entry: dict[str, Any]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    with (out_dir / "actions.jsonl").open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _click_screen(
    pid: int | None,
    title_hint: str | None,
    screen_x: int,
    screen_y: int,
    *,
    button: str = "left",
    wait_s: float = 1.0,
    out_dir: Path,
    action: dict[str, Any],
    character: str | None = None,
) -> dict[str, Any]:
    client = _select_client(pid, title_hint)
    if client is None:
        raise RuntimeError(f"no client for pid={pid!r} title={title_hint!r}")
    before = observe(pid, title_hint, out_dir, character=character)
    mouse = BackgroundMouse(client.hwnd, guard=lambda: True, rng=random.Random())
    sent = mouse.click(int(screen_x), int(screen_y), button=button)
    time.sleep(max(0.0, float(wait_s)))
    after = observe(pid, title_hint, out_dir, character=character)
    record = {
        "timestamp": time.time(),
        "action": action,
        "sent": bool(sent),
        "screen": [int(screen_x), int(screen_y)],
        "canvas_origin_before": before["canvas_origin"],
        "player_before": (before["feed"].get("player") or {}).get("world"),
        "player_after": (after["feed"].get("player") or {}).get("world"),
    }
    _append_log(out_dir, record)
    return {
        "sent": bool(sent),
        "before_player": record["player_before"],
        "after": after,
        "log": record,
    }


def click_canvas(
    pid: int | None,
    title_hint: str | None,
    x: int,
    y: int,
    *,
    button: str,
    wait_s: float,
    out_dir: Path,
    character: str | None = None,
) -> dict[str, Any]:
    client = _select_client(pid, title_hint)
    if client is None:
        raise RuntimeError("no matching client")
    left, top, width, height = _canvas_origin(client.hwnd)
    if not (0 <= x < width and 0 <= y < height):
        raise ValueError(f"canvas point ({x},{y}) outside {width}x{height}")
    return _click_screen(
        pid,
        title_hint,
        left + x,
        top + y,
        button=button,
        wait_s=wait_s,
        out_dir=out_dir,
        action={"kind": "click_canvas", "canvas": [int(x), int(y)], "button": button},
        character=character,
    )


def click_feed(
    pid: int | None,
    title_hint: str | None,
    name: str,
    *,
    kind: str,
    button: str,
    wait_s: float,
    out_dir: Path,
    character: str | None = None,
) -> dict[str, Any]:
    client = _select_client(pid, title_hint)
    if client is None:
        raise RuntimeError("no matching client")
    snapshot = _read_feed(character or client.character)
    if snapshot is None:
        raise RuntimeError("no fresh player-matched TargetFeed snapshot")
    left, top, _, _ = _canvas_origin(client.hwnd)
    needle = name.lower()
    candidates = []
    if kind in {"object", "any"}:
        for obj in snapshot.objects:
            if needle in obj.name.lower() and obj.reachable:
                candidates.append(
                    (obj.name.lower() != needle, obj.distance, "object", obj)
                )
    if kind in {"npc", "any"}:
        for npc in snapshot.npcs:
            if needle in npc.name.lower() and npc.reachable:
                candidates.append(
                    (npc.name.lower() != needle, npc.distance, "npc", npc)
                )
    if not candidates:
        raise RuntimeError(f"no reachable TargetFeed {kind} matching {name!r}")
    candidates.sort(key=lambda item: (item[0], item[1]))
    _, _, chosen_kind, target = candidates[0]
    if target.screen_hit is not None:
        sx, sy = int(target.screen_hit[0]), int(target.screen_hit[1])
    elif target.hit is not None:
        sx, sy = left + int(target.hit[0]), top + int(target.hit[1])
    elif target.hull is not None:
        hx, hy, hw, hh = target.hull
        sx, sy = left + hx + hw // 2, top + hy + hh // 2
    else:
        raise RuntimeError(f"{chosen_kind} {target.name!r} has no click point")
    return _click_screen(
        pid,
        title_hint,
        sx,
        sy,
        button=button,
        wait_s=wait_s,
        out_dir=out_dir,
        action={
            "kind": "click_feed",
            "feed_kind": chosen_kind,
            "target": target.name,
            "world": [target.world_x, target.world_y],
            "button": button,
        },
        character=character,
    )


def click_minimap_to(
    pid: int | None,
    title_hint: str | None,
    character: str | None,
    world_x: int,
    world_y: int,
    *,
    wait_s: float,
    out_dir: Path,
) -> dict[str, Any]:
    client = _select_client(pid, title_hint)
    if client is None:
        raise RuntimeError("no matching client")
    snapshot = _read_feed(character or client.character)
    if snapshot is None or snapshot.player is None or snapshot.camera_yaw is None:
        raise RuntimeError("no fresh player/yaw TargetFeed snapshot")
    _, _, width, height = _canvas_origin(client.hwnd)
    layout_name = "fixed" if is_fixed_classic_snapshot(snapshot) else "resizable"
    click_x, click_y = minimap_click_point(
        (snapshot.player.world_x, snapshot.player.world_y),
        (world_x, world_y),
        snapshot.camera_yaw,
        width,
        height,
        layout=layout_name,
    )
    result = click_canvas(
        pid,
        title_hint,
        click_x,
        click_y,
        button="left",
        wait_s=wait_s,
        out_dir=out_dir,
        character=character,
    )
    result["minimap"] = {
        "layout": layout_name,
        "from": [snapshot.player.world_x, snapshot.player.world_y],
        "to": [int(world_x), int(world_y)],
        "click_canvas": [click_x, click_y],
        "yaw": snapshot.camera_yaw,
    }
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pid", type=int, default=40096)
    parser.add_argument("--title", default="SuperHehe")
    parser.add_argument("--character", default="SuperHehe")
    parser.add_argument(
        "--out-dir",
        default=str(Path("tutorial_island_data") / "live_client"),
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("observe")
    p_canvas = sub.add_parser("click-canvas")
    p_canvas.add_argument("x", type=int)
    p_canvas.add_argument("y", type=int)
    p_canvas.add_argument("--button", default="left")
    p_canvas.add_argument("--wait", type=float, default=1.0)
    p_feed = sub.add_parser("click-feed")
    p_feed.add_argument("name")
    p_feed.add_argument("--kind", choices=["object", "npc", "any"], default="any")
    p_feed.add_argument("--button", default="left")
    p_feed.add_argument("--wait", type=float, default=1.0)
    p_mini = sub.add_parser("click-minimap-to")
    p_mini.add_argument("world_x", type=int)
    p_mini.add_argument("world_y", type=int)
    p_mini.add_argument("--wait", type=float, default=4.0)
    args = parser.parse_args(argv)
    out_dir = Path(args.out_dir)
    if args.command == "observe":
        result = observe(args.pid, args.title, out_dir, character=args.character)
    elif args.command == "click-canvas":
        result = click_canvas(
            args.pid,
            args.title,
            args.x,
            args.y,
            button=args.button,
            wait_s=args.wait,
            out_dir=out_dir,
            character=args.character,
        )
    elif args.command == "click-minimap-to":
        result = click_minimap_to(
            args.pid,
            args.title,
            args.character,
            args.world_x,
            args.world_y,
            wait_s=args.wait,
            out_dir=out_dir,
        )
    else:
        result = click_feed(
            args.pid,
            args.title,
            args.name,
            kind=args.kind,
            button=args.button,
            wait_s=args.wait,
            out_dir=out_dir,
            character=args.character,
        )
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
