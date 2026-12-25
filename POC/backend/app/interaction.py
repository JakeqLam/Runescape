"""Application-specific goblin click interaction built on the generic input layer."""
from __future__ import annotations

import random
import threading
import time
from collections import deque
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING

from . import coordinates as coords
from .config import (
    DEFAULT_ANCHOR_TIMEOUT_MS,
    DEFAULT_AUTO_RESUME,
    DEFAULT_BREAK_MAX_DURATION_MS,
    DEFAULT_BREAK_MAX_INTERVAL_MS,
    DEFAULT_BREAK_MIN_DURATION_MS,
    DEFAULT_BREAK_MIN_INTERVAL_MS,
    DEFAULT_BREAKS_ENABLED,
    DEFAULT_GOBLIN_COMBAT_QUIET_MS,
    DEFAULT_GOBLIN_COOLDOWN_MS,
    DEFAULT_GOBLIN_KILL_XP,
    DEFAULT_GOBLIN_MAX_GATE_ATTEMPTS,
    DEFAULT_GOBLIN_MIN_CONFIDENCE,
    DEFAULT_GOBLIN_MIN_SIMILARITY,
    DEFAULT_GOBLIN_POLL_MS,
    DEFAULT_GOBLIN_START_DELAY_MS,
    DEFAULT_HOVER_SETTLE_MS,
    DEFAULT_LOOT_BONES,
    DEFAULT_LOOT_MAX_CANDIDATES,
    DEFAULT_LOOT_TIMEOUT_MS,
    DEFAULT_REQUIRE_UPTEXT,
    DEFAULT_RESUME_POLL_THROTTLE_MS,
    DEFAULT_RESUME_QUIET_MS,
)
from .input import InputError, LoopDecision
from .windows import CaptureError

if TYPE_CHECKING:
    from .services import AppServices


@dataclass(frozen=True)
class GoblinLoopParams:
    window_id: str
    pid: int
    min_confidence: float = DEFAULT_GOBLIN_MIN_CONFIDENCE
    min_similarity: float = DEFAULT_GOBLIN_MIN_SIMILARITY
    cooldown_ms: int = DEFAULT_GOBLIN_COOLDOWN_MS
    max_clicks: int | None = None
    poll_ms: int = DEFAULT_GOBLIN_POLL_MS
    start_delay_ms: int = DEFAULT_GOBLIN_START_DELAY_MS
    require_uptext: bool = DEFAULT_REQUIRE_UPTEXT
    hover_settle_ms: int = DEFAULT_HOVER_SETTLE_MS
    max_gate_attempts: int = DEFAULT_GOBLIN_MAX_GATE_ATTEMPTS
    goblin_kill_xp: int = DEFAULT_GOBLIN_KILL_XP
    combat_quiet_ms: int = DEFAULT_GOBLIN_COMBAT_QUIET_MS
    breaks_enabled: bool = DEFAULT_BREAKS_ENABLED
    break_min_interval_ms: int = DEFAULT_BREAK_MIN_INTERVAL_MS
    break_max_interval_ms: int = DEFAULT_BREAK_MAX_INTERVAL_MS
    break_min_duration_ms: int = DEFAULT_BREAK_MIN_DURATION_MS
    break_max_duration_ms: int = DEFAULT_BREAK_MAX_DURATION_MS
    loot_bones: bool = DEFAULT_LOOT_BONES
    loot_timeout_ms: int = DEFAULT_LOOT_TIMEOUT_MS
    loot_max_candidates: int = DEFAULT_LOOT_MAX_CANDIDATES
    auto_resume: bool = DEFAULT_AUTO_RESUME
    resume_quiet_ms: int = DEFAULT_RESUME_QUIET_MS
    anchor_client_x: int | None = None
    anchor_client_y: int | None = None
    anchor_timeout_ms: int = DEFAULT_ANCHOR_TIMEOUT_MS


