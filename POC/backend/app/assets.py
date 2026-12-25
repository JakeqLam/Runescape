"""Local asset library: capture provenance, GrabCut crops, manifest, and contact sheets."""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
import re
import tempfile
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import Literal

import cv2
import numpy as np
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from .capture import grab_client_area
from .vision import encode_frame
from .windows import CaptureError, WindowService

REPO_ROOT = Path(__file__).resolve().parents[2]
CATEGORY_RE = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")
ASSET_ID_RE = re.compile(r"^[a-z][a-z0-9_-]{0,31}_[0-9]{4,}$")
SCREENSHOT_RE = re.compile(r"^[0-9a-f]{20}\.(?:png|jpg|jpeg|webp)$")
MAX_IMPORT_PIXELS = 4_000_000
MAX_IMPORT_DATA_URL = 12_000_000
PREVIEW_CACHE_MAX_ENTRIES = 64
PREVIEW_CACHE_TTL_SECONDS = 300.0

Orientation = Literal["N", "NE", "E", "SE", "S", "SW", "W", "NW", "unknown"]
ReviewStatus = Literal["pending", "approved", "rejected"]
SegmentationStatus = Literal["succeeded", "failed"]

_LOCKS_GUARD = threading.Lock()
_CATEGORY_LOCKS: dict[Path, threading.RLock] = {}


class AssetError(RuntimeError):
    """Invalid asset library state or input."""


@dataclass(frozen=True)
class AssetConfig:
    root: Path
    screenshot_dir: Path
    categories: tuple[str, ...]
    padding_px: int
    iterations: int


@dataclass(frozen=True)
class _CachedPreview:
    token: str
    source_sha256: str
    crop: dict
    parameters: dict
    result: dict
    created_at: float


_PREVIEW_CACHE_LOCK = threading.Lock()
_PREVIEW_CACHE: OrderedDict[str, _CachedPreview] = OrderedDict()


def _env_int(name: str, default: int, low: int, high: int) -> int:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise AssetError(f"{name} must be an integer.") from exc
    if not low <= value <= high:
        raise AssetError(f"{name} must be between {low} and {high}.")
    return value


def load_config() -> AssetConfig:
    root = Path(os.environ.get("VISION_ASSET_ROOT", str(REPO_ROOT / "assets"))).resolve()
    screenshots = Path(
        os.environ.get("VISION_ASSET_SCREENSHOT_DIR", str(REPO_ROOT / "outputs" / "screenshots"))
    ).resolve()
    raw_categories = os.environ.get("VISION_ASSET_CATEGORIES", "goblin")
    categories: list[str] = []
    for item in raw_categories.split(","):
        slug = item.strip()
        if not slug:
            continue
        if not CATEGORY_RE.fullmatch(slug):
            raise AssetError(f"Invalid category name: {slug!r}.")
        if slug not in categories:
            categories.append(slug)
    if not categories:
        raise AssetError("At least one asset category must be configured.")
    return AssetConfig(
        root=root,
        screenshot_dir=screenshots,
        categories=tuple(categories),
        padding_px=_env_int("VISION_ASSET_GRABCUT_PADDING", 12, 0, 256),
        iterations=_env_int("VISION_ASSET_GRABCUT_ITERATIONS", 5, 1, 20),
    )


def _require_category(category: str, config: AssetConfig) -> None:
    if not CATEGORY_RE.fullmatch(category) or category not in config.categories:
        raise HTTPException(422, "Unknown or invalid asset category.")


def _require_asset_id(asset_id: str) -> None:
    if not ASSET_ID_RE.fullmatch(asset_id):
        raise HTTPException(422, "Invalid asset identifier.")


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def _encode_png(image: np.ndarray) -> bytes:
    ok, encoded = cv2.imencode(".png", image)
    if not ok:
        raise AssetError("Unable to encode PNG.")
    return encoded.tobytes()


def _decode_image(raw: bytes) -> np.ndarray:
    image = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise AssetError("Cannot decode image.")
    return image


def _image_extension(raw: bytes) -> str | None:
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if raw.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return ".webp"
    return None


def _category_lock(category_dir: Path) -> threading.RLock:
    key = category_dir.resolve()
    with _LOCKS_GUARD:
        lock = _CATEGORY_LOCKS.get(key)
        if lock is None:
            lock = threading.RLock()
            _CATEGORY_LOCKS[key] = lock
        return lock


def _write_temp(directory: Path, prefix: str, data: bytes) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=prefix, suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        try:
            os.unlink(name)
        except OSError:
            pass
        raise
    return Path(name)


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    temp = _write_temp(path.parent, f".{path.name}.", data)
    try:
        os.replace(temp, path)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise


def _empty_manifest(category: str) -> dict:
    return {"schema_version": 1, "category": category, "assets": []}


def _manifest_path(category_dir: Path) -> Path:
    return category_dir / "manifest.json"


def _contact_sheet_path(category_dir: Path) -> Path:
    return category_dir / "contact-sheet.png"


