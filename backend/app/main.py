"""Local API for Vision Studio. Bind to loopback only."""
from __future__ import annotations

import ctypes
import sys
from dataclasses import asdict
from functools import lru_cache
from time import perf_counter
from typing import Literal

import cv2
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import coordinates as coords
from .assets import build_assets_router
from .capture import grab_client_area
from .input import ClickLoopRunner, InputError, InputManager, foreground_window
from .ocr import read_uptext
from .recognition import detect
from .vision import edge_image, encode_frame, fixture_image
from .windows import Bounds as WindowBounds
from .windows import CaptureError, WindowService, cursor_position
from .workbench import router
from .xp_watch import detect_xp

app = FastAPI(title="RuneScape Vision Studio", version="0.4.1")
app.include_router(router)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])


@app.middleware("http")
async def local_api(request: Request, call_next):
    # Cross-origin browser pages must not be able to initiate capture.
    origin = request.headers.get("origin")
    if origin and origin not in {"http://localhost:5173", "http://127.0.0.1:5173",
                                 "http://localhost:8000", "http://127.0.0.1:8000"}:
        return JSONResponse({"detail": "Only the local Vision Studio origin is allowed."}, 403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


@lru_cache(maxsize=1)
def windows() -> WindowService:
    return WindowService()


INPUT = InputManager()
RUNNER = ClickLoopRunner()
LAST_XP: dict = {}


app.include_router(build_assets_router(lambda: windows()))


class CaptureRequest(BaseModel):
    window_id: str = Field(pattern=r"^[0-9]{1,20}$")
    pid: int = Field(gt=0, le=4294967295)
    recognize: bool = False


@app.get("/api/health")
def health():
    return {"status": "ok", "version": "0.4.1", "platform": sys.platform,
            "desktop_capture": sys.platform == "win32", "opencv": cv2.__version__}


@app.get("/api/windows")
def list_windows():
    try:
        return {"windows": [asdict(window) for window in windows().enumerate()]}
    except CaptureError as exc:
        raise HTTPException(503, str(exc)) from exc


@app.get("/api/fixtures")
def fixtures():
    return {"fixtures": [{"id": "goblin", "name": "Goblin"}]}


@app.get("/api/fixtures/goblin")
def goblin(mode: Literal["source", "edges"] = "source"):
    started = perf_counter()
    image = fixture_image()
    if mode == "edges":
        image = edge_image(image)
    return {**encode_frame(image), "mode": mode,
            "elapsed_ms": round((perf_counter() - started) * 1000, 1)}


@app.post("/api/capture")
def capture(request: CaptureRequest):
    started = perf_counter()
    try:
        image, bounds = grab_client_area(windows(), request.window_id, request.pid)
        capture_ms = (perf_counter() - started) * 1000
        payload = {"bounds": asdict(bounds)}
        recognition_ms = ocr_ms = 0.0
        if request.recognize:
            t = perf_counter()
            result = detect(image)
            recognition_ms = (perf_counter() - t) * 1000
            t = perf_counter()
            uptext = read_uptext(image)
            ocr_ms = (perf_counter() - t) * 1000
            cursor = None
            pos = cursor_position()
            if pos is not None:
                rx, ry = pos[0] - bounds.left, pos[1] - bounds.top
                cursor = {"x": rx, "y": ry,
                          "inside": 0 <= rx < bounds.width and 0 <= ry < bounds.height}
            payload.update({
                "detections": result["detections"],
                "detection_count": len(result["detections"]),
                "recognition_ms": round(result["timings"].get("total_ms", recognition_ms), 1),
                "recognition_timings": result["timings"],
                "ocr": uptext,
                "ocr_ms": round(ocr_ms, 1),
                "cursor": cursor,
            })
        t = perf_counter()
        encoded = encode_frame(image, jpeg=True)
        encode_ms = (perf_counter() - t) * 1000
        payload.update(encoded)
        payload.update({
            "capture_ms": round(capture_ms, 1),
            "encode_ms": round(encode_ms, 1),
            "elapsed_ms": round((perf_counter() - started) * 1000, 1),
        })
        return payload
    except CaptureError as exc:
        raise HTTPException(409, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, f"Capture failed ({type(exc).__name__}).") from exc


# ---------------------------------------------------------------- input layer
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
    min_confidence: float = Field(default=8.0, ge=-100, le=1000)
    min_similarity: float = Field(default=0.0, ge=0, le=1)
    cooldown_ms: int = Field(default=10000, ge=0, le=600000)
    max_clicks: int | None = Field(default=None, ge=1, le=10000)
    poll_ms: int = Field(default=150, ge=10, le=5000)
    start_delay_ms: int = Field(default=0, ge=0, le=60000)


def _target(window_id: str, pid: int) -> tuple[dict, WindowBounds]:
    bounds = windows().resolve(window_id, pid)
    info = {"window_id": window_id, "hwnd": int(window_id), "pid": pid, "title": windows().title(window_id)}
    return info, bounds


def _resolve_point(req: InputPointRequest, bounds: WindowBounds) -> dict:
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


@app.get("/api/input/state")
def input_state():
    fg = foreground_window()
    cursor = cursor_position()
    return {**INPUT.state(), "runner": RUNNER.status(), "xp": LAST_XP, "foreground_hwnd": fg,
            "cursor": None if cursor is None else {"x": cursor[0], "y": cursor[1]},
            "desktop": _desktop_size(), "dpi": coords.dpi_info(fg)}


@app.post("/api/input/config")
def input_config(req: InputConfigRequest):
    try:
        state = INPUT.configure(armed=req.armed, dry_run=req.dry_run, backend=req.backend)
        return {**state, "runner": RUNNER.status()}
    except InputError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.post("/api/input/stop")
def input_stop():
    RUNNER.stop()
    INPUT.configure(armed=False)
    INPUT.release_all()
    return {"ok": True, **INPUT.state(), "runner": RUNNER.status()}


@app.post("/api/input/coordinates")
def input_coordinates(req: InputPointRequest):
    try:
        info, bounds = _target(req.window_id, req.pid)
    except CaptureError as exc:
        raise HTTPException(409, str(exc)) from exc
    resolved = _resolve_point(req, bounds)
    return {"target": info, "bounds": bounds.__dict__, "spaces": resolved,
            "dpi": coords.dpi_info(int(req.window_id))}


@app.post("/api/input/action")
def input_action(req: InputActionRequest):
    try:
        info, bounds = _target(req.window_id, req.pid)
    except CaptureError as exc:
        raise HTTPException(409, str(exc)) from exc
    desktop = start = None
    resolved = {}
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
    with INPUT.lock:
        dry_run = INPUT.dry_run
        backend = INPUT.backend
    try:
        if req.action == "position":
            if dry_run:
                pos = cursor_position() or (0, 0)
                return {"ok": True, "sent": False, "dry_run": True, "position": {"x": pos[0], "y": pos[1]}}
            controller = INPUT._controller("desktop", None)
            pos = controller.position()
            return {"ok": True, "sent": False, "dry_run": False, "position": {"x": pos[0], "y": pos[1]}}
        if req.action == "move_relative":
            if dry_run:
                result = {"ok": True, "sent": False, "dry_run": True, "resolved": resolved}
            else:
                if not INPUT.armed:
                    raise InputError("Input is not armed. Enable arming after leaving dry-run mode.")
                controller = INPUT._controller("desktop", None)
                controller.move_relative(req.dx, req.dy, max(0.0, req.duration_ms) / 1000.0)
                result = {"ok": True, "sent": True, "dry_run": False, "resolved": resolved}
            return {**result, "backend": backend}
        result = INPUT.perform(
            req.action, target=info, hwnd=int(req.window_id), desktop=desktop, start=start,
            button=req.button, amount=req.amount, horizontal=req.horizontal,
            duration_ms=req.duration_ms, resolved=resolved, allow_unfocused=req.allow_unfocused)
        return {**result, "backend": backend, "spaces": resolved}
    except InputError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.get("/api/input/goblin/status")
def goblin_status():
    return {"runner": RUNNER.status(), "input": INPUT.state(), "xp": LAST_XP}


@app.post("/api/input/goblin/start")
def goblin_start(req: GoblinLoopRequest):
    try:
        info, _bounds = _target(req.window_id, req.pid)
    except CaptureError as exc:
        raise HTTPException(409, str(exc)) from exc
    with INPUT.lock:
        dry_run = INPUT.dry_run
        backend = INPUT.backend
    if not dry_run and not INPUT.armed:
        raise HTTPException(409, "Real clicking requires arming: disable dry-run and arm input first.")
    hwnd = int(req.window_id)
    LAST_XP.clear()

    def pick_fn():
        frame, grab_bounds = grab_client_area(windows(), req.window_id, req.pid)
        xp = detect_xp(frame)
        LAST_XP.clear()
        LAST_XP.update(xp)
        if xp["xp_visible"]:
            return {"inactive": "XP visible in XP tracker ? script inactive"}
        result = detect(frame, min_confidence=req.min_confidence)
        detections = [d for d in result["detections"] if d["similarity"] >= req.min_similarity]
        if not detections:
            return None
        best = max(detections, key=lambda d: (d["confidence"], d["similarity"]))
        x0, y0, x1, y1 = best["bbox"]
        cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
        b = coords.Bounds(grab_bounds.left, grab_bounds.top, grab_bounds.width, grab_bounds.height)
        client = coords.image_to_client(coords.Point(cx, cy), coords.Size(frame.shape[1], frame.shape[0]), b)
        desktop = coords.client_to_desktop(client, b)
        return {
            "bbox": [x0, y0, x1, y1], "confidence": best["confidence"],
            "asset_id": best["asset_id"], "similarity": best["similarity"],
            "client": {"x": round(client.x, 2), "y": round(client.y, 2)},
            "desktop": {"x": round(desktop.x, 2), "y": round(desktop.y, 2)},
            "bounds": grab_bounds.__dict__, "image_size": [frame.shape[1], frame.shape[0]],
        }

    def click_fn(target):
        desktop = (target["desktop"]["x"], target["desktop"]["y"])
        resolved = {
            "client": target["client"], "desktop": target["desktop"],
            "image": {"x": round((target["bbox"][0] + target["bbox"][2]) / 2.0, 2),
                      "y": round((target["bbox"][1] + target["bbox"][3]) / 2.0, 2)},
        }
        info["title"] = windows().title(req.window_id)
        return INPUT.perform("click", target=info, hwnd=hwnd, desktop=desktop, button="left",
                             duration_ms=0, resolved=resolved, allow_unfocused=False)

    try:
        status = RUNNER.start(cooldown_ms=req.cooldown_ms, max_clicks=req.max_clicks,
                              pick_fn=pick_fn, click_fn=click_fn, poll_ms=req.poll_ms,
                              start_delay_ms=req.start_delay_ms)
    except InputError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"ok": True, **status, "dry_run": dry_run, "backend": backend,
            "min_confidence": req.min_confidence, "min_similarity": req.min_similarity,
            "cooldown_ms": req.cooldown_ms}


@app.post("/api/input/goblin/stop")
def goblin_stop():
    RUNNER.stop()
    INPUT.release_all()
    return {"ok": True, **RUNNER.status(), "input": INPUT.state()}
