"""Live Target Lens quest environment and interaction primitives.

This is the execution side of the WaspQuests-style sequential engine.  It
uses the read-only Target Lens JSON feed (inventory items, menu rows, nearby
NPC/quest objects, player/canvas geometry) together with the humanised mouse
backend and window capture.  Quest dialogue choices are located from the blue
option rows and advanced by mouse clicks; no keybinds are used.
"""

from __future__ import annotations

import math
import re
import time
from typing import Any

import cv2
import numpy as np

from opencvbot import webwalk, win32
from opencvbot.chat import chat_region, detect_chat_panel_rect
from opencvbot.layout import (
    inventory_slot_center,
    inventory_tab_center,
    is_fixed_classic_snapshot,
)
from opencvbot.plugin_feed import TargetFeed
from opencvbot.questing.engine import QuestStep, StepKind

# OSRS dialogue option blue/cyan text (HSV hue/sat/val bounds).
_OPTION_HSV_LOWER = (92, 85, 85)
_OPTION_HSV_UPPER = (138, 255, 255)


def _entity_name(entity: Any) -> str:
    return " ".join(str(getattr(entity, "name", "") or "").strip().lower().split())


def _actions(entity: Any) -> tuple[str, ...]:
    raw = getattr(entity, "actions", ()) or ()
    return tuple(
        " ".join(str(a).strip().lower().split()) for a in raw if str(a).strip()
    )