def validate_manifest(data: object, category: str) -> dict:
    if not isinstance(data, dict):
        raise AssetError("Manifest must be a JSON object.")
    if data.get("schema_version") != 1 or data.get("category") != category:
        raise AssetError("Manifest schema version or category is invalid.")
    assets = data.get("assets")
    if not isinstance(assets, list):
        raise AssetError("Manifest assets must be a list.")
    seen: set[str] = set()
    for entry in assets:
        if not isinstance(entry, dict):
            raise AssetError("Manifest asset entry must be an object.")
        asset_id = entry.get("id")
        if not isinstance(asset_id, str) or not ASSET_ID_RE.fullmatch(asset_id):
            raise AssetError("Manifest asset identifier is invalid.")
        if asset_id in seen:
            raise AssetError(f"Duplicate asset identifier in manifest: {asset_id}.")
        seen.add(asset_id)
        if entry.get("category") != category or not isinstance(entry.get("created_at"), str):
            raise AssetError("Manifest asset category or timestamp is invalid.")
        for key in ("source", "visual", "segmentation", "quality", "benchmark", "files"):
            if not isinstance(entry.get(key), dict):
                raise AssetError(f"Manifest asset is missing {key}.")
        source = entry["source"]
        for key in (
            "type", "application", "window_title", "screenshot", "screenshot_sha256",
            "image_width", "image_height", "crop", "crop_width", "crop_height",
        ):
            if key not in source:
                raise AssetError(f"Manifest source provenance is missing {key}.")
        crop = source["crop"]
        if not isinstance(crop, dict) or any(k not in crop for k in ("x", "y", "width", "height")):
            raise AssetError("Manifest crop coordinates are invalid.")
        segmentation = entry["segmentation"]
        if segmentation.get("status") not in ("succeeded", "failed"):
            raise AssetError("Manifest segmentation status is invalid.")
        if segmentation.get("method") != "grabcut" or not isinstance(segmentation.get("parameters"), dict):
            raise AssetError("Manifest segmentation method or parameters are invalid.")
        quality = entry["quality"]
        score = quality.get("human_score")
        if score is not None and (not isinstance(score, int) or isinstance(score, bool) or not 0 <= score <= 100):
            raise AssetError("Manifest human quality score is invalid.")
        if quality.get("review_status") not in ("pending", "approved", "rejected"):
            raise AssetError("Manifest review status is invalid.")
        benchmark = entry["benchmark"]
        if not isinstance(benchmark.get("recognition_score"), (int, float, type(None))):
            raise AssetError("Manifest benchmark score is invalid.")
        files = entry["files"]
        for kind in ("original", "mask", "asset"):
            spec = files.get(kind)
            if spec is None:
                if kind == "original":
                    raise AssetError("Manifest original crop file is missing.")
                continue
            if not isinstance(spec, dict) or not isinstance(spec.get("path"), str) or not isinstance(spec.get("sha256"), str):
                raise AssetError(f"Manifest {kind} file metadata is invalid.")
    return data


def load_manifest(category_dir: Path, category: str) -> dict:
    path = _manifest_path(category_dir)
    if not path.exists():
        return _empty_manifest(category)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise AssetError("Cannot read asset manifest.") from exc
    return validate_manifest(data, category)


