"""Probe: candidate features + linear classifier for goblin recognition.

Training data: reference screenshots + curated goblin assets (dev set only).
Evaluation data: four independent screenshots + reviewed ground truth (held out).
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
WORK = OUT / "gt_work"
SCREENSHOTS = ROOT / "outputs" / "screenshots"
ASSETS = ROOT / "assets" / "goblin"

GOOD_IDS = [f"goblin_{i:04d}" for i in range(1, 16) if f"goblin_{i:04d}" not in ("goblin_0011", "goblin_0014")]
REF_SHOTS = ["8be332177e806c714044.png", "bffccb1db54f7bffefdb.png", "5618b55abf4ff971eb2d.png", "96c21d98043eb218cfe6.png"]


# ---------------------------------------------------------------- color model
def quantize_hsv(hsv: np.ndarray) -> np.ndarray:
    a = hsv.reshape(-1, 3).astype(np.int32)
    h = np.clip(a[:, 0] * 18 // 180, 0, 17)
    s = np.clip(a[:, 1] * 8 // 256, 0, 7)
    v = np.clip(a[:, 2] * 8 // 256, 0, 7)
    return h * 64 + s * 8 + v


def build_lut() -> np.ndarray:
    fg, bg = [], []
    for aid in GOOD_IDS:
        img = cv2.imread(str(ASSETS / "original" / f"{aid}.png"))
        mask = cv2.imread(str(ASSETS / "masks" / f"{aid}.png"), 0) > 127
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        fg.append(quantize_hsv(hsv[mask]))
        bg.append(quantize_hsv(hsv[~mask]))
    hf = np.bincount(np.concatenate(fg), minlength=18 * 64).astype(np.float64)
    hf /= hf.sum()
    hb = np.bincount(np.concatenate(bg), minlength=18 * 64).astype(np.float64)
    hb /= hb.sum()
    return ((hf + 1e-5) / (hb + 1e-5)).astype(np.float32)


LUT = build_lut()


def ratio_map(img: np.ndarray) -> np.ndarray:
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    return LUT[quantize_hsv(hsv)].reshape(img.shape[:2])


def propose(img: np.ndarray, rmap: np.ndarray | None = None, thr: float = 10.0) -> list[dict]:
    if rmap is None:
        rmap = ratio_map(img)
    m = (rmap > thr).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    n, _, stats, cents = cv2.connectedComponentsWithStats(m, 8)
    cands = []
    for i in range(1, n):
        a = int(stats[i, cv2.CC_STAT_AREA])
        w = int(stats[i, cv2.CC_STAT_WIDTH])
        h = int(stats[i, cv2.CC_STAT_HEIGHT])
        if a < 100 or a > 3000 or w > 130 or h > 130:
            continue
        if a / (w * h) < 0.25:
            continue
        cands.append({"cx": int(round(cents[i][0])), "cy": int(round(cents[i][1])), "area": a, "w": w, "h": h})
    return cands


# ---------------------------------------------------------------- features
def hog_descriptor(gray: np.ndarray) -> np.ndarray:
    """HOG on a 64x64 grayscale patch: 8x8 cells, 9 unsigned orientation bins, 2x2 L2 blocks."""
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    mag, ang = cv2.cartToPolar(gx, gy, angleInDegrees=True)
    ang = ang.reshape(64, 64) % 180.0
    mag = mag.reshape(64, 64)
    bins = np.minimum((ang / 20.0).astype(np.int32), 8)
    acc = np.zeros((8, 8, 8, 8, 9), dtype=np.float32)
    ys, xs = np.indices((64, 64))
    np.add.at(acc, (ys // 8, ys % 8, xs // 8, xs % 8, bins), mag)
    cells = acc.sum(axis=(1, 3))  # (8,8,9)
    blocks = []
    for by in range(7):
        for bx in range(7):
            b = cells[by:by + 2, bx:bx + 2].reshape(-1)
            blocks.append(b / (np.linalg.norm(b) + 1e-6))
    return np.concatenate(blocks).astype(np.float32)


HOG_DIM = 7 * 7 * 36


def patch_features(img: np.ndarray, cx: int, cy: int, rmap: np.ndarray | None = None) -> np.ndarray:
    """Feature vector for a 64x64 crop centred at (cx, cy)."""
    h, w = img.shape[:2]
    half = 32
    x0 = max(0, min(w - 64, cx - half))
    y0 = max(0, min(h - 64, cy - half))
    patch = img[y0:y0 + 64, x0:x0 + 64]
    if patch.shape[0] != 64 or patch.shape[1] != 64:
        patch = cv2.resize(patch, (64, 64))
    gray = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY)
    hog = hog_descriptor(gray)
    hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV).astype(np.int32)
    H, S, V = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
    npx = 64.0 * 64.0
    grey = ((S < 80) & (V > 100)).sum() / npx
    bright_grey = ((S < 70) & (V > 130)).sum() / npx
    yellow = (((H >= 18) & (H <= 36)) & (S > 130) & (V > 110)).sum() / npx
    vivid = (((H >= 20) & (H <= 34)) & (S > 160) & (V > 120)).sum() / npx
    brown = (((H >= 8) & (H <= 28)) & (S > 100) & (V > 65) & (V <= 115)).sum() / npx
    dark = (V < 65).sum() / npx
    color = np.array([
        grey, bright_grey, yellow, vivid, brown, dark,
        V.mean() / 255.0, V.std() / 255.0, S.mean() / 255.0,
        (hsv[:, :, 0] < 12).mean(),  # reddish / skin
    ], dtype=np.float32)
    # colour-model likelihood in the crop
    q = quantize_hsv(hsv)
    r = LUT[q]
    rstats = np.array([r.mean(), r.max(), (r > 10).mean(), (r > 50).mean()], dtype=np.float32)
    entry = np.concatenate([hog.astype(np.float32), color, rstats])
    return entry


def candidate_features(img: np.ndarray, rmap: np.ndarray, cands: list[dict]) -> np.ndarray:
    return np.stack([patch_features(img, c["cx"], c["cy"], rmap) for c in cands])


# ---------------------------------------------------------------- training data
def augment_center(img: np.ndarray, cx: int, cy: int, rng: np.random.Generator) -> list[tuple[int, int]]:
    pts = [(cx, cy)]
    for _ in range(18):
        dx = int(rng.integers(-7, 8))
        dy = int(rng.integers(-7, 8))
        pts.append((cx + dx, cy + dy))
    # scale augmentation by centre-cropping / padding
    return pts


def scale_center(img: np.ndarray, cx: int, cy: int, factor: float) -> np.ndarray:
    h, w = img.shape[:2]
    half = int(round(40 / factor))
    x0, y0, x1, y1 = cx - half, cy - half, cx + half, cy + half
    pad = max(0, -x0, -y0, x1 - w, y1 - h)
    crop = img[max(0, y0):min(h, y1), max(0, x0):min(w, x1)]
    if pad:
        crop = cv2.copyMakeBorder(crop, max(0, -y0), max(0, y1 - h), max(0, -x0), max(0, x1 - w), cv2.BORDER_REPLICATE)
    out = cv2.resize(crop, (80, 80))
    out = cv2.resize(out, (64, 64))
    return cv2.resize(out, (max(1, w), max(1, h)), interpolation=cv2.INTER_LINEAR) if False else out


def build_dataset(rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    manifest = json.loads((ASSETS / "manifest.json").read_text())
    xs, ys = [], []
    ref_imgs = {name: cv2.imread(str(SCREENSHOTS / name)) for name in REF_SHOTS}

    # positives: asset crops centred in their source screenshots
    goblin_centers = {name: [] for name in REF_SHOTS}
    for asset in manifest["assets"]:
        aid = asset["id"]
        if aid not in GOOD_IDS:
            continue
        shot = asset["source"]["screenshot"]
        crop = asset["source"]["crop"]
        cx = crop["x"] + crop["width"] // 2
        cy = crop["y"] + crop["height"] // 2
        goblin_centers[shot].append((cx, cy))
        img = ref_imgs[shot]
        rmap = ratio_map(img)
        for dx, dy in augment_center(img, cx, cy, rng):
            xs.append(patch_features(img, cx + dx, cy + dy, rmap))
            ys.append(1)
        # simple brightness jitter of the crop
        for k in range(3):
            gamma = [0.92, 1.0, 1.08][k]
            lut = np.clip(np.arange(256) * gamma, 0, 255).astype(np.uint8)
            bright = cv2.LUT(img, lut)
            xs.append(patch_features(bright, cx, cy, rmap))
            ys.append(1)

    # hard negatives: colour proposals near no known goblin
    for name, img in ref_imgs.items():
        rmap = ratio_map(img)
        h, w = img.shape[:2]
        cands = propose(img, rmap)
        known = goblin_centers[name]
        for c in cands:
            if any((c["cx"] - gx) ** 2 + (c["cy"] - gy) ** 2 < 48 ** 2 for gx, gy in known):
                continue
            xs.append(patch_features(img, c["cx"], c["cy"], rmap))
            ys.append(0)
        # random negatives, biased to terrain and UI
        for _ in range(420):
            cx = int(rng.integers(40, w - 40))
            cy = int(rng.integers(40, h - 40))
            if any((cx - gx) ** 2 + (cy - gy) ** 2 < 46 ** 2 for gx, gy in known):
                continue
            xs.append(patch_features(img, cx, cy, rmap))
            ys.append(0)
    return np.stack(xs), np.array(ys, dtype=np.float32)


def train_logistic(x: np.ndarray, y: np.ndarray, epochs: int = 300, lr: float = 0.05, l2: float = 1e-4) -> tuple[np.ndarray, float]:
    mu = x.mean(0, keepdims=True)
    sd = x.std(0, keepdims=True) + 1e-6
    xs = (x - mu) / sd
    # balance classes
    wpos = float((y == 0).sum()) / max(1.0, float((y == 1).sum()))
    sw = np.where(y == 1, wpos, 1.0).astype(np.float32)
    sw /= sw.mean()
    d = xs.shape[1]
    w = np.zeros(d, dtype=np.float32)
    b = 0.0
    m = np.zeros_like(w)
    v = np.zeros_like(w)
    for t in range(1, epochs + 1):
        z = xs @ w + b
        p = 1.0 / (1.0 + np.exp(-np.clip(z, -30, 30)))
        g = (p - y) * sw
        gw = (xs.T @ g) / len(y) + l2 * w
        gb = float(g.mean())
        m = 0.9 * m + 0.1 * gw
        v = 0.999 * v + 0.001 * gw * gw
        mhat = m / (1 - 0.9 ** t)
        vhat = v / (1 - 0.999 ** t)
        w -= lr * mhat / (np.sqrt(vhat) + 1e-8)
        b -= lr * gb
    return (w / sd.ravel()).astype(np.float32), float(b - (w * mu.ravel() / sd.ravel()).sum())


def main():
    rng = np.random.default_rng(0)
    t0 = time.perf_counter()
    x, y = build_dataset(rng)
    print("dataset", x.shape, "pos", int(y.sum()), "neg", int((1 - y).sum()), f"{time.perf_counter()-t0:.1f}s")
    w, b = train_logistic(x, y)
    np.savez(WORK / "probe_model.npz", w=w, b=b)
    # training accuracy
    s = x @ w + b
    for thr in (0.0, 0.5, 1.0):
        pred = s > thr
        tp = int((pred & (y == 1)).sum())
        print(f"train thr {thr}: prec {tp/max(1,pred.sum()):.3f} rec {tp/max(1,(y==1).sum()):.3f}")

    # evaluation on held-out screenshots
    caps = json.loads((OUT / "evaluation_captures.json").read_text())
    gt = json.loads((WORK / "gt_colorproposal.json").read_text())
    for idx in (1, 2, 3, 4):
        img = cv2.imread(str(SCREENSHOTS / caps[idx - 1]["screenshot"]))
        rmap = ratio_map(img)
        t1 = time.perf_counter()
        cands = propose(img, rmap)
        feat = candidate_features(img, rmap, cands)
        scores = feat @ w + b
        dt = (time.perf_counter() - t1) * 1000
        boxes = [r["bbox"] for r in gt[str(idx)]]
        # label candidates
        lbl = []
        for c in cands:
            hit = any(bx0 - 6 <= c["cx"] <= bx1 + 6 and by0 - 6 <= c["cy"] <= by1 + 6 for bx0, by0, bx1, by1 in boxes)
            lbl.append(hit)
        lbl = np.array(lbl)
        order = np.argsort(-scores)
        print(f"\nshot{idx} cands {len(cands)} feature_ms {dt:.0f} positives {lbl.sum()}/{len(boxes)}")
        for thr in (-1.0, 0.0, 0.5, 1.0, 1.5, 2.0):
            pred = scores > thr
            tp = int((pred & lbl).sum())
            print(f"  thr {thr:+.1f}: prec {tp/max(1,int(pred.sum())):.2f} rec {tp}/{len(boxes)}={tp/len(boxes):.2f} fps {int((pred & ~lbl).sum())}")
        # best score per gt box and worst FPs
        print("  gt best scores:", sorted([round(float(scores[lbl].max()), 2) if lbl.any() else 0] , reverse=True)[:20])
        top_fp = [(round(float(scores[i]), 2), cands[i]["cx"], cands[i]["cy"], cands[i]["area"]) for i in order if not lbl[i]][:12]
        print("  top FP:", top_fp)
        # recall of GT: does any candidate in each box get high score?
        recs = []
        for bx0, by0, bx1, by1 in boxes:
            inside = [scores[i] for i, c in enumerate(cands) if bx0 - 6 <= c["cx"] <= bx1 + 6 and by0 - 6 <= c["cy"] <= by1 + 6]
            recs.append(round(float(max(inside)), 2) if inside else -9)
        print("  per-gt max score:", recs)


if __name__ == "__main__":
    main()
