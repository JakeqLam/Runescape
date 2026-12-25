"""Deterministically generate the Phase 3 color-generalization fixture set v2.

The set combines deterministic synthetic scenes with real-photo/stop-motion backgrounds from
CC0/public-domain Wikimedia Commons sources documented in ``v2/sources/sources.json``. Ground-truth
masks always describe visible synthetic target overlays, never the source photographs themselves.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

import cv2
import numpy as np

SET_ID = "color_generalization_v1"
SET_VERSION = "1.0.0"
SEED = 20261225
BASE_DIR = Path(__file__).resolve().parent / "v2"
SOURCES_JSON = BASE_DIR / "sources" / "sources.json"

TARGET_RGB: dict[str, tuple[int, int, int]] = {
    "copper": (176, 112, 64),
    "red": (194, 62, 52),
    "green": (66, 148, 86),
    "blue": (62, 98, 188),
    "yellow": (210, 176, 62),
    "magenta": (176, 70, 154),
    "cyan": (62, 166, 178),
    "violet": (112, 78, 184),
    "orange": (226, 128, 44),
    "teal": (48, 142, 136),
}

PALETTE = [
    (24, 27, 34),
    (38, 44, 52),
    (46, 58, 70),
    (62, 48, 38),
    (34, 50, 42),
    (58, 44, 66),
]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _bgr(rgb: tuple[int, int, int]) -> tuple[int, int, int]:
    return (int(rgb[2]), int(rgb[1]), int(rgb[0]))


def _rng(seed: int, fixture_id: str) -> np.random.Generator:
    return np.random.default_rng(seed + sum((index + 1) * ord(ch) for index, ch in enumerate(fixture_id)))


def _load_sources() -> dict[str, dict[str, Any]]:
    if not SOURCES_JSON.is_file():
        raise FileNotFoundError(f"Missing {SOURCES_JSON}")
    raw = json.loads(SOURCES_JSON.read_text(encoding="utf-8"))
    sources = {entry["id"]: entry for entry in raw["sources"]}
    for source_id, entry in sources.items():
        path = BASE_DIR / entry["path"]
        if not path.is_file():
            raise FileNotFoundError(f"Missing source {source_id}: {path}")
        if _sha256(path) != entry["sha256"]:
            raise ValueError(f"Source hash mismatch for {source_id}: {path}")
    return sources


def _resize_cover(image: np.ndarray, width: int, height: int, rng: np.random.Generator) -> np.ndarray:
    src_h, src_w = image.shape[:2]
    scale = max(width / src_w, height / src_h)
    new_w = max(width, int(np.ceil(src_w * scale)))
    new_h = max(height, int(np.ceil(src_h * scale)))
    interp = cv2.INTER_AREA if scale < 1.0 else cv2.INTER_LINEAR
    resized = cv2.resize(image, (new_w, new_h), interpolation=interp)
    x0 = int(rng.integers(0, max(1, new_w - width + 1)))
    y0 = int(rng.integers(0, max(1, new_h - height + 1)))
    return resized[y0:y0 + height, x0:x0 + width].copy()


def _background(width: int, height: int, spec: dict[str, Any], rng: np.random.Generator,
                sources: dict[str, dict[str, Any]], source_cache: dict[str, np.ndarray]) -> tuple[np.ndarray, dict[str, Any]]:
    target = _bgr(TARGET_RGB[spec["color"]])
    mode = spec.get("background", "flat_neutral")
    extra: dict[str, Any] = {}
    if mode in {"flat_neutral", "flat_colored"}:
        if mode == "flat_neutral":
            base = np.array(PALETTE[0], dtype=np.int16) + rng.integers(-8, 9, size=3)
        else:
            others = [p for p in PALETTE + [
                (92, 74, 44), (44, 72, 96), (72, 38, 38), (40, 70, 52), (98, 86, 64),
            ] if float(np.linalg.norm(np.array(p, dtype=np.float32) - np.array(target, dtype=np.float32))) > 55.0]
            base = np.array(others[int(rng.integers(0, len(others)))], dtype=np.int16)
            base = np.clip(base + rng.integers(-10, 11, size=3), 0, 255)
        image = np.zeros((height, width, 3), dtype=np.uint8)
        image[:] = base.astype(np.uint8)
        extra["background_color_bgr"] = [int(v) for v in image[0, 0]]
    elif mode == "flat_lowcontrast":
        # Mean-preserving tint near the target rather than a flat copy of it.
        target_f = np.array(target, dtype=np.float32)
        gray = np.array([110.0, 110.0, 110.0], dtype=np.float32)
        bg = np.clip(0.62 * target_f + 0.38 * gray, 0, 255).astype(np.uint8)
        image = np.zeros((height, width, 3), dtype=np.uint8)
        image[:] = bg
        extra["background_color_bgr"] = [int(v) for v in bg]
    elif mode == "gradient":
        yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
        t = np.clip((0.65 * xx / max(1, width - 1) + 0.35 * yy / max(1, height - 1)), 0, 1)
        c1 = np.array(PALETTE[int(rng.integers(0, len(PALETTE)))], dtype=np.float32)
        c2 = np.array(PALETTE[int(rng.integers(0, len(PALETTE)))], dtype=np.float32) * 1.6 + 18.0
        c2 = np.clip(c2, 0, 255)
        image = np.clip(c1[None, None, :] * (1.0 - t[..., None]) + c2[None, None, :] * t[..., None], 0, 255).astype(np.uint8)
    elif mode == "texture_noise":
        base = np.array(PALETTE[int(rng.integers(0, len(PALETTE)))], dtype=np.float32)
        low = rng.normal(0.0, 1.0, size=(max(4, height // 16), max(4, width // 16), 3)).astype(np.float32)
        low = cv2.resize(low, (width, height), interpolation=cv2.INTER_CUBIC)
        low = cv2.GaussianBlur(low, (0, 0), 2.0)
        image = np.clip(base[None, None, :] + low * 24.0 + rng.normal(0, 4.0, (height, width, 3)), 0, 255).astype(np.uint8)
        image = np.clip(image.astype(np.float32) * (0.72 + 0.5 * (low[..., :1] * 0.25 + 0.5)), 0, 255).astype(np.uint8)
    elif mode == "texture_pattern":
        image = np.zeros((height, width, 3), dtype=np.uint8)
        c1 = np.array(PALETTE[int(rng.integers(0, len(PALETTE)))], dtype=np.uint8)
        c2 = np.array(PALETTE[int(rng.integers(0, len(PALETTE)))], dtype=np.uint8) * 2 + 15
        c2 = np.clip(c2, 0, 255)
        cell = max(8, min(width, height) // int(rng.integers(5, 11)))
        for y in range(0, height, cell):
            for x in range(0, width, cell):
                color = c1 if ((x // cell + y // cell) % 2 == 0) else c2
                cv2.rectangle(image, (x, y), (min(width - 1, x + cell - 1), min(height - 1, y + cell - 1)),
                              tuple(int(v) for v in color), -1)
        image = cv2.GaussianBlur(image, (0, 0), 0.8)
    elif mode.startswith(("photo:", "stopmotion:")):
        source_id = mode.split(":", 1)[1]
        if source_id not in sources:
            raise KeyError(f"Unknown source id {source_id!r}")
        if source_id not in source_cache:
            source_path = BASE_DIR / sources[source_id]["path"]
            loaded = cv2.imread(str(source_path), cv2.IMREAD_COLOR)
            if loaded is None:
                raise ValueError(f"Could not read source image: {source_path}")
            source_cache[source_id] = loaded
        image = _resize_cover(source_cache[source_id], width, height, rng)
        extra["source_id"] = source_id
        extra["source_license"] = sources[source_id]["license"]
    elif mode == "vfx_stage":
        # Procedural stop-motion/VFX-style set: textured backdrop, floor seam, warm/cool practical light.
        yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
        t = yy / max(1, height - 1)
        top = np.array([34, 42, 52], dtype=np.float32)
        bottom = np.array([64, 52, 40], dtype=np.float32)
        image = (top[None, None, :] * (1 - t[..., None]) + bottom[None, None, :] * t[..., None]).astype(np.float32)
        low = rng.normal(0, 1, (max(4, height // 12), max(4, width // 12), 3)).astype(np.float32)
        low = cv2.resize(low, (width, height), interpolation=cv2.INTER_CUBIC)
        image += low * 12.0 + rng.normal(0, 3.0, (height, width, 3))
        floor_y = int(height * 0.72)
        cv2.line(image, (0, floor_y), (width - 1, floor_y), (22, 24, 30), max(1, height // 90))
        image = np.clip(image, 0, 255).astype(np.uint8)
    else:
        raise ValueError(f"Unknown background mode {mode!r}")
    return image, extra


def _shape_geometry(geometry: str, width: int, height: int, rng: np.random.Generator):
    """Yield (kind, points/params) in pixel coordinates for the target mask."""
    def pt(x: float, y: float) -> tuple[int, int]:
        return (round(x * (width - 1)), round(y * (height - 1)))

    def rect(x1: float, y1: float, x2: float, y2: float):
        return ("rect", (pt(x1, y1), pt(x2, y2)))

    def ellipse(cx: float, cy: float, rx: float, ry: float):
        return ("ellipse", (pt(cx, cy), (max(1, round(rx * width)), max(1, round(ry * height)))))

    def circle(cx: float, cy: float, r: float):
        return ("circle", (pt(cx, cy), max(1, round(r * min(width, height)))))

    def poly(points: list[tuple[float, float]]):
        return ("poly", [pt(x, y) for x, y in points])

    if geometry == "g1":
        return [ellipse(0.27, 0.44, 0.16, 0.22), rect(0.52, 0.14, 0.72, 0.40), circle(0.80, 0.72, 0.09)]
    if geometry == "g2":
        return [
            poly([(0.16, 0.20), (0.38, 0.78), (0.08, 0.78)]),
            rect(0.54, 0.22, 0.88, 0.38),
            rect(0.50, 0.56, 0.84, 0.66),
        ]
    if geometry == "g3":
        shapes = []
        for i in range(6):
            cx = 0.14 + 0.72 * (i % 3) / 2 + float(rng.uniform(-0.04, 0.04))
            cy = 0.22 + 0.56 * (i // 3) / 1 + float(rng.uniform(-0.05, 0.05))
            if i % 2 == 0:
                shapes.append(ellipse(cx, cy, float(rng.uniform(0.06, 0.10)), float(rng.uniform(0.07, 0.12))))
            else:
                shapes.append(circle(cx, cy, float(rng.uniform(0.045, 0.075))))
        return shapes
    if geometry == "g4":
        return [
            poly([(0.10, 0.28), (0.36, 0.12), (0.62, 0.26), (0.56, 0.66), (0.28, 0.82), (0.08, 0.58)]),
            ellipse(0.78, 0.31, 0.11, 0.17),
        ]
    if geometry == "g5":
        return [
            ("thick_line", (pt(0.16, 0.25), pt(0.62, 0.72), max(2, round(0.035 * min(width, height))))),
            ("thick_line", (pt(0.40, 0.20), pt(0.86, 0.44), max(2, round(0.045 * min(width, height))))),
            rect(0.68, 0.66, 0.88, 0.80),
        ]
    if geometry == "g6":
        return [
            ("ring", (pt(0.34, 0.48), (max(3, round(0.19 * width)), max(3, round(0.25 * height))),
                      max(2, round(0.055 * min(width, height))))),
            ellipse(0.78, 0.70, 0.09, 0.12),
        ]
    if geometry == "g7":
        shapes = []
        for _ in range(int(rng.integers(4, 7))):
            cx = float(rng.uniform(0.12, 0.88))
            cy = float(rng.uniform(0.12, 0.88))
            r = float(rng.uniform(0.05, 0.12))
            choice = int(rng.integers(0, 3))
            if choice == 0:
                shapes.append(circle(cx, cy, r))
            elif choice == 1:
                shapes.append(ellipse(cx, cy, r * 1.4, r))
            else:
                shapes.append(rect(max(0.02, cx - r), max(0.02, cy - r), min(0.98, cx + r), min(0.98, cy + r)))
        return shapes
    raise ValueError(f"Unknown geometry {geometry!r}")


def _draw_shapes(image: np.ndarray, mask: np.ndarray | None, shapes: list[tuple[str, Any]],
                 color_bgr: tuple[int, int, int], thickness_scale: float = 1.0) -> None:
    color = tuple(int(v) for v in color_bgr)
    for kind, data in shapes:
        if kind == "rect":
            (x1, y1), (x2, y2) = data
            cv2.rectangle(image, (x1, y1), (x2, y2), color, -1, cv2.LINE_8)
            if mask is not None:
                cv2.rectangle(mask, (x1, y1), (x2, y2), 255, -1, cv2.LINE_8)
        elif kind == "ellipse":
            center, axes = data
            cv2.ellipse(image, center, axes, 0, 0, 360, color, -1, cv2.LINE_8)
            if mask is not None:
                cv2.ellipse(mask, center, axes, 0, 0, 360, 255, -1, cv2.LINE_8)
        elif kind == "circle":
            center, radius = data
            cv2.circle(image, center, radius, color, -1, cv2.LINE_8)
            if mask is not None:
                cv2.circle(mask, center, radius, 255, -1, cv2.LINE_8)
        elif kind == "poly":
            points = np.array(data, dtype=np.int32).reshape(-1, 1, 2)
            cv2.fillPoly(image, [points], color, cv2.LINE_8)
            if mask is not None:
                cv2.fillPoly(mask, [points], 255, cv2.LINE_8)
        elif kind == "thick_line":
            p1, p2, thick = data
            thick = max(1, round(thick * thickness_scale))
            cv2.line(image, p1, p2, color, thick, cv2.LINE_8)
            if mask is not None:
                cv2.line(mask, p1, p2, 255, thick, cv2.LINE_8)
        elif kind == "ring":
            center, axes, thick = data
            thick = max(1, round(thick * thickness_scale))
            cv2.ellipse(image, center, axes, 0, 0, 360, color, thick, cv2.LINE_8)
            if mask is not None:
                cv2.ellipse(mask, center, axes, 0, 0, 360, 255, thick, cv2.LINE_8)
        else:
            raise ValueError(f"Unknown shape kind {kind!r}")


def _decoy_colors(target_bgr: tuple[int, int, int], rng: np.random.Generator, close: bool) -> list[tuple[int, int, int]]:
    hsv = cv2.cvtColor(np.uint8([[target_bgr]]), cv2.COLOR_BGR2HSV)[0, 0].astype(np.float32)
    colors: list[tuple[int, int, int]] = []
    for _ in range(3):
        hue = float(hsv[0])
        if close:
            hue += float(rng.choice([-1, 1]) * rng.uniform(5.0, 13.0))
            sat = float(np.clip(hsv[1] * rng.uniform(0.65, 1.15), 20, 255))
            val = float(np.clip(hsv[2] * rng.uniform(0.78, 1.15), 25, 255))
        else:
            hue += float(rng.uniform(35.0, 150.0))
            sat = float(rng.uniform(60.0, 230.0))
            val = float(rng.uniform(45.0, 220.0))
        hsv_new = np.uint8([[[hue % 180.0, sat, val]]])
        bgr = cv2.cvtColor(hsv_new, cv2.COLOR_HSV2BGR)[0, 0]
        colors.append((int(bgr[0]), int(bgr[1]), int(bgr[2])))
    gray = int(np.clip(rng.uniform(75.0, 170.0), 0, 255))
    colors.append((gray, gray, gray))
    return colors


def _draw_decoys(image: np.ndarray, width: int, height: int, target_bgr: tuple[int, int, int],
                 mode: str, rng: np.random.Generator) -> None:
    if mode == "none":
        return
    close = mode == "close"
    colors = _decoy_colors(target_bgr, rng, close)
    count = int(rng.integers(2, 5))
    for index in range(count):
        color = colors[index % len(colors)]
        cx = int(rng.uniform(0.08, 0.92) * width)
        cy = int(rng.uniform(0.08, 0.92) * height)
        rx = max(2, int(rng.uniform(0.03, 0.10) * width))
        ry = max(2, int(rng.uniform(0.03, 0.10) * height))
        if index % 2 == 0:
            cv2.ellipse(image, (cx, cy), (rx, ry), float(rng.uniform(0, 180)), 0, 360, color, -1, cv2.LINE_8)
        else:
            cv2.rectangle(image, (cx - rx, cy - ry), (cx + rx, cy + ry), color, -1, cv2.LINE_8)


def _apply_occlusion(image: np.ndarray, mask: np.ndarray, fraction: float, rng: np.random.Generator) -> tuple[np.ndarray, float]:
    if fraction <= 0:
        return mask, 0.0
    initial = int((mask > 0).sum())
    if initial == 0:
        return mask, 0.0
    height, width = image.shape[:2]
    occluded = np.zeros((height, width), dtype=np.uint8)
    palette = [(22, 28, 38), (38, 68, 42), (48, 62, 86), (74, 58, 42), (92, 92, 98), (18, 20, 22)]
    max_target = min(0.74, max(fraction * 1.6, fraction + 0.08))
    size_scale = 0.55 + 0.65 * fraction
    attempts = 0
    while attempts < 80:
        attempts += 1
        current = int((mask & (occluded > 0)).sum()) / initial
        if current >= fraction - 0.015 or current >= max_target:
            break
        ys, xs = np.where((mask > 0) & (occluded == 0))
        if xs.size == 0:
            break
        pick = int(rng.integers(0, xs.size))
        cx, cy = int(xs[pick]), int(ys[pick])
        color = palette[int(rng.integers(0, len(palette)))]
        candidate = np.zeros((height, width), dtype=np.uint8)
        if attempts % 2 == 0:
            rx = max(2, int(rng.uniform(0.05, 0.15) * width * size_scale))
            ry = max(2, int(rng.uniform(0.05, 0.15) * height * size_scale))
            angle = float(rng.uniform(0, 180))
            cv2.ellipse(candidate, (cx, cy), (rx, ry), angle, 0, 360, 255, -1, cv2.LINE_8)
            shape = ("ellipse", cx, cy, rx, ry, angle)
        else:
            half_w = max(3, int(rng.uniform(0.05, 0.16) * width * size_scale))
            half_h = max(2, int(rng.uniform(0.03, 0.10) * height * size_scale))
            angle = float(rng.uniform(-0.6, 0.6))
            box = cv2.boxPoints(((cx, cy), (2 * half_w, 2 * half_h), angle)).astype(np.int32)
            cv2.fillPoly(candidate, [box], 255, cv2.LINE_8)
            shape = ("poly", box)
        merged = cv2.bitwise_or(occluded, candidate)
        coverage = int((mask & (merged > 0)).sum()) / initial
        if coverage > max_target or coverage <= current + 1e-6:
            continue
        if shape[0] == "ellipse":
            cv2.ellipse(image, (shape[1], shape[2]), (shape[3], shape[4]), shape[5], 0, 360, color, -1, cv2.LINE_8)
        else:
            cv2.fillPoly(image, [shape[1]], color, cv2.LINE_8)
        occluded = merged
    final_mask = mask.copy()
    final_mask[occluded > 0] = 0
    actual = 1.0 - (int((final_mask > 0).sum()) / initial)
    return final_mask, round(float(actual), 4)


def _apply_illumination(image: np.ndarray, name: str, params: dict[str, Any], rng: np.random.Generator) -> np.ndarray:
    if name == "none":
        return image
    img = image.astype(np.float32)
    height, width = img.shape[:2]
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
    if name == "bright":
        delta = float(params.get("delta", 55.0))
        return np.clip(img + delta, 0, 255).astype(np.uint8)
    if name == "dark":
        scale = float(params.get("scale", 0.48))
        return np.clip(img * scale, 0, 255).astype(np.uint8)
    if name == "gamma":
        gamma = float(params.get("gamma", 1.6))
        return np.clip((np.clip(img, 0, 255) / 255.0) ** gamma * 255.0, 0, 255).astype(np.uint8)
    if name == "warm_cast":
        return np.clip(img * np.array([0.78, 0.97, 1.18], dtype=np.float32)[None, None, :], 0, 255).astype(np.uint8)
    if name == "cool_cast":
        return np.clip(img * np.array([1.22, 1.02, 0.80], dtype=np.float32)[None, None, :], 0, 255).astype(np.uint8)
    if name == "shading_mild":
        factor = 0.78 + 0.40 * (0.55 * xx / max(1, width - 1) + 0.45 * yy / max(1, height - 1))
        return np.clip(img * factor[..., None], 0, 255).astype(np.uint8)
    if name == "shading":
        factor = 0.55 + 0.80 * (0.60 * xx / max(1, width - 1) + 0.40 * yy / max(1, height - 1))
        return np.clip(img * factor[..., None], 0, 255).astype(np.uint8)
    if name == "vignette":
        cx, cy = 0.5 * width, 0.5 * height
        radius = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / max(1.0, 0.5 * np.hypot(width, height))
        factor = 0.55 + 0.70 * (1.0 - np.clip(radius, 0.0, 1.0) ** 1.6)
        return np.clip(img * factor[..., None], 0, 255).astype(np.uint8)
    if name == "spotlight":
        cx, cy = 0.56 * width, 0.44 * height
        radius = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / max(1.0, 0.55 * np.hypot(width, height))
        factor = 0.42 + 0.95 * np.exp(-(radius ** 2))
        return np.clip(img * factor[..., None], 0, 255).astype(np.uint8)
    if name == "low_contrast":
        factor = float(params.get("factor", 0.42))
        return np.clip(128.0 + (img - 128.0) * factor, 0, 255).astype(np.uint8)
    if name in {"desaturate", "saturate"}:
        gray = (0.114 * img[..., 0] + 0.587 * img[..., 1] + 0.299 * img[..., 2])[..., None]
        factor = 0.45 if name == "desaturate" else 1.45
        return np.clip(gray + (img - gray) * factor, 0, 255).astype(np.uint8)
    if name == "mixed_light":
        t = (0.75 * xx / max(1, width - 1) + 0.25 * yy / max(1, height - 1))[..., None]
        warm = np.array([0.78, 0.97, 1.18], dtype=np.float32)
        cool = np.array([1.22, 1.02, 0.80], dtype=np.float32)
        gains = warm[None, None, :] * (1.0 - t) + cool[None, None, :] * t
        brightness = (0.72 + 0.50 * t)
        return np.clip(img * gains * brightness, 0, 255).astype(np.uint8)
    if name == "noise_blur":
        blurred = cv2.GaussianBlur(image, (5, 5), float(params.get("blur_sigma", 1.2)))
        noise = rng.normal(0.0, float(params.get("noise_sigma", 9.0)), blurred.shape).astype(np.float32)
        return np.clip(blurred.astype(np.float32) + noise, 0, 255).astype(np.uint8)
    if name == "vfx_style":
        graded = img * np.array([0.92, 0.98, 1.07], dtype=np.float32)[None, None, :]
        cx, cy = 0.5 * width, 0.5 * height
        radius = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / max(1.0, 0.5 * np.hypot(width, height))
        factor = 0.70 + 0.38 * (1.0 - np.clip(radius, 0, 1) ** 1.8)
        graded *= factor[..., None]
        noise = rng.normal(0.0, 5.0, graded.shape).astype(np.float32)
        return np.clip(graded + noise, 0, 255).astype(np.uint8)
    raise ValueError(f"Unknown illumination {name!r}")


def _fixture_specs() -> list[dict[str, Any]]:
    def s(fid: str, split: str, width: int, height: int, color: str, geometry: str,
          background: str = "flat_neutral", perturbation: str = "none", *,
          params: dict[str, Any] | None = None, occlusion: float = 0.0,
          decoys: str = "far", jpeg_quality: int | None = None,
          tags: list[str] | None = None, description: str = "") -> dict[str, Any]:
        return {
            "id": fid, "split": split, "width": width, "height": height, "color": color,
            "geometry": geometry, "background": background, "perturbation": perturbation,
            "params": params or {}, "occlusion": occlusion, "decoys": decoys,
            "jpeg_quality": jpeg_quality, "tags": tags or [], "description": description,
        }

    specs: list[dict[str, Any]] = [
        # --- calibration split: only these fixtures may influence tolerance/ratio selection ---
        s("cal_copper_clean", "calibration", 320, 180, "copper", "g1", decoys="none",
          tags=["clean"], description="Copper target, simple shapes, flat neutral background."),
        s("cal_red_clean", "calibration", 320, 180, "red", "g2", decoys="none",
          tags=["clean"], description="Red target, triangle bars, flat neutral background."),
        s("cal_green_clean", "calibration", 320, 180, "green", "g3", "flat_colored", decoys="none",
          tags=["clean", "color_background"], description="Green target, scattered dots, colored background."),
        s("cal_blue_clean", "calibration", 320, 180, "blue", "g4", decoys="none",
          tags=["clean"], description="Blue target, irregular polygon, flat neutral background."),
        s("cal_yellow_clean", "calibration", 480, 270, "yellow", "g5", decoys="none",
          tags=["clean", "resolution_standard"], description="Yellow target, thin bars, 480x270."),
        s("cal_magenta_clean", "calibration", 320, 180, "magenta", "g2", "flat_colored", decoys="none",
          tags=["clean", "color_background"], description="Magenta target, bars, colored background."),
        s("cal_copper_small", "calibration", 96, 64, "copper", "g3", decoys="none",
          tags=["clean", "resolution_tiny"], description="Copper target, tiny 96x64 resolution."),
        s("cal_red_shading_mild", "calibration", 320, 180, "red", "g1", perturbation="shading_mild",
          tags=["illumination", "shading", "mild"], description="Mild spatial shading on red target."),
        s("cal_green_jpeg70", "calibration", 320, 180, "green", "g2", "texture_noise",
          jpeg_quality=70, tags=["compression", "jpeg", "mild", "texture"],
          description="Mild JPEG compression (q=70) on green target with texture."),
        s("cal_blue_occlusion_mild", "calibration", 320, 180, "blue", "g1", occlusion=0.15,
          decoys="far", tags=["occlusion", "mild"], description="Mild partial occlusion (~15%) on blue target."),

        # --- development split: use for failure analysis and method design, not tolerance calibration ---
        s("dev_cyan_clean", "development", 320, 180, "cyan", "g2", "flat_colored",
          tags=["clean", "unseen_color"], description="Cyan target, triangles/bars."),
        s("dev_orange_decoys_close", "development", 320, 180, "orange", "g4", decoys="close",
          tags=["decoys", "close_decoys", "unseen_color"], description="Orange target with near-color decoys."),
        s("dev_blue_texture_bg", "development", 320, 180, "blue", "g1", "texture_noise",
          tags=["background", "texture"], description="Blue target on noisy textured background."),
        s("dev_green_photo_brick", "development", 320, 180, "green", "g1", "photo:brick_wall",
          tags=["background", "real_photo", "photo_composite"],
          description="Green target over a CC0 brick-wall photograph."),
        s("dev_red_photo_ferns", "development", 320, 180, "red", "g3", "photo:ferns_brick",
          tags=["background", "real_photo", "photo_composite"],
          description="Red target over a CC0 ferns-on-brick photograph."),
        s("dev_copper_photo_grass", "development", 320, 180, "copper", "g5", "photo:green_field",
          tags=["background", "real_photo", "photo_composite"],
          description="Copper target over a CC0 grass-field photograph."),
        s("dev_magenta_stopmotion_clay", "development", 320, 180, "magenta", "g1",
          "stopmotion:stopmotion_claymation", tags=["background", "stop_motion", "real_image", "photo_composite"],
          description="Magenta target over a public-domain stop-motion claymation still."),
        s("dev_teal_stopmotion_iguanodon", "development", 320, 180, "teal", "g3",
          "stopmotion:stopmotion_iguanodon", tags=["background", "stop_motion", "real_image", "photo_composite", "unseen_color"],
          description="Teal target over a public-domain 1925 stop-motion frame."),
        s("dev_copper_bright", "development", 320, 180, "copper", "g1", perturbation="bright",
          params={"delta": 55.0}, tags=["illumination", "brightness", "bright"],
          description="Copper target with +55 uniform brightness shift."),
        s("dev_red_dark", "development", 320, 180, "red", "g2", perturbation="dark",
          params={"scale": 0.48}, tags=["illumination", "brightness", "dark"],
          description="Red target under 0.48x exposure scaling."),
        s("dev_green_gamma_dark", "development", 320, 180, "green", "g4", perturbation="gamma",
          params={"gamma": 1.8}, tags=["illumination", "gamma"], description="Green target with gamma 1.8."),
        s("dev_blue_warm_cast", "development", 320, 180, "blue", "g5", perturbation="warm_cast",
          tags=["illumination", "color_temperature", "warm_cast"],
          description="Blue target with warm channel cast."),
        s("dev_yellow_cool_cast", "development", 320, 180, "yellow", "g3", perturbation="cool_cast",
          tags=["illumination", "color_temperature", "cool_cast"],
          description="Yellow target with cool channel cast."),
        s("dev_magenta_shading_strong", "development", 320, 180, "magenta", "g2", "texture_noise",
          perturbation="shading", tags=["illumination", "shading", "texture"],
          description="Magenta target with strong spatial shading gradient."),
        s("dev_cyan_vignette", "development", 320, 180, "cyan", "g1", "flat_colored",
          perturbation="vignette", tags=["illumination", "vignette"],
          description="Cyan target with radial vignette."),
        s("dev_red_mixed_light", "development", 480, 270, "red", "g4", "gradient",
          perturbation="mixed_light", tags=["illumination", "mixed_lighting", "resolution_standard"],
          description="Red target with spatial warm-to-cool mixed lighting."),
        s("dev_blue_lowcontrast", "development", 320, 180, "blue", "g1", perturbation="low_contrast",
          tags=["illumination", "low_contrast"], description="Blue target with 0.42 contrast compression."),
        s("dev_yellow_saturate", "development", 320, 180, "yellow", "g2", "flat_colored",
          perturbation="saturate", tags=["color", "saturation"],
          description="Yellow target with increased saturation."),
        s("dev_green_desaturate", "development", 320, 180, "green", "g5", "flat_colored",
          perturbation="desaturate", tags=["color", "saturation"],
          description="Green target with reduced saturation."),
        s("dev_copper_jpeg20", "development", 320, 180, "copper", "g3", "texture_noise",
          jpeg_quality=20, tags=["compression", "jpeg", "texture"],
          description="Copper target with strong JPEG compression q=20."),
        s("dev_red_blur_noise", "development", 320, 180, "red", "g1", perturbation="noise_blur",
          tags=["noise", "blur"], description="Red target with blur and Gaussian noise."),
        s("dev_blue_occlusion25", "development", 320, 180, "blue", "g2", "texture_noise",
          occlusion=0.25, tags=["occlusion", "texture"], description="Blue target with ~25% occlusion."),
        s("dev_green_occlusion50", "development", 320, 180, "green", "g4", occlusion=0.50,
          tags=["occlusion", "strong_occlusion"], description="Green target with ~50% occlusion."),
        s("dev_yellow_tiny", "development", 96, 64, "yellow", "g1",
          tags=["resolution", "resolution_tiny"], description="Yellow target at 96x64."),
        s("dev_magenta_large", "development", 640, 360, "magenta", "g1", "texture_noise",
          jpeg_quality=60, tags=["resolution", "resolution_large", "compression", "jpeg"],
          description="Magenta target at 640x360 with JPEG q=60 and texture."),
        s("dev_cyan_portrait", "development", 180, 320, "cyan", "g3", "flat_colored",
          tags=["resolution", "resolution_portrait"], description="Cyan target at 180x320 portrait."),
        s("dev_copper_vfx_synth", "development", 320, 180, "copper", "g5", "vfx_stage",
          perturbation="vfx_style", jpeg_quality=85, tags=["vfx", "synthetic_vfx", "compression", "jpeg"],
          description="Synthetic VFX-style stage with copper target and film-like grade/grain."),

        # --- held-out evaluation split: frozen before final evaluation; never used for calibration/tuning ---
        s("heldout_orange_clean", "heldout", 320, 180, "orange", "g2",
          tags=["clean", "unseen_color"], description="Held-out orange target, triangle/bar geometry."),
        s("heldout_teal_decoys_close", "heldout", 320, 180, "teal", "g5", decoys="close",
          tags=["decoys", "close_decoys", "unseen_color"], description="Held-out teal target with near-color decoys."),
        s("heldout_violet_clean", "heldout", 480, 270, "violet", "g4", "flat_colored",
          tags=["clean", "unseen_color", "resolution_standard"], description="Held-out violet target at 480x270."),
        s("heldout_green_clean", "heldout", 160, 96, "green", "g3", "flat_colored",
          tags=["clean", "resolution_small"], description="Held-out green target at 160x96."),
        s("heldout_blue_bright", "heldout", 320, 180, "blue", "g2", perturbation="bright",
          params={"delta": 72.0}, tags=["illumination", "brightness", "bright"],
          description="Held-out blue target with +72 brightness."),
        s("heldout_copper_dark", "heldout", 320, 180, "copper", "g4", perturbation="dark",
          params={"scale": 0.42}, tags=["illumination", "brightness", "dark"],
          description="Held-out copper target at 0.42x exposure."),
        s("heldout_yellow_gamma_bright", "heldout", 320, 180, "yellow", "g1", "texture_noise",
          perturbation="gamma", params={"gamma": 0.65}, tags=["illumination", "gamma", "texture"],
          description="Held-out yellow target with gamma 0.65."),
        s("heldout_red_warm_cast", "heldout", 320, 180, "red", "g3", perturbation="warm_cast",
          tags=["illumination", "color_temperature", "warm_cast"],
          description="Held-out red target with warm cast."),
        s("heldout_cyan_cool_cast", "heldout", 320, 180, "cyan", "g5", perturbation="cool_cast",
          tags=["illumination", "color_temperature", "cool_cast", "unseen_color"],
          description="Held-out cyan target with cool cast."),
        s("heldout_magenta_shading_strong", "heldout", 320, 180, "magenta", "g2", "gradient",
          perturbation="shading", tags=["illumination", "shading", "gradient"],
          description="Held-out magenta target with strong shading."),
        s("heldout_green_vignette", "heldout", 320, 180, "green", "g1", perturbation="vignette",
          tags=["illumination", "vignette"], description="Held-out green target with vignette."),
        s("heldout_teal_spotlight", "heldout", 320, 180, "teal", "g4", perturbation="spotlight",
          tags=["illumination", "spotlight", "unseen_color"], description="Held-out teal target with spotlight."),
        s("heldout_red_mixed_light", "heldout", 480, 270, "red", "g6", "gradient",
          perturbation="mixed_light", tags=["illumination", "mixed_lighting", "resolution_standard"],
          description="Held-out red target with mixed spatial lighting."),
        s("heldout_blue_lowcontrast", "heldout", 320, 180, "blue", "g3", perturbation="low_contrast",
          tags=["illumination", "low_contrast"], description="Held-out blue target with low contrast."),
        s("heldout_yellow_desaturate", "heldout", 320, 180, "yellow", "g4", "texture_noise",
          perturbation="desaturate", tags=["color", "saturation", "texture"],
          description="Held-out yellow target with reduced saturation."),
        s("heldout_copper_saturate", "heldout", 320, 180, "copper", "g2", "flat_colored",
          perturbation="saturate", tags=["color", "saturation"],
          description="Held-out copper target with increased saturation."),
        s("heldout_violet_jpeg15", "heldout", 320, 180, "violet", "g5", "gradient",
          jpeg_quality=15, tags=["compression", "jpeg", "strong_compression", "unseen_color"],
          description="Held-out violet target with JPEG q=15."),
        s("heldout_orange_jpeg40", "heldout", 320, 180, "orange", "g1", "texture_noise",
          jpeg_quality=40, tags=["compression", "jpeg", "texture"],
          description="Held-out orange target with JPEG q=40."),
        s("heldout_green_blur_noise", "heldout", 320, 180, "green", "g1", "texture_noise",
          perturbation="noise_blur", tags=["noise", "blur", "texture"],
          description="Held-out green target with blur and noise."),
        s("heldout_orange_tiny", "heldout", 96, 64, "orange", "g4", "flat_colored",
          tags=["resolution", "resolution_tiny"], description="Held-out 96x64 orange target."),
        s("heldout_magenta_large", "heldout", 640, 360, "magenta", "g6",
          jpeg_quality=50, tags=["resolution", "resolution_large", "compression", "jpeg"],
          description="Held-out 640x360 magenta target with JPEG q=50."),
        s("heldout_cyan_occlusion30", "heldout", 320, 180, "cyan", "g1", "texture_noise",
          occlusion=0.30, tags=["occlusion", "texture"], description="Held-out cyan target with ~30% occlusion."),
        s("heldout_red_occlusion55", "heldout", 320, 180, "red", "g4", occlusion=0.55,
          tags=["occlusion", "strong_occlusion"], description="Held-out red target with ~55% occlusion."),
        s("heldout_yellow_photo_brick", "heldout", 320, 180, "yellow", "g2", "photo:brick_closeup",
          perturbation="warm_cast", tags=["background", "real_photo", "photo_composite", "illumination", "warm_cast"],
          description="Held-out yellow target over a CC0 brick photograph with warm cast."),
        s("heldout_green_photo_ferns", "heldout", 320, 180, "green", "g1", "photo:ferns_brick",
          tags=["background", "real_photo", "photo_composite"],
          description="Held-out green target over a CC0 fern-on-brick photograph."),
        s("heldout_copper_photo_grass", "heldout", 320, 180, "copper", "g3", "photo:green_grass",
          jpeg_quality=50, tags=["background", "real_photo", "photo_composite", "compression", "jpeg"],
          description="Held-out copper target over a CC0 grass photograph with JPEG q=50."),
        s("heldout_blue_photo_gravel", "heldout", 320, 180, "blue", "g4", "photo:gravel",
          perturbation="cool_cast", tags=["background", "real_photo", "photo_composite", "illumination", "cool_cast"],
          description="Held-out blue target over a CC0 gravel photograph with cool cast."),
        s("heldout_magenta_stopmotion_clay", "heldout", 320, 180, "magenta", "g2",
          "stopmotion:stopmotion_claymation", jpeg_quality=60,
          tags=["background", "stop_motion", "real_image", "photo_composite", "compression", "jpeg"],
          description="Held-out magenta target over a public-domain stop-motion claymation still."),
        s("heldout_teal_stopmotion_iguanodon", "heldout", 320, 180, "teal", "g1",
          "stopmotion:stopmotion_iguanodon", tags=["background", "stop_motion", "real_image", "photo_composite", "unseen_color"],
          description="Held-out teal target over a public-domain 1925 stop-motion frame."),
        s("heldout_yellow_stopmotion_production", "heldout", 320, 180, "yellow", "g3",
          "stopmotion:stopmotion_production", perturbation="desaturate",
          tags=["background", "stop_motion", "real_image", "photo_composite", "color", "saturation"],
          description="Held-out yellow target over a CC0 stop-motion production photograph, desaturated."),
        s("heldout_copper_vfx_synth", "heldout", 320, 180, "copper", "g5", "vfx_stage",
          perturbation="vfx_style", jpeg_quality=80, tags=["vfx", "synthetic_vfx", "compression", "jpeg"],
          description="Held-out synthetic VFX-style stage, copper target."),
        s("heldout_violet_vfx_synth", "heldout", 320, 180, "violet", "g3", "vfx_stage",
          perturbation="noise_blur", tags=["vfx", "synthetic_vfx", "noise", "blur", "unseen_color"],
          description="Held-out synthetic VFX-style stage, violet target, blur/noise."),
    ]
    return specs


def generate(output_dir: Path, *, force: bool = False) -> Path:
    manifest_path = output_dir / "manifest.json"
    if manifest_path.exists() and not force:
        raise FileExistsError(f"{manifest_path} exists; pass --force to regenerate")
    sources = _load_sources()
    source_cache: dict[str, np.ndarray] = {}
    images_dir = output_dir / "images"
    masks_dir = output_dir / "masks"
    images_dir.mkdir(parents=True, exist_ok=True)
    masks_dir.mkdir(parents=True, exist_ok=True)
    # Remove stale generated files only when explicitly regenerating.
    if force:
        for old in images_dir.glob("*"):
            if old.is_file():
                old.unlink()
        for old in masks_dir.glob("*"):
            if old.is_file():
                old.unlink()

    entries: list[dict[str, Any]] = []
    for spec in _fixture_specs():
        fixture_id = spec["id"]
        width, height = int(spec["width"]), int(spec["height"])
        rng = _rng(SEED, fixture_id)
        target_rgb = TARGET_RGB[spec["color"]]
        target_bgr = _bgr(target_rgb)
        image, extra = _background(width, height, spec, rng, sources, source_cache)
        _draw_decoys(image, width, height, target_bgr, spec.get("decoys", "far"), rng)
        shapes = _shape_geometry(spec["geometry"], width, height, rng)
        mask = np.zeros((height, width), dtype=np.uint8)
        _draw_shapes(image, mask, shapes, target_bgr)
        initial_fraction = float((mask > 0).mean())
        if not 0.004 <= initial_fraction <= 0.45:
            raise ValueError(f"{fixture_id}: unreasonable target area fraction {initial_fraction:.4f}")
        actual_occlusion = 0.0
        if spec.get("occlusion", 0.0) > 0:
            mask, actual_occlusion = _apply_occlusion(image, mask, float(spec["occlusion"]), rng)
            if int(mask.sum()) == 0:
                raise ValueError(f"{fixture_id}: occlusion removed all target pixels")
        image = _apply_illumination(image, spec.get("perturbation", "none"), spec.get("params", {}), rng)

        jpeg_quality = spec.get("jpeg_quality")
        if jpeg_quality is not None:
            image_rel = f"images/{fixture_id}.jpg"
            image_path = output_dir / image_rel
            ok = cv2.imwrite(str(image_path), image, [int(cv2.IMWRITE_JPEG_QUALITY), int(jpeg_quality)])
        else:
            image_rel = f"images/{fixture_id}.png"
            image_path = output_dir / image_rel
            ok = cv2.imwrite(str(image_path), image)
        if not ok:
            raise RuntimeError(f"Failed writing fixture image {fixture_id}")
        mask_rel = f"masks/{fixture_id}.png"
        mask_path = output_dir / mask_rel
        if not cv2.imwrite(str(mask_path), mask):
            raise RuntimeError(f"Failed writing fixture mask {fixture_id}")

        width_bucket = "tiny" if min(width, height) < 80 else ("large" if max(width, height) >= 600 else
                                                               ("portrait" if height > width else "standard"))
        tags = list(spec.get("tags", []))
        if spec["perturbation"] not in {"none", "vfx_style"}:
            tags.append(spec["perturbation"])
        metadata: dict[str, Any] = {
            "description": spec.get("description", ""),
            "split": spec["split"],
            "source_kind": ("synthetic" if not (spec["background"].startswith("photo:") or
                                                spec["background"].startswith("stopmotion:"))
                            else ("real_image_composite")),
            "family": spec["background"],
            "background": spec["background"],
            "geometry": spec["geometry"],
            "perturbation": spec["perturbation"],
            "perturbation_params": spec.get("params", {}),
            "occlusion_nominal": float(spec.get("occlusion", 0.0)),
            "occlusion_actual": float(actual_occlusion),
            "target_fraction_before_occlusion": round(initial_fraction, 6),
            "resolution_bucket": width_bucket,
            "tags": sorted(set(tags)),
            "target_rgb": list(target_rgb),
            "target_bgr": list(target_bgr),
        }
        if spec.get("decoys", "none") != "none":
            metadata["decoys"] = spec["decoys"]
        if jpeg_quality is not None:
            metadata["jpeg_quality"] = int(jpeg_quality)
        metadata.update(extra)
        entries.append({
            "id": fixture_id,
            "version": SET_VERSION,
            "image": image_rel,
            "sha256": _sha256(image_path),
            "width": width,
            "height": height,
            "metadata": metadata,
            "annotations": [{
                "id": "target_mask",
                "kind": "mask",
                "path": mask_rel,
                "sha256": _sha256(mask_path),
            }],
        })

    split_counts = {}
    for entry in entries:
        split = entry["metadata"]["split"]
        split_counts[split] = split_counts.get(split, 0) + 1
    manifest = {
        "schema_version": 1,
        "set_id": SET_ID,
        "version": SET_VERSION,
        "created_at": "2026-12-25T00:00:00Z",
        "generator": "experiments.fixtures.generate_color_generalization_v2",
        "seed": SEED,
        "metadata": {
            "description": (
                "Phase 3 expanded color-generalization fixtures spanning multiple target colors, geometries, "
                "illumination conditions, backgrounds, resolutions, JPEG artifacts, partial occlusion, and "
                "CC0/public-domain real-photo/stop-motion composite backgrounds."
            ),
            "license": (
                "Project-owned synthetic fixtures; external backgrounds are CC0/public-domain sources "
                "documented in sources/sources.json and sources/SOURCES.md."
            ),
            "splits": split_counts,
            "split_policy": (
                "Only fixtures with metadata.split == 'calibration' may influence tolerance/ratio selection. "
                "Development fixtures are for failure analysis/method design; heldout fixtures are frozen "
                "for final evaluation only."
            ),
            "sources_manifest": "sources/sources.json",
            "sources_manifest_sha256": _sha256(SOURCES_JSON),
        },
        "fixtures": entries,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    return manifest_path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=str(BASE_DIR))
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    print(generate(Path(args.output), force=args.force))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
