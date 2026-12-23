"""Input diagnostics and goblin interaction API routes."""
from __future__ import annotations

import ctypes
import sys
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import coordinates as coords
from ..config import (
    DEFAULT_GOBLIN_COOLDOWN_MS,
    DEFAULT_GOBLIN_MIN_CONFIDENCE,
    DEFAULT_GOBLIN_MIN_SIMILARITY,
    DEFAULT_GOBLIN_POLL_MS,
    DEFAULT_GOBLIN_START_DELAY_MS,
)
from ..input import InputError, foreground_window
from ..interaction import GoblinLoopParams, resolve_target
from ..services import AppServices, get_services
from ..windows import CaptureError

router = APIRouter()

Services = Annotated[AppServices, Depends(get_services)]


class InputConfigRequest(BaseModel):
    armed: bool | None = None
    dry_run: bool | None = None
    backend: Literal["desktop", "window"] | None = None


class InputPointRequest(BaseModel):
    window_id: str = Field(pattern=r"^[0-9]{1,20}$")
    pid: int = Field(gt=0, le=4294967295)
    space: Literal["preview", "image", "roi", "client", "desktop"] = "image"
    x: float
    y: float
    image_width: int | None = Field(default=None, ge=1, le=100000)
    image_height: int | None = Field(default=None, ge=1, le=100000)
    container_width: int | None = Field(default=None, ge=1, le=100000)
    container_height: int | None = Field(default=None, ge=1, le=100000)
    roi: tuple[int, int, int, int] | None = None


class InputActionRequest(InputPointRequest):
    action: Literal["move", "move_relative", "hover", "click", "double_click", "button_down",
                    "button_up", "scroll", "drag", "release_all", "position"]
    button: Literal["left", "right", "middle"] = "left"
    start_x: float | None = None
    start_y: float | None = None
    start_space: Literal["preview", "image", "roi", "client", "desktop"] = "image"
    dx: float = 0.0
    dy: float = 0.0
    amount: int = 0
    horizontal: bool = False
    duration_ms: float = Field(default=0.0, ge=0, le=60000)
    allow_unfocused: bool = False


class GoblinLoopRequest(BaseModel):
    window_id: str = Field(pattern=r"^[0-9]{1,20}$")
    pid: int = Field(gt=0, le=4294967295)
    min_confidence: float = Field(default=DEFAULT_GOBLIN_MIN_CONFIDENCE, ge=-100, le=1000)
    min_similarity: float = Field(default=DEFAULT_GOBLIN_MIN_SIMILARITY, ge=0, le=1)
    cooldown_ms: int = Field(default=DEFAULT_GOBLIN_COOLDOWN_MS, ge=0, le=600000)
    max_clicks: int | None = Field(default=None, ge=1, le=10000)
    poll_ms: int = Field(default=DEFAULT_GOBLIN_POLL_MS, ge=10, le=5000)
    start_delay_ms: int = Field(default=DEFAULT_GOBLIN_START_DELAY_MS, ge=0, le=60000)


