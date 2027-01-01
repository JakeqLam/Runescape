"""Live Target Lens quest environment and interaction primitives.

This is the execution side of the WaspQuests-style sequential engine.  It
uses the read-only Target Lens JSON feed (inventory items, menu rows, nearby
NPC/quest objects, player/canvas geometry) together with the humanised mouse
backend and window capture.  Quest dialogue choices are located from the blue
option rows and advanced by mouse clicks; no keybinds are used.
"""

from __future__ import annotations

import ctypes
import math
import re
import time
from typing import Any, ClassVar

import cv2
import numpy as np

from opencvbot import webwalk, win32
from opencvbot.chat import chat_region, detect_chat_panel_rect
from opencvbot.layout import (
    inventory_slot_center,
    inventory_tab_center,
    is_fixed_classic_snapshot,
    resolve_layout,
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
        self._last_hint_tab_at = 0.0
        self._last_notice_at = 0.0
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
        raw_condition = str(condition)
        if "|" in raw_condition:
            parts = [part.strip() for part in raw_condition.split("|") if part.strip()]
            verdicts = [self.check(part) for part in parts]
            if any(verdict is True for verdict in verdicts):
                return True
            if any(verdict is None for verdict in verdicts):
                return None
            return False
        text = raw_condition.strip().lower()
        snapshot = self._snapshot()
        player = self._player(snapshot)
        counts = self.inventory_items(snapshot)
        if (
            text.startswith(("item:", "not_item:", "no_item:"))
            and getattr(snapshot, "inventory", None) is None
        ):
            # Inventory feed temporarily unavailable (scene transition):
            # abstain instead of claiming the item is absent.
            return None
        if text.startswith("item:"):
            rest = str(condition).split(":", 1)[1].strip().lower()
            m = re.match(r"^(.+?)\s*>=\s*(\d+)$", rest)
            name, need = (
                (" ".join(m.group(1).split()), int(m.group(2)))
                if m
                else (" ".join(rest.split()), 1)
            )
            if not name:
                return None
            # Exact inventory item name: substring matching made "item:bread"
            # match "Bread dough" and skip baking until the range.
            return counts.get(name, 0) >= need
        if text.startswith(("not_item:", "no_item:")):
            name = " ".join(text.split(":", 1)[1].split())
            return counts.get(name, 0) <= 0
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
        if text.startswith("reach:"):
            if snapshot is None:
                return None
            reach = getattr(snapshot, "reach", None)
            if reach is None:
                return None
            parts = str(condition).split(":", 1)[1].split(",")
            try:
                rx, ry = int(float(parts[0])), int(float(parts[1]))
            except (ValueError, IndexError):
                return None
            verdict = reach.tile_reachable(rx, ry)
            return None if verdict is None else bool(verdict)
        if text.startswith(("widget_group:", "no_widget_group:")):
            try:
                wanted_group = int(text.split(":", 1)[1].strip())
            except ValueError:
                return None
            widgets = getattr(snapshot, "widgets", None)
            if widgets is None:
                return None
            present = any(
                int(getattr(widget, "group", 0) or 0) == wanted_group
                for widget in widgets
            )
            return (not present) if text.startswith("no_widget_group:") else present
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
        if text in {"dialogue", "not_dialogue", "no_dialogue"}:
            npc_open = self._npc_dialogue_open(snapshot)
            if npc_open is not None:
                return npc_open if text == "dialogue" else not npc_open
            frame = self._grab()
            if frame is None:
                return None
            modal, rows = self._dialogue_state(frame, snapshot)
            if text == "dialogue":
                return bool(modal is True or rows)
            if modal is False:
                return True
            if modal is True or rows:
                return False
            return None
        return None

    # ------------------------------------------------------------------ geometry
    def _point_occluded(self, snapshot: Any, point: tuple[int, int]) -> bool:
        """True when a screen point lies under HUD panels or off-canvas."""
        origin, _frame_origin, cw, ch = self._canvas_origin(snapshot)
        if cw <= 0 or ch <= 0:
            return False
        lx = int(point[0]) - int(origin[0])
        ly = int(point[1]) - int(origin[1])
        if lx < 0 or ly < 0 or lx >= cw or ly >= ch:
            return True
        layout_name = "fixed" if is_fixed_classic_snapshot(snapshot) else "resizable"
        for x1, y1, x2, y2 in resolve_layout(cw, ch, layout_name).exclusions(cw, ch):
            if x1 <= lx < x2 and y1 <= ly < y2:
                return True
        return False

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
        *,
        ignore_occlusion: bool = False,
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
            point = self._point_for(entity, snapshot)
            if point is None:
                continue
            if not ignore_occlusion and self._point_occluded(snapshot, point):
                continue
            dist = int(getattr(entity, "distance", 0) or 0)
            scored.append((name_rank, dist, entity))
            if len(scored) >= 48 and name_rank > 0:
                break
        if not scored:
            return None
        scored.sort(key=lambda item: (item[0], item[1]))
        return scored[0][2]

    def _lever_handle_point(
        self,
        snapshot: Any,
        entity: Any,
        *,
        frame: np.ndarray | None = None,
    ) -> tuple[float, float] | None:
        """Locate the red handle of a Draynor basement lever on screen.

        Target Lens' generic click point uses the object's RuneLite clickbox
        centre, which for the varbit wall levers sits ~20 px above the
        rendered handle; clicking there just walks onto the tile.  The red
        handle itself is a small high-contrast blob just below/right of the
        exported hit point, so detect its centroid in the canvas frame.
        """
        hit = getattr(entity, "hit", None)
        if hit is None:
            return None
        if frame is None:
            frame = self._grab()
        if frame is None:
            return None
        _origin, frame_origin, _cw, _ch = self._canvas_origin(snapshot)
        # Feed hit/tile coordinates are logical-canvas pixels while the
        # captured frame is the whole client window; the canvas sits at
        # frame_origin inside it (e.g. (4, 27) in resizable mode).
        hx = int(hit[0]) + int(frame_origin[0])
        hy = int(hit[1]) + int(frame_origin[1])
        height, width = frame.shape[:2]
        x0 = max(0, hx - 45)
        x1 = min(width, hx + 45)
        y0 = max(0, hy - 15)
        y1 = min(height, hy + 55)
        if x1 - x0 < 8 or y1 - y0 < 8:
            return None
        region = frame[y0:y1, x0:x1]
        hsv = cv2.cvtColor(region, cv2.COLOR_BGR2HSV)
        mask = (
            ((hsv[..., 0] < 10) | (hsv[..., 0] > 170))
            & (hsv[..., 1] > 120)
            & (hsv[..., 2] > 90)
        ).astype(np.uint8)
        count, _labels, stats, centroids = cv2.connectedComponentsWithStats(mask, 8)
        best: tuple[float, float, float] | None = None
        for idx in range(1, count):
            area = int(stats[idx, cv2.CC_STAT_AREA])
            if area < 4 or area > 250:
                continue
            px = float(centroids[idx][0]) + x0 - int(frame_origin[0])
            py = float(centroids[idx][1]) + y0 - int(frame_origin[1])
            dist = math.hypot(px - float(hit[0]), py - float(hit[1]))
            if best is None or dist < best[0]:
                best = (dist, px, py)
        if best is None:
            return None
        return best[1], best[2]

    def _post_mouse_raw(self, message: int, wparam: int, x: int, y: int) -> bool:
        post = getattr(self.mouse, "_post", None)
        if callable(post):
            try:
                return bool(post(message, wparam, x, y))
            except Exception:  # noqa: BLE001 - optional background mouse helper
                return False
        return False

    def _dismiss_menu(self, timeout: float = 0.25) -> None:
        """Close any open context menu without touching the real cursor."""
        deadline = time.monotonic() + max(0.05, timeout)
        hwnd = getattr(self.mouse, "canvas_hwnd", None)
        while time.monotonic() < deadline:
            snapshot = self._snapshot()
            menu = getattr(snapshot, "menu", None) if snapshot is not None else None
            if snapshot is not None and menu is None:
                return
            if hwnd:
                try:
                    user32 = ctypes.windll.user32
                    user32.PostMessageW(int(hwnd), 0x0100, 0x1B, 0)
                    user32.PostMessageW(int(hwnd), 0x0101, 0x1B, 0)
                except Exception:  # noqa: BLE001 - non-Windows / test doubles
                    return
            elif snapshot is not None and menu is not None:
                cx, cy = self._menu_click_point(
                    snapshot, menu, max(0, len(getattr(menu, "entries", ())) - 1)
                )
                self._click_fast(cx, cy)
            if not self.sleep(0.02):
                return

    def _lever_interaction(self, step: QuestStep) -> bool:
        """Pull a basement lever through its held-open context menu.

        The Draynor Manor basement levers are varbit scenery whose left-click
        default can resolve to Walk here; the real action is the top context
        menu row "Pull <Lever>".  Background context menus close on the next
        tick when the real OS cursor is outside them, so right-click, move the
        posted cursor onto the top row immediately (which keeps the menu
        open), wait for the Target Lens menu export to confirm the exact Pull
        entry, then click that row before it vanishes.
        """
        for _attempt in range(2):
            snapshot = self._snapshot()
            if snapshot is None or self._player(snapshot) is None:
                return False
            entity = self._find_entity(snapshot, "object", step.target, step.action)
            if entity is None:
                return False
            wx = int(getattr(entity, "world_x", 0) or 0)
            wy = int(getattr(entity, "world_y", 0) or 0)
            plane = int(getattr(entity, "plane", 0) or 0)
            # Stand on or adjacent to the lever tile (Chebyshev 1).  Lever
            # tiles can be unwalkable wall scenery, so requiring the exact
            # tile makes the walk stall; interact works from either tile.
            for _walk_try in range(2):
                snapshot = self._snapshot()
                player = self._player(snapshot)
                if snapshot is None or player is None:
                    return False
                if (
                    max(
                        abs(int(player.world_x) - wx),
                        abs(int(player.world_y) - wy),
                    )
                    <= 1
                ):
                    break
                self.walk_to(
                    float(wx),
                    float(wy),
                    plane,
                    tolerance=1.5,
                    timeout=min(20.0, max(8.0, float(step.timeout))),
                )
                if not self.sleep(0.55):
                    return False
            snapshot = self._snapshot()
            player = self._player(snapshot)
            if snapshot is None or player is None:
                return False
            if (
                max(
                    abs(int(player.world_x) - wx),
                    abs(int(player.world_y) - wy),
                )
                > 1
            ):
                self._walk_minimap(wx, wy, plane, 1.0, 6.0)
                if not self.sleep(0.5):
                    return False
                snapshot = self._snapshot()
                player = self._player(snapshot)
                if snapshot is None or player is None:
                    return False
                if (
                    max(
                        abs(int(player.world_x) - wx),
                        abs(int(player.world_y) - wy),
                    )
                    > 1
                ):
                    # Not in interaction range: do not send a Pull click (a
                    # retry of a toggle step must not toggle twice blindly).
                    self.log(
                        f"quest: not within reach of {step.target} "
                        f"({player.world_x},{player.world_y})"
                    )
                    return False
            entity = self._find_entity(snapshot, "object", step.target, step.action)
            if entity is None:
                return False
            origin, _frame_origin, _cw, _ch = self._canvas_origin(snapshot)
            frame = self._grab()
            red = self._lever_handle_point(snapshot, entity, frame=frame)
            candidates: list[tuple[float, float]] = []
            if red is not None:
                candidates.append(red)
            hit = getattr(entity, "hit", None)
            if hit is not None:
                hx, hy = float(hit[0]), float(hit[1])
                for dy in (0, 4, 8, 12, -4, 16, -8):
                    for dx in (0, 4, -4, 8, 12, -8, 16, 20, -12):
                        candidates.append((hx + dx, hy + dy))
            if not candidates:
                return False
            for cx, cy in candidates[:64]:
                self._dismiss_menu(0.2)
                x = round(origin[0] + cx)
                y = round(origin[1] + cy)
                posted = self._post_mouse_raw(0x0200, 0, x, y)
                if posted:
                    if not self.sleep(0.07):
                        return False
                    self._post_mouse_raw(0x0204, 0x0002, x, y)
                    self._post_mouse_raw(0x0205, 0, x, y)
                    if not self.sleep(0.03):
                        return False
                    # Hover the top menu row to keep the context menu alive.
                    self._post_mouse_raw(0x0200, 0, x, y + 26)
                else:
                    if not self.mouse.click(int(x), int(y), button="right"):
                        return False
                menu = None
                menu_snapshot = None
                deadline = time.monotonic() + 0.55
                while time.monotonic() < deadline:
                    snap = self._snapshot()
                    menu = getattr(snap, "menu", None) if snap is not None else None
                    if menu is not None:
                        menu_snapshot = snap
                        break
                    if not self.sleep(0.005):
                        return False
                if menu is None or menu_snapshot is None:
                    self._dismiss_menu(0.15)
                    continue
                entries = tuple(getattr(menu, "entries", ()) or ())
                wanted_target = " ".join(step.target.strip().lower().split())
                pull_index = None
                for idx, entry in enumerate(entries):
                    opt = str(getattr(entry, "option", "") or "").strip().lower()
                    tgt = " ".join(
                        str(getattr(entry, "target", "") or "").strip().lower().split()
                    )
                    if opt == "pull" and (not wanted_target or wanted_target in tgt):
                        pull_index = idx
                        break
                if pull_index is None:
                    self._dismiss_menu(0.2)
                    continue
                display_row = len(entries) - 1 - pull_index
                cx_click, cy_click = self._menu_click_point(
                    menu_snapshot, menu, display_row
                )
                if not self._click_fast(cx_click, cy_click):
                    return False
                if not self.sleep(1.0):
                    return True
                return True
        return False

    def _hover_menu_click(
        self, x: int, y: int, option: str, target_substr: str = ""
    ) -> bool:
        """Right-click at a point, keep the exported context menu open by
        moving the posted cursor onto the matching row, then click that row."""
        self._dismiss_menu(0.15)
        posted = self._post_mouse_raw(0x0200, 0, int(x), int(y))
        if posted:
            if not self.sleep(0.07):
                return False
            self._post_mouse_raw(0x0204, 0x0002, int(x), int(y))
            self._post_mouse_raw(0x0205, 0, int(x), int(y))
        elif not self.mouse.click(int(x), int(y), button="right"):
            return False
        wanted = option.strip().lower()
        wanted_target = " ".join(target_substr.lower().split())

        def locate(snapshot: Any, menu: Any) -> tuple[int, int] | None:
            entries = tuple(getattr(menu, "entries", ()) or ())
            entries_key = tuple(
                (
                    str(getattr(entry, "option", "") or "").strip().lower(),
                    " ".join(
                        str(getattr(entry, "target", "") or "").strip().lower().split()
                    ),
                )
                for entry in entries
            )
            found = None
            for idx, (opt, tgt) in enumerate(entries_key):
                if (opt == wanted or opt.startswith(wanted)) and (
                    not wanted_target or wanted_target in tgt
                ):
                    found = idx
                    break
            if found is None:
                return None
            display_row = len(entries) - 1 - found
            return self._menu_click_point(snapshot, menu, display_row)

        menu = None
        menu_snapshot = None
        deadline = time.monotonic() + 0.55
        while time.monotonic() < deadline:
            snap = self._snapshot()
            menu = getattr(snap, "menu", None) if snap is not None else None
            if menu is not None:
                menu_snapshot = snap
                break
            if not self.sleep(0.005):
                return False
        if menu is None or menu_snapshot is None:
            self._dismiss_menu(0.12)
            return False
        point = locate(menu_snapshot, menu)
        if point is None:
            self._dismiss_menu(0.15)
            return False
        if posted:
            # Hover the computed row itself.  The menu can flip/clamp near
            # canvas edges, so the row position comes from the exported menu
            # bounds rather than a fixed offset below the click point.
            self._post_mouse_raw(0x0200, 0, int(point[0]), int(point[1]))
            if not self.sleep(0.025):
                return False
        # Re-read the menu right before clicking (posted hover can dismiss it
        # between ticks); recompute the row from the freshest snapshot.
        fresh_menu = None
        fresh_snapshot = None
        fresh_deadline = time.monotonic() + 0.18
        while time.monotonic() < fresh_deadline:
            snap = self._snapshot()
            candidate = getattr(snap, "menu", None) if snap is not None else None
            if candidate is not None:
                fresh_menu = candidate
                fresh_snapshot = snap
                break
            if not self.sleep(0.005):
                return False
        if fresh_menu is None or fresh_snapshot is None:
            self._dismiss_menu(0.1)
            return False
        fresh_point = locate(fresh_snapshot, fresh_menu)
        if fresh_point is None:
            self._dismiss_menu(0.12)
            return False
        ok = self._click_fast(fresh_point[0], fresh_point[1])
        if not self.sleep(0.25):
            return bool(ok)
        return bool(ok)

    def _use_key_on_door(self, step: QuestStep) -> bool:
        """Select the key inventory item and use it on the specific door."""
        if step.world is None:
            return False
        wx, wy, plane = (
            int(step.world[0]),
            int(step.world[1]),
            int(step.world[2]),
        )
        key_name = step.item or "key"

        def find_door(snap: Any) -> Any | None:
            rows = []
            for obj in self.objects(snap):
                if "door" not in _entity_name(obj):
                    continue
                if int(getattr(obj, "plane", 0) or 0) != plane:
                    continue
                if (
                    math.hypot(
                        int(getattr(obj, "world_x", 0) or 0) - wx,
                        int(getattr(obj, "world_y", 0) or 0) - wy,
                    )
                    <= 3.0
                ):
                    rows.append(obj)
            rows.sort(
                key=lambda o: math.hypot(
                    int(getattr(o, "world_x", 0) or 0) - wx,
                    int(getattr(o, "world_y", 0) or 0) - wy,
                )
            )
            return rows[0] if rows else None

        def is_open(door: Any) -> bool:
            return any(a == "close" or a.startswith("close ") for a in _actions(door))

        snapshot = self._snapshot()
        player = self._player(snapshot)
        if snapshot is None or player is None:
            return False
        door = find_door(snapshot)
        if door is None:
            self.walk_to(
                float(wx),
                float(wy),
                plane,
                tolerance=1.8,
                timeout=min(12.0, max(6.0, float(step.timeout))),
            )
            if not self.sleep(0.4):
                return False
            snapshot = self._snapshot()
            if snapshot is None:
                return False
            door = find_door(snapshot)
            if door is None:
                self.log("quest: key door not found in feed")
                return False
        if is_open(door):
            return True
        if int(getattr(door, "distance", 0) or 0) > 2:
            self.walk_to(
                float(wx),
                float(wy),
                plane,
                tolerance=1.5,
                timeout=min(15.0, max(8.0, float(step.timeout))),
            )
            if not self.sleep(0.5):
                return False
            snapshot = self._snapshot()
            if snapshot is None:
                return False
            door = find_door(snapshot)
            if door is None:
                self.log("quest: key door not found after walking")
                return False
            if is_open(door):
                return True
        if not self._click_inventory(snapshot, key_name):
            return False
        if not self.sleep(0.3):
            return False
        snapshot = self._snapshot()
        if snapshot is None:
            return False
        door = find_door(snapshot)
        if door is None:
            return False
        point = self._point_for(door, snapshot)
        if point is None:
            # Deselect the item before bailing out.
            self._click_inventory(snapshot, key_name)
            return False
        if not self._click_left(point[0], point[1]):
            self._click_inventory(snapshot, key_name)
            return False
        if not self.sleep(1.0):
            return True
        return True

    def _surface_door_open(self, step: QuestStep) -> bool:
        """Open a specific surface door/gate by its world coordinates.

        Avoids the generic nearest-door/menu/sight logic walking into a
        different room (e.g. the aggressive skeleton room in Draynor Manor)
        when the requested door is out of view.
        """
        if step.world is None:
            return False
        wx, wy, plane = (int(step.world[0]), int(step.world[1]), int(step.world[2]))
        radius = max(float(step.tolerance), 2.5) + 1.0

        def matching(snap: Any) -> list[Any]:
            rows: list[Any] = []
            for obj in self.objects(snap):
                name = _entity_name(obj)
                if "door" not in name and "gate" not in name:
                    continue
                if int(getattr(obj, "plane", 0) or 0) != plane:
                    continue
                ox = int(getattr(obj, "world_x", 0) or 0)
                oy = int(getattr(obj, "world_y", 0) or 0)
                if math.hypot(ox - wx, oy - wy) <= radius:
                    rows.append(obj)
            rows.sort(
                key=lambda o: (
                    math.hypot(int(o.world_x) - wx, int(o.world_y) - wy),
                    int(getattr(o, "distance", 0) or 0),
                )
            )
            return rows

        def near_target(snap: Any) -> bool:
            pl = self._player(snap)
            if pl is None or int(pl.plane) != plane:
                return False
            return math.hypot(int(pl.world_x) - wx, int(pl.world_y) - wy) <= 3.0

        for _attempt in range(5):
            snapshot = self._snapshot()
            player = self._player(snapshot)
            if snapshot is None or player is None:
                return False
            rows = matching(snapshot)
            if not rows:
                if near_target(snapshot):
                    return True
                self.walk_to(
                    float(wx),
                    float(wy),
                    plane,
                    tolerance=1.8,
                    timeout=min(15.0, max(7.0, float(step.timeout))),
                )
                if not self.sleep(0.4):
                    return False
                snapshot = self._snapshot()
                if snapshot is None:
                    return False
                rows = matching(snapshot)
                if not rows:
                    return near_target(snapshot)
            door = rows[0]
            acts = _actions(door)
            if any(a == "close" or a.startswith("close ") for a in acts):
                return True  # already open
            point = self._point_for(door, snapshot)
            can_click = (
                point is not None
                and not self._point_occluded(snapshot, point)
                and bool(getattr(door, "reachable", True))
                and int(getattr(door, "distance", 0) or 0) <= 2
            )
            if not can_click:
                self.walk_to(
                    float(wx),
                    float(wy),
                    plane,
                    tolerance=1.8,
                    timeout=min(18.0, max(7.0, float(step.timeout))),
                )
                if not self.sleep(0.5):
                    return False
                snapshot = self._snapshot()
                player = self._player(snapshot)
                if snapshot is None or player is None:
                    return False
                rows = matching(snapshot)
                if not rows:
                    return near_target(snapshot)
                door = rows[0]
                acts = _actions(door)
                if any(a == "close" or a.startswith("close ") for a in acts):
                    return True
                point = self._point_for(door, snapshot)
                if point is None:
                    continue
            if point is not None and self._hover_menu_click(
                point[0], point[1], "open", "door"
            ):
                if not self.sleep(0.9):
                    return True
                fresh = self._snapshot()
                if fresh is None or self._player(fresh) is None:
                    return True
                rows2 = matching(fresh)
                if not rows2:
                    return near_target(fresh)
                acts2 = _actions(rows2[0])
                if any(a == "close" or a.startswith("close ") for a in acts2):
                    return True
            else:
                self.walk_to(
                    float(wx),
                    float(wy),
                    plane,
                    tolerance=1.8,
                    timeout=min(15.0, max(7.0, float(step.timeout))),
                )
                if not self.sleep(0.4):
                    return False
        return False

    def _basement_door_open(self, step: QuestStep) -> bool:
        """Open a specific Draynor Manor basement door via its right-click
        Open row.  Returns True only after the door leaves the feed (opened);
        locked doors with no Open row leave the step retryable."""
        if step.world is None:
            return False
        wx, wy, plane = (
            int(step.world[0]),
            int(step.world[1]),
            int(step.world[2]),
        )

        def find_door(snap: Any) -> Any | None:
            exact: list[Any] = []
            near: list[Any] = []
            for obj in self.objects(snap):
                if "door" not in _entity_name(obj):
                    continue
                if int(getattr(obj, "plane", 0) or 0) != plane:
                    continue
                ox = int(getattr(obj, "world_x", 0) or 0)
                oy = int(getattr(obj, "world_y", 0) or 0)
                if (ox, oy) == (wx, wy):
                    exact.append(obj)
                elif abs(ox - wx) <= 1 and abs(oy - wy) <= 1:
                    near.append(obj)
            if exact:
                return exact[0]
            near.sort(
                key=lambda o: math.hypot(int(o.world_x) - wx, int(o.world_y) - wy)
            )
            return near[0] if near else None

        for _attempt in range(3):
            snapshot = self._snapshot()
            if snapshot is None or self._player(snapshot) is None:
                return False
            entity = find_door(snapshot)
            if entity is None:
                return True
            if int(getattr(entity, "distance", 0) or 0) > 2:
                self.walk_to(
                    float(wx),
                    float(wy),
                    plane,
                    tolerance=1.5,
                    timeout=min(15.0, max(7.0, float(step.timeout))),
                )
                if not self.sleep(0.4):
                    return False
                snapshot = self._snapshot()
                if snapshot is None or self._player(snapshot) is None:
                    return False
                entity = find_door(snapshot)
                if entity is None:
                    return True
            if int(getattr(entity, "distance", 0) or 0) > 3:
                continue
            origin, _frame_origin, _cw, _ch = self._canvas_origin(snapshot)
            points: list[tuple[float, float]] = []
            for key in ("hit", "tile"):
                point = getattr(entity, key, None)
                if point is None:
                    continue
                hx, hy = float(point[0]), float(point[1])
                for dx, dy in (
                    (0, 0),
                    (0, 6),
                    (0, -6),
                    (6, 0),
                    (-6, 0),
                    (0, 10),
                    (0, -10),
                ):
                    cand_x, cand_y = hx + dx, hy + dy
                    screen = (
                        round(origin[0] + cand_x),
                        round(origin[1] + cand_y),
                    )
                    if not self._point_occluded(snapshot, screen):
                        points.append((cand_x, cand_y))
            # Keep the exact hit first, then a few nearby offsets.
            ordered: list[tuple[float, float]] = []
            seen: set[tuple[int, int]] = set()
            for point in points:
                key = (round(point[0]), round(point[1]))
                if key in seen:
                    continue
                seen.add(key)
                ordered.append(point)
            for cx, cy in ordered[:10]:
                screen_x = round(origin[0] + cx)
                screen_y = round(origin[1] + cy)
                if self._hover_menu_click(screen_x, screen_y, "open", "door"):
                    # The click itself is the acknowledgement: clicking an
                    # unlocked OSRS door often walks the character through it
                    # and auto-closes it behind them, so the door object is
                    # still exported.  The step's reach: verify checks the far
                    # side and retries the click if it did not really open.
                    return True
        self.log(f"quest: basement door ({wx},{wy}) no Open menu row")
        return False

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
        if (
            ensure_tab
            and getattr(snapshot, "inventory_bounds", None) is None
            and time.monotonic() - self._last_inventory_tab_at > 8.0
        ):
            tab_point = self._tab_point(snapshot, "inventory")
            if tab_point is None:
                try:
                    tab_point = inventory_tab_center(cw, ch, layout=layout)
                except ValueError:
                    tab_point = None
            if tab_point is not None:
                self._click_left(origin[0] + tab_point[0], origin[1] + tab_point[1])
                self._last_inventory_tab_at = time.monotonic()
                if not self.sleep(0.25):
                    return False
                fresh = self._snapshot()
                if fresh is not None and self._player(fresh) is not None:
                    snapshot = fresh
                    origin, _frame_origin, cw, ch = self._canvas_origin(snapshot)
        slot_point = self._inventory_slot_point(snapshot, int(slot))
        if slot_point is None:
            return False
        sx = origin[0] + int(slot_point[0]) + self.rng.randint(-2, 2)
        sy = origin[1] + int(slot_point[1]) + self.rng.randint(-2, 2)
        return self._click_left(sx, sy)

    def _inventory_slot_point(self, snapshot: Any, slot: int) -> tuple[int, int] | None:
        """Canvas-local centre of one backpack slot (widget bounds/fallback)."""
        if not 0 <= slot < 28:
            return None
        bounds = getattr(snapshot, "inventory_bounds", None)
        if isinstance(bounds, (list, tuple)) and len(bounds) >= 4:
            x, y, width, height = (int(v) for v in bounds[:4])
            if width > 0 and height > 0:
                col, row = slot % 4, slot // 4
                return (
                    round(x + (col + 0.5) * width / 4.0),
                    round(y + (row + 0.5) * height / 7.0),
                )
        _origin, _frame_origin, cw, ch = self._canvas_origin(snapshot)
        layout = self._layout(snapshot)
        try:
            if layout == "fixed":
                return inventory_slot_center(cw, ch, slot, layout="fixed")
        except ValueError:
            return None
        # Resizable at reduced window sizes anchors the backpack grid to the
        # bottom-right panel (centred 42/36 px cells); the old (width-177,
        # height-271) offset is ~14 px left and ~45 px low at 765x651.
        col, row = slot % 4, slot // 4
        return int(cw - 163 + 42 * col), int(ch - 316 + 36 * row)

    # ------------------------------------------------------------------ walking
    def _door_waypoint(
        self, snapshot: Any, goal_x: int, goal_y: int
    ) -> tuple[int, int, Any] | None:
        """Find a closed door leading toward an unreachable goal and a
        reachable tile beside it (on the player's side of the reach grid)."""
        player = self._player(snapshot)
        reach = getattr(snapshot, "reach", None)
        if player is None or reach is None:
            return None
        px, py = int(player.world_x), int(player.world_y)
        best: tuple[float, int, int, Any] | None = None
        for obj in self.objects(snapshot):
            name = _entity_name(obj)
            if "door" not in name and "gate" not in name:
                continue
            if not getattr(obj, "reachable", True):
                continue
            if int(getattr(obj, "plane", 0) or 0) != int(player.plane):
                continue
            if not any(a == "open" or a.startswith("open ") for a in _actions(obj)):
                continue
            dx = int(getattr(obj, "world_x", 0) or 0)
            dy = int(getattr(obj, "world_y", 0) or 0)
            # The locked tube-room door opens onto the lethal skeleton room;
            # only the designated key/open steps may click it.
            if (dx, dy) == (3107, 3367) or dy > 9000:
                continue
            if math.hypot(dx - px, dy - py) > 45.0:
                continue
            to_goal = math.hypot(dx - goal_x, dy - goal_y)
            if to_goal > 45.0:
                continue
            approach: tuple[int, int] | None = None
            approach_dist = 1e9
            for ox in (-1, 0, 1):
                for oy in (-1, 0, 1):
                    if ox == 0 and oy == 0:
                        continue
                    ax, ay = dx + ox, dy + oy
                    if reach.tile_reachable(ax, ay) is not True:
                        continue
                    dist = math.hypot(ax - px, ay - py)
                    if dist < approach_dist:
                        approach_dist = dist
                        approach = (ax, ay)
            if approach is None:
                continue
            if best is None or to_goal < best[0]:
                best = (to_goal, approach[0], approach[1], obj)
        if best is None:
            return None
        return best[1], best[2], best[3]

    def _local_walk_waypoint(
        self,
        snapshot: Any,
        goal_x: int,
        goal_y: int,
        tolerance: float,
    ) -> tuple[int, int] | None:
        """BFS over the plugin's reachable-tile grid and return a short
        clear-line waypoint toward a reachable goal (handles basement
        pillars/obstacles that direct minimap clicks bump into)."""
        player = self._player(snapshot)
        reach = getattr(snapshot, "reach", None)
        if player is None or reach is None:
            return None
        try:
            rx0 = int(getattr(reach, "x", 0) or 0)
            ry0 = int(getattr(reach, "y", 0) or 0)
            rw = int(getattr(reach, "width", 0) or 0)
            rh = int(getattr(reach, "height", 0) or 0)
        except (TypeError, ValueError):
            return None
        if rw <= 0 or rh <= 0 or rw * rh > 40000:
            return None
        sx, sy = int(player.world_x), int(player.world_y)

        def ok(x: int, y: int) -> bool:
            if x < rx0 or y < ry0 or x >= rx0 + rw or y >= ry0 + rh:
                return False
            return bool(reach.tile_reachable(x, y))

        if not ok(sx, sy):
            return None
        tol = max(0.5, float(tolerance))
        start = (sx, sy)
        queue: list[tuple[int, int]] = [start]
        parent: dict[tuple[int, int], tuple[int, int] | None] = {start: None}
        goal_found: tuple[int, int] | None = None
        qi = 0
        steps = (
            (0, 1),
            (0, -1),
            (1, 0),
            (-1, 0),
            (1, 1),
            (1, -1),
            (-1, 1),
            (-1, -1),
        )
        while qi < len(queue) and len(parent) < 4000:
            x, y = queue[qi]
            qi += 1
            if math.hypot(x - goal_x, y - goal_y) <= tol:
                goal_found = (x, y)
                break
            for dx, dy in steps:
                nx, ny = x + dx, y + dy
                if (nx, ny) in parent or not ok(nx, ny):
                    continue
                if dx and dy and not (ok(x + dx, y) and ok(x, y + dy)):
                    continue
                parent[(nx, ny)] = (x, y)
                queue.append((nx, ny))
        if goal_found is None:
            return None
        path: list[tuple[int, int]] = []
        cur: tuple[int, int] | None = goal_found
        while cur is not None and cur != start:
            path.append(cur)
            cur = parent.get(cur)
        path.reverse()
        if not path:
            return None

        def clear_line(tx: int, ty: int) -> bool:
            count = max(abs(tx - sx), abs(ty - sy)) * 4
            if count <= 0:
                return True
            for idx in range(1, count + 1):
                tt = idx / count
                px = round(sx + (tx - sx) * tt)
                py = round(sy + (ty - sy) * tt)
                if not ok(px, py):
                    return False
            return True

        best = path[0]
        for cand in path[: min(len(path), 10)]:
            if clear_line(*cand):
                best = cand
            else:
                break
        return best

    def _walk_minimap(
        self,
        goal_x: int,
        goal_y: int,
        goal_plane: int,
        tolerance: float,
        timeout: float,
    ) -> bool:
        deadline = time.monotonic() + max(0.5, timeout)
        basement = int(goal_y) > 9000
        stuck_timeout = 2.5
        door_try_gap = 2.5
        door_deadline_span = 4.0
        click_gap = 0.85
        loop_sleep = 0.18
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
                now - last_moved > stuck_timeout
                and now - last_door_try > door_try_gap
                and not self.ctx.stopping()
            ):
                if basement:
                    # Basement doors need the right-click Open interaction
                    # from the designated door steps; a left-click / arbitrary
                    # nearby-door detour here wanders into locked rooms.
                    return False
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
                    door_deadline = time.monotonic() + door_deadline_span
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
                        if near_door or self._door_opened_at(probe, door_xy):
                            if not self.sleep(0.35):
                                return False
                            break
                        if (
                            probe_pos == start_pos
                            and time.monotonic() - now > door_deadline_span - 1.2
                        ):
                            break
                    next_click = 0.0
                    last_moved = time.monotonic()
                    continue
            target_x, target_y = int(goal_x), int(goal_y)
            door_to_click: Any = None
            reach = getattr(snapshot, "reach", None)
            blocked = bool(
                reach is not None and reach.tile_reachable(goal_x, goal_y) is False
            )
            if blocked and reach is not None:
                # The goal tile itself is often an obstacle (ladder, anvil,
                # NPC tile); if a reachable tile lies within the arrival
                # tolerance, walk to that instead of treating the goal as a
                # closed-off room needing a door.
                radius = max(2, math.ceil(float(tolerance)))
                best_tile: tuple[float, int, int] | None = None
                for dx in range(-radius, radius + 1):
                    for dy in range(-radius, radius + 1):
                        if dx == 0 and dy == 0:
                            continue
                        step_dist = math.hypot(dx, dy)
                        if step_dist > float(tolerance) + 0.01:
                            continue
                        tx, ty = int(goal_x) + dx, int(goal_y) + dy
                        if reach.tile_reachable(tx, ty) is not True:
                            continue
                        if best_tile is None or step_dist < best_tile[0]:
                            best_tile = (step_dist, tx, ty)
                if best_tile is not None:
                    blocked = False
                    target_x, target_y = best_tile[1], best_tile[2]
            if blocked and basement:
                return False
            if not blocked:
                waypoint = self._local_walk_waypoint(
                    snapshot, int(target_x), int(target_y), tolerance
                )
                if waypoint is not None:
                    target_x, target_y = waypoint
            if blocked:
                via = self._door_waypoint(snapshot, int(goal_x), int(goal_y))
                if via is not None:
                    ax, ay, door = via
                    adist = math.hypot(
                        int(player.world_x) - ax, int(player.world_y) - ay
                    )
                    if adist <= 2.0:
                        door_to_click = door
                        target_x, target_y = ax, ay
                    else:
                        target_x, target_y = ax, ay
            if door_to_click is not None:
                if now >= next_click:
                    point = self._point_for(door_to_click, snapshot)
                    if point is not None:
                        self._click_left(point[0], point[1])
                        next_click = time.monotonic() + 1.4
                        last_moved = time.monotonic()
            elif now >= next_click:
                yaw = getattr(snapshot, "camera_yaw", None)
                if yaw is None:
                    return False
                origin, _frame_origin, cw, ch = self._canvas_origin(snapshot)
                layout = self._layout(snapshot)
                try:
                    cx, cy = webwalk.minimap_click_point(
                        (int(player.world_x), int(player.world_y)),
                        (int(target_x), int(target_y)),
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
                next_click = time.monotonic() + click_gap
            if not self.sleep(loop_sleep):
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

    def _door_opened_at(self, snapshot: Any, xy: tuple[int, int]) -> bool:
        """True when the specific door at ``xy`` is no longer openable."""
        target_x, target_y = int(xy[0]), int(xy[1])
        for obj in self.objects(snapshot):
            name = _entity_name(obj)
            if "door" not in name and "gate" not in name:
                continue
            ox = int(getattr(obj, "world_x", 0) or 0)
            oy = int(getattr(obj, "world_y", 0) or 0)
            if abs(ox - target_x) <= 1 and abs(oy - target_y) <= 1:
                acts = _actions(obj)
                if any(a == "open" or a.startswith("open ") for a in acts):
                    return False
        return True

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
            ox = int(getattr(obj, "world_x", 0) or 0)
            oy = int(getattr(obj, "world_y", 0) or 0)
            if (ox, oy) == (3107, 3367) or oy > 9000:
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
        # Long overworld walks use the WaspLib web graph; local/interior
        # walks (Tutorial Island, houses) use direct minimap clicks with the
        # walker's own nearby-door/gate stuck handler - the web graph routes
        # Tutorial Island through a gate node and its cached object scan can
        # report the briefly-open gate as still closed.
        if current_plane == 0 and distance > 45.0:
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

    def _dialogue_options_open(self, snapshot: Any) -> bool | None:
        """True when clickable NPC dialogue choice rows (group 219) are up."""
        widgets = getattr(snapshot, "widgets", None)
        if widgets is None:
            return None
        return any(
            int(getattr(widget, "group", 0) or 0) == 219
            and int(getattr(widget, "index", 0) or 0) > 0
            and str(getattr(widget, "text", "") or "").strip()
            for widget in widgets
        )

    def _npc_dialogue_open(self, snapshot: Any) -> bool | None:
        """True when an NPC/player dialogue or option menu is open.

        Group 193 sprite/continue mesboxes ("You manage to mine some copper.")
        are click-to-continue chatbox messages, not NPC dialogue: TALK steps
        must not pre-complete just because a skilling message is on screen.
        Returns None when the feed has no widget export (pixel fallback).
        """
        widgets = getattr(snapshot, "widgets", None)
        if widgets is None:
            return None
        for widget in widgets:
            text = str(getattr(widget, "text", "") or "").strip()
            if not text:
                continue
            group = int(getattr(widget, "group", 0) or 0)
            if group in (231, 217, 219):
                return True
        return False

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
                # Index 0 is the dialogue prompt header ("Do you want to
                # go to the mainland?"); clickable options start at index 1.
                if index <= 0:
                    continue
                options.append((box[1], index, text, box))
            # Only real dialogue groups count; group 229 is the system/tutorial
            # chatbox message box ("I can't reach that!", "You need to talk
            # to ...") and must not look like an active NPC dialogue.
            if group in (11, 231, 217, 219, 193):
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
                # Widget exports lag a click by a tick; probe a few fresh
                # snapshots so a brief empty widget list between dialogue pages
                # is not mistaken for the conversation ending.
                still_open = False
                for _ in range(3):
                    if not self.sleep(0.15):
                        return False
                    probe = self._snapshot()
                    if probe is None:
                        continue
                    probe_mod, _probe_rows = self._widget_dialogue(probe)
                    if probe_mod is True:
                        still_open = True
                        break
                if still_open:
                    continue
                break
            options_open = self._dialogue_options_open(snapshot)
            if rows and options_open is False:
                # Plain "Click here to continue" prompt/page: advance it
                # without consuming a scripted dialogue-option choice.
                fx, fy = rows[0]
                sx, sy = self._frame_to_screen((fx, fy), snapshot)
                self._click_left(sx, sy)
                clicks += 1
                if not self.sleep(self.rng.uniform(0.35, 0.55)):
                    return False
                continue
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
    def _click_widget_row(self, snapshot: Any, group: int, wanted: str) -> bool:
        """Click a matching text row in an exported interface widget group."""
        if snapshot is None:
            return False
        origin, _frame_origin, _cw, _ch = self._canvas_origin(snapshot)
        wanted_text = " ".join(wanted.strip().lower().split())
        for widget in getattr(snapshot, "widgets", None) or ():
            if int(getattr(widget, "group", 0) or 0) != int(group):
                continue
            text = " ".join(str(getattr(widget, "text", "") or "").split())
            if text.lower() != wanted_text:
                continue
            bounds = getattr(widget, "bounds", None)
            if not isinstance(bounds, (list, tuple)) or len(bounds) < 4:
                continue
            x, y, width, height = (int(v) for v in bounds[:4])
            if width <= 0 or height <= 0:
                continue
            return self._click_left(
                origin[0] + x + width // 2, origin[1] + y + height // 2
            )
        return False

    def _click_inventory_then_entity(
        self, item: str, kind: str, target: str, action: str = ""
    ) -> bool:
        snapshot = self._snapshot()
        if snapshot is None or self._player(snapshot) is None:
            return False
        is_anvil = "anvil" in target.strip().lower()
        # A smithing recipe menu may already be open from a previous
        # interaction: click the tutorial dagger recipe directly.
        if is_anvil and self._click_widget_row(snapshot, 312, "dagger"):
            return self.sleep(0.45)
        if not self._click_inventory(snapshot, item):
            return False
        if not self.sleep(self.rng.uniform(0.18, 0.32)):
            return False
        clicked = self.click_entity(kind, target, action)
        if clicked and is_anvil:
            deadline = time.monotonic() + 2.5
            while time.monotonic() < deadline and not self.ctx.stopping():
                fresh = self._snapshot()
                if self._click_widget_row(fresh, 312, "dagger"):
                    return self.sleep(0.45)
                if not self.sleep(0.2):
                    return False
        return clicked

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
        if bool(getattr(snapshot, "menu_supported", False)) and self._hover_menu_click(
            sx, sy, "take", wanted
        ):
            return True
        return self._click_left(sx, sy)

    def _tube_door_step(self) -> QuestStep:
        return QuestStep(
            id="tube_door",
            kind=StepKind.INTERACT_OBJECT,
            target="Door",
            action="Open",
            world=(3107, 3367, 0),
            tolerance=2.0,
            timeout=8.0,
        )

    def _leave_tube_room(self) -> bool:
        """Get back west out of the skeleton room after grabbing the tube."""
        for _ in range(3):
            snapshot = self._snapshot()
            player = self._player(snapshot)
            if snapshot is None or player is None:
                return False
            if int(player.world_x) <= 3105:
                return True
            door = None
            for obj in self.objects(snapshot):
                if "door" not in _entity_name(obj):
                    continue
                if (int(obj.world_x), int(obj.world_y), int(obj.plane)) == (
                    3107,
                    3367,
                    0,
                ):
                    door = obj
                    break
            if door is not None:
                self._surface_door_open(self._tube_door_step())
                if not self.sleep(0.15):
                    return False
            self.walk_to(3104, 3367, 0, tolerance=1.6, timeout=4.0)
            snapshot = self._snapshot()
            player = self._player(snapshot)
            if player is not None and int(player.world_x) <= 3105:
                return True
        return False

    def _grab_rubber_tube(self) -> bool:
        """Fast tube grab: left-click the ground item directly (no context
        menu while inside the skeleton room), confirm the inventory, and
        immediately walk back out west."""
        snapshot = self._snapshot()
        player = self._player(snapshot)
        if snapshot is None or player is None:
            return False
        if any("rubber tube" in name for name in self.inventory_items(snapshot)):
            return True
        if int(player.world_x) <= 3107:
            door = None
            for obj in self.objects(snapshot):
                if "door" not in _entity_name(obj):
                    continue
                if (int(obj.world_x), int(obj.world_y), int(obj.plane)) == (
                    3107,
                    3367,
                    0,
                ):
                    door = obj
                    break
            if door is not None and any(
                a == "open" or a.startswith("open ") for a in _actions(door)
            ):
                self._surface_door_open(self._tube_door_step())
                if not self.sleep(0.15):
                    return False
        deadline = time.monotonic() + 8.0
        last_click = 0.0
        while time.monotonic() < deadline and not self.ctx.stopping():
            snapshot = self._snapshot()
            player = self._player(snapshot)
            if snapshot is None or player is None:
                if not self.sleep(0.1):
                    return False
                continue
            if any("rubber tube" in name for name in self.inventory_items(snapshot)):
                self._leave_tube_room()
                return True
            now = time.monotonic()
            if now - last_click >= 0.9:
                candidates = []
                for item in getattr(snapshot, "items", ()) or ():
                    if "rubber tube" not in _entity_name(item):
                        continue
                    if int(getattr(item, "plane", 0) or 0) != 0:
                        continue
                    ix = int(getattr(item, "world_x", 0) or 0)
                    iy = int(getattr(item, "world_y", 0) or 0)
                    if abs(ix - 3111) > 3 or abs(iy - 3367) > 3:
                        continue
                    point = self._point_for(item, snapshot)
                    if point is None or self._point_occluded(snapshot, point):
                        continue
                    candidates.append(
                        (math.hypot(ix - player.world_x, iy - player.world_y), point)
                    )
                if candidates:
                    candidates.sort(key=lambda row: row[0])
                    point = candidates[0][1]
                    bone_danger = False
                    for npc in self.npcs(snapshot):
                        if "skeleton" not in _entity_name(npc):
                            continue
                        nx = int(getattr(npc, "world_x", 0) or 0)
                        ny = int(getattr(npc, "world_y", 0) or 0)
                        if math.hypot(nx - 3111, ny - 3367) <= 2.0:
                            bone_danger = True
                            break
                    if bone_danger and bool(getattr(snapshot, "menu_supported", False)):
                        self._hover_menu_click(
                            point[0], point[1], "take", "rubber tube"
                        )
                    else:
                        self._click_fast(point[0], point[1])
                    last_click = now
            if not self.sleep(0.1):
                return False
        snapshot = self._snapshot()
        if snapshot is not None and any(
            "rubber tube" in name for name in self.inventory_items(snapshot)
        ):
            self._leave_tube_room()
            return True
        self.log("quest: rubber tube not picked up before timeout")
        self._leave_tube_room()
        return False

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
            step_px = 35
        return origin[0] + int(ix + (tab_index - 3) * step_px), origin[1] + int(iy)

    #: (column, row) in the two-row 7-column side-panel tab grid.
    _TAB_LAYOUT_POS: ClassVar[dict[str, tuple[int, int]]] = {
        "combat": (0, 0),
        "skills": (1, 0),
        "quests": (2, 0),
        "inventory": (3, 0),
        "equipment": (4, 0),
        "prayer": (5, 0),
        "magic": (6, 0),
        "account": (2, 1),
        "settings": (4, 1),
    }

    def _tab_point(self, snapshot: Any, key: str) -> tuple[int, int] | None:
        """Canvas-local centre of a side-panel tab (feed tabs or fallback)."""
        tabs = getattr(snapshot, "tabs", None)
        if isinstance(tabs, dict):
            bounds = tabs.get(key)
            if isinstance(bounds, (list, tuple)) and len(bounds) >= 4:
                x, y, width, height = (int(v) for v in bounds[:4])
                if width > 0 and height > 0:
                    return x + width // 2, y + height // 2
        pos = self._TAB_LAYOUT_POS.get(key)
        if pos is None:
            return None
        col, row = pos
        _origin, _frame_origin, cw, ch = self._canvas_origin(snapshot)
        layout = self._layout(snapshot)
        if layout == "fixed":
            ix, iy = inventory_tab_center(cw, ch, layout="fixed")
            return int(ix + (col - 3) * 33), int(iy + row * 36)
        # Resizable RuneLite anchors the two-row, seven-column stone tab grid
        # to the bottom-right corner: on 765x651 the centres are x = width -
        # 221 + 34*col, y = height - 64 + 36*row (inventory at 646,587;
        # settings spanner at 680,623 - verified live).
        return (
            int(cw - 221 + 34 * col),
            int(ch - 64 + 36 * row),
        )

    def _tutorial_hint_tab(self, snapshot: Any) -> str:
        """Return a tab key requested by the Tutorial Island hint (group 614)."""
        widgets = getattr(snapshot, "widgets", None)
        if widgets is None:
            return ""
        hint = " ".join(
            " ".join(str(getattr(w, "text", "") or "").split())
            for w in widgets
            if int(getattr(w, "group", 0) or 0) in (614, 263)
        ).lower()
        if not hint:
            return ""
        # Only react to instructions that ask to OPEN a menu; hints like
        # "Click the shrimp in your inventory" must not toggle the panel.
        if "open your skills" in hint or "open the skills" in hint:
            return "skills"
        if (
            "open your inventory" in hint
            or "open your backpack" in hint
            or "flashing backpack icon" in hint
        ):
            return "inventory"
        if (
            "open your combat" in hint
            or "open the combat" in hint
            or "crossed swords" in hint
        ):
            return "combat"
        if "open your prayer" in hint or "open the prayer" in hint:
            return "prayer"
        if (
            "open your magic" in hint
            or "open up the magic" in hint
            or "magic interface" in hint
            or "open your spellbook" in hint
            or "open the spellbook" in hint
        ):
            return "magic"
        if (
            "open your quest" in hint
            or "open the quest" in hint
            or "quest journal" in hint
            or "flashing icon to the left of your inventory" in hint
        ):
            return "quests"
        if (
            "open your equipment" in hint
            or "open your worn" in hint
            or "flashing icon of a man" in hint
            or "icon of a man" in hint
        ):
            return "equipment"
        if (
            "account management" in hint
            and "flashing icon" in hint
            and "click on the flashing icon" in hint
        ):
            return "account"
        if "spanner" in hint and ("click" in hint or "flashing" in hint):
            return "settings"
        return ""

    def _maybe_dismiss_chat_notice(self) -> bool:
        """Dismiss a system/tutorial chatbox message (widget group 229)."""
        now = time.monotonic()
        if now - self._last_notice_at < 0.9:
            return False
        snapshot = self._snapshot()
        if snapshot is None or self._player(snapshot) is None:
            return False
        widgets = getattr(snapshot, "widgets", None)
        if not widgets:
            return False
        _origin, frame_origin, _cw, _ch = self._canvas_origin(snapshot)
        target: tuple[int, int] | None = None
        for widget in widgets:
            # Group 229 = tutorial/system chatbox notice; group 162 child
            # "Click here to continue" = normal chatbox message page
            # ("Nothing interesting happens.", "I can't reach that!", ...);
            # group 193 = sprite/scrolling chatbox page ("You manage to mine
            # some copper.", ...).
            if int(getattr(widget, "group", 0) or 0) not in (11, 162, 193, 229):
                continue
            text = " ".join(str(getattr(widget, "text", "") or "").lower().split())
            bounds = getattr(widget, "bounds", None)
            if "click here to continue" not in text or not isinstance(
                bounds, (list, tuple)
            ):
                continue
            if len(bounds) < 4:
                continue
            x, y, width, height = (int(v) for v in bounds[:4])
            if width <= 0 or height <= 0:
                continue
            target = (
                x + width // 2 + int(frame_origin[0]),
                y + height // 2 + int(frame_origin[1]),
            )
            break
        if target is None:
            return False
        self._last_notice_at = now
        sx, sy = self._frame_to_screen(target, snapshot)
        if self._click_left(sx, sy):
            self.log("quest: dismissed tutorial chat notice")
            return self.sleep(0.35)
        return False

    def _maybe_tutorial_hint_tab(self) -> bool:
        now = time.monotonic()
        if now - self._last_hint_tab_at < 1.2:
            return False
        snapshot = self._snapshot()
        if snapshot is None or self._player(snapshot) is None:
            return False
        key = self._tutorial_hint_tab(snapshot)
        if not key:
            return False
        point = self._tab_point(snapshot, key)
        if point is None:
            return False
        origin, _frame_origin, _cw, _ch = self._canvas_origin(snapshot)
        self._last_hint_tab_at = now
        if self._click_left(origin[0] + point[0], origin[1] + point[1]):
            if key == "inventory":
                self._last_inventory_tab_at = now
            self.log(f"quest: tutorial hint - clicked {key} tab")
            return self.sleep(0.8)
        return False

    def _custom(self, step: QuestStep, name: str) -> bool:
        key = " ".join(name.strip().lower().split())
        if key == "tutorial_hint_click":
            # The execute() preamble already follows the flashing tutorial
            # hint tab; treat this as an acknowledgement step.
            return True
        if key == "tube_grab":
            return self._grab_rubber_tube()
        if key.startswith("webwalk:"):
            try:
                parts = key.split(":", 1)[1].split(",")
                gx, gy = int(parts[0]), int(parts[1])
                gp = int(parts[2]) if len(parts) > 2 else 0
            except (ValueError, IndexError):
                return False
            snapshot = self._snapshot()
            player = self._player(snapshot)
            if snapshot is None or player is None:
                return False
            if int(player.plane) != gp:
                return False
            if math.hypot(
                int(player.world_x) - gx,
                int(player.world_y) - gy,
            ) <= float(step.tolerance):
                return True
            try:
                ok = webwalk.walk_to(
                    (float(gx), float(gy)),
                    mouse=self.mouse,
                    get_rect=self._logical_rect,
                    read_feed=self.feed.read,
                    stop=self.ctx.stopping,
                    sleep=self.sleep,
                    log=self.log,
                    focus_ok=lambda: True,
                    layout=self._layout(snapshot),
                    timeout=min(float(step.timeout or 60.0), 150.0),
                    tolerance=float(step.tolerance),
                    open_doors=True,
                    rng=self.rng,
                )
            except Exception as exc:  # noqa: BLE001 - optional webwalk failure
                self.log(f"quest: webwalk failed ({exc})")
                return False
            if ok:
                return True
            # webwalk may stop within the tolerance just short of returning
            # True (e.g. after a late route correction); accept that arrival.
            end_snapshot = self._snapshot()
            end_player = self._player(end_snapshot)
            return (
                end_player is not None
                and int(end_player.plane) == gp
                and math.hypot(
                    int(end_player.world_x) - gx,
                    int(end_player.world_y) - gy,
                )
                <= max(3.0, float(step.tolerance))
            )
        if key == "tutorial_ranged_rat":
            # Tutorial Island ranged step: shoot a giant rat from outside the
            # pen.  The plugin's walking-reachability grid marks caged rats
            # unreachable, so this scripted step clicks a visible rat directly.
            progress_check = (
                "widget_text:when you're ready|"
                "widget_text:click on the indicated ladder"
            )
            deadline = time.monotonic() + max(10.0, float(step.timeout or 25.0))
            last_click = 0.0
            while time.monotonic() < deadline and not self.ctx.stopping():
                snapshot = self._snapshot()
                player = self._player(snapshot)
                if snapshot is not None and player is not None:
                    if self.check(progress_check) is True:
                        return True
                    targeting = getattr(player, "targeting", None)
                    try:
                        fighting = targeting is not None and int(targeting) >= 0
                    except (TypeError, ValueError):
                        fighting = False
                    now = time.monotonic()
                    if not fighting and now - last_click >= 0.7:
                        candidates: list[tuple[int, int, int, int]] = []
                        for npc in self.npcs(snapshot):
                            name = _entity_name(npc)
                            if "rat" not in name:
                                continue
                            if not any(
                                a == "attack" or a.startswith("attack ")
                                for a in _actions(npc)
                            ):
                                continue
                            point = self._point_for(npc, snapshot)
                            if point is None:
                                continue
                            if self._point_occluded(snapshot, point):
                                continue
                            candidates.append(
                                (
                                    int(getattr(npc, "distance", 0) or 0),
                                    point[0],
                                    point[1],
                                    0,
                                )
                            )
                        if candidates:
                            candidates.sort()
                            _dist, px, py, _ = candidates[0]
                            self._click_left(px, py)
                            last_click = now
                if not self.sleep(0.3):
                    return False
            return self.check(progress_check) is True
        if key == "tutorial_equipment_stats":
            snapshot = self._snapshot()
            if snapshot is None or self._player(snapshot) is None:
                return False
            origin, _frame_origin, cw, ch = self._canvas_origin(snapshot)
            layout = self._layout(snapshot)
            if layout == "fixed":
                x, y = cw - 260, ch - 160
            else:
                x, y = cw - 170, ch - 131
            clicked = self._click_left(origin[0] + int(x), origin[1] + int(y))
            return clicked and self.sleep(0.5)
        if key == "tutorial_poll_booth":
            progress_check = "widget_group:928|widget_text:polls are run periodically"
            if self.check(progress_check) is True:
                return True
            snapshot = self._snapshot()
            if snapshot is None or self._player(snapshot) is None:
                return False
            clicked = self.click_entity("object", "Poll booth", "Use")
            if not clicked:
                return False
            deadline = time.monotonic() + 15.0
            while time.monotonic() < deadline and not self.ctx.stopping():
                if self.check(progress_check) is True:
                    return True
                self._maybe_dismiss_chat_notice()
                if not self.sleep(0.35):
                    return False
            return self.check(progress_check) is True
        if key == "tutorial_close_interface":
            snapshot = self._snapshot()
            if snapshot is None or self._player(snapshot) is None:
                return False
            origin, _frame_origin, cw, _ch = self._canvas_origin(snapshot)
            widgets = getattr(snapshot, "widgets", None) or ()
            target: tuple[int, int] | None = None
            for widget in widgets:
                group = int(getattr(widget, "group", 0) or 0)
                text = str(getattr(widget, "text", "") or "").lower()
                bounds = getattr(widget, "bounds", None)
                if (
                    group == 12
                    and "bank of gielinor" in text
                    and isinstance(bounds, (list, tuple))
                    and len(bounds) >= 4
                ):
                    bx, by, bw, bh = (int(v) for v in bounds[:4])
                    if bw > 0 and bh > 0:
                        target = (bx + bw - 13, by + bh // 2)
                        break
            if target is None and any(
                int(getattr(widget, "group", 0) or 0) == 928 for widget in widgets
            ):
                target = (int(cw) - 263, 18)
            if target is None:
                if any(
                    int(getattr(widget, "group", 0) or 0) in (12, 928)
                    for widget in widgets
                ):
                    target = (int(cw) - 263, 18)
                else:
                    return True
            clicked = self._click_left(
                origin[0] + int(target[0]), origin[1] + int(target[1])
            )
            return clicked and self.sleep(0.45)
        if key == "tutorial_close_stats_interface":
            snapshot = self._snapshot()
            if snapshot is None or self._player(snapshot) is None:
                return False
            origin, _frame_origin, _cw, _ch = self._canvas_origin(snapshot)
            for widget in getattr(snapshot, "widgets", None) or ():
                if int(getattr(widget, "group", 0) or 0) != 84:
                    continue
                text = str(getattr(widget, "text", "") or "").lower()
                bounds = getattr(widget, "bounds", None)
                if (
                    "equip your character" not in text
                    or not isinstance(bounds, (list, tuple))
                    or len(bounds) < 4
                ):
                    continue
                bx, by, bw, bh = (int(v) for v in bounds[:4])
                if bw <= 0 or bh <= 0:
                    continue
                cx = bx + bw - 13
                cy = by + bh // 2
                clicked = self._click_left(origin[0] + cx, origin[1] + cy)
                return clicked and self.sleep(0.4)
            # No stats window: still acknowledge (already closed).
            return True
        if key == "tutorial_open_prayer":
            snapshot = self._snapshot()
            if snapshot is None or self._player(snapshot) is None:
                return False
            if (
                any(
                    int(getattr(widget, "group", 0) or 0) == 541
                    for widget in (getattr(snapshot, "widgets", None) or ())
                )
                or self.check(
                    "widget_text:talk with brother brace|"
                    "widget_text:your final instructor|"
                    "widget_text:follow the path heading eastward"
                )
                is True
            ):
                return True
            origin, _frame_origin, _cw, _ch = self._canvas_origin(snapshot)
            point = self._tab_point(snapshot, "prayer")
            if point is None:
                point = (
                    self._side_tab_point(snapshot, 5)[0] - origin[0],
                    self._side_tab_point(snapshot, 5)[1] - origin[1],
                )
            clicked = self._click_left(origin[0] + point[0], origin[1] + point[1])
            if clicked:
                self.sleep(0.35)
            return clicked
        if key == "tutorial_cast_wind_strike":
            progress_check = (
                "widget_text:magic instructor to continue|widget_text:to the mainland"
            )
            deadline = time.monotonic() + max(12.0, float(step.timeout or 25.0))
            attempts = 0
            while time.monotonic() < deadline and not self.ctx.stopping():
                if self.check(progress_check) is True:
                    return True
                snapshot = self._snapshot()
                player = self._player(snapshot)
                if snapshot is None or player is None:
                    if not self.sleep(0.3):
                        return False
                    continue
                self._maybe_dismiss_chat_notice()
                if not any(
                    int(getattr(widget, "group", 0) or 0) == 218
                    for widget in (getattr(snapshot, "widgets", None) or ())
                ):
                    origin, _frame_origin, _cw, _ch = self._canvas_origin(snapshot)
                    point = self._tab_point(snapshot, "magic")
                    if point is not None:
                        self._click_left(origin[0] + point[0], origin[1] + point[1])
                        if not self.sleep(0.5):
                            return False
                    snapshot = self._snapshot() or snapshot
                origin, _frame_origin, cw, ch = self._canvas_origin(snapshot)
                # New tutorial combat-filter spellbook: Home Teleport at
                # cw-170, Minigame Teleport at cw-102, Wind Strike at cw-34
                # (all on row y=ch-220 in resizable layout).
                spell_x, spell_y = cw - 34, ch - 220
                if not self._click_left(
                    origin[0] + int(spell_x), origin[1] + int(spell_y)
                ):
                    return False
                if not self.sleep(0.4):
                    return False
                snapshot = self._snapshot()
                if snapshot is None or self._player(snapshot) is None:
                    continue
                chickens: list[tuple[int, int, int]] = []
                for npc in self.npcs(snapshot):
                    if "chicken" not in _entity_name(npc):
                        continue
                    if not any(
                        a == "attack" or a.startswith("attack ") for a in _actions(npc)
                    ):
                        continue
                    point = self._point_for(npc, snapshot)
                    if point is None:
                        continue
                    if self._point_occluded(snapshot, point):
                        continue
                    chickens.append(
                        (int(getattr(npc, "distance", 0) or 0), point[0], point[1])
                    )
                if not chickens:
                    if not self.sleep(0.35):
                        return False
                    continue
                chickens.sort()
                _dist, px, py = chickens[0]
                self._click_left(px, py)
                attempts += 1
                wait_until = time.monotonic() + 2.5
                while time.monotonic() < wait_until:
                    if self.check(progress_check) is True:
                        return True
                    if not self.sleep(0.3):
                        return False
                if attempts == 2:
                    # If the click only walked around a wall, step back into
                    # the wizard's chicken room before retrying the cast.
                    self.walk_to(3139, 3088, 0, tolerance=2.5, timeout=12.0)
            return self.check(progress_check) is True
        if key == "tutorial_cast_home_teleport":
            progress_check = "pos:3221,3218,0,12"
            deadline = time.monotonic() + max(20.0, float(step.timeout or 30.0))
            while time.monotonic() < deadline and not self.ctx.stopping():
                if self.check(progress_check) is True:
                    return True
                snapshot = self._snapshot()
                player = self._player(snapshot)
                if snapshot is None or player is None:
                    if not self.sleep(0.4):
                        return False
                    continue
                if int(player.world_y) < 2500:
                    return True
                self._maybe_dismiss_chat_notice()
                origin, _frame_origin, cw, ch = self._canvas_origin(snapshot)
                if not any(
                    int(getattr(widget, "group", 0) or 0) == 218
                    for widget in (getattr(snapshot, "widgets", None) or ())
                ):
                    point = self._tab_point(snapshot, "magic")
                    if point is not None:
                        self._click_left(origin[0] + point[0], origin[1] + point[1])
                        if not self.sleep(0.6):
                            return False
                    snapshot = self._snapshot() or snapshot
                    origin, _frame_origin, cw, ch = self._canvas_origin(snapshot)
                if not self._click_left(
                    origin[0] + int(cw - 170), origin[1] + int(ch - 220)
                ):
                    return False
                # Home Teleport casts for ~14 seconds after the spell click;
                # no extra click is needed, just wait for the teleport.
                teleport_deadline = time.monotonic() + 22.0
                while time.monotonic() < teleport_deadline:
                    if self.check(progress_check) is True:
                        return True
                    fresh = self._snapshot()
                    probe = self._player(fresh)
                    if probe is not None and int(probe.world_y) < 2500:
                        return True
                    if not self.sleep(0.5):
                        return False
            return self.check(progress_check) is True
        return True

    def execute(self, step: QuestStep) -> bool:
        kind = step.kind
        if kind not in (StepKind.WAIT, StepKind.CONVERSATION, StepKind.CUTSCENE):
            # Dismiss a blocking tutorial/system chatbox notice (group 229)
            # first, then follow flashing tutorial tab hints ("open your
            # inventory", "open your skills menu", settings spanner, ...).
            self._maybe_dismiss_chat_notice()
            self._maybe_tutorial_hint_tab()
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
        if (
            kind is StepKind.USE_ON_OBJECT
            and (step.item or "").strip().lower() == "key"
            and "door" in (step.target or "").strip().lower()
            and step.world is not None
            and 3320 <= int(step.world[1]) <= 3390
        ):
            return self._use_key_on_door(step)
        if kind is StepKind.INTERACT_OBJECT and step.world is not None:
            action_lower = (step.action or "").strip().lower()
            if action_lower == "open" and any(
                word in step.target.lower() for word in ("door", "gate")
            ):
                world_y = int(step.world[1])
                if world_y > 9000:
                    return self._basement_door_open(step)
                if 3320 <= world_y <= 3390:
                    return self._surface_door_open(step)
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
        if not self._entity_visible(step, entity_kind, step.target, entity_action):
            snapshot = self._snapshot()
            match = (
                self._find_entity(
                    snapshot,
                    entity_kind,
                    step.target,
                    entity_action,
                    ignore_occlusion=True,
                )
                if snapshot is not None
                else None
            )
            if match is not None:
                # The entity is present but hidden behind the HUD/side panel
                # or chatbox: walk closer instead of clicking the panel, then
                # turn the camera if it is still occluded.
                self.walk_to(
                    float(getattr(match, "world_x", 0) or 0),
                    float(getattr(match, "world_y", 0) or 0),
                    int(getattr(match, "plane", 0) or 0),
                    tolerance=2.0,
                    timeout=min(30.0, max(10.0, float(step.timeout))),
                )
                if not self._entity_visible(
                    step, entity_kind, step.target, entity_action
                ) and not self._rotate_entity_into_view(
                    step, entity_kind, step.target, entity_action
                ):
                    return False
            elif not self._ensure_world(step) or (
                not self._entity_visible(step, entity_kind, step.target, entity_action)
                and not self._rotate_entity_into_view(
                    step, entity_kind, step.target, entity_action
                )
            ):
                return False
        if kind is StepKind.TALK:
            return self.click_entity("npc", step.target, step.action or "Talk-to")
        if kind is StepKind.INTERACT_NPC:
            return self.click_entity("npc", step.target, step.action)
        if kind is StepKind.INTERACT_OBJECT:
            action_lower = (step.action or "").strip().lower()
            if action_lower == "open" and any(
                word in step.target.lower() for word in ("door", "gate")
            ):
                if step.world is not None and int(step.world[1]) > 9000:
                    return self._basement_door_open(step)
                return self._open_door_interaction(step)
            if action_lower.startswith("pull") and "lever" in step.target.lower():
                return self._lever_interaction(step)
            if action_lower.startswith("climb") and "ladder" in step.target.lower():
                return self._climb_interaction(step)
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

    def _closed_door_visible(self, snapshot: Any, name: str) -> bool:
        """True when a matching door/gate is still in its closed (Open) state."""
        player = self._player(snapshot)
        if player is None:
            return False
        wanted = " ".join(name.strip().lower().split())
        for obj in self.objects(snapshot):
            ename = _entity_name(obj)
            if ename != wanted and wanted not in ename:
                continue
            if int(getattr(obj, "plane", 0) or 0) != int(player.plane):
                continue
            if any(
                action == "open" or action.startswith("open ")
                for action in _actions(obj)
            ):
                return True
        return False

    def _door_candidates(self, snapshot: Any, name: str) -> list[Any]:
        player = self._player(snapshot)
        if player is None:
            return []
        wanted = " ".join(name.strip().lower().split())
        rows: list[tuple[int, int, Any]] = []
        for obj in self.objects(snapshot):
            ename = _entity_name(obj)
            if not ename or (ename != wanted and wanted not in ename):
                continue
            if int(getattr(obj, "plane", 0) or 0) != int(player.plane):
                continue
            if not getattr(obj, "reachable", True):
                continue
            if not any(a == "open" or a.startswith("open ") for a in _actions(obj)):
                continue
            point = self._point_for(obj, snapshot)
            if point is None or self._point_occluded(snapshot, point):
                continue
            rows.append((int(getattr(obj, "distance", 0) or 0), len(rows), obj))
        rows.sort(key=lambda item: (item[0], item[1]))
        return [obj for _dist, _idx, obj in rows]

    def _open_door_interaction(self, step: QuestStep) -> bool:
        """Click a door/gate, wait for the approach/open, retry if it only walked."""
        if step.verify and self.check(step.verify) is True:
            return True
        for attempt in range(4):
            snapshot = self._snapshot()
            player = self._player(snapshot)
            if snapshot is None or player is None:
                return False
            if step.verify and self.check(step.verify) is True:
                return True
            if not self._closed_door_visible(snapshot, step.target):
                return True  # already open
            if not self._entity_visible(
                step, "object", step.target, "Open"
            ) and not self._ensure_world(step):
                return False
            fresh0 = self._snapshot()
            player = self._player(fresh0) or player
            if fresh0 is not None and step.verify and self.check(step.verify) is True:
                return True
            start_pos = (int(player.world_x), int(player.world_y))
            candidates = self._door_candidates(fresh0, step.target) if fresh0 else []
            if candidates and step.world is not None:
                # Prefer the specific door matching the step's world tile
                # (e.g. the account room door rather than a nearby bank door).
                wx, wy, _wp = step.world
                candidates.sort(
                    key=lambda obj: math.hypot(
                        int(getattr(obj, "world_x", 0) or 0) - int(wx),
                        int(getattr(obj, "world_y", 0) or 0) - int(wy),
                    )
                )
            clicked = False
            if candidates:
                # Try the nearest few matching gate/door tiles: a projected
                # hit point can land on ground next to the obstacle.
                ordered = (
                    candidates[attempt % len(candidates) :]
                    + candidates[: attempt % len(candidates)]
                )
                for obj in ordered[:3]:
                    point = self._point_for(obj, fresh0)
                    if point is None:
                        continue
                    if bool(getattr(fresh0, "menu_supported", False)):
                        if self._menu_select(
                            point[0],
                            point[1],
                            "open",
                            _entity_name(obj),
                            timeout=0.6,
                        ):
                            clicked = True
                            break
                    elif self._click_left(point[0], point[1]):
                        clicked = True
                        break
            if not clicked:
                clicked = self.click_entity("object", step.target, "Open")
            if not clicked:
                if not self._ensure_world(step):
                    return False
                if not self.sleep(0.25):
                    return False
                continue
            if not step.verify:
                # Acknowledgement-based door step (the following WALK verifies
                # arrival): a successful click completes the step.
                return True
            deadline = time.monotonic() + 3.5
            last_pos = start_pos
            stable = 0
            moved = False
            while time.monotonic() < deadline and not self.ctx.stopping():
                if not self.sleep(0.18):
                    return False
                fresh = self._snapshot()
                probe = self._player(fresh)
                if fresh is None or probe is None:
                    continue
                if step.verify and self.check(step.verify) is True:
                    return True
                if not self._closed_door_visible(fresh, step.target):
                    return True
                pos = (int(probe.world_x), int(probe.world_y))
                if pos != start_pos:
                    moved = True
                if moved and pos == last_pos:
                    stable += 1
                else:
                    stable = 0
                last_pos = pos
                if stable >= 3:
                    break
        if step.verify and self.check(step.verify) is True:
            return True
        return not self._closed_door_visible(self._snapshot(), step.target)

    def _rotate_entity_into_view(
        self,
        step: QuestStep,
        kind: str,
        name: str,
        action: str,
        *,
        attempts: int = 12,
    ) -> bool:
        """Rotate the camera until an occluded interactable is clickable."""
        rotate = getattr(self.mouse, "rotate_camera", None)
        if not callable(rotate):
            return False
        for _ in range(max(1, attempts)):
            try:
                if not rotate(1, 35.0):
                    return False
            except Exception:  # noqa: BLE001 - optional camera support
                return False
            if not self.sleep(0.75):
                return False
            if self._entity_visible(step, kind, name, action):
                return True
        return self._entity_visible(step, kind, name, action)

    def _climb_interaction(self, step: QuestStep) -> bool:
        """Click a ladder/trapdoor; re-click if the first click only approached."""
        for _attempt in range(4):
            snapshot = self._snapshot()
            player = self._player(snapshot)
            if snapshot is None or player is None:
                return False
            if step.verify and self.check(step.verify) is True:
                return True
            if not self._entity_visible(
                step, "object", step.target, step.action
            ) and not self._ensure_world(step):
                return False
            before = self._player(self._snapshot()) or player
            before_pos = (int(before.world_x), int(before.world_y))
            if not self.click_entity("object", step.target, step.action):
                return False
            deadline = time.monotonic() + 2.2
            while time.monotonic() < deadline and not self.ctx.stopping():
                if not self.sleep(0.2):
                    return False
                fresh = self._snapshot()
                probe = self._player(fresh)
                if fresh is None or probe is None:
                    continue
                if step.verify and self.check(step.verify) is True:
                    return True
                if (int(probe.world_x), int(probe.world_y)) != before_pos:
                    break
            if step.verify and self.check(step.verify) is True:
                return True
        return not step.verify or self.check(step.verify) is True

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
