"""Application-specific goblin click interaction built on the generic input layer."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING

from . import coordinates as coords
from .config import (
    DEFAULT_GOBLIN_COOLDOWN_MS,
    DEFAULT_GOBLIN_MIN_CONFIDENCE,
    DEFAULT_GOBLIN_MIN_SIMILARITY,
    DEFAULT_GOBLIN_POLL_MS,
    DEFAULT_GOBLIN_START_DELAY_MS,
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


def resolve_target(windows, window_id: str, pid: int) -> tuple[dict, coords.Bounds]:
    """Validate a target window identity and return its info and client bounds."""
    bounds = windows.resolve(window_id, pid)
    info = {"window_id": window_id, "hwnd": int(window_id), "pid": pid,
            "title": windows.title(window_id)}
    return info, bounds


class GoblinClickService:
    """Rate-limited goblin clicking: capture -> XP watch -> detect -> highest confidence click."""

    def __init__(self, services: AppServices) -> None:
        self.services = services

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

        def pick_fn() -> LoopDecision:
            frame, grab_bounds = svc.grab_client_area(svc.windows(), params.window_id, params.pid)
            xp = svc.detect_xp(frame)
            svc.xp_state.clear()
            svc.xp_state.update(xp)
            if xp["xp_visible"]:
                return LoopDecision.inactive("XP visible in XP tracker — script inactive")
            result = svc.detect(frame, min_confidence=params.min_confidence)
            detections = [d for d in result["detections"] if d["similarity"] >= params.min_similarity]
            if not detections:
                return LoopDecision.wait()
            best = max(detections, key=lambda d: (d["confidence"], d["similarity"]))
            x0, y0, x1, y1 = best["bbox"]
            cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
            bounds = coords.Bounds(grab_bounds.left, grab_bounds.top, grab_bounds.width, grab_bounds.height)
            client = coords.image_to_client(coords.Point(cx, cy), coords.Size(frame.shape[1], frame.shape[0]), bounds)
            desktop = coords.client_to_desktop(client, bounds)
            return LoopDecision.click({
                "bbox": [x0, y0, x1, y1], "confidence": best["confidence"],
                "asset_id": best["asset_id"], "similarity": best["similarity"],
                "client": {"x": round(client.x, 2), "y": round(client.y, 2)},
                "desktop": {"x": round(desktop.x, 2), "y": round(desktop.y, 2)},
                "bounds": asdict(grab_bounds), "image_size": [frame.shape[1], frame.shape[0]],
            })

        def click_fn(target: dict) -> dict:
            desktop = (target["desktop"]["x"], target["desktop"]["y"])
            resolved = {
                "client": target["client"], "desktop": target["desktop"],
                "image": {"x": round((target["bbox"][0] + target["bbox"][2]) / 2.0, 2),
                          "y": round((target["bbox"][1] + target["bbox"][3]) / 2.0, 2)},
            }
            info["title"] = svc.windows().title(params.window_id)
            return svc.input.perform("click", target=info, hwnd=hwnd, desktop=desktop, button="left",
                                     duration_ms=0, resolved=resolved, allow_unfocused=False)

        status = svc.runner.start(
            cooldown_ms=params.cooldown_ms, max_clicks=params.max_clicks,
            pick_fn=pick_fn, click_fn=click_fn, poll_ms=params.poll_ms,
            start_delay_ms=params.start_delay_ms)
        return {"ok": True, **status, "dry_run": dry_run, "backend": backend,
                "min_confidence": params.min_confidence, "min_similarity": params.min_similarity,
                "cooldown_ms": params.cooldown_ms}

    def status(self) -> dict:
        svc = self.services
        return {"runner": svc.runner.status().as_dict(), "input": svc.input.state(),
                "xp": dict(svc.xp_state)}

    def stop(self) -> dict:
        svc = self.services
        svc.runner.stop()
        svc.input.release_all()
        return {"ok": True, **svc.runner.status().as_dict(), "input": svc.input.state()}


__all__ = ["CaptureError", "GoblinClickService", "GoblinLoopParams", "resolve_target"]
