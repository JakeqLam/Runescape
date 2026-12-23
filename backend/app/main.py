"""Local API for Vision Studio. Bind to loopback only."""
from __future__ import annotations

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

from .assets import build_assets_router
from .capture import grab_client_area
from .ocr import read_uptext
from .recognition import detect
from .vision import edge_image, encode_frame, fixture_image
from .windows import CaptureError, WindowService, cursor_position
from .workbench import router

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