def _resolve_point(req: InputPointRequest, bounds: coords.Bounds) -> dict:
    if req.x is None or req.y is None:
        raise HTTPException(422, "x and y are required.")
    image_w = req.image_width or bounds.width
    image_h = req.image_height or bounds.height
    roi = None
    if req.roi is not None:
        rx, ry, rw, rh = req.roi
        if rw <= 0 or rh <= 0 or not (0 <= rx < image_w and 0 <= ry < image_h and rx + rw <= image_w and ry + rh <= image_h):
            raise HTTPException(422, "ROI outside image.")
        roi = coords.Roi(rx, ry, rw, rh)
    container = None
    if req.container_width and req.container_height:
        container = coords.Size(req.container_width, req.container_height)
    try:
        return coords.resolve_spaces(
            coords.Point(req.x, req.y), req.space,
            image=coords.Size(image_w, image_h),
            container=container,
            bounds=coords.Bounds(bounds.left, bounds.top, bounds.width, bounds.height),
            roi=roi,
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


def _desktop_size() -> dict:
    if sys.platform != "win32":
        return {"width": 0, "height": 0, "monitors": 0}
    user32 = ctypes.windll.user32
    return {"width": int(user32.GetSystemMetrics(78)), "height": int(user32.GetSystemMetrics(79)),
            "monitors": int(user32.GetSystemMetrics(80))}


def _target(services: AppServices, window_id: str, pid: int) -> tuple[dict, coords.Bounds]:
    try:
        return resolve_target(services.windows(), window_id, pid)
    except CaptureError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get("/api/input/state")
def input_state(services: Services):
    fg = foreground_window()
    cursor = services.cursor_position()
    return {**services.input.state(), "runner": services.runner.status().as_dict(),
            "xp": dict(services.xp_state), "foreground_hwnd": fg,
            "cursor": None if cursor is None else {"x": cursor[0], "y": cursor[1]},
            "desktop": _desktop_size(), "dpi": coords.dpi_info(fg)}


@router.post("/api/input/config")
def input_config(req: InputConfigRequest, services: Services):
    try:
        state = services.input.configure(armed=req.armed, dry_run=req.dry_run, backend=req.backend)
        return {**state, "runner": services.runner.status().as_dict()}
    except InputError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/api/input/stop")
def input_stop(services: Services):
    services.runner.stop()
    services.input.configure(armed=False)
    services.input.release_all()
    return {"ok": True, **services.input.state(), "runner": services.runner.status().as_dict()}


@router.post("/api/input/coordinates")
def input_coordinates(req: InputPointRequest, services: Services):
    info, bounds = _target(services, req.window_id, req.pid)
    resolved = _resolve_point(req, bounds)
    return {"target": info, "bounds": bounds.__dict__, "spaces": resolved,
            "dpi": coords.dpi_info(int(req.window_id))}


@router.post("/api/input/action")
def input_action(req: InputActionRequest, services: Services):
    info, bounds = _target(services, req.window_id, req.pid)
    desktop = start = None
    resolved: dict = {}
    if req.action in ("move", "hover", "click", "double_click", "button_down", "button_up", "scroll"):
        resolved = _resolve_point(req, bounds)
        desktop = (resolved["desktop"]["x"], resolved["desktop"]["y"])
    elif req.action == "drag":
        if req.start_x is None or req.start_y is None:
            raise HTTPException(422, "start_x and start_y are required for drag.")
        start_res = _resolve_point(req.model_copy(update={"space": req.start_space, "x": req.start_x, "y": req.start_y}), bounds)
        end_res = _resolve_point(req, bounds)
        resolved = {"start": start_res, "end": end_res}
        start = (start_res["desktop"]["x"], start_res["desktop"]["y"])
        desktop = (end_res["desktop"]["x"], end_res["desktop"]["y"])
    elif req.action == "move_relative":
        resolved = {"dx": req.dx, "dy": req.dy}
        desktop = None
    with services.input.lock:
        backend = services.input.backend
    try:
        if req.action == "position":
            return services.input.position()
        if req.action == "move_relative":
            result = services.input.perform(
                "move_relative", target=info, hwnd=int(req.window_id),
                relative=(req.dx, req.dy), duration_ms=req.duration_ms, resolved=resolved)
            return {"ok": result["ok"], "sent": result["sent"], "dry_run": result["dry_run"],
                    "resolved": resolved, "backend": backend}
        result = services.input.perform(
            req.action, target=info, hwnd=int(req.window_id), desktop=desktop, start=start,
            button=req.button, amount=req.amount, horizontal=req.horizontal,
            duration_ms=req.duration_ms, resolved=resolved, allow_unfocused=req.allow_unfocused)
        return {**result, "backend": backend, "spaces": resolved}
    except InputError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get("/api/input/goblin/status")
def goblin_status(services: Services):
    return services.goblin.status()


@router.post("/api/input/goblin/start")
def goblin_start(req: GoblinLoopRequest, services: Services):
    _target(services, req.window_id, req.pid)
    params = GoblinLoopParams(
        window_id=req.window_id, pid=req.pid, min_confidence=req.min_confidence,
        min_similarity=req.min_similarity, cooldown_ms=req.cooldown_ms,
        max_clicks=req.max_clicks, poll_ms=req.poll_ms, start_delay_ms=req.start_delay_ms,
    )
    try:
        return services.goblin.start(params)
    except InputError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/api/input/goblin/stop")
def goblin_stop(services: Services):
    return services.goblin.stop()
