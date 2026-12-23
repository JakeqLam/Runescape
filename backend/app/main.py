"""Local API for Vision Studio. Bind to loopback only."""
from __future__ import annotations

import sys
from dataclasses import asdict
from functools import lru_cache
from time import perf_counter
from typing import Literal

import cv2
import numpy as np
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .vision import edge_image, encode_frame, fixture_image
from .windows import Bounds, CaptureError, WindowService
from .workbench import router

app = FastAPI(title="RuneScape Vision Studio", version="0.3.0")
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


class CaptureRequest(BaseModel):
    window_id: str = Field(pattern=r"^[0-9]{1,20}$")
    pid: int = Field(gt=0, le=4294967295)


@app.get("/api/health")
def health():
    return {"status": "ok", "version": "0.3.0", "platform": sys.platform,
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
        bounds = windows().resolve(request.window_id, request.pid)
        if bounds.width * bounds.height > 16_000_000:
            raise CaptureError("Client area exceeds the 16 megapixel preview limit.")
        # MSS captures visible desktop pixels, not occluded window contents.
        import mss

        with mss.MSS() as screen:
            virtual = screen.monitors[0]
            desktop = Bounds(virtual["left"], virtual["top"], virtual["width"], virtual["height"])
            if not bounds.within(desktop):
                raise CaptureError("Client area is outside the visible desktop. Reposition the window.")
            frame = np.asarray(screen.grab(asdict(bounds)))
        image = cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)
        encoded = encode_frame(image, jpeg=True)
        return {**encoded, "bounds": asdict(bounds),
                "elapsed_ms": round((perf_counter() - started) * 1000, 1)}
    except CaptureError as exc:
        raise HTTPException(409, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, f"Capture failed ({type(exc).__name__}).") from exc
