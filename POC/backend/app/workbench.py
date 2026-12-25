"""Offline image diagnostics with bounded input and explicit pixel coordinates."""
import base64
import binascii
import struct
from time import perf_counter

import cv2
import numpy as np
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .vision import encode_frame, fixture_image

router = APIRouter()


class Analysis(BaseModel):
    image: str | None = Field(default=None, max_length=12_000_000)
    low: tuple[int, int, int] = (0, 0, 0)
    high: tuple[int, int, int] = (179, 255, 255)
    roi: tuple[int, int, int, int] | None = None
    pixel: tuple[int, int] | None = None
    min_area: int = Field(default=10, ge=0, le=16_000_000)


def decode_image(value):
    if value is None:
        return fixture_image()
    try:
        header, payload = value.split(',', 1)
        if header != 'data:image/png;base64':
            raise ValueError('Expected PNG input.')
        raw = base64.b64decode(payload, validate=True)
        if raw[:8] != b'\x89PNG\r\n\x1a\n' or raw[12:16] != b'IHDR':
            raise ValueError('Invalid PNG.')
        width, height = struct.unpack('>II', raw[16:24])
        if not 0 < width * height <= 4_000_000:
            raise ValueError('Image exceeds four megapixels.')
        image = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise ValueError('Cannot decode image.')
        return image
    except (ValueError, binascii.Error, struct.error, cv2.error) as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post('/api/analyze')
def analyze(req: Analysis):
    started = perf_counter()
    image = decode_image(req.image)
    h, w = image.shape[:2]
    if any(not 0 <= a <= b <= limit for a, b, limit in zip(req.low, req.high, (179, 255, 255))):
        raise HTTPException(422, 'Invalid HSV bounds.')
    x, y, rw, rh = req.roi or (0, 0, w, h)
    if not (0 <= x < w and 0 <= y < h and 0 < rw <= w-x and 0 < rh <= h-y):
        raise HTTPException(422, 'ROI outside image.')
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    mask = np.zeros((h, w), np.uint8)
    mask[y:y+rh, x:x+rw] = cv2.inRange(hsv[y:y+rh, x:x+rw], np.array(req.low), np.array(req.high))
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    overlay = image.copy()
    boxes = []
    for contour in sorted(contours, key=cv2.contourArea, reverse=True):
        area = cv2.contourArea(contour)
        if area < req.min_area:
            break
        if len(boxes) >= 200:
            break
        bx, by, bw, bh = cv2.boundingRect(contour)
        boxes.append({'x': bx, 'y': by, 'width': bw, 'height': bh, 'area': area})
        cv2.drawContours(overlay, [contour], -1, (80, 220, 120), 1)
        cv2.rectangle(overlay, (bx, by), (bx+bw-1, by+bh-1), (0, 220, 255), 1)
    pixel = None
    if req.pixel is not None:
        px, py = req.pixel
        if not (0 <= px < w and 0 <= py < h):
            raise HTTPException(422, 'Pixel outside image.')
        pixel = {'x': px, 'y': py, 'rgb': image[py, px, ::-1].tolist(), 'hsv': hsv[py, px].tolist()}
    return {'source': encode_frame(image), 'mask': encode_frame(mask), 'contours': encode_frame(overlay),
                'boxes': boxes, 'pixel': pixel, 'matched_pixels': int(cv2.countNonZero(mask)),
                'elapsed_ms': round((perf_counter()-started)*1000, 1)}
