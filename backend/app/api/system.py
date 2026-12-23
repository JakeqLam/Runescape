"""System, fixture and live capture API routes."""
from __future__ import annotations

import sys
from dataclasses import asdict
from time import perf_counter
from typing import Annotated, Literal

import cv2
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..config import APP_VERSION
from ..services import AppServices, get_services
from ..vision import edge_image, encode_frame, fixture_image
from ..windows import CaptureError

router = APIRouter()

Services = Annotated[AppServices, Depends(get_services)]


class CaptureRequest(BaseModel):
    window_id: str = Field(pattern=r"^[0-9]{1,20}$")
    pid: int = Field(gt=0, le=4294967295)
    recognize: bool = False


@router.get("/api/health")
def health():
    return {"status": "ok", "version": APP_VERSION, "platform": sys.platform,
            "desktop_capture": sys.platform == "win32", "opencv": cv2.__version__}


@router.get("/api/windows")
def list_windows(services: Services):
    try:
        return {"windows": [asdict(window) for window in services.windows().enumerate()]}
    except CaptureError as exc:
        raise HTTPException(503, str(exc)) from exc


@router.get("/api/fixtures")
def fixtures():
    return {"fixtures": [{"id": "goblin", "name": "Goblin"}]}


@router.get("/api/fixtures/goblin")
def goblin(mode: Literal["source", "edges"] = "source"):
    started = perf_counter()
    image = fixture_image()
    if mode == "edges":
        image = edge_image(image)
    return {**encode_frame(image), "mode": mode,
            "elapsed_ms": round((perf_counter() - started) * 1000, 1)}


@router.post("/api/capture")
def capture(request: CaptureRequest, services: Services):
    started = perf_counter()
    try:
        image, bounds = services.grab_client_area(services.windows(), request.window_id, request.pid)
        capture_ms = (perf_counter() - started) * 1000
        payload = {"bounds": asdict(bounds)}
        recognition_ms = ocr_ms = 0.0
        if request.recognize:
            t = perf_counter()
            result = services.detect(image)
            recognition_ms = (perf_counter() - t) * 1000
            t = perf_counter()
            uptext = services.read_uptext(image)
            ocr_ms = (perf_counter() - t) * 1000
            cursor = None
            pos = services.cursor_position()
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