class LiveQuestEnvironment:
    """Drives live OSRS interactions for :class:`QuestEngine`."""

    def __init__(
        self,
        ctx: Any,
        *,
        feed: Any | None = None,
        mouse: Any | None = None,
        capture: Any | None = None,
        transform: Any | None = None,
        log: Any | None = None,
        rng: Any | None = None,
    ) -> None:
        self.ctx = ctx
        self.feed = feed if feed is not None else (ctx.feed or TargetFeed())
        self.mouse = mouse
        self.capture = capture
        self.transform = transform
        self.rng = rng if rng is not None else ctx.rng
        self._log = log if log is not None else ctx.log
        self._last_inventory_tab_at = 0.0
        self._failed_actions = 0

    # ------------------------------------------------------------------ protocol
    def log(self, message: str) -> None:
        self._log(message)

    def sleep(self, seconds: float) -> bool:
        return bool(self.ctx.sleep(seconds))

    # ------------------------------------------------------------------ feed
    def _snapshot(self) -> Any:
        try:
            return self.feed.read()
        except Exception:  # noqa: BLE001 - optional feed must never crash
            return None

    def _player(self, snapshot: Any) -> Any | None:
        if snapshot is None or not getattr(snapshot, "logged_in", False):
            return None
        return getattr(snapshot, "player", None)

    def _layout(self, snapshot: Any) -> str:
        return "fixed" if is_fixed_classic_snapshot(snapshot) else "resizable"

    def _logical_rect(self) -> tuple[int, int, int, int] | None:
        if self.transform is None:
            return None
        rect = win32.get_client_rect(int(self.ctx.hwnd))
        if rect is None:
            return None
        return self.transform.logical_client_rect(rect)

    def _canvas_origin(
        self, snapshot: Any
    ) -> tuple[tuple[int, int], tuple[int, int], int, int]:
        """Return ``(screen_origin, frame_origin, canvas_w, canvas_h)``."""
        canvas_screen = getattr(snapshot, "canvas_screen", None)
        rect = self._logical_rect()
        if canvas_screen is not None:
            screen_origin = (int(canvas_screen[0]), int(canvas_screen[1]))
        elif rect is not None:
            screen_origin = (int(rect[0]), int(rect[1]))
        else:
            screen_origin = (0, 0)
        if rect is not None:
            frame_origin = (
                screen_origin[0] - int(rect[0]),
                screen_origin[1] - int(rect[1]),
            )
        else:
            frame_origin = (0, 0)
        cw = int(getattr(snapshot, "canvas_w", 0) or 0)
        ch = int(getattr(snapshot, "canvas_h", 0) or 0)
        if cw <= 0 or ch <= 0:
            cw, ch = 765, 503
        return screen_origin, frame_origin, cw, ch

    def objects(self, snapshot: Any) -> list[Any]:
        if snapshot is None:
            return []
        rows = list(getattr(snapshot, "objects", ()) or ())
        rows.extend(getattr(snapshot, "quest_objects", ()) or ())
        seen: set[tuple[Any, ...]] = set()
        unique: list[Any] = []
        for obj in rows:
            key = (
                int(getattr(obj, "obj_id", 0) or 0),
                int(getattr(obj, "world_x", 0) or 0),
                int(getattr(obj, "world_y", 0) or 0),
                int(getattr(obj, "plane", 0) or 0),
            )
            if key in seen:
                continue
            seen.add(key)
            unique.append(obj)
        return unique

    def npcs(self, snapshot: Any) -> list[Any]:
        if snapshot is None:
            return []
        rows = list(getattr(snapshot, "npcs", ()) or ())
        rows.extend(getattr(snapshot, "quest_npcs", ()) or ())
        seen: set[int] = set()
        unique: list[Any] = []
        for npc in rows:
            idx = int(getattr(npc, "index", 0) or 0)
            if idx in seen:
                continue
            seen.add(idx)
            unique.append(npc)
        return unique

    def inventory_items(self, snapshot: Any) -> dict[str, int]:
        inventory = (
            getattr(snapshot, "inventory", None) if snapshot is not None else None
        )
        counts: dict[str, int] = {}
        if inventory is None:
            return counts
        for item in getattr(inventory, "items", ()) or ():
            name = _entity_name(item)
            if not name:
                continue
            qty = max(1, int(getattr(item, "quantity", 1) or 1))
            counts[name] = counts.get(name, 0) + qty
        return counts

    def _inventory_slot(self, snapshot: Any, name: str) -> int | None:
        inventory = (
            getattr(snapshot, "inventory", None) if snapshot is not None else None
        )
        wanted = " ".join(name.strip().lower().split())
        if inventory is None or not wanted:
            return None
        exact: int | None = None
        partial: int | None = None
        for item in getattr(inventory, "items", ()) or ():
            item_name = _entity_name(item)
            if item_name == wanted:
                exact = int(getattr(item, "slot", 0) or 0)
                break
            if partial is None and wanted in item_name:
                partial = int(getattr(item, "slot", 0) or 0)
        return exact if exact is not None else partial

    # ------------------------------------------------------------------ checks
    def check(self, condition: Any) -> bool | None:
        if condition is None or condition == "":
            return None
        if callable(condition):
            try:
                return condition(self)
            except Exception:  # noqa: BLE001 - predicates fail closed
                return None
        text = str(condition).strip().lower()
        snapshot = self._snapshot()
        player = self._player(snapshot)
        counts = self.inventory_items(snapshot)
        if text.startswith("item:"):
            rest = str(condition).split(":", 1)[1].strip().lower()
            m = re.match(r"^(.+?)\s*>=\s*(\d+)$", rest)
            name, need = (m.group(1).strip(), int(m.group(2))) if m else (rest, 1)
            if not name:
                return None
            if exact := next((v for k, v in counts.items() if k == name), None):
                return exact >= need
            return sum(v for k, v in counts.items() if name in k) >= need
        if text.startswith(("not_item:", "no_item:")):
            name = text.split(":", 1)[1].strip()
            return not any(name == k or name in k for k in counts if k)
        if text.startswith("pos:"):
            if player is None:
                return None
            parts = [p.strip() for p in text.split(":", 1)[1].split(",")]
            try:
                x, y = int(float(parts[0])), int(float(parts[1]))
                plane = int(float(parts[2])) if len(parts) >= 3 else int(player.plane)
                tol = float(parts[3]) if len(parts) >= 4 else 2.5
            except (ValueError, IndexError):
                return None
            if int(player.plane) != plane:
                return False
            return (float(player.world_x) - x) ** 2 + (
                float(player.world_y) - y
            ) ** 2 <= tol * tol
        if text.startswith("plane:"):
            if player is None:
                return None
            try:
                return int(player.plane) == int(text.split(":", 1)[1])
            except ValueError:
                return None
        if text.startswith(("widget_text:", "chatbox_contains:")):
            needle = " ".join(str(condition).split(":", 1)[1].lower().split())
            if not needle:
                return None
            widgets = getattr(snapshot, "widgets", None)
            if widgets is None:
                return None
            for widget in widgets:
                haystack = " ".join(
                    str(getattr(widget, "text", "") or "").lower().split()
                )
                if needle in haystack:
                    return True
            return False
        if text.startswith("object_state:"):
            rest = str(condition).split(":", 1)[1].strip().lower()
            if "=" not in rest:
                return None
            name, action = (part.strip() for part in rest.split("=", 1))
            if not name or not action or snapshot is None or player is None:
                return None
            wanted_name = " ".join(name.split())
            for obj in self.objects(snapshot):
                ename = _entity_name(obj)
                if ename != wanted_name and wanted_name not in ename:
                    continue
                if int(getattr(obj, "plane", 0) or 0) != int(player.plane):
                    continue
                if not any(a == action or a.startswith(action) for a in _actions(obj)):
                    continue
                return True
            return False
        if text in {"reward", "quest_reward"}:
            frame = self._grab()
            return None if frame is None else self._status_box_visible(frame, snapshot)
        if text == "dialogue":
            frame = self._grab()
            if frame is None:
                return None
            modal, rows = self._dialogue_state(frame, snapshot)
            return bool(modal is True or rows)
        if text in {"not_dialogue", "no_dialogue"}:
            frame = self._grab()
            if frame is None:
                return None
            modal, rows = self._dialogue_state(frame, snapshot)
            if modal is False:
                return True
            if modal is True or rows:
                return False
            return None
        return None

    # ------------------------------------------------------------------ geometry
    def _point_for(self, entity: Any, snapshot: Any) -> tuple[int, int] | None:
        origin, _frame_origin, cw, ch = self._canvas_origin(snapshot)
        screen_hit = getattr(entity, "screen_hit", None)
        if screen_hit is not None:
            x, y = int(screen_hit[0]), int(screen_hit[1])
            if 0 <= x < 100000 and 0 <= y < 100000:
                return x, y
        hit = getattr(entity, "hit", None)
        if hit is not None:
            return origin[0] + int(hit[0]), origin[1] + int(hit[1])
        hull = getattr(entity, "hull", None)
        if hull is not None:
            hx, hy, hw, hh = (int(v) for v in hull)
            if hw > 0 and hh > 0:
                return origin[0] + hx + hw // 2, origin[1] + hy + hh // 2
        tile = getattr(entity, "tile", None)
        if tile is not None:
            return origin[0] + int(tile[0]), origin[1] + int(tile[1])
        _ = cw, ch
        return None

    def _click_left(self, x: int, y: int) -> bool:
        return bool(self.mouse.click(int(x), int(y)))

    def _click_fast(self, x: int, y: int) -> bool:
        fast = getattr(self.mouse, "click_fast", None)
        if callable(fast):
            try:
                return bool(fast(int(x), int(y), button="left"))
            except TypeError:
                pass
        return bool(self.mouse.click(int(x), int(y), button="left"))

    def _menu_click_point(self, snapshot: Any, menu: Any, row: int) -> tuple[int, int]:
        origin, _frame_origin, _cw, _ch = self._canvas_origin(snapshot)
        mx = origin[0] + int(getattr(menu, "x", 0) or 0)
        my = origin[1] + int(getattr(menu, "y", 0) or 0)
        width = int(getattr(menu, "width", 0) or 0) or 120
        # Context menu rows: 18 px header, 15 px per row (same geometry as loot).
        cx = mx + self.rng.randint(12, max(14, min(width - 8, 80)))
        cy = my + 26 + int(row) * 15 + self.rng.randint(-2, 2)
        return int(cx), int(cy)

    def _menu_select(
        self,
        x: int,
        y: int,
        option: str,
        target: str,
        *,
        timeout: float = 0.9,
    ) -> bool:
        """Right-click and pick the exact exported Target Lens menu row."""
        if not self.mouse.click(int(x), int(y), button="right"):
            return False
        wanted_option = " ".join(option.strip().lower().split())
        wanted_target = " ".join(target.strip().lower().split())
        deadline = time.monotonic() + timeout
        last_snapshot = None
        while time.monotonic() < deadline:
            snapshot = self._snapshot()
            if snapshot is not None:
                last_snapshot = snapshot
                menu = getattr(snapshot, "menu", None)
                if menu is not None:
                    entries = tuple(getattr(menu, "entries", ()) or ())
                    for idx, entry in enumerate(entries):
                        opt = " ".join(
                            str(getattr(entry, "option", "") or "")
                            .strip()
                            .lower()
                            .split()
                        )
                        tgt = " ".join(
                            str(getattr(entry, "target", "") or "")
                            .strip()
                            .lower()
                            .split()
                        )
                        if (
                            opt == wanted_option
                            or (wanted_option and opt.startswith(wanted_option))
                        ) and (not wanted_target or wanted_target in tgt):
                            display_row = len(entries) - 1 - idx
                            cx, cy = self._menu_click_point(snapshot, menu, display_row)
                            return self._click_fast(cx, cy)
            if not self.sleep(0.04):
                return False
        _ = last_snapshot
        return False

    # ------------------------------------------------------------------ entity actions
    def _find_entity(
        self,
        snapshot: Any,
        kind: str,
        name: str,
        action: str = "",
    ) -> Any | None:
        player = self._player(snapshot)
        wanted = " ".join(name.strip().lower().split())
        wanted_action = " ".join(action.strip().lower().split())
        rows = self.objects(snapshot) if kind == "object" else self.npcs(snapshot)
        scored: list[tuple[int, int, Any]] = []
        for entity in rows:
            ename = _entity_name(entity)
            if not ename:
                continue
            if ename == wanted:
                name_rank = 0
            elif wanted and wanted in ename:
                name_rank = 1
            else:
                continue
            if not getattr(entity, "reachable", True):
                continue
            plane = int(getattr(entity, "plane", 0) or 0)
            if player is not None and plane != int(getattr(player, "plane", 0) or 0):
                continue
            if wanted_action:
                acts = _actions(entity)
                if not any(
                    a == wanted_action
                    or (wanted_action and a.startswith(wanted_action))
                    for a in acts
                ):
                    continue
            if self._point_for(entity, snapshot) is None:
                continue
            dist = int(getattr(entity, "distance", 0) or 0)
            scored.append((name_rank, dist, entity))
            if len(scored) >= 48 and name_rank > 0:
                break
        if not scored:
            return None
        scored.sort(key=lambda item: (item[0], item[1]))
        return scored[0][2]

    def click_entity(self, kind: str, name: str, action: str = "") -> bool:
        """Click an NPC/object by name, using the exact menu row if needed."""
        snapshot = self._snapshot()
        if self._player(snapshot) is None:
            self.log("quest: Target Lens feed not logged in - cannot click")
            return False
        entity = self._find_entity(snapshot, kind, name, action)
        if entity is None:
            # A door/obstacle that is already open exposes a Close action;
            # treating Open as already satisfied avoids closing it by mistake.
            wanted_action = " ".join(action.strip().lower().split())
            if wanted_action == "open" and kind == "object":
                opened = self._find_entity(snapshot, kind, name, "close")
                if opened is not None:
                    self.log(f"quest: {kind} {name!r} is already open - moving on")
                    return True
            self.log(
                f"quest: {kind} {name!r}"
                + (f" with action {action!r}" if action else "")
                + " is not visible/reachable in the feed"
            )
            return False
        point = self._point_for(entity, snapshot)
        if point is None:
            return False
        acts = _actions(entity)
        wanted_action = " ".join(action.strip().lower().split())
        primary = not wanted_action or not acts or acts[0].startswith(wanted_action)
        # Re-read a fresh feed right before clicking so moving NPCs update.
        fresh = self._snapshot()
        fresh_entity = (
            self._find_entity(fresh, kind, name, action) if fresh is not None else None
        )
        if fresh is not None and fresh_entity is not None:
            fresh_point = self._point_for(fresh_entity, fresh)
            if fresh_point is not None:
                point = fresh_point
                snapshot = fresh
        sx, sy = point
        ok = (
            self._click_left(sx, sy)
            if primary
            else self._menu_select(sx, sy, action, name)
        )
        if not ok:
            self.log(
                f"quest: click on {kind} {name!r}"
                + (f" ({action})" if action else "")
                + " failed"
            )
        return ok

    def _click_inventory(
        self, snapshot: Any, name: str, *, ensure_tab: bool = True
    ) -> bool:
        slot = self._inventory_slot(snapshot, name)
        if slot is None:
            self.log(f"quest: inventory item {name!r} not found in the feed")
            return False
        origin, _frame_origin, cw, ch = self._canvas_origin(snapshot)
        layout = self._layout(snapshot)
        if ensure_tab and time.monotonic() - self._last_inventory_tab_at > 8.0:
            try:
                tx, ty = inventory_tab_center(cw, ch, layout=layout)
                self._click_left(origin[0] + tx, origin[1] + ty)
                self._last_inventory_tab_at = time.monotonic()
                if not self.sleep(0.25):
                    return False
            except ValueError:
                pass
        try:
            cx, cy = inventory_slot_center(cw, ch, int(slot), layout=layout)
        except ValueError:
            return False
        sx = origin[0] + int(cx) + self.rng.randint(-2, 2)
        sy = origin[1] + int(cy) + self.rng.randint(-2, 2)
        return self._click_left(sx, sy)

    # ------------------------------------------------------------------ walking
    def _walk_minimap(
        self,
        goal_x: int,
        goal_y: int,
        goal_plane: int,
        tolerance: float,
        timeout: float,
    ) -> bool:
        deadline = time.monotonic() + max(0.5, timeout)
        next_click = 0.0
        last_pos: tuple[int, int] | None = None
        last_moved = time.monotonic()
        last_door_try = 0.0
        while time.monotonic() < deadline and not self.ctx.stopping():
            snapshot = self._snapshot()
            player = self._player(snapshot)
            if player is None:
                if not self.sleep(0.25):
                    return False
                continue
            if int(player.plane) != int(goal_plane):
                return False
            distance = (
                (float(player.world_x) - goal_x) ** 2
                + (float(player.world_y) - goal_y) ** 2
            ) ** 0.5
            if distance <= tolerance:
                return True
            pos = (int(player.world_x), int(player.world_y))
            if last_pos is None or pos != last_pos:
                last_pos = pos
                last_moved = time.monotonic()
            now = time.monotonic()
            if (
                now - last_moved > 2.5
                and now - last_door_try > 2.5
                and not self.ctx.stopping()
            ):
                last_door_try = now
                door_xy = self._open_nearby_door(snapshot)
                if door_xy is not None:
                    self.log("quest: walk stuck - opening nearby door")
                    # Clicking a door makes the character walk to it and open
                    # it; do NOT send another minimap click on the first step
                    # of that walk or it cancels the door approach.  Wait until
                    # the character reaches the door tile (or the door opens),
                    # with a bounded fallback wait.
                    start_pos = pos
                    door_deadline = time.monotonic() + 4.0
                    while time.monotonic() < door_deadline:
                        if not self.sleep(0.3):
                            return False
                        probe = self._snapshot()
                        probe_player = self._player(probe)
                        if probe_player is None:
                            continue
                        probe_pos = (
                            int(probe_player.world_x),
                            int(probe_player.world_y),
                        )
                        near_door = (
                            abs(probe_pos[0] - door_xy[0]) <= 1
                            and abs(probe_pos[1] - door_xy[1]) <= 1
                        )
                        if near_door or self._door_open_near(probe):
                            if not self.sleep(0.35):
                                return False
                            break
                        if probe_pos == start_pos and time.monotonic() - now > 2.8:
                            break
                    next_click = 0.0
                    last_moved = time.monotonic()
                    continue
            if now >= next_click:
                yaw = getattr(snapshot, "camera_yaw", None)
                if yaw is None:
                    return False
                origin, _frame_origin, cw, ch = self._canvas_origin(snapshot)
                layout = self._layout(snapshot)
                try:
                    cx, cy = webwalk.minimap_click_point(
                        (int(player.world_x), int(player.world_y)),
                        (int(goal_x), int(goal_y)),
                        int(yaw),
                        cw,
                        ch,
                        layout=layout,
                        # The resizable minimap is anchored 83 px from the
                        # canvas top/right edges; without the canvas bounds
                        # minimap_click_point falls back to the old fixed
                        # (110,110) offset and clicks ~27 px off the minimap.
                        canvas_offset=(0, 0),
                        canvas_size=(cw, ch),
                    )
                except Exception:  # noqa: BLE001 - invalid geometry => retry
                    if not self.sleep(0.25):
                        return False
                    continue
                self._click_left(origin[0] + cx, origin[1] + cy)
                next_click = time.monotonic() + 0.85
            if not self.sleep(0.18):
                return False
        snapshot = self._snapshot()
        player = self._player(snapshot)
        if player is None or int(player.plane) != int(goal_plane):
            return False
        return (float(player.world_x) - goal_x) ** 2 + (
            float(player.world_y) - goal_y
        ) ** 2 <= tolerance * tolerance

    def _door_open_near(self, snapshot: Any) -> bool:
        player = self._player(snapshot)
        if player is None:
            return False
        for obj in self.objects(snapshot):
            name = _entity_name(obj)
            if "door" not in name and "gate" not in name:
                continue
            if int(getattr(obj, "distance", 0) or 0) > 8:
                continue
            if int(getattr(obj, "plane", 0) or 0) != int(player.plane):
                continue
            if any(a == "close" or a.startswith("close ") for a in _actions(obj)):
                return True
        return False

    def _open_nearby_door(self, snapshot: Any) -> tuple[int, int] | None:
        player = self._player(snapshot)
        if player is None:
            return None
        candidates: list[tuple[int, int, int, int, int]] = []
        for obj in self.objects(snapshot):
            name = _entity_name(obj)
            if "door" not in name and "gate" not in name:
                continue
            if not getattr(obj, "reachable", True):
                continue
            if int(getattr(obj, "plane", 0) or 0) != int(player.plane):
                continue
            acts = _actions(obj)
            if not any(a == "open" or a.startswith("open ") for a in acts):
                continue
            distance = int(getattr(obj, "distance", 0) or 0)
            if distance > 8:
                continue
            point = self._point_for(obj, snapshot)
            if point is None:
                continue
            candidates.append(
                (
                    distance,
                    point[0],
                    point[1],
                    int(getattr(obj, "world_x", 0) or 0),
                    int(getattr(obj, "world_y", 0) or 0),
                )
            )
        if not candidates:
            return None
        candidates.sort()
        _dist, point_x, point_y, world_x, world_y = candidates[0]
        if not self._click_left(point_x, point_y):
            return None
        return (world_x, world_y)

    def walk_to(
        self,
        goal_x: int,
        goal_y: int,
        goal_plane: int = 0,
        *,
        tolerance: float = 2.5,
        timeout: float = 60.0,
    ) -> bool:
        snapshot = self._snapshot()
        player = self._player(snapshot)
        if player is None:
            return False
        current_plane = int(player.plane)
        distance = (
            (float(player.world_x) - goal_x) ** 2
            + (float(player.world_y) - goal_y) ** 2
        ) ** 0.5
        if current_plane == goal_plane and distance <= tolerance:
            return True
        if current_plane != goal_plane:
            return False
        # Long overworld walks use the WaspLib web graph (doors/gates handled).
        if current_plane == 0 and distance > 18.0:
            started = time.monotonic()
            try:
                ok = webwalk.walk_to(
                    (float(goal_x), float(goal_y)),
                    mouse=self.mouse,
                    get_rect=self._logical_rect,
                    read_feed=self.feed.read,
                    stop=self.ctx.stopping,
                    sleep=self.sleep,
                    log=self.log,
                    focus_ok=lambda: True,
                    layout=self._layout(snapshot),
                    timeout=min(timeout, 150.0),
                    tolerance=tolerance,
                    open_doors=True,
                    rng=self.rng,
                )
            except Exception as exc:  # noqa: BLE001 - fallback to minimap clicks
                self.log(f"quest: webwalk failed ({exc}); using minimap clicks")
                ok = False
            if ok:
                return True
            remaining = max(1.0, timeout - (time.monotonic() - started))
            if self.ctx.stopping():
                return False
            return self._walk_minimap(goal_x, goal_y, goal_plane, tolerance, remaining)
        return self._walk_minimap(goal_x, goal_y, goal_plane, tolerance, timeout)

    # ------------------------------------------------------------------ dialogue
    def _grab(self) -> np.ndarray | None:
        if self.capture is None:
            return None
        try:
            return self.capture.grab()
        except RuntimeError:
            return None

    def _normal_chat_chrome(
        self, frame: np.ndarray, rect: tuple[int, int, int, int]
    ) -> bool:
        """True when normal chatbox tabs/scrollbar are visible (not modal)."""
        height, width = frame.shape[:2]
        x1, y1, x2, y2 = rect
        strip_top = max(0, min(height, y2))
        strip_bottom = max(strip_top, min(height, y2 + 28))
        if strip_bottom - strip_top >= 8 and x2 > x1:
            strip = frame[strip_top:strip_bottom, x1:x2]
            hsv = cv2.cvtColor(strip, cv2.COLOR_BGR2HSV)
            if float((hsv[..., 2] < 100).mean()) >= 0.60:
                return True
        right_left = max(0, min(width, x2))
        right_right = max(right_left, min(width, x2 + 32))
        if right_right - right_left >= 8 and y2 > y1:
            strip = frame[y1:y2, right_left:right_right]
            hsv = cv2.cvtColor(strip, cv2.COLOR_BGR2HSV)
            if float((hsv[..., 2] < 100).mean()) >= 0.40:
                return True
        return False

    def _blue_option_rows(
        self, frame: np.ndarray, rect: tuple[int, int, int, int]
    ) -> list[tuple[int, int]]:
        """Locate clickable blue dialogue option rows inside the chat panel."""
        x1, y1, x2, y2 = rect
        height, width = frame.shape[:2]
        x1, x2 = max(0, x1), min(width, x2)
        y1, y2 = max(0, y1), min(height, y2)
        if x2 <= x1 + 8 or y2 <= y1 + 8:
            return []
        region = frame[y1:y2, x1:x2]
        hsv = cv2.cvtColor(region, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(
            hsv, np.array(_OPTION_HSV_LOWER), np.array(_OPTION_HSV_UPPER)
        )
        counts = (mask > 0).sum(axis=1)
        rows: list[tuple[int, int]] = []
        active: list[int] = []
        for index, count in enumerate(counts):
            if count >= 4:
                if active and index - active[-1] > 3:
                    rows.extend(self._finish_option_row(active, mask, x1, y1))
                    active = []
                active.append(index)
            elif active and index - active[-1] > 3:
                rows.extend(self._finish_option_row(active, mask, x1, y1))
                active = []
        if active:
            rows.extend(self._finish_option_row(active, mask, x1, y1))
        rows.sort(key=lambda point: point[1])
        # Tutorial/quest header titles (e.g. the blue "Moving on" heading on
        # the Tutorial Island door hint) sit near the top of the chatbox and
        # are not clickable dialogue options.  Real "Click here to continue"
        # prompts and choice rows live in the lower part of the panel (choice
        # menus start around the middle; the continue prompt is near the
        # bottom), so ignore blue rows in the top 35% of the panel height.
        panel_height = max(1, y2 - y1)
        min_row_y = y1 + max(6, int(panel_height * 0.35))
        return [point for point in rows if point[1] >= min_row_y]

    @staticmethod
    def _finish_option_row(
        indices: list[int], mask: np.ndarray, off_x: int, off_y: int
    ) -> list[tuple[int, int]]:
        if not indices:
            return []
        sub = mask[indices[0] : indices[-1] + 1]
        xs = np.where(sub > 0)[1]
        if len(xs) < 12:
            return []
        span = int(xs.max() - xs.min())
        if span < 10:
            return []
        cx = off_x + int(xs.mean())
        cy = off_y + indices[0] + (indices[-1] - indices[0]) // 2
        return [(cx, cy)]

    def _widget_dialogue(
        self, snapshot: Any
    ) -> tuple[bool | None, list[tuple[int, int]]]:
        """Resolve active dialogue + clickable rows from exported widgets.

        Dialogue widget groups: 231 = NPC name/text, 217 = player text,
        219 = dialogue options, 193 = sprite/scrolling dialogue text.
        Returns ``(None, [])`` when the plugin feed has no widget export
        (older jar) so the pixel fallback can still run.
        """
        widgets = getattr(snapshot, "widgets", None)
        if widgets is None:
            return None, []
        _origin, frame_origin, _cw, _ch = self._canvas_origin(snapshot)

        def frame_point(bounds: Any) -> tuple[int, int]:
            x, y, width, height = (int(v) for v in bounds[:4])
            # Widget bounds are canvas-local; _frame_to_screen adds the frame
            # origin back, so return the equivalent frame/client point.
            return (
                x + width // 2 + int(frame_origin[0]),
                y + height // 2 + int(frame_origin[1]),
            )

        options: list[tuple[int, int, str, tuple[int, int, int, int]]] = []
        continue_bounds: tuple[int, int, int, int] | None = None
        npc_bounds: tuple[int, int, int, int] | None = None
        npc_text_present = False
        for widget in widgets:
            text = " ".join(str(getattr(widget, "text", "") or "").split())
            if not text:
                continue
            group = int(getattr(widget, "group", 0) or 0)
            bounds = getattr(widget, "bounds", None)
            if not isinstance(bounds, (list, tuple)) or len(bounds) < 4:
                continue
            box = tuple(int(v) for v in bounds[:4])
            if box[2] <= 0 or box[3] <= 0:
                continue
            lower = text.lower()
            if group == 219:
                index = int(getattr(widget, "index", 0) or 0)
                options.append((box[1], index, text, box))
            if "click here to continue" in lower:
                continue_bounds = box
            if group in (231, 217):
                npc_text_present = True
                area = box[2] * box[3]
                if npc_bounds is None or area > npc_bounds[2] * npc_bounds[3]:
                    npc_bounds = box
        if options:
            # Deduplicate nested containers that repeat the same option text.
            options.sort(key=lambda item: (item[0], item[1]))
            seen_options: set[tuple[int, int, str]] = set()
            rows: list[tuple[int, int]] = []
            for _box_y, _index, text, box in options:
                key = (box[0], box[1], text.lower())
                if key in seen_options:
                    continue
                seen_options.add(key)
                rows.append(frame_point(box))
            if rows:
                return True, rows
        if continue_bounds is not None:
            return True, [frame_point(continue_bounds)]
        if npc_text_present:
            # NPC/player dialogue text without an explicit continue widget:
            # clicking the text body still advances, matching OSRS behaviour.
            return True, [frame_point(npc_bounds)] if npc_bounds is not None else []
        # Group 193 text without a continue prompt is a tutorial/notice hint
        # (e.g. "Moving on"), not an active clickable NPC dialogue.
        return False, []

    def _dialogue_state(
        self, frame: np.ndarray, snapshot: Any
    ) -> tuple[bool | None, list[tuple[int, int]]]:
        widget_state = self._widget_dialogue(snapshot)
        if widget_state[0] is not None:
            return widget_state
        # Fallback for an older plugin jar without widget export: locate blue
        # option/continue rows in the captured chat panel.
        rect = detect_chat_panel_rect(frame)
        if rect is None:
            return None, []
        # Blue option/continue rows are the strongest dialogue signal.  Real
        # resizable RuneLite keeps the dark chat-tab strip visible below the
        # dialogue panel, so checking "normal chat chrome" first wrongly
        # classified active NPC dialogue (e.g. Gielinor Guide's
        # "Click here to continue") as non-modal.
        rows = self._blue_option_rows(frame, rect)
        if rows:
            return True, rows
        if self._normal_chat_chrome(frame, rect):
            return False, []
        return True, []

    def _frame_to_screen(
        self, point: tuple[int, int], snapshot: Any
    ) -> tuple[int, int]:
        origin, frame_origin, _cw, _ch = self._canvas_origin(snapshot)
        return (
            int(origin[0] + point[0] - frame_origin[0]),
            int(origin[1] + point[1] - frame_origin[1]),
        )

    def _continue_click_point(self, frame: np.ndarray) -> tuple[int, int]:
        rect = detect_chat_panel_rect(frame)
        height, width = frame.shape[:2]
        if rect is None:
            layout = "resizable"
            _ = layout
            return width // 3, int(height * 0.88)
        x1, y1, x2, y2 = rect
        return (
            int(x1 + (x2 - x1) * 0.5),
            int(max(y1 + 8, y2 - 16)),
        )

    def _dialogue_click(self, step: QuestStep, *, answers: bool = True) -> bool:
        snapshot = self._snapshot()
        if snapshot is None:
            return False
        pending = list(step.options) if answers else []
        clicks = 0
        modal: bool | None = None
        rows: list[tuple[int, int]] = []
        frame_seen = False
        deadline = time.monotonic() + max(2.0, float(step.timeout))
        while (
            clicks < max(1, int(step.max_clicks))
            and time.monotonic() < deadline
            and not self.ctx.stopping()
        ):
            fresh_snapshot = self._snapshot()
            if fresh_snapshot is not None:
                snapshot = fresh_snapshot
            frame = self._grab()
            if frame is None:
                if not self.sleep(0.2):
                    return False
                continue
            frame_seen = True
            modal, rows = self._dialogue_state(frame, snapshot)
            if modal is False:
                break
            if rows and pending:
                choice = pending.pop(0)
                index = max(0, min(len(rows) - 1, int(choice) - 1))
                fx, fy = rows[index]
                sx, sy = self._frame_to_screen((fx, fy), snapshot)
                self._click_left(sx, sy)
                clicks += 1
                if not self.sleep(self.rng.uniform(0.35, 0.55)):
                    return False
                continue
            if rows and not pending:
                # Options are up but our scripted answers are exhausted: pick
                # the last (usually Continue/Goodbye) option once, then wait for
                # the modal to close.
                if clicks > 0 and not answers:
                    break
                fx, fy = rows[-1]
                sx, sy = self._frame_to_screen((fx, fy), snapshot)
                self._click_left(sx, sy)
                clicks += 1
                if not self.sleep(self.rng.uniform(0.35, 0.55)):
                    return False
                continue
            # No options detected: click inside the dialogue panel to advance.
            if modal is None and clicks == 0:
                # Chat panel not found: still try the standard chatbox point.
                pass
            fx, fy = self._continue_click_point(frame)
            sx, sy = self._frame_to_screen((fx, fy), snapshot)
            self._click_left(sx, sy)
            clicks += 1
            if not self.sleep(self.rng.uniform(0.35, 0.55)):
                return False
        if not frame_seen:
            return False
        if modal is True or rows:
            # Options or a dialogue page are still on screen after the click
            # budget/timeout: report failure so the engine retries the step.
            self.log(
                f"quest: dialogue for {step.id} still open after {clicks} click(s)"
            )
            return False
        return True

    # ------------------------------------------------------------------ item helpers
    def _click_inventory_then_entity(
        self, item: str, kind: str, target: str, action: str = ""
    ) -> bool:
        snapshot = self._snapshot()
        if snapshot is None or self._player(snapshot) is None:
            return False
        if not self._click_inventory(snapshot, item):
            return False
        if not self.sleep(self.rng.uniform(0.18, 0.32)):
            return False
        return self.click_entity(kind, target, action)

    def _click_inventory_then_inventory(self, item: str, item2: str) -> bool:
        snapshot = self._snapshot()
        if snapshot is None or self._player(snapshot) is None:
            return False
        if not self._click_inventory(snapshot, item):
            return False
        if not self.sleep(self.rng.uniform(0.2, 0.35)):
            return False
        fresh = self._snapshot()
        if fresh is None:
            return False
        return self._click_inventory(fresh, item2, ensure_tab=False)

    def click_ground_item(self, name: str) -> bool:
        snapshot = self._snapshot()
        player = self._player(snapshot)
        if snapshot is None or player is None:
            return False
        wanted = " ".join(name.strip().lower().split())
        rows = []
        for item in getattr(snapshot, "items", ()) or ():
            item_name = _entity_name(item)
            if item_name != wanted and wanted not in item_name:
                continue
            if int(getattr(item, "owner", 0) or 0) == 2:
                continue
            if not getattr(item, "reachable", True):
                continue
            if int(getattr(item, "plane", 0) or 0) != int(player.plane):
                continue
            point = self._point_for(item, snapshot)
            if point is None:
                continue
            rows.append((int(getattr(item, "distance", 0) or 0), point))
        if not rows:
            self.log(f"quest: ground item {name!r} not visible in the feed")
            return False
        rows.sort(key=lambda item: item[0])
        sx, sy = rows[0][1]
        if bool(getattr(snapshot, "menu_supported", False)) and self._menu_select(
            sx, sy, "take", wanted, timeout=0.7
        ):
            return True
        return self._click_left(sx, sy)

    # ------------------------------------------------------------------ movement
    def _ensure_world(self, step: QuestStep) -> bool:
        """Walk near a step's world point before interacting with it."""
        if step.world is None:
            return True
        snapshot = self._snapshot()
        player = self._player(snapshot)
        if player is None:
            return False
        x, y, plane = step.world
        if int(player.plane) != int(plane):
            return False
        distance = math.hypot(float(player.world_x) - x, float(player.world_y) - y)
        if distance <= max(0.5, float(step.tolerance)):
            return True
        return self.walk_to(
            x,
            y,
            plane,
            tolerance=max(0.5, float(step.tolerance)),
            timeout=min(150.0, max(45.0, float(step.timeout))),
        )

    # ------------------------------------------------------------------ custom steps
    def _side_tab_point(self, snapshot: Any, tab_index: int) -> tuple[int, int]:
        """Best-effort side-panel tab click point (inventory is tab 3)."""
        origin, _frame_origin, cw, ch = self._canvas_origin(snapshot)
        layout = self._layout(snapshot)
        ix, iy = inventory_tab_center(cw, ch, layout=layout)
        if layout == "fixed":
            step_px = 33
        else:
            step_px = round(34 * max(1.0, ch / 503.0))
        return origin[0] + int(ix + (tab_index - 3) * step_px), origin[1] + int(iy)

    def _custom(self, step: QuestStep, name: str) -> bool:
        key = " ".join(name.strip().lower().split())
        if key == "tutorial_open_prayer":
            snapshot = self._snapshot()
            if snapshot is None or self._player(snapshot) is None:
                return False
            sx, sy = self._side_tab_point(snapshot, 5)  # Prayer tab
            clicked = self._click_left(sx, sy)
            if clicked:
                self.sleep(0.35)
            return clicked
        if key == "tutorial_cast_wind_strike":
            snapshot = self._snapshot()
            if snapshot is None or self._player(snapshot) is None:
                return False
            sx, sy = self._side_tab_point(snapshot, 6)  # Magic tab
            if not self._click_left(sx, sy):
                return False
            if not self.sleep(0.4):
                return False
            origin, _frame_origin, cw, ch = self._canvas_origin(snapshot)
            layout = self._layout(snapshot)
            # First spellbook slot (Wind Strike) sits in the top-left cell of
            # the spell grid; offsets follow the side-panel tab anchoring.
            if layout == "fixed":
                spell_x, spell_y = cw - 210 + 22, 180 + 58
            else:
                spell_x, spell_y = cw - 190 + 24, ch - 305 + 62
            if not self._click_left(origin[0] + int(spell_x), origin[1] + int(spell_y)):
                return False
            if not self.sleep(0.4):
                return False
            return self.click_entity("npc", "Chicken", "Attack")
        return True

    def execute(self, step: QuestStep) -> bool:
        kind = step.kind
        if kind is StepKind.WALK:
            if step.world is None:
                return False
            x, y, plane = step.world
            return self.walk_to(
                x, y, plane, tolerance=step.tolerance, timeout=step.timeout
            )
        if kind is StepKind.WAIT:
            return self.sleep(min(max(0.2, step.timeout), 60.0))
        if kind is StepKind.CONVERSATION:
            return self._dialogue_click(step, answers=True)
        if kind is StepKind.CUTSCENE:
            return self._dialogue_click(step, answers=False)
        if kind is StepKind.COMBINE:
            return self._click_inventory_then_inventory(step.item, step.item2)
        if kind is StepKind.CLICK_ITEM:
            snapshot = self._snapshot()
            if snapshot is None:
                return False
            return self._click_inventory(snapshot, step.item or step.target)
        if kind is StepKind.LOOT:
            # Prefer the live exported item when it is already reachable
            # instead of walking to a potentially stale wiki coordinate first.
            if not self._ground_item_visible(
                step.target or step.item
            ) and not self._ensure_world(step):
                return False
            return self.click_ground_item(step.target or step.item)
        entity_kind = (
            "object"
            if kind in (StepKind.INTERACT_OBJECT, StepKind.USE_ON_OBJECT)
            else "npc"
        )
        entity_action = step.action or ("Talk-to" if kind is StepKind.TALK else "")
        # If the target NPC/object is already visible and reachable in the
        # live feed, click it directly.  Walking to a wiki-coordinate world
        # point first is only a fallback: a stale/guessed door coordinate can
        # otherwise send the character wandering outside the building while
        # the actual door is already on screen.
        if not self._entity_visible(
            step, entity_kind, step.target, entity_action
        ) and not self._ensure_world(step):
            return False
        if kind is StepKind.TALK:
            return self.click_entity("npc", step.target, step.action or "Talk-to")
        if kind is StepKind.INTERACT_NPC:
            return self.click_entity("npc", step.target, step.action)
        if kind is StepKind.INTERACT_OBJECT:
            return self.click_entity("object", step.target, step.action)
        if kind is StepKind.USE_ON_OBJECT:
            return self._click_inventory_then_entity(
                step.item, "object", step.target, step.action
            )
        if kind is StepKind.USE_ON_NPC:
            return self._click_inventory_then_entity(
                step.item, "npc", step.target, step.action
            )
        if kind is StepKind.CUSTOM:
            return self._custom(step, step.target)
        return False

    def _entity_visible(
        self, step: QuestStep, kind: str, name: str, action: str
    ) -> bool:
        snapshot = self._snapshot()
        if snapshot is None or self._player(snapshot) is None:
            return False
        if self._find_entity(snapshot, kind, name, action) is not None:
            return True
        # An already-open door exposes Close instead of Open; same check as
        # click_entity so we also avoid walking to a stale door coordinate.
        wanted_action = " ".join(action.strip().lower().split())
        if wanted_action == "open" and kind == "object":
            return self._find_entity(snapshot, kind, name, "close") is not None
        return False

    def _ground_item_visible(self, name: str) -> bool:
        snapshot = self._snapshot()
        player = self._player(snapshot)
        if snapshot is None or player is None:
            return False
        wanted = " ".join(name.strip().lower().split())
        for item in getattr(snapshot, "items", ()) or ():
            item_name = _entity_name(item)
            if item_name != wanted and wanted not in item_name:
                continue
            if int(getattr(item, "owner", 0) or 0) == 2:
                continue
            if not getattr(item, "reachable", True):
                continue
            if int(getattr(item, "plane", 0) or 0) != int(player.plane):
                continue
            if self._point_for(item, snapshot) is not None:
                return True
        return False

    # ------------------------------------------------------------------ misc
    def _status_box_visible(self, frame: np.ndarray, snapshot: Any) -> bool | None:
        """Best-effort reward/quest-complete notice detection (fail-closed)."""
        _ = snapshot
        height, width = frame.shape[:2]
        # Quest reward/notice dialogs use the dark brown box in the top-left
        # area of the game canvas.  Without a verified template we abstain
        # (None) rather than claiming completion from colour alone.
        _ = height, width, chat_region
        return None
