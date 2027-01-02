"""Shared world-walking, banking, camera and break helpers for tool bots.

Used by the fishing and woodcutting runners: startup ~45 deg camera, Target
Lens bank trips via the WaspLib web graph (gates/doors, nearest bank), the
click-only "Deposit inventory then withdraw gear" flow (template matching the
gear icon in the bank grid with scrollbar sweeps), and occasional left/right
camera rotation.  Gear item classification is supplied by subclasses via
``_is_tool_item``.
"""

from __future__ import annotations

import math
import os
import time
from typing import Any

from opencvbot import input as wininput
from opencvbot import webwalk, win32
from opencvbot.banking import (
    AutoBank,
    bank_close_point,
    bank_deposit_point,
    bank_grid_changed,
    bank_grid_image,
    bank_icon_template,
    bank_quantity_point,
    bank_scroll_point,
    find_bank_booth,
    find_bank_interior_box,
    match_bank_icon,
    nearest_bank,
)
from opencvbot.bots.base import BotRunContext, Tally
from opencvbot.camera import (
    CAMERA_PITCH_UNITS_PER_DRAG_PX,
    STARTUP_DRAG_MAX_PX,
    STARTUP_DRAG_MIN_PX,
    STARTUP_MAX_DRAGS,
    STARTUP_PITCH_TOLERANCE,
    STARTUP_PRE_PAUSE,
    STARTUP_SETTLE_PAUSE,
    STARTUP_STALL_UNITS,
    THIRD_PERSON_CAMERA_PITCH,
    startup_pitch_target,
    startup_settle_pause,
    startup_tilt_pixels,
    tilt_start_fraction,
)
from opencvbot.layout import (
    exclusions_in_frame,
    inventory_slot_center,
    inventory_tab_center,
    is_fixed_classic_snapshot,
)
from opencvbot.minimap import CAMERA_DEG_PER_SECOND
from opencvbot.plugin_feed import FeedInventoryItem, FeedSnapshot

_OCCASIONAL_CAMERA_MAX_ROTATION_DEG = 180.0
_OCCASIONAL_CAMERA_INTERVAL = (55.0, 160.0)


#: Extra click points inside the exported bank-booth hull (fractions of
#: hull x/y/w/h) tried when the plugin's bounding-box-centre hit point misses
#: the booth model (then the click lands on walking ground instead of opening).
_BOOTH_HULL_CLICK_FRACTIONS: tuple[tuple[float, float], ...] = (
    (0.50, 0.62),
    (0.50, 0.78),
    (0.35, 0.55),
    (0.65, 0.55),
    (0.50, 0.42),
)


def _booth_click_points(snapshot: Any, booth: Any) -> list[tuple[int, int]]:
    """Ordered logical screen click points for a bank booth object."""
    points: list[tuple[int, int]] = []
    screen_hit = getattr(booth, "screen_hit", None)
    if screen_hit is not None:
        points.append((int(screen_hit[0]), int(screen_hit[1])))
    hull = getattr(booth, "hull", None)
    origin = getattr(snapshot, "canvas_screen", None)
    if hull is not None and origin is not None:
        hx, hy, hw, hh = (int(value) for value in hull)
        if hw > 0 and hh > 0:
            for frac_x, frac_y in _BOOTH_HULL_CLICK_FRACTIONS:
                px = int(origin[0]) + hx + round(hw * frac_x)
                py = int(origin[1]) + hy + round(hh * frac_y)
                if all(abs(px - ox) > 2 or abs(py - oy) > 2 for ox, oy in points):
                    points.append((px, py))
    return points


def _option_bool(options: dict[str, Any], key: str, default: bool) -> bool:
    raw = options.get(key, default)
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, str):
        return raw.strip().lower() not in {"", "0", "false", "no", "off"}
    return bool(raw)


