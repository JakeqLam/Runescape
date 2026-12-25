"""Read-only goblin recognition engine for Vision Studio.

Pipeline (all local, no game input):
  1. HSV colour-model likelihood map built once from the curated reference assets.
  2. Textured density map -> non-maximum-suppressed proposal peaks (~120 per frame).
  3. 64x64 patch features (HOG + colour layout + likelihood stats) fed to a small
     linear classifier whose weights were trained offline on the reference
     screenshots only (see experiments/recognition_v0.5.0).
  4. HUD layout mask, metal-pixel gate, flat-slab (staircase) rejection, refinement.
  5. Bounding box estimated from the local colour-mask component; matched reference
     asset id and similarity from resized masked ZNCC against the 13 good references.

Reference assets and model weights are loaded once and reused across frames.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np

ASSETS = Path(__file__).resolve().parents[2] / "assets" / "goblin"
MODEL_PATH = Path(__file__).resolve().with_name("recognition_model.npz")
GOOD_IDS = [f"goblin_{i:04d}" for i in range(1, 16) if f"goblin_{i:04d}" not in ("goblin_0011", "goblin_0014")]
HOG_DIM = 7 * 7 * 36

# Colour-model / proposal / verification configuration (values frozen at v0.5)
COLOR_MIN_SUPPORT = 0.0008
COLOR_SMOOTHING = 0.0002
TEXTURE_STD = 8.0
DENSITY_LIKELIHOOD = 3.0
DENSITY_WINDOW = 40
PEAK_LIMIT = 120
PEAK_MIN_DISTANCE = 34
PEAK_MIN_VALUE = 0.05
MASK_LIKELIHOOD = 2.5
METAL_GATE = 0.03
DEDUPE_RADIUS = 38.0
DEDUPE_IOU_THRESHOLD = 0.55
SLAB_MIN_WIDTH = 80
SLAB_MAX_HEIGHT = 40
SLAB_MIN_AREA = 400
COMPONENT_MIN_AREA = 150
COMPONENT_MAX_DIM = 92
COMPONENT_MAX_ASPECT = 2.4
MIN_BOX_SIZE = 44

_YS, _XS = np.indices((64, 64))
_CELL_BIN = (((_YS // 8) * 8 + (_XS // 8)) * 9)
_BLOCK_IDX = [(by, bx) for by in range(7) for bx in range(7)]


_Q_LUT = np.zeros((256, 1, 3), np.uint8)
_Q_LUT[:, 0, 0] = np.clip(np.arange(256) * 18 // 180, 0, 17)
_Q_LUT[:, 0, 1] = np.clip(np.arange(256) * 8 // 256, 0, 7)
_Q_LUT[:, 0, 2] = np.clip(np.arange(256) * 8 // 256, 0, 7)


def _quantize_hsv_array(hsv: np.ndarray) -> np.ndarray:
    """Quantize an HSV image to 18*64 colour-bin codes (uint16)."""
    if hsv.dtype != np.uint8:
        hsv = hsv.astype(np.uint8)
    hsv = np.ascontiguousarray(hsv)
    q = cv2.LUT(hsv, _Q_LUT)
    return q[..., 0].astype(np.uint16) * 64 + q[..., 1].astype(np.uint16) * 8 + q[..., 2].astype(np.uint16)


def _build_codes(hsv: np.ndarray) -> np.ndarray:
    a = hsv.reshape(-1, 3).astype(np.int32)
    h = np.clip(a[:, 0] * 18 // 180, 0, 17)
    s = np.clip(a[:, 1] * 8 // 256, 0, 7)
    v = np.clip(a[:, 2] * 8 // 256, 0, 7)
    return h * 64 + s * 8 + v


@lru_cache(maxsize=1)
def _lut() -> np.ndarray:
    fg, bg = [], []
    for aid in GOOD_IDS:
        img = cv2.imread(str(ASSETS / "original" / f"{aid}.png"))
        mask = cv2.imread(str(ASSETS / "masks" / f"{aid}.png"), 0) > 127
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        fg.append(_build_codes(hsv[mask]).ravel())
        bg.append(_build_codes(hsv[~mask]).ravel())
    hf = np.bincount(np.concatenate(fg), minlength=18 * 64).astype(np.float64)
    hf /= hf.sum()
    hb = np.bincount(np.concatenate(bg), minlength=18 * 64).astype(np.float64)
    hb /= hb.sum()
    out = np.where(hf > COLOR_MIN_SUPPORT, np.log((hf + COLOR_SMOOTHING) / (hb + COLOR_SMOOTHING)), 0.0)
    return out.astype(np.float32)


@lru_cache(maxsize=1)
def _model() -> tuple[np.ndarray, float]:
    data = np.load(MODEL_PATH)
    return data["w"].astype(np.float32), float(data["b"])


@lru_cache(maxsize=1)
def _templates() -> list[tuple[str, np.ndarray, np.ndarray, float]]:
    """Resized 64x64 reference crops, eroded masks, zero-mean foreground templates."""
    out = []
    for aid in GOOD_IDS:
        img = cv2.imread(str(ASSETS / "original" / f"{aid}.png"))
        mask = cv2.imread(str(ASSETS / "masks" / f"{aid}.png"), 0)
        sq = cv2.resize(img, (64, 64), interpolation=cv2.INTER_AREA).astype(np.float32)
        sqm = (cv2.resize(mask, (64, 64), interpolation=cv2.INTER_AREA) > 127).astype(np.float32)
        sqm = cv2.erode(sqm, np.ones((3, 3), np.uint8))
        ms = float(sqm.sum()) or 1.0
        feat = sq.copy()
        for c in range(3):
            feat[:, :, c] = (feat[:, :, c] - (feat[:, :, c] * sqm).sum() / ms) * sqm
        var_t = sum(float((feat[:, :, c] ** 2).sum()) for c in range(3))
        out.append((aid, feat, sqm, var_t))
    return out


def fg_likelihood(img: np.ndarray, hsv: np.ndarray | None = None) -> np.ndarray:
    if hsv is None:
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    return _lut()[_quantize_hsv_array(hsv)]


def hog_descriptor(gray: np.ndarray) -> np.ndarray:
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    mag, ang = cv2.cartToPolar(gx, gy, angleInDegrees=True)
    bins = np.minimum((ang.reshape(64, 64) % 180.0 / 20.0).astype(np.int32), 8)
    flat = (_CELL_BIN + bins).ravel()
    cells = np.bincount(flat, weights=mag.ravel(), minlength=64 * 9).astype(np.float32).reshape(8, 8, 9)
    blocks = []
    for by, bx in _BLOCK_IDX:
        b = cells[by:by + 2, bx:bx + 2].reshape(-1)
        blocks.append(b / (np.linalg.norm(b) + 1e-6))
    return np.concatenate(blocks).astype(np.float32)


def crop64(img: np.ndarray, cx: int, cy: int) -> np.ndarray:
    h, w = img.shape[:2]
    x0 = max(0, min(w - 64, cx - 32))
    y0 = max(0, min(h - 64, cy - 32))
    patch = img[y0:y0 + 64, x0:x0 + 64]
    if patch.shape[0] != 64 or patch.shape[1] != 64:
        patch = cv2.resize(patch, (64, 64))
    return patch


def patch_features(patch: np.ndarray) -> np.ndarray:
    """Feature vector for a 64x64 crop; must match the offline training extractor."""
    gray = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY)
    hog = hog_descriptor(gray)
    hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV).astype(np.int32)
    H, S, V = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
    n = 64.0 * 64.0
    hq = np.clip(H * 8 // 180, 0, 7)
    sq = np.clip(S * 4 // 256, 0, 3)
    vq = np.clip(V * 4 // 256, 0, 3)
    hist = np.bincount((hq * 16 + sq * 4 + vq).ravel(), minlength=128).astype(np.float32)[:128] / n
    hist = np.sqrt(hist)
    metal = ((S < 85) & (V > 95)).astype(np.float32)
    bright = (V > 130).astype(np.float32)
    yellow = (((H >= 18) & (H <= 36)) & (S > 125) & (V > 105)).astype(np.float32)
    vivid = (((H >= 20) & (H <= 35)) & (S > 160) & (V > 115)).astype(np.float32)
    brown = (((H >= 8) & (H <= 28)) & (S > 95) & (V > 55) & (V <= 115)).astype(np.float32)
    green = (((H >= 36) & (H <= 85)) & (S > 70)).astype(np.float32)
    dark = (V <= 70).astype(np.float32)
    spatial = []
    for m in (metal, bright, yellow, vivid, brown, green, dark):
        spatial.append(cv2.resize(m, (8, 8), interpolation=cv2.INTER_AREA).ravel())
    spatial = np.concatenate(spatial).astype(np.float32)
    if metal.sum() > 0 and yellow.sum() > 0:
        near_metal = cv2.dilate(metal, np.ones((9, 9), np.float32)) > 0
        adj = float((yellow.astype(bool) & near_metal).sum()) / (yellow.sum() + 1.0)
        near_yellow = cv2.dilate(yellow, np.ones((9, 9), np.float32)) > 0
        adj2 = float((metal.astype(bool) & near_yellow).sum()) / (metal.sum() + 1.0)
    else:
        adj = adj2 = 0.0
    like = _lut()[_quantize_hsv_array(hsv)]
    stats = np.array([
        metal.mean(), bright.mean(), yellow.mean(), vivid.mean(), brown.mean(), green.mean(), dark.mean(),
        V.mean() / 255.0, V.std() / 255.0, S.mean() / 255.0, S.std() / 255.0,
        adj, adj2,
        float(like.mean()), float((like > 2.5).mean()), float((like > 3.5).mean()),
        0.0,
    ], dtype=np.float32)
    return np.concatenate([hog, hist, spatial, stats])


def density_map(img: np.ndarray, thr: float = DENSITY_LIKELIHOOD, tex: float = TEXTURE_STD, window: int = DENSITY_WINDOW) -> np.ndarray:
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    like = _lut()[_quantize_hsv_array(hsv)].reshape(img.shape[:2])
    m = (like > thr).astype(np.float32)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)
    mu = cv2.blur(gray, (5, 5))
    mu2 = cv2.blur(gray * gray, (5, 5))
    std = np.sqrt(np.maximum(mu2 - mu * mu, 0))
    m *= (std > tex).astype(np.float32)
    return cv2.blur(m, (window, window), borderType=cv2.BORDER_CONSTANT)


def hud_mask(shape: tuple[int, ...]) -> np.ndarray:
    """Client-relative HUD exclusion for the OSRS fixed-resizable layout."""
    h, w = shape[:2]
    m = np.ones((h, w), dtype=bool)
    m[:, int(0.893 * w):] = False
    m[:int(0.26 * h), int(0.72 * w):] = False
    m[int(0.585 * h):, int(0.815 * w):] = False
    m[int(0.75 * h):, :int(0.41 * w)] = False
    m[int(0.955 * h):, int(0.555 * w):] = False
    return m


def peaks_nms(dens: np.ndarray, k: int = PEAK_LIMIT, min_dist: int = PEAK_MIN_DISTANCE, min_val: float = PEAK_MIN_VALUE,
              allowed: np.ndarray | None = None) -> list[tuple[int, int, float]]:
    """Greedy NMS over local maxima of the density map."""
    size = 2 * min_dist + 1
    dil = cv2.dilate(dens, np.ones((size, size), np.uint8))
    cand = (dens >= dil - 1e-6) & (dens >= min_val)
    if allowed is not None:
        cand &= allowed
    ys, xs = np.where(cand)
    if len(xs) == 0:
        return []
    vals = dens[ys, xs]
    order = np.argsort(-vals)
    suppressed = np.zeros(dens.shape, dtype=bool)
    kept: list[tuple[int, int, float]] = []
    h, w = dens.shape
    for oi in order:
        x = int(xs[oi]); y = int(ys[oi])
        if suppressed[y, x]:
            continue
        kept.append((x, y, float(vals[oi])))
        suppressed[max(0, y - min_dist):min(h, y + min_dist + 1),
                   max(0, x - min_dist):min(w, x + min_dist + 1)] = True
        if len(kept) >= k:
            break
    return kept


def _refine_center(mask: np.ndarray, px: int, py: int, radius: int = 44, iters: int = 4) -> tuple[float, float]:
    cx, cy = float(px), float(py)
    h, w = mask.shape
    for _ in range(iters):
        x0 = max(0, int(cx - radius)); x1 = min(w, int(cx + radius) + 1)
        y0 = max(0, int(cy - radius)); y1 = min(h, int(cy + radius) + 1)
        ys, xs = np.where(mask[y0:y1, x0:x1] > 0)
        if len(xs) < 15:
            break
        d2 = (xs + x0 - cx) ** 2 + (ys + y0 - cy) ** 2
        keep = d2 <= radius * radius
        if keep.sum() < 15:
            break
        ncx = float((xs[keep] + x0).mean()); ncy = float((ys[keep] + y0).mean())
        if abs(ncx - cx) + abs(ncy - cy) < 0.5:
            cx, cy = ncx, ncy
            break
        cx, cy = ncx, ncy
    return cx, cy


def _mask_box(mask: np.ndarray, cx: float, cy: float, radius: int = 46, min_size: int = 48) -> list[int]:
    h, w = mask.shape
    x0 = max(0, int(cx - radius)); x1 = min(w, int(cx + radius) + 1)
    y0 = max(0, int(cy - radius)); y1 = min(h, int(cy + radius) + 1)
    ys, xs = np.where(mask[y0:y1, x0:x1] > 0)
    if len(xs) < 15:
        return [int(cx - 25), int(cy - 25), int(cx + 25), int(cy + 25)]
    d2 = (xs + x0 - cx) ** 2 + (ys + y0 - cy) ** 2
    keep = d2 <= radius * radius
    if keep.sum() < 15:
        return [int(cx - 25), int(cy - 25), int(cx + 25), int(cy + 25)]
    xs = xs[keep] + x0; ys = ys[keep] + y0
    bx0, by0, bx1, by1 = int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1
    bcx, bcy = (bx0 + bx1) // 2, (by0 + by1) // 2
    if bx1 - bx0 < min_size:
        bx0, bx1 = bcx - min_size // 2, bcx + min_size // 2
    if by1 - by0 < min_size:
        by0, by1 = bcy - min_size // 2, bcy + min_size // 2
    return [bx0, by0, bx1, by1]


def _template_similarity(patch: np.ndarray) -> tuple[str, float]:
    p = patch.astype(np.float32)
    pf = p - p.mean(axis=(0, 1), keepdims=True)
    best_id, best_val = "-", 0.0
    for aid, feat, sqm, var_t in _templates():
        num = 0.0
        var_i = 0.0
        for c in range(3):
            num += float((pf[:, :, c] * feat[:, :, c]).sum())
            var_i += float((pf[:, :, c] ** 2 * sqm).sum())
        val = num / float(np.sqrt(max(var_i, 0.0) * var_t + 1e-6))
        if val > best_val:
            best_id, best_val = aid, val
    return best_id, round(float(np.clip(best_val, 0.0, 1.0)), 3)


def _preprocess(image: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Shared frame preprocessing: HSV, colour likelihood, texture std, density map."""
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    like = _lut()[_quantize_hsv_array(hsv)]
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY).astype(np.float32)
    mu = cv2.blur(gray, (5, 5))
    mu2 = cv2.blur(gray * gray, (5, 5))
    std = np.sqrt(np.maximum(mu2 - mu * mu, 0))
    tex = (std > TEXTURE_STD).astype(np.float32)
    dens = cv2.blur(((like > DENSITY_LIKELIHOOD).astype(np.float32) * tex), (DENSITY_WINDOW, DENSITY_WINDOW),
                    borderType=cv2.BORDER_CONSTANT)
    return hsv, like, tex, dens