class GoblinSession:
    """Thread-safe session stats and live feed for the goblin click loop."""

    def __init__(self, kill_xp: int = DEFAULT_GOBLIN_KILL_XP) -> None:
        self.lock = threading.RLock()
        self.feed: deque[dict] = deque(maxlen=120)
        self._seq = 0
        self.reset(kill_xp)

    def reset(self, kill_xp: int = DEFAULT_GOBLIN_KILL_XP) -> None:
        with self.lock:
            self.started_at = time.time()
            self.attacks = 0
            self.plans = 0
            self.gate_attempts = 0
            self.gate_rejected = 0
            self.gate_matched = 0
            self.xp_base: int | None = None
            self.xp_current: int | None = None
            self.xp_gained = 0
            self.kills = 0
            self.kill_xp = max(1, int(kill_xp))
            self.breaks_taken = 0
            self.break_active = False
            self.break_until: float | None = None
            self.looted_bones = 0
            self.loot_misses = 0
            self.feed.clear()
            self._seq = 0

    def _event_locked(self, kind: str, message: str, **data) -> dict:
        self._seq += 1
        event = {"seq": self._seq, "time": time.time(), "type": kind, "message": message, **data}
        self.feed.append(event)
        return event

    def event(self, kind: str, message: str, **data) -> dict:
        with self.lock:
            return self._event_locked(kind, message, **data)

    def record_xp(self, value: int) -> int:
        with self.lock:
            if self.xp_base is None:
                self.xp_base = value
                self.xp_current = value
                return 0
            if value < (self.xp_current or 0):
                self.xp_base = value
                self.xp_current = value
                self.xp_gained = 0
                self.kills = 0
                self._event_locked("xp_reset", f"XP tracker reset (baseline {value})", value=value)
                return 0
            previous = self.xp_current or value
            self.xp_current = value
            gained = max(0, value - self.xp_base)
            self.xp_gained = gained
            if value != previous:
                delta = value - previous
                self._event_locked("xp_gain", f"XP +{delta} (session +{gained})",
                                   delta=delta, total=gained, raw_total=value)
            kills = gained // self.kill_xp
            new_kills = 0
            if kills > self.kills:
                new_kills = kills - self.kills
                self.kills = kills
                self._event_locked("kill", f"Goblin killed (est.) #{kills} ? session +{gained} XP",
                                   kills=kills, xp_gained=gained)
            return new_kills

    def record_gate(self, matched: bool) -> None:
        with self.lock:
            self.gate_attempts += 1
            if matched:
                self.gate_matched += 1
            else:
                self.gate_rejected += 1

    def start_break(self, duration_ms: int, until_epoch: float) -> None:
        with self.lock:
            self.break_active = True
            self.break_until = until_epoch
            self.breaks_taken += 1
            self._event_locked("break_start", f"Human-like break for {duration_ms / 1000.0:.1f}s",
                               duration_ms=duration_ms, until=until_epoch)

    def end_break(self) -> None:
        with self.lock:
            self.break_active = False
            self.break_until = None
            self._event_locked("break_end", "Break over ? resuming")

    def record_loot(self, item: str, bbox: list[int] | None = None,
                    desktop: tuple[float, float] | None = None) -> None:
        with self.lock:
            if str(item).lower() == "bones":
                self.looted_bones += 1
            self._event_locked("loot", f"Looted {item}",
                               item=item, bbox=bbox,
                               desktop=None if desktop is None else {"x": desktop[0], "y": desktop[1]})

    def record_loot_miss(self) -> None:
        with self.lock:
            self.loot_misses += 1
            self._event_locked("loot_miss", "No lootable bones found before timeout")

    def record_attack(self, target: dict, gate_attempts: int = 1) -> None:
        with self.lock:
            self.attacks += 1
            self._event_locked(
                "attack",
                f"Attacked {target.get('asset_id', '?')} (conf {float(target.get('confidence', 0.0)):.1f}, "
                f"gate try {gate_attempts})",
                asset_id=target.get("asset_id"), confidence=target.get("confidence"),
                gate_attempts=gate_attempts, desktop=target.get("desktop"))

    def snapshot(self) -> dict:
        with self.lock:
            return {
                "started_at": self.started_at,
                "attacks": self.attacks,
                "plans": self.plans,
                "gate_attempts": self.gate_attempts,
                "gate_rejected": self.gate_rejected,
                "gate_matched": self.gate_matched,
                "xp_base": self.xp_base,
                "xp_current": self.xp_current,
                "xp_gained": self.xp_gained,
                "kills": self.kills,
                "kill_xp": self.kill_xp,
                "breaks_taken": self.breaks_taken,
                "break_active": self.break_active,
                "break_until": self.break_until,
                "looted_bones": self.looted_bones,
                "loot_misses": self.loot_misses,
                "feed": list(self.feed)[-80:],
            }