class WorldToolRunner:
    """Shared camera/banking/web-walk runner behaviour for fishing/woodcutting."""

    tool_label = "tool"
    home_label = "spot"
    activity_label = "bot"

    def __init__(
        self,
        options: dict[str, Any],
        ctx: BotRunContext,
        *,
        mouse: Any,
        capture: Any,
        transform: Any,
        feed: Any,
        tally_label: str = "actions",
    ) -> None:
        self.options = options
        self.ctx = ctx
        self.mouse = mouse
        self.capture = capture
        self.transform = transform
        self.feed = feed
        self.log = ctx.log
        self.rng = ctx.rng
        self.policy = ctx.policy
        self.bank_when_full = _option_bool(options, "bank_when_full", True)
        self.rotate_camera_start = _option_bool(options, "rotate_camera_start", True)
        self._startup_camera_done = not self.rotate_camera_start
        self.tally = Tally(label=tally_label, started_at=0.0, timer=ctx.timer)
        self.home: tuple[float, float, int] | None = None
        self.last_used: int | None = None
        self.bank_retry_at = 0.0
        self._retry_bank: AutoBank | None = None
        self.bank_return_home: tuple[float, float] | None = None
        self.camera_rotation_next_at = time.monotonic() + self.rng.uniform(
            *_OCCASIONAL_CAMERA_INTERVAL
        )
        self._log_at: dict[str, float] = {}
        self._bank_disabled_logged = False
        self._full_logged = False
        self._inventory_tab_next_at = 0.0

    def _select_inventory_tab(self, snapshot: FeedSnapshot | None) -> bool:
        """Click the inventory tab with the mouse (no keybinds).

        Re-opens the inventory side panel periodically while skilling so the
        inventory stays visible; the click uses the normal humanised mouse
        backend and the measured tab position for the active layout.
        """
        if snapshot is None or not getattr(snapshot, "logged_in", False):
            return False
        origin = getattr(snapshot, "canvas_screen", None)
        canvas_w = int(getattr(snapshot, "canvas_w", 0) or 0)
        canvas_h = int(getattr(snapshot, "canvas_h", 0) or 0)
        if origin is None or canvas_w <= 0 or canvas_h <= 0:
            return False
        if not self._focus_ok() or self.ctx.stopping():
            return False
        try:
            tab_x, tab_y = inventory_tab_center(
                canvas_w, canvas_h, layout=self._slot_layout(snapshot)
            )
        except ValueError:
            return False
        if not self.ctx.sleep(self.policy.reaction_delay(self.rng)):
            return False
        if not self._focus_ok():
            return False
        x = int(origin[0]) + int(tab_x) + self.rng.randint(-2, 2)
        y = int(origin[1]) + int(tab_y) + self.rng.randint(-2, 2)
        ok = bool(self.mouse.click(x, y))
        self._inventory_tab_next_at = time.monotonic() + self.rng.uniform(45.0, 90.0)
        if ok:
            self._log_throttled(
                "inventory_tab",
                "inventory: clicked inventory tab (mouse, no keybind)",
                120.0,
            )
        return ok

    def _maybe_select_inventory_tab(self, snapshot: FeedSnapshot | None) -> bool:
        """Periodically ensure the inventory tab is selected while skilling."""
        if time.monotonic() < self._inventory_tab_next_at:
            return False
        if snapshot is None or not getattr(snapshot, "logged_in", False):
            return False
        try:
            if self._bank_ui_open():
                return False
        except Exception:  # noqa: BLE001 - optional capture check
            return False
        return self._select_inventory_tab(snapshot)

    def _is_tool_item(self, item: FeedInventoryItem) -> bool:
        """True for gear that must be withdrawn again after banking."""
        return False

    def _on_bank_trip_returned(self) -> None:
        """Hook for subclasses to reset per-activity state after a bank trip."""

    # ------------------------------------------------------------------ logging
    def _maybe_human_pause(self, before: str) -> bool:
        """Occasionally insert a longer human pause before the next action.

        Returns False when the sleep was interrupted (stop requested).  Uses
        ``AntibanPolicy.action_pause_delay`` (``long_pause_chance`` /
        ``long_pause``, tuned by PlayerSense).
        """
        delay = self.policy.action_pause_delay(self.rng)
        if delay <= 0.0:
            return True
        self.log(f"human pause: waiting {delay:.1f}s before the next {before}")
        return bool(self.ctx.antiban_sleep(delay))

    def _log_throttled(self, key: str, message: str, interval: float = 8.0) -> None:
        now = time.monotonic()
        if now - self._log_at.get(key, 0.0) >= interval:
            self._log_at[key] = now
            self.log(message)

    def _layout(self, snapshot: FeedSnapshot | None) -> str:
        requested = str(getattr(self.ctx, "layout", "auto") or "auto").lower()
        if requested != "auto":
            return requested
        if snapshot is not None:
            resized = getattr(snapshot, "is_resized", None)
            if resized is not None:
                return "fixed" if resized is False else "resizable"
        return "auto"

    # ------------------------------------------------------------------ geometry
    def _logical_rect(self) -> tuple[int, int, int, int] | None:
        rect = win32.get_client_rect(self.ctx.hwnd)
        if rect is None:
            return None
        return self.transform.logical_client_rect(rect)

    def _fallback_canvas_origin(self) -> tuple[int, int] | None:
        origin = getattr(self.transform, "_canvas_screen", None)
        if origin is None:
            return None
        return int(origin[0]), int(origin[1])

    def _slot_layout(self, snapshot: FeedSnapshot) -> str:
        layout = self._layout(snapshot)
        if layout in ("fixed", "resizable"):
            return layout
        return "fixed" if is_fixed_classic_snapshot(snapshot) else "resizable"

    def _frame_exclusions(
        self,
        snapshot: FeedSnapshot | None,
        left: int,
        top: int,
        width: int,
        height: int,
    ) -> list[tuple[int, int, int, int]]:
        """HUD/margin exclusion zones in the normalised logical client frame."""
        layout_name = self._layout(snapshot)
        canvas_offset: tuple[int, int] | None = None
        canvas_size: tuple[int, int] | None = None
        canvas = (
            getattr(snapshot, "canvas_screen", None) if snapshot is not None else None
        )
        canvas_w = (
            int(getattr(snapshot, "canvas_w", 0) or 0) if snapshot is not None else 0
        )
        canvas_h = (
            int(getattr(snapshot, "canvas_h", 0) or 0) if snapshot is not None else 0
        )
        if canvas is not None and canvas_w > 0 and canvas_h > 0:
            canvas_offset = (int(canvas[0]) - int(left), int(canvas[1]) - int(top))
            canvas_size = (canvas_w, canvas_h)
        rects = list(
            exclusions_in_frame(
                width,
                height,
                layout_name,
                canvas_offset=canvas_offset,
                canvas_size=canvas_size,
            )
        )
        if canvas_offset is not None and canvas_size is not None:
            ox, oy = canvas_offset
            cw, ch = canvas_size
            if ox > 0:
                rects.append((0, 0, ox, height))
            if oy > 0:
                rects.append((0, 0, width, oy))
            if ox + cw < width:
                rects.append((ox + cw, 0, width, height))
            if oy + ch < height:
                rects.append((0, oy + ch, width, height))
        return rects

    def _inventory_template(
        self, frame: Any, snapshot: FeedSnapshot, slot: int
    ) -> Any | None:
        """Crop a reference icon template from an inventory slot on screen."""
        rect = self._logical_rect()
        canvas = getattr(snapshot, "canvas_screen", None)
        if rect is None or canvas is None or frame is None:
            return None
        canvas_w = int(getattr(snapshot, "canvas_w", 0) or 0)
        canvas_h = int(getattr(snapshot, "canvas_h", 0) or 0)
        if canvas_w <= 0 or canvas_h <= 0:
            return None
        try:
            cx, cy = inventory_slot_center(
                canvas_w, canvas_h, int(slot), layout=self._slot_layout(snapshot)
            )
        except ValueError:
            return None
        frame_center = (
            int(canvas[0]) - int(rect[0]) + int(cx),
            int(canvas[1]) - int(rect[1]) + int(cy),
        )
        return bank_icon_template(frame, frame_center)

    def _focus_ok(self) -> bool:
        hwnd = int(self.ctx.hwnd)
        if win32.is_minimized(hwnd):
            self._log_throttled(
                "minimized",
                "RuneLite window is minimized - restore it so the bot can "
                "capture the game and verify tooltips (background mode "
                "still needs the game visible)",
                4.0,
            )
            return False
        if self.ctx.background:
            if win32.is_cursor_in_window(hwnd):
                self._log_throttled(
                    "cursor",
                    "real cursor is over the RuneLite window - background bot "
                    "paused; move the cursor off the game window to resume",
                    4.0,
                )
                return False
            return True
        if win32.is_foreground(hwnd):
            return True
        foreground = win32.foreground_window()
        if foreground and win32.get_window_pid(foreground) == os.getpid():
            return False
        win32.focus_window(hwnd)
        return win32.is_foreground(hwnd)

    # ------------------------------------------------------------------ camera
    def _current_camera_yaw(self) -> int | None:
        try:
            snapshot = self.feed.read()
        except Exception:  # noqa: BLE001 - optional feed
            return None
        if snapshot is None or not getattr(snapshot, "logged_in", False):
            return None
        return getattr(snapshot, "camera_yaw", None)

    def _current_camera_pitch(self) -> int | None:
        try:
            snapshot = self.feed.read()
        except Exception:  # noqa: BLE001 - optional feed
            return None
        if snapshot is None or not getattr(snapshot, "logged_in", False):
            return None
        return getattr(snapshot, "camera_pitch", None)

    def _send_camera_tilt(self, pixels: float) -> bool:
        """Tilt the camera: real middle-drag or posted drag (no yaw change)."""
        if pixels == 0.0 or not self._focus_ok():
            return False
        if not self.ctx.background:
            drag = getattr(self.mouse, "middle_drag", None)
            if drag is None:
                return False
            rect = self._logical_rect()
            if rect is None:
                return False
            left, top, width, height = rect
            x_frac, y_frac = tilt_start_fraction(self.rng, pixels)
            start_x = left + int(width * x_frac)
            start_y = top + int(height * y_frac)
            return bool(drag(start_x, start_y, 0, round(pixels)))
        tilt = getattr(self.mouse, "tilt_camera", None)
        if tilt is None:
            return False
        direction = 1 if pixels > 0 else -1
        return bool(tilt(direction, abs(pixels)))

    def _rotate_camera_at_start(self) -> bool:
        """Set the camera to a ~45 degree player view at startup.

        OSRS pitch 2048 JAU14 is ~45 deg above horizontal looking at the
        player (1024 is flat first-person-ish, 4096 is top-down).  Uses Target
        Lens ``camera_pitch`` feedback in a closed loop; without telemetry it
        only drags in the raising direction (never clamps to the flat end).
        No horizontal turn is made.
        """
        if self._startup_camera_done or not self.rotate_camera_start:
            return False
        target_pitch, offset_deg = startup_pitch_target(self.rng)
        current = self._current_camera_pitch()
        drags = 0
        final_pitch: int | None = current
        kept_existing = False
        if current is not None:
            if abs(target_pitch - current) <= STARTUP_PITCH_TOLERANCE:
                kept_existing = True
            else:
                if not self.ctx.sleep(self.rng.uniform(*STARTUP_PRE_PAUSE)):
                    return False
                units_per_px = CAMERA_PITCH_UNITS_PER_DRAG_PX
                stalled = 0
                for attempt in range(STARTUP_MAX_DRAGS):
                    error = target_pitch - current
                    if abs(error) <= STARTUP_PITCH_TOLERANCE:
                        break
                    signed = startup_tilt_pixels(error, units_per_px, self.rng, attempt)
                    if not self._send_camera_tilt(signed):
                        if drags == 0:
                            return False
                        break
                    drags += 1
                    if not self.ctx.sleep(startup_settle_pause(self.rng)):
                        return False
                    updated = self._current_camera_pitch()
                    if updated is None:
                        break
                    delta = updated - current
                    if abs(delta) < STARTUP_STALL_UNITS:
                        stalled += 1
                        if stalled >= 2:
                            current = updated
                            break
                    else:
                        stalled = 0
                        observed = abs(delta) / max(1.0, abs(signed))
                        if 4.0 <= observed <= 40.0:
                            units_per_px = 0.55 * units_per_px + 0.45 * observed
                    current = updated
                final_pitch = current
        else:
            # No feed camera telemetry: only raise toward the angled view.
            fallback_pixels = max(
                STARTUP_DRAG_MIN_PX,
                min(
                    STARTUP_DRAG_MAX_PX,
                    (target_pitch - THIRD_PERSON_CAMERA_PITCH)
                    / CAMERA_PITCH_UNITS_PER_DRAG_PX,
                ),
            )
            if not self._send_camera_tilt(fallback_pixels):
                return False
            drags += 1
            if not self.ctx.sleep(self.rng.uniform(*STARTUP_SETTLE_PAUSE)):
                return False
        self._startup_camera_done = True
        self.camera_rotation_next_at = time.monotonic() + self.rng.uniform(
            *_OCCASIONAL_CAMERA_INTERVAL
        )
        how = "posted middle-drag" if self.ctx.background else "real middle-drag"
        offset_text = f"{offset_deg:+.1f} deg"
        if kept_existing and final_pitch is not None:
            self.log(
                f"startup: camera pitch {final_pitch} already ~45 deg "
                f"(target {target_pitch}, {offset_text} offset) - keeping it"
            )
        elif final_pitch is not None:
            self.log(
                f"startup: setting ~45 deg camera pitch {final_pitch} "
                f"(target {target_pitch}, {offset_text} offset, {how}, "
                f"{drags} drag(s))"
            )
        else:
            self.log(
                f"startup: setting ~45 deg camera ~{target_pitch} "
                f"({offset_text} offset, {how}, {drags} drag(s))"
            )
        return True

    def _rotate_camera_with_arrow_keys(
        self, angle_deg: float, direction: int
    ) -> tuple[bool, int | None, int | None]:
        """Smoothly hold LEFT/RIGHT for the calculated turn (no pitch tilt)."""
        if angle_deg <= 0.0 or direction == 0:
            return False, None, None
        if not self._focus_ok() or self.ctx.stopping():
            return False, None, None
        key = wininput.VK_RIGHT if direction > 0 else wininput.VK_LEFT
        hwnd = int(self.ctx.hwnd)
        previous_fg = win32.foreground_window()
        restore_fg = int(previous_fg) if previous_fg != hwnd else 0
        sent_any = False
        key_is_down = False
        start_yaw: int | None = None
        try:
            if not win32.is_foreground(hwnd):
                if not win32.focus_window(hwnd):
                    return False, start_yaw, start_yaw
                if not self.ctx.sleep(self.rng.uniform(0.05, 0.09)):
                    return False, start_yaw, start_yaw
                if not win32.is_foreground(hwnd):
                    return False, start_yaw, start_yaw
            start_yaw = self._current_camera_yaw()
            hold = max(0.05, min(6.0, float(angle_deg) / CAMERA_DEG_PER_SECOND))
            wininput.key_down(key)
            key_is_down = True
            sent_any = True
            deadline = time.monotonic() + hold
            while time.monotonic() < deadline:
                if self.ctx.stopping():
                    break
                if not win32.is_foreground(hwnd):
                    break
                time.sleep(min(0.02, max(0.0, deadline - time.monotonic())))
            end_yaw = self._current_camera_yaw()
            return sent_any, start_yaw, end_yaw
        except Exception:  # noqa: BLE001 - input failure must not crash worker
            return sent_any, start_yaw, self._current_camera_yaw()
        finally:
            if key_is_down:
                try:
                    wininput.key_up(key)
                except Exception as exc:  # noqa: BLE001
                    self.log(f"camera: arrow key release failed ({exc})")
            if restore_fg and win32.foreground_window() == hwnd:
                try:
                    win32.focus_window(restore_fg)
                except Exception:  # noqa: BLE001
                    self._log_throttled(
                        "restore_fg",
                        "camera: could not restore previous foreground window",
                        10.0,
                    )

    def _rotate_camera_towards(self, world_x: float, world_y: float) -> bool:
        """Turn toward an off-screen gate/door before webwalk tries to open it."""
        try:
            snapshot = self.feed.read()
        except Exception:  # noqa: BLE001
            return False
        if snapshot is None or not getattr(snapshot, "logged_in", False):
            return False
        player = getattr(snapshot, "player", None)
        if player is None or snapshot.camera_yaw is None:
            return False
        dx = float(world_x) - float(player.world_x)
        dy = float(world_y) - float(player.world_y)
        vx, vy = webwalk.world_to_minimap_delta(dx, dy, snapshot.camera_yaw)
        bearing = math.degrees(math.atan2(vx, -vy))
        if abs(bearing) < 4.0:
            return True
        direction = 1 if bearing > 0 else -1
        angle = min(_OCCASIONAL_CAMERA_MAX_ROTATION_DEG, abs(bearing))
        sent, _before, _after = self._rotate_camera_with_arrow_keys(angle, direction)
        if sent:
            side = "right" if direction > 0 else "left"
            self.log(
                f"webwalk: rotated camera {side} {angle:.0f} deg via {side} arrow "
                f"key to face gate/door at ({world_x:.0f},{world_y:.0f})"
            )
        return sent

    def _maybe_occasional_camera_rotation(self) -> bool:
        if not getattr(self.ctx, "occasional_camera_rotation", False):
            return False
        now = time.monotonic()
        if now < self.camera_rotation_next_at:
            return False
        if not self._focus_ok():
            self.camera_rotation_next_at = now + 12.0
            return False
        direction = 1 if self.rng.choice((True, False)) else -1
        angle_deg = self.rng.uniform(1.0, _OCCASIONAL_CAMERA_MAX_ROTATION_DEG)
        sent, before_yaw, after_yaw = self._rotate_camera_with_arrow_keys(
            angle_deg, direction
        )
        self.camera_rotation_next_at = now + self.rng.uniform(
            *_OCCASIONAL_CAMERA_INTERVAL
        )
        if not sent:
            self.camera_rotation_next_at = now + 12.0
            return False
        side = "right" if direction > 0 else "left"
        yaw_text = ""
        if before_yaw is not None and after_yaw is not None:
            yaw_text = f" (yaw {before_yaw} -> {after_yaw})"
        self.log(
            f"camera: occasional rotation {side} {angle_deg:.1f} deg via "
            f"{side} arrow key{yaw_text}"
        )
        return True

    # ------------------------------------------------------------------ banking
    def _bank_box(
        self,
    ) -> tuple[tuple[int, int, int, int], tuple[int, int, int, int]] | None:
        rect = self._logical_rect()
        if rect is None:
            return None
        try:
            frame = self.capture.grab()
        except RuntimeError:
            return None
        box = find_bank_interior_box(frame)
        if box is None:
            return None
        return rect, box

    def _bank_ui_open(self) -> bool:
        return self._bank_box() is not None

    def _auto_open_bank(self) -> bool:
        for attempt in range(4):
            if self.ctx.stopping() or not self._focus_ok():
                return False
            if not self.ctx.sleep(
                self.rng.uniform(0.90, 1.15)
                if attempt == 0
                else self.rng.uniform(0.75, 0.95)
            ):
                return False
            snapshot = self.feed.read()
            if snapshot is None or not snapshot.logged_in:
                return False
            if self._bank_ui_open():
                if not self.ctx.sleep(
                    self.policy.reaction_delay(self.rng) + self.rng.uniform(0.22, 0.38)
                ):
                    return False
                if self._bank_ui_open():
                    return True
            booth = find_bank_booth(snapshot)
            if booth is None:
                self.log(
                    "banking: no reachable bank booth in the feed yet "
                    f"(attempt {attempt + 1}/4)"
                )
                continue
            if booth.screen_hit is None:
                continue
            points = _booth_click_points(snapshot, booth)
            if not points:
                continue
            sx, sy = points[attempt % len(points)]
            if not self.ctx.sleep(self.policy.reaction_delay(self.rng)):
                return False
            suffix = (
                f" (point {attempt % len(points) + 1}/{len(points)})" if attempt else ""
            )
            self.log(
                f"banking: opening {booth.name} at ({booth.world_x},{booth.world_y})"
                f"{suffix}"
            )
            if not self.mouse.click(sx, sy):
                continue
            deadline = time.monotonic() + 2.4
            while time.monotonic() < deadline and not self.ctx.stopping():
                if not self.ctx.sleep(self.rng.uniform(0.07, 0.13)):
                    return False
                if self._bank_ui_open():
                    if not self.ctx.sleep(
                        self.policy.reaction_delay(self.rng)
                        + self.rng.uniform(0.22, 0.40)
                    ):
                        return False
                    if self._bank_ui_open():
                        return True
        return False

    @staticmethod
    def _item_key(name: str) -> str:
        return " ".join(str(name or "").strip().lower().split())

    def _inventory_tool_quantity(self, item_id: int, name: str) -> int:
        snapshot = self.feed.read()
        inventory = getattr(snapshot, "inventory", None)
        if inventory is None:
            return 0
        total = 0
        wanted_name = self._item_key(name)
        for item in getattr(inventory, "items", ()) or ():
            try:
                qty = max(1, int(getattr(item, "quantity", 1) or 1))
            except (TypeError, ValueError):
                qty = 1
            if int(item_id) > 0:
                if int(getattr(item, "item_id", 0) or 0) == int(item_id):
                    total += qty
            elif self._item_key(getattr(item, "name", "")) == wanted_name:
                total += qty
        return total

    def _click_bank_control(
        self,
        rect: tuple[int, int, int, int],
        point: tuple[int, int],
        *,
        jitter: tuple[int, int] = (1, 1),
    ) -> bool:
        sx = int(rect[0]) + int(point[0]) + self.rng.randint(-jitter[0], jitter[0])
        sy = int(rect[1]) + int(point[1]) + self.rng.randint(-jitter[1], jitter[1])
        return bool(self.mouse.click(sx, sy))

    def _set_bank_quantity_mode(self, mode: str) -> bool:
        info = self._bank_box()
        if info is None:
            return False
        rect, box = info
        if not self._click_bank_control(rect, bank_quantity_point(box, mode)):
            return False
        return self.ctx.sleep(self.rng.uniform(0.16, 0.28))

    def _capture_bank_view(
        self,
    ) -> tuple[tuple[int, int, int, int], tuple[int, int, int, int], Any] | None:
        """Capture the current frame and locate the open bank box in it."""
        rect = self._logical_rect()
        if rect is None:
            return None
        try:
            frame = self.capture.grab()
        except RuntimeError:
            return None
        if frame is None:
            return None
        box = find_bank_interior_box(frame)
        if box is None:
            return None
        return rect, box, frame

    def _find_bank_tool(self, template: Any):
        view = self._capture_bank_view()
        if view is None:
            return None
        rect, box, frame = view
        _score, center = match_bank_icon(frame, box, template)
        if center is None:
            return None
        return rect, box, frame, center

    def _scroll_bank_to_find(
        self, template: Any, direction: str, *, max_steps: int = 160
    ):
        view = self._capture_bank_view()
        if view is None:
            return None
        rect, box, frame = view
        previous = bank_grid_image(frame, box)
        for _step in range(max_steps):
            if self.ctx.stopping():
                return None
            if not self._click_bank_control(
                rect, bank_scroll_point(box, direction), jitter=(2, 2)
            ):
                return None
            if not self.ctx.sleep(self.rng.uniform(0.16, 0.26)):
                return None
            view = self._capture_bank_view()
            if view is None:
                return None
            rect, box, frame = view
            _score, center = match_bank_icon(frame, box, template)
            if center is not None:
                return rect, box, frame, center
            current = bank_grid_image(frame, box)
            if not bank_grid_changed(previous, current):
                return None
            previous = current
        return None

    def _locate_bank_tool(self, template: Any):
        """Find a fishing tool's icon in the visible bank grid (click-only)."""
        found = self._find_bank_tool(template)
        if found is not None:
            return found
        # The deposited item can sit below the visible rows in a large bank:
        # sweep the bank scrollbar (up to the top, then down to the bottom),
        # matching every visible view; no typing or bank search needed.
        found = self._scroll_bank_to_find(template, "up")
        if found is not None:
            return found
        return self._scroll_bank_to_find(template, "down")

    def _withdraw_tool_from_bank(
        self, item_id: int, name: str, quantity: int, template: Any
    ) -> bool:
        """Click a fishing tool's icon in the open bank and confirm it left."""
        need = max(1, int(quantity))
        located = self._locate_bank_tool(template)
        if located is None:
            self.log(f"banking: could not find {name} in the bank grid")
            return False
        for attempt in range(2):
            if attempt:
                located = self._find_bank_tool(template)
                if located is None:
                    break
            rect, _box, _frame, center = located
            if not self.ctx.sleep(self.rng.uniform(0.08, 0.15)):
                return False
            if not self._click_bank_control(rect, center, jitter=(6, 4)):
                return False
            deadline = time.monotonic() + 1.6
            while time.monotonic() < deadline and not self.ctx.stopping():
                if not self.ctx.sleep(self.rng.uniform(0.08, 0.14)):
                    return False
                if self._inventory_tool_quantity(item_id, name) >= need:
                    return True
        self.log(f"banking: bank withdraw of {name} was not confirmed in inventory")
        return False

    def _withdraw_tools(self, tools: list[Any]) -> bool:
        """Withdraw deposited gear/supplies by clicking bank icons."""
        if not tools:
            return True
        if not self._bank_ui_open() and not self._auto_open_bank():
            return False
        any_stack = any(int(tool[2]) > 1 for tool in tools)
        stack_mode = False
        ok = True
        try:
            if any_stack:
                stack_mode = True
                if not self._set_bank_quantity_mode("all"):
                    ok = False
            if ok:
                for item_id, name, quantity, template in tools:
                    if self.ctx.stopping():
                        ok = False
                        break
                    if not self._withdraw_tool_from_bank(
                        item_id, name, quantity, template
                    ):
                        ok = False
                        break
        finally:
            if stack_mode and not self.ctx.stopping():
                self._set_bank_quantity_mode("1")
        if not ok:
            return False
        deadline = time.monotonic() + 1.2
        missing: list[tuple[str, int, int]] = []
        while time.monotonic() < deadline and not self.ctx.stopping():
            missing = [
                (name, quantity, self._inventory_tool_quantity(item_id, name))
                for item_id, name, quantity, _template in tools
                if self._inventory_tool_quantity(item_id, name) < max(1, int(quantity))
            ]
            if not missing:
                return True
            if not self.ctx.sleep(self.rng.uniform(0.10, 0.15)):
                break
        self.log(
            f"banking: {self.tool_label} missing after withdrawal: "
            + ", ".join(
                f"{name} (need {need}, have {have})" for name, need, have in missing
            )
        )
        return False

    def _auto_deposit_inventory(self) -> bool:
        """Deposit the whole inventory in one click, then take fishing gear back.

        ``Deposit inventory`` banks every item (fish and fishing gear) at once.
        Reference icons for the carried gear are cropped from the inventory
        before depositing; the gear is then found again among the visible bank
        grid cells by masked template matching and clicked to withdraw it, with
        scrollbar sweeps when the bank is taller than the visible rows (no
        typing or bank search).  Needs the Target Lens per-slot inventory export
        to know what gear was carried.
        """
        if not self._bank_ui_open():
            return False
        if not self.ctx.sleep(self.rng.uniform(0.24, 0.42)):
            return False
        snapshot = self.feed.read()
        inventory = getattr(snapshot, "inventory", None)
        items = tuple(getattr(inventory, "items", ()) or ())
        if inventory is None or (
            not items and int(getattr(inventory, "used", 0) or 0) > 0
        ):
            self.log(
                "banking: Target Lens feed has no inventory item details "
                "(restart RuneLite to load the updated plugin jar) - skipping "
                "deposit so tools are not banked"
            )
            return False
        if not items:
            self.last_used = 0
            self.log("banking: inventory is already empty")
            return True
        tool_items = [item for item in items if self._is_tool_item(item)]
        tool_templates: dict[int, Any] = {}
        if tool_items:
            try:
                frame = self.capture.grab()
            except RuntimeError:
                frame = None
            if frame is None:
                self.log(
                    "banking: could not capture the inventory to record "
                    f"{self.tool_label} icons - skipping deposit so gear is not banked"
                )
                return False
            for item in tool_items:
                slot = int(getattr(item, "slot", -1) or 0)
                template = self._inventory_template(frame, snapshot, slot)
                if template is None:
                    self.log(
                        f"banking: could not record the bank icon for {item.name} "
                        "- skipping deposit so gear is not banked"
                    )
                    return False
                tool_templates[slot] = template
        tools: list[tuple[int, str, int, Any]] = []
        index_by_key: dict[tuple[int, str], int] = {}
        for item in tool_items:
            item_id = int(getattr(item, "item_id", 0) or 0)
            name = str(getattr(item, "name", "") or "")
            try:
                qty = max(1, int(getattr(item, "quantity", 1) or 1))
            except (TypeError, ValueError):
                qty = 1
            slot = int(getattr(item, "slot", -1) or 0)
            template = tool_templates.get(slot)
            if template is None:
                continue
            key = (item_id, self._item_key(name))
            if key in index_by_key:
                index = index_by_key[key]
                tool_id, tool_name, tool_qty, tool_template = tools[index]
                tools[index] = (tool_id, tool_name, tool_qty + qty, tool_template)
            else:
                index_by_key[key] = len(tools)
                tools.append((item_id, name, qty, template))
        if tools:
            names = ", ".join(name for _id, name, _quantity, _template in tools)
            self.log(
                f"banking: deposit all, then taking {self.tool_label} back out: {names}"
            )
        info = self._bank_box()
        if info is None:
            return False
        rect, box = info
        button_x, button_y = bank_deposit_point(box)
        screen_x = int(rect[0]) + int(button_x)
        screen_y = int(rect[1]) + int(button_y)
        if not self.mouse.click(screen_x, screen_y):
            return False
        used_before = int(getattr(inventory, "used", len(items)) or len(items))
        used_last: int | None = used_before
        confirmed = False
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline and not self.ctx.stopping():
            if not self.ctx.sleep(self.rng.uniform(0.08, 0.14)):
                return False
            fresh = self.feed.read()
            fresh_inv = getattr(fresh, "inventory", None)
            if fresh_inv is None:
                continue
            used_last = int(getattr(fresh_inv, "used", 0) or 0)
            fresh_items = tuple(getattr(fresh_inv, "items", ()) or ())
            if used_last == 0 and not fresh_items:
                confirmed = True
                break
        if not confirmed:
            self.log(
                f"banking: inventory still has {used_last} item(s) after "
                "Deposit inventory"
            )
            return False
        self.last_used = 0
        self.log(
            f"banking: clicked Deposit inventory (deposited all {used_before} item(s))"
        )
        if not tools:
            return True
        if not self._withdraw_tools(tools):
            raise RuntimeError(
                f"deposited all items but could not withdraw the {self.tool_label} "
                "from the bank - stopping so the bot does not continue without "
                "its tool"
            )
        gear_text = ", ".join(
            f"{name} x{quantity}" if quantity > 1 else name
            for _id, name, quantity, _template in tools
        )
        fresh = self.feed.read()
        fresh_inv = getattr(fresh, "inventory", None)
        if fresh_inv is not None:
            self.last_used = int(getattr(fresh_inv, "used", 0) or 0)
        self.log(f"banking: {self.tool_label} withdrawn: {gear_text}")
        return True

    def _auto_close_bank(self) -> bool:
        for attempt in range(3):
            info = self._bank_box()
            if info is None:
                return True
            if not self.ctx.sleep(self.policy.reaction_delay(self.rng)):
                return False
            info = self._bank_box()
            if info is None:
                return True
            rect, box = info
            button_x, button_y = bank_close_point(box)
            close_x = int(rect[0]) + int(button_x)
            close_y = int(rect[1]) + int(button_y)
            if not self.mouse.click(close_x, close_y):
                return False
            if not self.ctx.sleep(
                self.policy.reaction_delay(self.rng) + self.rng.uniform(0.18, 0.32)
            ):
                return False
            if not self._bank_ui_open():
                return True
            if attempt == 1:
                self.log("banking: banking interface still open - retrying close")
        return not self._bank_ui_open()

    def _walk(
        self,
        goal_xy: tuple[float, float],
        snapshot: FeedSnapshot | None,
        *,
        tolerance: float = 2.5,
        timeout: float = 180.0,
    ) -> bool:
        return bool(
            webwalk.walk_to(
                goal_xy,
                mouse=self.mouse,
                get_rect=self._logical_rect,
                read_feed=self.feed.read,
                stop=self.ctx.stopping,
                sleep=self.ctx.sleep,
                log=self.log,
                focus_ok=self._focus_ok,
                layout=self._layout(snapshot),
                timeout=timeout,
                tolerance=tolerance,
                open_doors=True,
                rng=self.rng,
                rotate_towards=self._rotate_camera_towards,
            )
        )

    def _walk_home(
        self, home_xy: tuple[float, float], snapshot: FeedSnapshot | None
    ) -> bool:
        return self._walk(home_xy, snapshot, tolerance=2.5, timeout=210.0)

    def _resume_walk_home(self) -> bool:
        snapshot = self.feed.read()
        if snapshot is None or not snapshot.logged_in or not self._focus_ok():
            self.bank_retry_at = time.monotonic() + 30.0
            return False
        home_xy = self.bank_return_home
        if home_xy is None:
            return False
        self.log(
            f"banking: resuming walk back to {self.home_label} "
            f"({home_xy[0]:.0f},{home_xy[1]:.0f})"
        )
        if not self._walk_home(home_xy, snapshot):
            self.bank_retry_at = time.monotonic() + 30.0
            self.log(
                f"banking: failed to walk back to the {self.home_label} - will retry"
            )
            return False
        self.bank_return_home = None
        self._retry_bank = None
        self.bank_retry_at = 0.0
        self._inventory_tab_next_at = 0.0
        self._on_bank_trip_returned()
        self.log(
            f"bank trip finished - back at the {self.home_label} - "
            f"resuming {self.activity_label}"
        )
        return True

    def _run_bank_trip(self, bank: AutoBank, home_xy: tuple[float, float]) -> bool:
        started = time.monotonic()
        snapshot = self.feed.read()
        if (
            snapshot is None
            or not snapshot.logged_in
            or snapshot.player is None
            or snapshot.canvas_screen is None
            or snapshot.camera_yaw is None
        ):
            self.log("banking: Target Lens feed/telemetry unavailable - aborting")
            return False
        self.log(
            f"banking: web-walking to nearest bank {bank.name} at "
            f"({bank.goal[0]:.0f},{bank.goal[1]:.0f})"
        )
        if not self._walk(bank.goal, snapshot, tolerance=bank.tolerance, timeout=180.0):
            self.log("banking: failed to reach the bank - aborting trip")
            return False
        if not self._auto_open_bank():
            # Keep retrying the same bank instead of letting nearest_bank pick a
            # far-away fallback bank (e.g. 197 tiles to Falador) just because the
            # booth click missed or the local reachability grid was momentarily
            # awkward.
            self._retry_bank = bank
            self.log("banking: failed to open the bank interface - aborting trip")
            return False
        if not self._auto_deposit_inventory():
            self.log("banking: failed to deposit inventory - aborting trip")
            return False
        if not self._auto_close_bank():
            self.log("banking: failed to close bank interface - aborting trip")
            return False
        # Once the bank is closed, select the inventory tab again with a mouse
        # click on the next loop so the player's backpack stays visible.
        self._inventory_tab_next_at = 0.0
        self.bank_return_home = home_xy
        if not self.ctx.sleep(self.rng.uniform(0.35, 0.65)):
            return False
        self.log(
            f"banking: inventory deposited - web-walking back to "
            f"{self.home_label} ({home_xy[0]:.0f},{home_xy[1]:.0f})"
        )
        if not self._walk_home(home_xy, snapshot):
            self.log(
                f"banking: failed to walk back to the {self.home_label} - will retry"
            )
            return False
        self.bank_return_home = None
        self._retry_bank = None
        self._on_bank_trip_returned()
        self.log(
            f"bank trip finished (auto {bank.key}, "
            f"{time.monotonic() - started:.0f}s) - "
            f"resuming {self.activity_label}"
        )
        return True

    def _try_bank(self, snapshot: FeedSnapshot) -> bool:
        if not self.bank_when_full:
            return False
        now = time.monotonic()
        if now < self.bank_retry_at:
            return False
        if self.bank_return_home is not None:
            return self._resume_walk_home()
        inventory = getattr(snapshot, "inventory", None)
        if inventory is None or not getattr(inventory, "full", False):
            return False
        player = getattr(snapshot, "player", None)
        if player is None or not snapshot.logged_in:
            return False
        if int(getattr(player, "plane", 0)) != 0:
            if not self._bank_disabled_logged:
                self._bank_disabled_logged = True
                self.log(
                    "banking: auto-bank only supports ground-floor areas - "
                    "banking disabled"
                )
            return False
        if self.home is None:
            self.home = (
                float(player.world_x),
                float(player.world_y),
                int(player.plane),
            )
        if int(self.home[2]) != 0:
            self.log("banking: start plane is not ground floor - aborting trip")
            self.bank_retry_at = now + 30.0
            return False
        home_xy = (float(self.home[0]), float(self.home[1]))
        reach = getattr(snapshot, "reach", None)
        if self._retry_bank is not None:
            bank = self._retry_bank
            distance = math.hypot(
                bank.goal[0] - float(player.world_x),
                bank.goal[1] - float(player.world_y),
            )
            chosen: tuple[AutoBank, float] | None = (bank, distance)
        else:
            chosen = nearest_bank(
                (float(player.world_x), float(player.world_y)),
                tile_reachable=getattr(reach, "tile_reachable", None),
                snapshot=snapshot,
            )
        if chosen is None:
            self.log(
                "banking: Target Lens feed unavailable - cannot pick a nearest bank yet"
            )
            self.bank_retry_at = now + 30.0
            return False
        bank, distance = chosen
        used = int(getattr(inventory, "used", 0) or 0)
        slots = int(getattr(inventory, "slots", 0) or 0)
        self.log(
            f"banking: inventory full ({used}/{slots} slots) - nearest bank "
            f"{bank.name} ({distance:.0f} tiles), dynamic trip"
        )
        if self._run_bank_trip(bank, home_xy):
            self.bank_retry_at = 0.0
            return True
        self.bank_retry_at = time.monotonic() + 30.0
        return False
