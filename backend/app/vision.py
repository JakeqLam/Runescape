"""Frame encoding and basic OpenCV diagnostics; no desktop input or automation."""
from __future__ import annotations

import base64
from pathlib import Path

import cv2
import numpy as np

FIXTURE_PATH = Path(__file__).resolve().parents[2] / "assets" / "fixtures" / "goblin.webp"


def fixture_image() -> np.ndarray:
    # imdecode avoids Windows path encoding problems.
    image = cv2.imdecode(np.frombuffer(FIXTURE_PATH.read_bytes(), dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise RuntimeError("Cannot decode goblin fixture.")
    return image


def edge_image(image: np.ndarray) -> np.ndarray:
    return cv2.Canny(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY), 50, 150)


def encode_frame(image: np.ndarray, *, jpeg: bool = False) -> dict:
    extension = ".jpg" if jpeg else ".png"
    mime = "image/jpeg" if jpeg else "image/png"
    params = [cv2.IMWRITE_JPEG_QUALITY, 88] if jpeg else []
    ok, encoded = cv2.imencode(extension, image, params)
    if not ok:
        raise RuntimeError("Unable to encode frame.")
    height, width = image.shape[:2]
    return {
        "image": f"data:{mime};base64," + base64.b64encode(encoded).decode("ascii"),
        "width": width,
        "height": height,
    }