def _commit_manifest_and_sheet(category_dir: Path, manifest: dict) -> None:
    sheet_bytes = _render_contact_sheet(category_dir, manifest)
    manifest_bytes = (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    manifest_target = _manifest_path(category_dir)
    previous_manifest = manifest_target.read_bytes() if manifest_target.exists() else None
    manifest_temp = _write_temp(category_dir, ".manifest-", manifest_bytes)
    sheet_temp = Path()
    manifest_replaced = False
    try:
        sheet_temp = _write_temp(category_dir, ".contact-sheet-", sheet_bytes)
        os.replace(manifest_temp, manifest_target)
        manifest_replaced = True
        os.replace(sheet_temp, _contact_sheet_path(category_dir))
    except BaseException:
        manifest_temp.unlink(missing_ok=True)
        if sheet_temp != Path():
            sheet_temp.unlink(missing_ok=True)
        if manifest_replaced:
            if previous_manifest is None:
                manifest_target.unlink(missing_ok=True)
            else:
                _atomic_write_bytes(manifest_target, previous_manifest)
        raise


def _remove_files(paths: list[Path]) -> None:
    for path in paths:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass


def _write_new_file(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    created = False
    try:
        with open(path, "xb") as handle:
            created = True
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        if created:
            path.unlink(missing_ok=True)
        raise


def _screenshot_path(config: AssetConfig, name: str) -> Path:
    if not SCREENSHOT_RE.fullmatch(name):
        raise AssetError("Invalid screenshot identifier.")
    directory = config.screenshot_dir.resolve()
    path = (directory / name).resolve()
    if path.parent != directory:
        raise AssetError("Invalid screenshot path.")
    return path


def _store_screenshot(raw: bytes, extension: str, config: AssetConfig) -> tuple[str, str]:
    digest = _sha256_bytes(raw)
    name = f"{digest[:20]}{extension}"
    path = _screenshot_path(config, name)
    config.screenshot_dir.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        _write_new_file(path, raw)
    return name, digest


def _load_source_screenshot(config: AssetConfig, name: str) -> tuple[np.ndarray, str, bytes]:
    path = _screenshot_path(config, name)
    if not path.is_file():
        raise AssetError("Screenshot not found.")
    raw = path.read_bytes()
    digest = _sha256_bytes(raw)
    image = _decode_image(raw)
    return image, digest, raw


def _validate_crop(crop: dict, image: np.ndarray) -> None:
    height, width = image.shape[:2]
    x, y = crop["x"], crop["y"]
    crop_w, crop_h = crop["width"], crop["height"]
    if x < 0 or y < 0 or crop_w <= 0 or crop_h <= 0:
        raise HTTPException(422, "Crop coordinates are invalid.")
    if x + crop_w > width or y + crop_h > height:
        raise HTTPException(422, "Crop is outside the source image.")


def _crop_dict(crop: CropSpec) -> dict:
    return {"x": crop.x, "y": crop.y, "width": crop.width, "height": crop.height}


def _resolve_segmentation_options(
    config: AssetConfig, padding_px: int | None, iterations: int | None
) -> tuple[int, int]:
    return (
        config.padding_px if padding_px is None else padding_px,
        config.iterations if iterations is None else iterations,
    )


def _sharpness(crop: np.ndarray) -> dict:
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    value = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    return {"method": "laplacian_variance", "value": round(value, 6)}


def _attempt_record(segmentation: dict, timestamp: str) -> dict:
    return {
        "timestamp": timestamp,
        "method": segmentation["method"],
        "parameters": dict(segmentation["parameters"]),
        "status": segmentation["status"],
        "failure_details": segmentation["failure_details"],
        "foreground_pixels": segmentation["foreground_pixels"],
        "foreground_coverage_pct": segmentation["foreground_coverage_pct"],
        "connected_components": segmentation["connected_components"],
        "sharpness": dict(segmentation["sharpness"]),
    }


def _preview_clock() -> float:
    return time.monotonic()


def _purge_expired_previews(now: float) -> None:
    ttl = PREVIEW_CACHE_TTL_SECONDS
    expired = [
        token for token, cached in _PREVIEW_CACHE.items()
        if now - cached.created_at >= ttl
    ]
    for token in expired:
        _PREVIEW_CACHE.pop(token, None)


def _store_preview(
    result: dict, source_sha256: str, crop: dict, parameters: dict
) -> None:
    token = result["preview_token"]
    cached = _CachedPreview(
        token=token,
        source_sha256=source_sha256,
        crop=dict(crop),
        parameters=dict(parameters),
        result={
            "original_png": result["original_png"],
            "mask_png": result["mask_png"],
            "asset_png": result["asset_png"],
            "segmentation": dict(result["segmentation"]),
            "checksums": dict(result["checksums"]),
            "preview_token": token,
        },
        created_at=_preview_clock(),
    )
    capacity = max(1, int(PREVIEW_CACHE_MAX_ENTRIES))
    with _PREVIEW_CACHE_LOCK:
        _purge_expired_previews(cached.created_at)
        _PREVIEW_CACHE.pop(token, None)
        while len(_PREVIEW_CACHE) >= capacity:
            _PREVIEW_CACHE.popitem(last=False)
        _PREVIEW_CACHE[token] = cached


def _get_preview(token: str) -> _CachedPreview | None:
    now = _preview_clock()
    with _PREVIEW_CACHE_LOCK:
        _purge_expired_previews(now)
        cached = _PREVIEW_CACHE.get(token)
        if cached is None:
            return None
        _PREVIEW_CACHE.move_to_end(token)
        return cached


def _clear_preview_cache() -> None:
    with _PREVIEW_CACHE_LOCK:
        _PREVIEW_CACHE.clear()


def _preview_token(
    source_sha256: str, crop: dict, parameters: dict, checksums: dict, segmentation: dict
) -> str:
    token_source = json.dumps(
        {
            "source_sha256": source_sha256,
            "crop": crop,
            "parameters": parameters,
            "checksums": checksums,
            "status": segmentation["status"],
            "failure_details": segmentation["failure_details"],
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return _sha256_bytes(token_source)


def _process_crop(
    source: np.ndarray,
    source_sha256: str,
    crop: dict,
    padding_px: int,
    iterations: int,
) -> dict:
    _validate_crop(crop, source)
    x, y = crop["x"], crop["y"]
    width, height = crop["width"], crop["height"]
    original = source[y:y + height, x:x + width].copy()
    parameters = {"padding_px": padding_px, "iterations": iterations}
    sharpness = _sharpness(original)
    mask: np.ndarray | None = None
    failure_details: str | None = None

    pad_x0 = max(0, x - padding_px)
    pad_y0 = max(0, y - padding_px)
    pad_x1 = min(source.shape[1], x + width + padding_px)
    pad_y1 = min(source.shape[0], y + height + padding_px)
    local = source[pad_y0:pad_y1, pad_x0:pad_x1].copy()
    local_x, local_y = x - pad_x0, y - pad_y0
    grab_mask = np.zeros(local.shape[:2], np.uint8)
    bgd_model = np.zeros((1, 65), np.float64)
    fgd_model = np.zeros((1, 65), np.float64)
    try:
        cv2.grabCut(
            local, grab_mask, (local_x, local_y, width, height),
            bgd_model, fgd_model, iterations, cv2.GC_INIT_WITH_RECT,
        )
    except cv2.error as exc:
        failure_details = f"GrabCut failed: {exc}"
    else:
        foreground = np.where(
            (grab_mask == cv2.GC_FGD) | (grab_mask == cv2.GC_PR_FGD), 255, 0
        ).astype(np.uint8)
        roi_mask = np.ascontiguousarray(foreground[local_y:local_y + height, local_x:local_x + width])
        if cv2.countNonZero(roi_mask) == 0:
            failure_details = "GrabCut produced an empty foreground mask."
        else:
            mask = roi_mask

    original_png = _encode_png(original)
    checksums = {"original_sha256": _sha256_bytes(original_png), "mask_sha256": None, "asset_sha256": None}
    mask_png: bytes | None = None
    asset_png: bytes | None = None
    asset: np.ndarray | None = None
    if mask is None:
        segmentation = {
            "method": "grabcut",
            "parameters": parameters,
            "status": "failed",
            "failure_details": failure_details or "Segmentation failed.",
            "foreground_pixels": 0,
            "foreground_coverage_pct": 0.0,
            "connected_components": 0,
            "sharpness": sharpness,
        }
    else:
        foreground_pixels = int(cv2.countNonZero(mask))
        component_count = max(0, int(cv2.connectedComponents(mask, connectivity=8)[0]) - 1)
        segmentation = {
            "method": "grabcut",
            "parameters": parameters,
            "status": "succeeded",
            "failure_details": None,
            "foreground_pixels": foreground_pixels,
            "foreground_coverage_pct": round(foreground_pixels * 100.0 / (width * height), 4),
            "connected_components": component_count,
            "sharpness": sharpness,
        }
        mask_png = _encode_png(mask)
        asset = np.dstack([original, mask])
        asset_png = _encode_png(asset)
        checksums["mask_sha256"] = _sha256_bytes(mask_png)
        checksums["asset_sha256"] = _sha256_bytes(asset_png)

    preview_token = _preview_token(
        source_sha256, crop, parameters, checksums, segmentation
    )
    return {
        "original": original,
        "mask": mask,
        "asset": asset,
        "original_png": original_png,
        "mask_png": mask_png,
        "asset_png": asset_png,
        "segmentation": segmentation,
        "checksums": checksums,
        "preview_token": preview_token,
    }


def _fit_panel(image: np.ndarray, size: int) -> np.ndarray:
    height, width = image.shape[:2]
    scale = min(size / max(width, 1), size / max(height, 1))
    new_w = max(1, round(width * scale))
    new_h = max(1, round(height * scale))
    resized = cv2.resize(image, (new_w, new_h), interpolation=cv2.INTER_NEAREST)
    panel = np.full((size, size, 3), (18, 22, 25), dtype=np.uint8)
    y0 = (size - new_h) // 2
    x0 = (size - new_w) // 2
    panel[y0:y0 + new_h, x0:x0 + new_w] = resized
    return panel


def _placeholder_panel(text: str, size: int) -> np.ndarray:
    panel = np.full((size, size, 3), (30, 25, 25), dtype=np.uint8)
    cv2.putText(panel, text, (10, size // 2), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (160, 160, 210), 1, cv2.LINE_AA)
    return panel


def _checkerboard(width: int, height: int, size: int = 12) -> np.ndarray:
    yy, xx = np.indices((height, width))
    tiles = ((xx // size) + (yy // size)) % 2
    board = np.empty((height, width, 3), dtype=np.uint8)
    board[tiles == 0] = (74, 74, 74)
    board[tiles == 1] = (120, 120, 120)
    return board


def _read_png(path: Path, flags: int) -> np.ndarray | None:
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    return cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), flags)


def _render_contact_sheet(category_dir: Path, manifest: dict) -> bytes:
    assets = manifest["assets"]
    panel_size = 160
    gap = 12
    header = 30
    row_height = header + panel_size + gap
    width = gap + 3 * panel_size + 2 * gap + gap
    height = max(row_height, gap + len(assets) * row_height)
    sheet = np.full((height, width, 3), (25, 28, 32), dtype=np.uint8)
    colors = {
        "pending": (180, 190, 196),
        "approved": (170, 230, 180),
        "rejected": (135, 140, 241),
    }
    for index, entry in enumerate(assets):
        row_y = gap + index * row_height
        review = entry["quality"]["review_status"]
        score = entry["quality"]["human_score"]
        orientation = entry["visual"]["orientation"]
        seg_status = entry["segmentation"]["status"]
        title = (
            f"{entry['id']} | orient={orientation} | score={score if score is not None else '--'}"
            f" | review={review} | seg={seg_status}"
        )
        cv2.putText(
            sheet, title, (gap, row_y + 18), cv2.FONT_HERSHEY_SIMPLEX, 0.45,
            colors.get(review, colors["pending"]), 1, cv2.LINE_AA,
        )
        panel_y = row_y + header
        x_positions = [gap + i * (panel_size + gap) for i in range(3)]
        files = entry["files"]

        original = None
        if files.get("original"):
            original = _read_png(category_dir / files["original"]["path"], cv2.IMREAD_COLOR)
        if original is None:
            panels = [_placeholder_panel("No original", panel_size)]
        else:
            panels = [_fit_panel(original, panel_size)]

        mask_spec = files.get("mask")
        mask_image = None
        if mask_spec:
            mask_image = _read_png(category_dir / mask_spec["path"], cv2.IMREAD_GRAYSCALE)
        if mask_image is None:
            panels.append(_placeholder_panel("No mask", panel_size))
        else:
            panels.append(_fit_panel(cv2.cvtColor(mask_image, cv2.COLOR_GRAY2BGR), panel_size))

        asset_spec = files.get("asset")
        asset_image = None
        if asset_spec:
            asset_image = _read_png(category_dir / asset_spec["path"], cv2.IMREAD_UNCHANGED)
        if asset_image is None or asset_image.ndim != 3 or asset_image.shape[2] != 4:
            panels.append(_placeholder_panel("No transparent PNG", panel_size))
        else:
            bgr = asset_image[:, :, :3]
            alpha = asset_image[:, :, 3:4].astype(np.float32) / 255.0
            board = _checkerboard(asset_image.shape[1], asset_image.shape[0])
            composite = (bgr.astype(np.float32) * alpha + board.astype(np.float32) * (1.0 - alpha)).astype(np.uint8)
            panels.append(_fit_panel(composite, panel_size))

        for x_pos, panel in zip(x_positions, panels):
            sheet[panel_y:panel_y + panel_size, x_pos:x_pos + panel_size] = panel
            cv2.rectangle(
                sheet, (x_pos, panel_y), (x_pos + panel_size - 1, panel_y + panel_size - 1),
                (70, 80, 88), 1,
            )
    return _encode_png(sheet)


def _is_runelite_title(title: str) -> bool:
    return bool(re.match(r"^runelite\b", title.strip(), re.IGNORECASE))


def _safe_text(value: object) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def _window_title(service: WindowService, window_id: str) -> str:
    getter = getattr(service, "title", None)
    if callable(getter):
        try:
            value = _safe_text(getter(window_id))
            if value:
                return value
        except (AttributeError, TypeError, ValueError, OSError, CaptureError):
            return ""
    return ""


def _application_name(service: WindowService, pid: int, title: str) -> str:
    getter = getattr(service, "process_name", None)
    if callable(getter):
        try:
            value = getter(pid)
            if isinstance(value, str) and value.strip():
                return Path(value.strip()).stem
        except (AttributeError, TypeError, ValueError, OSError, CaptureError):
            pass
    if _is_runelite_title(title):
        return "RuneLite"
    return "Unknown"


def _next_asset_id(category_dir: Path, category: str, manifest: dict) -> str:
    highest = 0
    pattern = re.compile(rf"^{re.escape(category)}_([0-9]{{4,}})$")
    for entry in manifest["assets"]:
        match = pattern.fullmatch(entry["id"])
        if match:
            highest = max(highest, int(match.group(1)))
    for folder in ("original", "masked", "masks"):
        directory = category_dir / folder
        if directory.is_dir():
            for path in directory.glob(f"{category}_*.png"):
                match = pattern.fullmatch(path.stem)
                if match:
                    highest = max(highest, int(match.group(1)))
    number = highest + 1
    while True:
        candidate = f"{category}_{number:04d}"
        if not any(
            (category_dir / folder / f"{candidate}.png").exists()
            for folder in ("original", "masked", "masks")
        ):
            return candidate
        number += 1


def _file_entry(path: Path, category_dir: Path, sha256: str) -> dict:
    return {"path": path.relative_to(category_dir).as_posix(), "sha256": sha256}


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


# Request models


class ConfigDictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CaptureRequest(ConfigDictModel):
    window_id: str = Field(pattern=r"^[0-9]{1,20}$")
    pid: int = Field(gt=0, le=4294967295)


class ImportRequest(ConfigDictModel):
    filename: str = Field(min_length=1, max_length=255)
    image: str = Field(min_length=1, max_length=MAX_IMPORT_DATA_URL)


class CropSpec(ConfigDictModel):
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    width: int = Field(gt=0)
    height: int = Field(gt=0)


class PreviewRequest(ConfigDictModel):
    screenshot: str = Field(max_length=64)
    crop: CropSpec
    padding_px: int | None = Field(default=None, ge=0, le=256)
    iterations: int | None = Field(default=None, ge=1, le=20)


class SourceInput(ConfigDictModel):
    type: Literal["window_capture", "imported_image"]
    application: str | None = Field(default=None, max_length=128)
    window_title: str | None = Field(default=None, max_length=512)
    window_id: str | None = Field(default=None, pattern=r"^[0-9]{1,20}$")
    pid: int | None = Field(default=None, gt=0, le=4294967295)
    original_filename: str | None = Field(default=None, max_length=255)


class VisualInput(ConfigDictModel):
    orientation: Orientation = "unknown"
    pose: str | None = Field(default=None, max_length=64)
    camera_perspective: str | None = Field(default=None, max_length=64)
    camera_zoom: str | None = Field(default=None, max_length=32)
    notes: str = Field(default="", max_length=2000)


class QualityInput(ConfigDictModel):
    human_score: int | None = Field(default=None, ge=0, le=100)
    review_status: ReviewStatus = "pending"


class CreateAssetRequest(ConfigDictModel):
    category: str = Field(pattern=r"^[a-z][a-z0-9_-]{0,31}$")
    screenshot: str = Field(max_length=64)
    source: SourceInput
    crop: CropSpec
    padding_px: int | None = Field(default=None, ge=0, le=256)
    iterations: int | None = Field(default=None, ge=1, le=20)
    preview_token: str = Field(pattern=r"^[0-9a-f]{64}$")
    visual: VisualInput = Field(default_factory=VisualInput)
    quality: QualityInput = Field(default_factory=QualityInput)


class UpdateAssetRequest(ConfigDictModel):
    orientation: Orientation | None = None
    pose: str | None = Field(default=None, max_length=64)
    camera_perspective: str | None = Field(default=None, max_length=64)
    camera_zoom: str | None = Field(default=None, max_length=32)
    notes: str | None = Field(default=None, max_length=2000)
    human_score: int | None = Field(default=None, ge=0, le=100)
    review_status: ReviewStatus | None = None


class RetryRequest(ConfigDictModel):
    padding_px: int | None = Field(default=None, ge=0, le=256)
    iterations: int | None = Field(default=None, ge=1, le=20)


def _source_description(
    source: SourceInput,
    screenshot: str,
    screenshot_sha256: str,
    width: int,
    height: int,
    crop: CropSpec,
) -> dict:
    data = {
        "type": source.type,
        "application": source.application,
        "window_title": source.window_title,
        "screenshot": screenshot,
        "screenshot_sha256": screenshot_sha256,
        "image_width": width,
        "image_height": height,
        "crop": _crop_dict(crop),
        "crop_width": crop.width,
        "crop_height": crop.height,
    }
    if source.window_id is not None:
        data["window_id"] = source.window_id
    if source.pid is not None:
        data["pid"] = source.pid
    if source.original_filename is not None:
        data["original_filename"] = Path(source.original_filename).name
    return data


def _preview_response(result: dict, crop: CropSpec, source_sha256: str) -> dict:
    return {
        "original": encode_frame(result["original"]),
        "mask": encode_frame(result["mask"]) if result["mask"] is not None else None,
        "asset": encode_frame(result["asset"]) if result["asset"] is not None else None,
        "segmentation": result["segmentation"],
        "checksums": result["checksums"],
        "parameters": result["segmentation"]["parameters"],
        "preview_token": result["preview_token"],
        "crop": _crop_dict(crop),
        "source_sha256": source_sha256,
    }


def build_assets_router(get_windows: Callable[[], WindowService]) -> APIRouter:
    router = APIRouter()

    @router.get("/api/assets/windows")
    def asset_windows():
        try:
            service = get_windows()
            windows = service.enumerate()
        except CaptureError as exc:
            raise HTTPException(503, str(exc)) from exc
        applications: dict[int, str] = {}
        items = []
        runelite_ids: list[str] = []
        for window in windows:
            is_runelite = _is_runelite_title(window.title)
            if window.pid not in applications:
                applications[window.pid] = _application_name(service, window.pid, window.title)
            items.append({
                "id": window.id,
                "pid": window.pid,
                "title": window.title,
                "minimized": window.minimized,
                "bounds": asdict(window.bounds) if window.bounds is not None else None,
                "is_runelite": is_runelite,
                "application": applications[window.pid],
            })
            if is_runelite:
                runelite_ids.append(window.id)
        preselected = runelite_ids[0] if len(runelite_ids) == 1 else None
        return {
            "windows": items,
            "runelite_count": len(runelite_ids),
            "runelite_available": bool(runelite_ids),
            "preselected_id": preselected,
        }

    @router.post("/api/assets/capture")
    def capture_screenshot(request: CaptureRequest):
        started = perf_counter()
        try:
            service = get_windows()
            title = _window_title(service, request.window_id)
            application = _application_name(service, request.pid, title)
            image, bounds = grab_client_area(service, request.window_id, request.pid)
        except CaptureError as exc:
            raise HTTPException(409, str(exc)) from exc
        except Exception as exc:
            raise HTTPException(500, f"Capture failed ({type(exc).__name__}).") from exc
        try:
            config = load_config()
            raw = _encode_png(image)
            screenshot, digest = _store_screenshot(raw, ".png", config)
        except AssetError as exc:
            raise HTTPException(500, str(exc)) from exc
        source = {
            "type": "window_capture",
            "application": application,
            "window_title": title or None,
            "window_id": request.window_id,
            "pid": request.pid,
            "original_filename": None,
        }
        return {
            **encode_frame(image),
            "screenshot": screenshot,
            "source_sha256": digest,
            "source": source,
            "bounds": asdict(bounds),
            "elapsed_ms": round((perf_counter() - started) * 1000, 1),
        }

    @router.post("/api/assets/screenshots/import")
    def import_screenshot(request: ImportRequest):
        started = perf_counter()
        try:
            header, payload = request.image.split(",", 1)
            if not header.startswith("data:image/") or ";base64" not in header:
                raise ValueError("Expected an image data URL.")
            raw = base64.b64decode(payload, validate=True)
            extension = _image_extension(raw)
            if extension is None:
                raise ValueError("Unsupported image format. Use PNG, JPEG, or WebP.")
            image = _decode_image(raw)
            height, width = image.shape[:2]
            if width * height > MAX_IMPORT_PIXELS:
                raise ValueError("Image exceeds four megapixels.")
        except (ValueError, binascii.Error) as exc:
            raise HTTPException(422, str(exc)) from exc
        except AssetError as exc:
            raise HTTPException(422, str(exc)) from exc
        try:
            config = load_config()
            screenshot, digest = _store_screenshot(raw, extension, config)
        except AssetError as exc:
            raise HTTPException(500, str(exc)) from exc
        source = {
            "type": "imported_image",
            "application": None,
            "window_title": None,
            "original_filename": Path(request.filename).name,
        }
        return {
            **encode_frame(image),
            "screenshot": screenshot,
            "source_sha256": digest,
            "source": source,
            "elapsed_ms": round((perf_counter() - started) * 1000, 1),
        }

    @router.post("/api/assets/preview")
    def preview_asset(request: PreviewRequest):
        started = perf_counter()
        try:
            config = load_config()
            source_image, source_sha256, _ = _load_source_screenshot(config, request.screenshot)
            crop = _crop_dict(request.crop)
            _validate_crop(crop, source_image)
            padding_px, iterations = _resolve_segmentation_options(
                config, request.padding_px, request.iterations
            )
            parameters = {"padding_px": padding_px, "iterations": iterations}
            result = _process_crop(
                source_image, source_sha256, crop, padding_px, iterations
            )
            response = _preview_response(result, request.crop, source_sha256)
            _store_preview(result, source_sha256, crop, parameters)
        except AssetError as exc:
            raise HTTPException(422, str(exc)) from exc
        return {
            **response,
            "elapsed_ms": round((perf_counter() - started) * 1000, 1),
        }

    @router.post("/api/assets")
    def create_asset(request: CreateAssetRequest):
        try:
            config = load_config()
        except AssetError as exc:
            raise HTTPException(500, str(exc)) from exc
        _require_category(request.category, config)
        try:
            source_image, source_sha256, _ = _load_source_screenshot(config, request.screenshot)
        except AssetError as exc:
            raise HTTPException(422, str(exc)) from exc
        crop = _crop_dict(request.crop)
        _validate_crop(crop, source_image)
        padding_px, iterations = _resolve_segmentation_options(
            config, request.padding_px, request.iterations
        )
        parameters = {"padding_px": padding_px, "iterations": iterations}
        cached = _get_preview(request.preview_token)
        if cached is None:
            raise HTTPException(
                409, "Preview is stale or expired. Regenerate the mask preview before saving."
            )
        result = cached.result
        token_valid = (
            cached.token == request.preview_token
            and result["preview_token"] == request.preview_token
            and cached.source_sha256 == source_sha256
            and cached.crop == crop
            and cached.parameters == parameters
            and _preview_token(
                cached.source_sha256,
                cached.crop,
                cached.parameters,
                result["checksums"],
                result["segmentation"],
            ) == request.preview_token
        )
        if not token_valid:
            raise HTTPException(
                409, "Preview is stale or expired. Regenerate the mask preview before saving."
            )

        category_dir = config.root / request.category
        lock = _category_lock(category_dir)
        with lock:
            try:
                manifest = load_manifest(category_dir, request.category)
            except AssetError as exc:
                raise HTTPException(500, str(exc)) from exc
            original_sha256 = result["checksums"]["original_sha256"]
            for existing in manifest["assets"]:
                if existing["files"]["original"]["sha256"] == original_sha256:
                    raise HTTPException(
                        409,
                        f"Duplicate asset: original crop matches existing asset {existing['id']}.",
                    )
            asset_id = _next_asset_id(category_dir, request.category, manifest)
            original_path = category_dir / "original" / f"{asset_id}.png"
            mask_path = category_dir / "masks" / f"{asset_id}.png"
            masked_path = category_dir / "masked" / f"{asset_id}.png"
            files = {
                "original": _file_entry(
                    original_path, category_dir, result["checksums"]["original_sha256"]
                ),
                "mask": None,
                "asset": None,
            }
            created: list[Path] = []
            try:
                _write_new_file(original_path, result["original_png"])
                created.append(original_path)
                if result["segmentation"]["status"] == "succeeded":
                    _write_new_file(mask_path, result["mask_png"])
                    created.append(mask_path)
                    _write_new_file(masked_path, result["asset_png"])
                    created.append(masked_path)
                    files["mask"] = _file_entry(
                        mask_path, category_dir, result["checksums"]["mask_sha256"]
                    )
                    files["asset"] = _file_entry(
                        masked_path, category_dir, result["checksums"]["asset_sha256"]
                    )
                now = _utc_now()
                segmentation = dict(result["segmentation"])
                segmentation["attempts"] = [_attempt_record(result["segmentation"], now)]
                entry = {
                    "id": asset_id,
                    "category": request.category,
                    "created_at": now,
                    "source": _source_description(
                        request.source,
                        request.screenshot,
                        source_sha256,
                        source_image.shape[1],
                        source_image.shape[0],
                        request.crop,
                    ),
                    "visual": request.visual.model_dump(),
                    "segmentation": segmentation,
                    "quality": request.quality.model_dump(),
                    "benchmark": {"recognition_score": None, "benchmark_id": None},
                    "files": files,
                }
                manifest["assets"].append(entry)
                _commit_manifest_and_sheet(category_dir, manifest)
            except (OSError, AssetError) as exc:
                _remove_files(created)
                raise HTTPException(500, f"Unable to save asset ({type(exc).__name__}).") from exc
            except BaseException:
                _remove_files(created)
                raise
            return entry

    @router.get("/api/assets")
    def list_assets(category: str | None = None):
        try:
            config = load_config()
        except AssetError as exc:
            raise HTTPException(500, str(exc)) from exc
        selected = category or config.categories[0]
        _require_category(selected, config)
        category_dir = config.root / selected
        try:
            manifest = load_manifest(category_dir, selected)
        except AssetError as exc:
            raise HTTPException(500, str(exc)) from exc
        return {
            "categories": list(config.categories),
            "default_category": config.categories[0],
            "category": selected,
            "grabcut": {"padding_px": config.padding_px, "iterations": config.iterations},
            "assets": manifest["assets"],
            "contact_sheet_url": (
                f"/api/assets/{selected}/contact-sheet" if manifest["assets"] else None
            ),
        }

    @router.patch("/api/assets/{category}/{asset_id}")
    def update_asset(category: str, asset_id: str, request: UpdateAssetRequest):
        try:
            config = load_config()
        except AssetError as exc:
            raise HTTPException(500, str(exc)) from exc
        _require_category(category, config)
        _require_asset_id(asset_id)
        category_dir = config.root / category
        updates = request.model_dump(exclude_unset=True)
        lock = _category_lock(category_dir)
        with lock:
            try:
                manifest = load_manifest(category_dir, category)
            except AssetError as exc:
                raise HTTPException(500, str(exc)) from exc
            entry = next((item for item in manifest["assets"] if item["id"] == asset_id), None)
            if entry is None:
                raise HTTPException(404, "Asset not found.")
            for key in ("orientation", "pose", "camera_perspective", "camera_zoom", "notes"):
                if key in updates:
                    if updates[key] is None and key != "orientation":
                        entry["visual"][key] = None
                    elif updates[key] is not None:
                        entry["visual"][key] = updates[key]
            if "human_score" in updates:
                entry["quality"]["human_score"] = updates["human_score"]
            if "review_status" in updates and updates["review_status"] is not None:
                entry["quality"]["review_status"] = updates["review_status"]
            try:
                _commit_manifest_and_sheet(category_dir, manifest)
            except (OSError, AssetError) as exc:
                raise HTTPException(500, f"Unable to update manifest ({type(exc).__name__}).") from exc
            return entry

    @router.post("/api/assets/{category}/{asset_id}/retry")
    def retry_segmentation(category: str, asset_id: str, request: RetryRequest):
        try:
            config = load_config()
        except AssetError as exc:
            raise HTTPException(500, str(exc)) from exc
        _require_category(category, config)
        _require_asset_id(asset_id)
        category_dir = config.root / category
        lock = _category_lock(category_dir)
        with lock:
            try:
                manifest = load_manifest(category_dir, category)
            except AssetError as exc:
                raise HTTPException(500, str(exc)) from exc
            entry = next((item for item in manifest["assets"] if item["id"] == asset_id), None)
            if entry is None:
                raise HTTPException(404, "Asset not found.")
            segmentation_existing = entry["segmentation"]
            if segmentation_existing["status"] != "failed":
                raise HTTPException(409, "Only failed segmentation assets can be retried.")
            try:
                source_image, source_sha256, _ = _load_source_screenshot(
                    config, entry["source"]["screenshot"]
                )
            except AssetError as exc:
                raise HTTPException(409, str(exc)) from exc
            old_parameters = segmentation_existing.get("parameters", {})
            padding_px = (
                request.padding_px if request.padding_px is not None
                else int(old_parameters.get("padding_px", config.padding_px))
            )
            iterations = (
                request.iterations if request.iterations is not None
                else int(old_parameters.get("iterations", config.iterations))
            )
            crop = entry["source"]["crop"]
            result = _process_crop(source_image, source_sha256, crop, padding_px, iterations)
            if result["checksums"]["original_sha256"] != entry["files"]["original"]["sha256"]:
                raise HTTPException(409, "Source crop no longer matches the preserved original.")
            created: list[Path] = []
            try:
                now = _utc_now()
                segmentation = dict(result["segmentation"])
                previous_attempts = list(segmentation_existing.get("attempts", []))
                segmentation["attempts"] = [
                    *previous_attempts,
                    _attempt_record(result["segmentation"], now),
                ]
                entry["segmentation"] = segmentation
                if result["segmentation"]["status"] == "succeeded":
                    mask_path = category_dir / "masks" / f"{asset_id}.png"
                    masked_path = category_dir / "masked" / f"{asset_id}.png"
                    _write_new_file(mask_path, result["mask_png"])
                    created.append(mask_path)
                    _write_new_file(masked_path, result["asset_png"])
                    created.append(masked_path)
                    entry["files"]["mask"] = _file_entry(
                        mask_path, category_dir, result["checksums"]["mask_sha256"]
                    )
                    entry["files"]["asset"] = _file_entry(
                        masked_path, category_dir, result["checksums"]["asset_sha256"]
                    )
                _commit_manifest_and_sheet(category_dir, manifest)
            except (OSError, AssetError) as exc:
                _remove_files(created)
                raise HTTPException(500, f"Unable to update asset ({type(exc).__name__}).") from exc
            except BaseException:
                _remove_files(created)
                raise
            return entry

    @router.get("/api/assets/{category}/{asset_id}/files/{kind}")
    def asset_file(category: str, asset_id: str, kind: str):
        try:
            config = load_config()
        except AssetError as exc:
            raise HTTPException(500, str(exc)) from exc
        _require_category(category, config)
        _require_asset_id(asset_id)
        if kind not in ("original", "mask", "asset"):
            raise HTTPException(404, "Asset file type not found.")
        category_dir = config.root / category
        try:
            manifest = load_manifest(category_dir, category)
        except AssetError as exc:
            raise HTTPException(500, str(exc)) from exc
        entry = next((item for item in manifest["assets"] if item["id"] == asset_id), None)
        if entry is None:
            raise HTTPException(404, "Asset not found.")
        spec = entry["files"].get(kind)
        if spec is None:
            raise HTTPException(404, "Asset file not available.")
        base = category_dir.resolve()
        path = (category_dir / spec["path"]).resolve()
        if not path.is_relative_to(base) or not path.is_file():
            raise HTTPException(404, "Asset file not found.")
        return FileResponse(path, media_type="image/png")

    @router.get("/api/assets/{category}/contact-sheet")
    def contact_sheet(category: str):
        try:
            config = load_config()
        except AssetError as exc:
            raise HTTPException(500, str(exc)) from exc
        _require_category(category, config)
        category_dir = config.root / category
        path = _contact_sheet_path(category_dir)
        if not path.is_file():
            raise HTTPException(404, "Contact sheet not found.")
        return FileResponse(path, media_type="image/png")

    return router