def _iou(a: list[int], b: list[int]) -> float:
    x0 = max(a[0], b[0]); y0 = max(a[1], b[1]); x1 = min(a[2], b[2]); y1 = min(a[3], b[3])
    inter = max(0, x1 - x0) * max(0, y1 - y0)
    return inter / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter + 1e-9)


def detect(image: np.ndarray, min_confidence: float = 0.0) -> dict:
    """Detect goblins in a BGR frame. Returns boxes, asset matches and timing."""
    t_start = perf_counter()
    w, b = _model()
    _hsv, like, tex, dens = _preprocess(image)
    gm = hud_mask(image.shape)
    peaks = peaks_nms(dens, PEAK_LIMIT, min_dist=PEAK_MIN_DISTANCE, allowed=gm)
    t_prop = perf_counter()

    mask = cv2.morphologyEx(((like > MASK_LIKELIHOOD) & (tex > 0)).astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    mc = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    _n, comp_lab, comp_stats, _ = cv2.connectedComponentsWithStats(mc, 8)

    if not peaks:
        return {"detections": [], "timings": {"propose_ms": round((t_prop - t_start) * 1000, 1), "total_ms": round((perf_counter() - t_start) * 1000, 1)}}

    feats = np.stack([patch_features(crop64(image, x, y)) for x, y, _ in peaks])
    scores = feats @ w + b
    t_feat = perf_counter()

    cands = []
    for i in np.argsort(-scores):
        if scores[i] <= min_confidence:
            break
        px, py, _ = peaks[i]
        patch = crop64(image, px, py)
        hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV).astype(np.int32)
        metal = float(((hsv[:, :, 1] < 85) & (hsv[:, :, 2] > 95)).mean())
        if metal < METAL_GATE:
            continue
        cx, cy = _refine_center(mask, px, py)
        # pick the mask component under/near the refined centre
        comp = int(comp_lab[int(np.clip(cy, 0, image.shape[0] - 1)), int(np.clip(cx, 0, image.shape[1] - 1))])
        if comp == 0:
            y0 = max(0, int(cy) - 14); y1 = min(image.shape[0], int(cy) + 15)
            x0 = max(0, int(cx) - 14); x1 = min(image.shape[1], int(cx) + 15)
            sub = comp_lab[y0:y1, x0:x1]
            ids, counts = np.unique(sub[sub > 0], return_counts=True)
            comp = int(ids[np.argmax(counts)]) if len(ids) else 0
        if comp > 0:
            cw = int(comp_stats[comp, cv2.CC_STAT_WIDTH]); ch = int(comp_stats[comp, cv2.CC_STAT_HEIGHT])
            ca = int(comp_stats[comp, cv2.CC_STAT_AREA])
            # reject wide flat scenery slabs such as the hut staircase
            if cw >= SLAB_MIN_WIDTH and ch <= SLAB_MAX_HEIGHT and ca >= SLAB_MIN_AREA:
                continue
        cands.append({"peak": (px, py), "center": (cx, cy), "score": float(scores[i]), "metal": metal, "comp": comp})

    kept = []
    for c in cands:
        cx, cy = c["center"]
        if any((cx - k["center"][0]) ** 2 + (cy - k["center"][1]) ** 2 <= DEDUPE_RADIUS ** 2 for k in kept):
            continue
        kept.append(c)

    boxed = []
    for c in kept:
        comp = c["comp"]
        box = None
        if comp > 0:
            x = int(comp_stats[comp, cv2.CC_STAT_LEFT]); y = int(comp_stats[comp, cv2.CC_STAT_TOP])
            cw = int(comp_stats[comp, cv2.CC_STAT_WIDTH]); ch = int(comp_stats[comp, cv2.CC_STAT_HEIGHT])
            ca = int(comp_stats[comp, cv2.CC_STAT_AREA])
            if (ca >= COMPONENT_MIN_AREA and cw <= COMPONENT_MAX_DIM and ch <= COMPONENT_MAX_DIM
                    and max(cw / max(ch, 1), ch / max(cw, 1)) <= COMPONENT_MAX_ASPECT):
                box = [x, y, x + cw, y + ch]
        if box is None:
            box = _mask_box(mask, *c["center"])
        bcx = (box[0] + box[2]) // 2; bcy = (box[1] + box[3]) // 2
        if box[2] - box[0] < MIN_BOX_SIZE:
            box[0], box[2] = bcx - MIN_BOX_SIZE // 2, bcx + MIN_BOX_SIZE // 2
        if box[3] - box[1] < MIN_BOX_SIZE:
            box[1], box[3] = bcy - MIN_BOX_SIZE // 2, bcy + MIN_BOX_SIZE // 2
        boxed.append({**c, "bbox": [int(v) for v in box]})

    selected = []
    for item in sorted(boxed, key=lambda d: -d["score"]):
        if any(_iou(item["bbox"], s["bbox"]) > DEDUPE_IOU_THRESHOLD for s in selected):
            continue
        selected.append(item)

    detections = []
    for c in selected:
        box = c["bbox"]
        bcx = (box[0] + box[2]) // 2; bcy = (box[1] + box[3]) // 2
        patch = crop64(image, bcx, bcy)
        asset_id, similarity = _template_similarity(patch)
        detections.append({
            "bbox": box,
            "center": [round(float(c["center"][0]), 1), round(float(c["center"][1]), 1)],
            "asset_id": asset_id,
            "similarity": similarity,
            "confidence": round(float(c["score"]), 2),
        })
    detections.sort(key=lambda d: (-d["confidence"], d["bbox"][1], d["bbox"][0]))
    t_end = perf_counter()
    return {
        "detections": detections,
        "timings": {
            "propose_ms": round((t_prop - t_start) * 1000, 1),
            "features_ms": round((t_feat - t_prop) * 1000, 1),
            "post_ms": round((t_end - t_feat) * 1000, 1),
            "total_ms": round((t_end - t_start) * 1000, 1),
        },
    }