def resolve_target(windows, window_id: str, pid: int) -> tuple[dict, coords.Bounds]:
    """Validate a target window identity and return its info and client bounds."""
    bounds = windows.resolve(window_id, pid)
    info = {"window_id": window_id, "hwnd": int(window_id), "pid": pid,
            "title": windows.title(window_id)}
    return info, bounds


def is_attack_uptext(result: dict) -> bool:
    """True when OCR detected the 'Attack Goblin' UpText option."""
    if result.get("attack_goblin"):
        return True
    text = str(result.get("text") or "").lower()
    return "attack" in text and "goblin" in text


class GoblinClickService:
    """Rate-limited goblin clicking: capture -> XP watch -> detect -> UpText gate -> click."""

    def __init__(self, services: AppServices, rng: random.Random | None = None) -> None:
        self.services = services
        self._rng = rng or random.Random()
        self.last_gate: dict | None = None
        self.last_anchor: dict | None = None
        self._xp_clear_since: float | None = None
        self._last_resume_check: float | None = None
        self._no_target_since: float | None = None
        self._last_xp_watch: float | None = None
        self._last_gate_reject_feed: float | None = None
        self._auto_resume = DEFAULT_AUTO_RESUME
        self._break_until: float | None = None
        self._next_break_at: float | None = None
        self._loot_enabled = False
        self._loot_timeout_ms = DEFAULT_LOOT_TIMEOUT_MS
        self._loot_max_candidates = DEFAULT_LOOT_MAX_CANDIDATES
        self._pending_loot = 0
        self._loot_deadline: float | None = None
        self._hold_target = False
        self._last_attack_at: float | None = None
        self._last_xp_change_at: float | None = None
        self._last_xp_seen: int | None = None
        self._session = GoblinSession(DEFAULT_GOBLIN_KILL_XP)

    def _reset_state(self) -> None:
        self.last_gate = None
        self.last_anchor = None
        self._xp_clear_since = None
        self._last_resume_check = None
        self._no_target_since = None
        self._last_xp_watch = None
        self._last_gate_reject_feed = None
        self._break_until = None
        self._next_break_at = None
        self._pending_loot = 0
        self._loot_deadline = None
        self._hold_target = False
        self._last_attack_at = None
        self._last_xp_change_at = None
        self._last_xp_seen = None

    def _schedule_next_break(self, now: float, params: GoblinLoopParams) -> None:
        if not params.breaks_enabled:
            self._next_break_at = None
            return
        low = max(100, min(params.break_min_interval_ms, params.break_max_interval_ms))
        high = max(low, max(params.break_min_interval_ms, params.break_max_interval_ms))
        self._next_break_at = now + self._rng.randint(low, high) / 1000.0

    def _break_gate(self, params: GoblinLoopParams) -> bool:
        """Return True while a human-like break is active (blocks captures/clicks)."""
        now = time.monotonic()
        if self._break_until is not None:
            if now < self._break_until:
                return True
            self._break_until = None
            self._session.end_break()
            self._schedule_next_break(now, params)
            return False
        if self._next_break_at is not None and now >= self._next_break_at:
            low = max(0, min(params.break_min_duration_ms, params.break_max_duration_ms))
            high = max(low, max(params.break_min_duration_ms, params.break_max_duration_ms))
            duration_ms = self._rng.randint(low, high)
            if duration_ms <= 0:
                self._schedule_next_break(now, params)
                return False
            self._break_until = now + duration_ms / 1000.0
            self._session.start_break(duration_ms, time.time() + duration_ms / 1000.0)
            return True
        return False

    def _sample_xp(self, frame) -> None:
        reader = getattr(self.services, "read_xp_total", None)
        if reader is None:
            return
        try:
            result = reader(frame)
        except Exception:  # noqa: BLE001 - diagnostics must never stop gameplay
            return
        if isinstance(result, dict) and result.get("found") and isinstance(result.get("value"), (int, float)):
            value = int(result["value"])
            if self._last_xp_seen is not None and value != self._last_xp_seen:
                self._last_xp_change_at = time.monotonic()
            self._last_xp_seen = value
            new_kills = self._session.record_xp(value)
            if new_kills > 0 and self._loot_enabled:
                self._pending_loot += new_kills

    def session_state(self) -> dict:
        return self._session.snapshot()

    def start(self, params: GoblinLoopParams) -> dict:
        svc = self.services
        info, _bounds = resolve_target(svc.windows(), params.window_id, params.pid)
        with svc.input.lock:
            dry_run = svc.input.dry_run
            backend = svc.input.backend
        if not dry_run and not svc.input.armed:
            raise InputError("Real clicking requires arming: disable dry-run and arm input first.")
        hwnd = int(params.window_id)
        svc.xp_state.clear()
        self._reset_state()
        self._auto_resume = params.auto_resume
        self._session.reset(params.goblin_kill_xp)
        self._session.event("start", f"Loop started (cooldown {params.cooldown_ms} ms, "
                                     f"gate {'on' if params.require_uptext else 'off'})")
        self._loot_enabled = bool(params.loot_bones)
        self._loot_timeout_ms = max(100, int(params.loot_timeout_ms))
        self._loot_max_candidates = max(1, int(params.loot_max_candidates))
        self._schedule_next_break(time.monotonic(), params)

        def try_loot(frame, grab_bounds) -> bool:
            if not self._loot_enabled or self._pending_loot <= 0 or dry_run:
                return False
            now = time.monotonic()
            if self._loot_deadline is None:
                self._loot_deadline = now + self._loot_timeout_ms / 1000.0
            if now > self._loot_deadline:
                self._pending_loot = 0
                self._loot_deadline = None
                self._hold_target = False
                self._session.record_loot_miss()
                return False
            detector = getattr(svc, "detect_bones", None)
            if detector is None:
                return False
            try:
                candidates = list(detector(frame))[:self._loot_max_candidates]
            except Exception:  # noqa: BLE001 - diagnostics must not stop gameplay
                candidates = []
            if not candidates:
                return False
            bounds = coords.Bounds(grab_bounds.left, grab_bounds.top, grab_bounds.width, grab_bounds.height)
            for candidate in candidates:
                x0, y0, x1, y1 = candidate["bbox"]
                cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
                client = coords.image_to_client(
                    coords.Point(cx, cy), coords.Size(frame.shape[1], frame.shape[0]), bounds)
                desktop = coords.client_to_desktop(client, bounds)
                resolved = {
                    "image": {"x": round(cx, 2), "y": round(cy, 2)},
                    "client": {"x": round(client.x, 2), "y": round(client.y, 2)},
                    "desktop": {"x": round(desktop.x, 2), "y": round(desktop.y, 2)},
                }
                info["title"] = svc.windows().title(params.window_id)
                with svc.input.lock:
                    active_backend = svc.input.backend
                hover_backend = "desktop" if active_backend == "window" else None
                svc.input.perform("hover", target=info, hwnd=hwnd,
                                  desktop=(desktop.x, desktop.y),
                                  duration_ms=params.hover_settle_ms,
                                  resolved=resolved, allow_unfocused=False,
                                  backend_override=hover_backend)
                gate_frame, _ = svc.grab_client_area(svc.windows(), params.window_id, params.pid)
                gate = svc.read_uptext(gate_frame)
                if not gate.get("take_item"):
                    continue
                result = svc.input.perform("click", target=info, hwnd=hwnd,
                                           desktop=(desktop.x, desktop.y), button="left",
                                           duration_ms=0, resolved=resolved, allow_unfocused=False)
                if result.get("sent"):
                    item = gate.get("loot_item") or "Bones"
                    self._session.record_loot(item, candidate.get("bbox"),
                                              (round(desktop.x, 2), round(desktop.y, 2)))
                    self._pending_loot = max(0, self._pending_loot - 1)
                    if self._pending_loot == 0:
                        self._loot_deadline = None
                        self._hold_target = False
                    return True
            return False

        def pick_fn() -> LoopDecision:
            nonlocal info
            if self._break_gate(params):
                return LoopDecision.wait()
            frame, grab_bounds = svc.grab_client_area(svc.windows(), params.window_id, params.pid)
            self._sample_xp(frame)
            if not dry_run and params.loot_bones and try_loot(frame, grab_bounds):
                return LoopDecision.wait()
            if not dry_run and self._hold_target:
                last_activity = max(self._last_attack_at or 0.0, self._last_xp_change_at or 0.0)
                if time.monotonic() - last_activity < params.combat_quiet_ms / 1000.0:
                    return LoopDecision.wait()
                self._hold_target = False
            xp = svc.detect_xp(frame)
            svc.xp_state.clear()
            svc.xp_state.update(xp)
            if xp["xp_visible"]:
                self._xp_clear_since = None
                self._no_target_since = None
                return LoopDecision.inactive("XP visible in XP tracker — script inactive")
            result = svc.detect(frame, min_confidence=params.min_confidence)
            detections = [d for d in result["detections"] if d["similarity"] >= params.min_similarity]
            bounds = coords.Bounds(grab_bounds.left, grab_bounds.top, grab_bounds.width, grab_bounds.height)
            if not detections:
                self._maybe_walk_anchor(params, bounds, info, hwnd)
                return LoopDecision.wait()
            self._no_target_since = None
            candidates = sorted(detections, key=lambda d: (d["confidence"], d["similarity"]),
                                reverse=True)
            # In real gated mode inspect several top candidates so one scenery false positive
            # cannot stall the poll while a lower-ranked candidate is a real goblin. Dry-run and
            # ungated mode keep the single top candidate to remain cheap/deterministic.
            scan_limit = max(1, int(params.max_gate_attempts))
            if dry_run or not params.require_uptext:
                scan_limit = 1
            gate_candidates = candidates[:scan_limit]
            gated_attempts = 0
            for attempt_index, best in enumerate(gate_candidates, start=1):
                x0, y0, x1, y1 = best["bbox"]
                cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
                client = coords.image_to_client(
                    coords.Point(cx, cy), coords.Size(frame.shape[1], frame.shape[0]), bounds)
                desktop = coords.client_to_desktop(client, bounds)
                resolved = {
                    "image": {"x": round(cx, 2), "y": round(cy, 2)},
                    "client": {"x": round(client.x, 2), "y": round(client.y, 2)},
                    "desktop": {"x": round(desktop.x, 2), "y": round(desktop.y, 2)},
                }
                if params.require_uptext:
                    info["title"] = svc.windows().title(params.window_id)
                    gate_frame = frame
                    if not dry_run:
                        with svc.input.lock:
                            active_backend = svc.input.backend
                        # RuneLite ignores window-targeted mouse-move messages for UpText
                        # hover, so keep the read-only gate hover on the desktop cursor
                        # while actual button clicks use the configured backend.
                        hover_backend = "desktop" if active_backend == "window" else None
                        svc.input.perform("hover", target=info, hwnd=hwnd,
                                          desktop=(desktop.x, desktop.y),
                                          duration_ms=params.hover_settle_ms,
                                          resolved=resolved, allow_unfocused=False,
                                          backend_override=hover_backend)
                        gate_frame, _ = svc.grab_client_area(
                            svc.windows(), params.window_id, params.pid)
                    gate = svc.read_uptext(gate_frame)
                    ok = is_attack_uptext(gate)
                    gated_attempts = attempt_index
                    self._session.record_gate(ok)
                    self.last_gate = {
                        "ok": bool(ok), "text": gate.get("text", ""),
                        "attack_goblin": bool(gate.get("attack_goblin")),
                        "confidence": float(gate.get("confidence", 0.0)), "at": time.time(),
                        "attempts": attempt_index, "max_attempts": len(gate_candidates),
                        "bbox": [x0, y0, x1, y1],
                    }
                    if not ok:
                        continue
                return LoopDecision.click({
                    "bbox": [x0, y0, x1, y1], "confidence": best["confidence"],
                    "asset_id": best["asset_id"], "similarity": best["similarity"],
                    "client": {"x": round(client.x, 2), "y": round(client.y, 2)},
                    "desktop": {"x": round(desktop.x, 2), "y": round(desktop.y, 2)},
                    "bounds": asdict(grab_bounds), "image_size": [frame.shape[1], frame.shape[0]],
                    "gate_attempts": attempt_index,
                })
            if gated_attempts:
                now = time.monotonic()
                if (self._last_gate_reject_feed is None
                        or now - self._last_gate_reject_feed >= 2.0):
                    self._last_gate_reject_feed = now
                    self._session.event("gate_reject",
                                        f"UpText gate rejected {gated_attempts} candidate(s)",
                                        attempts=gated_attempts)
            return LoopDecision.wait()

        def click_fn(target: dict) -> dict:
            desktop = (target["desktop"]["x"], target["desktop"]["y"])
            resolved = {
                "client": target["client"], "desktop": target["desktop"],
                "image": {"x": round((target["bbox"][0] + target["bbox"][2]) / 2.0, 2),
                          "y": round((target["bbox"][1] + target["bbox"][3]) / 2.0, 2)},
            }
            info["title"] = svc.windows().title(params.window_id)
            with svc.input.lock:
                active_backend = svc.input.backend
            if active_backend == "window":
                # RuneLite AWT hit-tests using the OS cursor position; move the pointer
                # smoothly to the target before delivering the window-targeted click.
                svc.input.perform("move", target=info, hwnd=hwnd, desktop=desktop,
                                  duration_ms=0, resolved=resolved, allow_unfocused=False,
                                  backend_override="desktop")
            result = svc.input.perform("click", target=info, hwnd=hwnd, desktop=desktop, button="left",
                                       duration_ms=0, resolved=resolved, allow_unfocused=False)
            if result.get("sent"):
                self._session.record_attack(target, int(target.get("gate_attempts", 1)))
                self._hold_target = True
                self._last_attack_at = time.monotonic()
                self._last_xp_change_at = self._last_attack_at
            else:
                with self._session.lock:
                    self._session.plans += 1
            return result

        def resume_fn() -> bool:
            if not params.auto_resume:
                return False
            now = time.monotonic()
            if (self._last_resume_check is not None
                    and (now - self._last_resume_check) * 1000 < DEFAULT_RESUME_POLL_THROTTLE_MS):
                return False
            self._last_resume_check = now
            frame, _ = svc.grab_client_area(svc.windows(), params.window_id, params.pid)
            self._sample_xp(frame)
            xp = svc.detect_xp(frame)
            svc.xp_state.clear()
            svc.xp_state.update(xp)
            if xp["xp_visible"]:
                self._xp_clear_since = None
                return False
            if self._xp_clear_since is None:
                self._xp_clear_since = now
                return False
            if (now - self._xp_clear_since) * 1000 >= params.resume_quiet_ms:
                self._xp_clear_since = None
                return True
            return False

        def watch_fn() -> str | None:
            now = time.monotonic()
            if (self._last_xp_watch is not None
                    and (now - self._last_xp_watch) * 1000 < 350):
                return None
            self._last_xp_watch = now
            frame, _ = svc.grab_client_area(svc.windows(), params.window_id, params.pid)
            self._sample_xp(frame)
            xp = svc.detect_xp(frame)
            svc.xp_state.clear()
            svc.xp_state.update(xp)
            if xp["xp_visible"]:
                return "XP visible in XP tracker ? script inactive"
            return None

        status = svc.runner.start(
            cooldown_ms=params.cooldown_ms, max_clicks=params.max_clicks,
            pick_fn=pick_fn, click_fn=click_fn, poll_ms=params.poll_ms,
            start_delay_ms=params.start_delay_ms, resume_fn=resume_fn, watch_fn=watch_fn)
        return {"ok": True, **status, "dry_run": dry_run, "backend": backend,
                "min_confidence": params.min_confidence, "min_similarity": params.min_similarity,
                "cooldown_ms": params.cooldown_ms, "require_uptext": params.require_uptext,
                "max_gate_attempts": max(1, int(params.max_gate_attempts)),
                "auto_resume": params.auto_resume, "resume_quiet_ms": params.resume_quiet_ms,
                "combat_quiet_ms": params.combat_quiet_ms,
                "breaks_enabled": params.breaks_enabled,
                "break_min_interval_ms": params.break_min_interval_ms,
                "break_max_interval_ms": params.break_max_interval_ms,
                "break_min_duration_ms": params.break_min_duration_ms,
                "break_max_duration_ms": params.break_max_duration_ms,
                "loot_bones": params.loot_bones,
                "loot_timeout_ms": params.loot_timeout_ms,
                "loot_max_candidates": params.loot_max_candidates,
                "anchor": ([params.anchor_client_x, params.anchor_client_y]
                           if params.anchor_client_x is not None and params.anchor_client_y is not None else None),
                "session": self._session.snapshot()}

    def _maybe_walk_anchor(self, params: GoblinLoopParams, bounds: coords.Bounds,
                           info: dict, hwnd: int) -> None:
        if params.anchor_client_x is None or params.anchor_client_y is None:
            return
        svc = self.services
        now = time.monotonic()
        if self._no_target_since is None:
            self._no_target_since = now
            return
        if (now - self._no_target_since) * 1000 < params.anchor_timeout_ms:
            return
        ax, ay = params.anchor_client_x, params.anchor_client_y
        if not (0 <= ax < bounds.width and 0 <= ay < bounds.height):
            self._no_target_since = now
            return
        desktop = coords.client_to_desktop(coords.Point(ax, ay), bounds)
        resolved = {
            "client": {"x": float(ax), "y": float(ay)},
            "desktop": {"x": round(desktop.x, 2), "y": round(desktop.y, 2)},
        }
        info["title"] = svc.windows().title(params.window_id)
        try:
            svc.input.perform("click", target=info, hwnd=hwnd,
                              desktop=(desktop.x, desktop.y), button="left",
                              duration_ms=0, resolved=resolved, allow_unfocused=False)
        finally:
            self._no_target_since = time.monotonic()
            self.last_anchor = {"client": resolved["client"], "at": time.time()}

    def status(self) -> dict:
        svc = self.services
        return {"runner": svc.runner.status().as_dict(), "input": svc.input.state(),
                "xp": dict(svc.xp_state), "uptext_gate": self.last_gate,
                "anchor": self.last_anchor, "session": self._session.snapshot(),
                "resume_policy": {"auto_resume": self._auto_resume,
                                  "xp_clear_since": self._xp_clear_since}}

    def stop(self) -> dict:
        svc = self.services
        svc.runner.stop()
        svc.input.release_all()
        self._break_until = None
        self._pending_loot = 0
        self._loot_deadline = None
        self._hold_target = False
        self._session.break_active = False
        self._session.break_until = None
        self._session.event("stop", "Loop stopped")
        return {"ok": True, **svc.runner.status().as_dict(), "input": svc.input.state(),
                "session": self._session.snapshot()}


__all__ = ["CaptureError", "GoblinClickService", "GoblinLoopParams", "GoblinSession",
           "is_attack_uptext", "resolve_target"]
