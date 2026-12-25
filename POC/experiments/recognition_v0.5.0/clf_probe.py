"""Probe 2: color/HOG features + linear classifier on density-peak proposals.

Train on reference screenshots (manually labelled peak patches);
evaluate on the independent evaluation screenshots with reviewed GT boxes.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import proposal_util as pu  # noqa: E402

WORK = pu.WORK


def hog_descriptor(gray: np.ndarray) -> np.ndarray:
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    mag, ang = cv2.cartToPolar(gx, gy, angleInDegrees=True)
    ang = ang.reshape(64, 64) % 180.0
    mag = mag.reshape(64, 64)
    bins = np.minimum((ang / 20.0).astype(np.int32), 8)
    acc = np.zeros((8, 8, 8, 8, 9), dtype=np.float32)
    ys, xs = np.indices((64, 64))
    np.add.at(acc, (ys // 8, ys % 8, xs // 8, xs % 8, bins), mag)
    cells = acc.sum(axis=(1, 3))
    blocks = []
    for by in range(7):
        for bx in range(7):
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


def features(img: np.ndarray, cx: int, cy: int, dens_val: float = 0.0) -> np.ndarray:
    patch = crop64(img, cx, cy)
    gray = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY)
    hog = hog_descriptor(gray)
    hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV).astype(np.int32)
    H, S, V = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
    n = 64.0 * 64.0
    # 1. coarse HSV histogram 8x4x4
    hq = np.clip(H * 8 // 180, 0, 7)
    sq = np.clip(S * 4 // 256, 0, 3)
    vq = np.clip(V * 4 // 256, 0, 3)
    hist = np.bincount((hq * 16 + sq * 4 + vq).ravel(), minlength=128).astype(np.float32) / n
    hist = np.sqrt(hist)
    # 2. spatial class maps 8x8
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
    # 3. metal/yellow adjacency: fraction of yellow pixels near metal within 5px
    if metal.sum() > 0 and yellow.sum() > 0:
        near_metal = cv2.dilate(metal, np.ones((9, 9), np.float32)) > 0
        adj = float((yellow.astype(bool) & near_metal).sum()) / (yellow.sum() + 1.0)
        near_yellow = cv2.dilate(yellow, np.ones((9, 9), np.float32)) > 0
        adj2 = float((metal.astype(bool) & near_yellow).sum()) / (metal.sum() + 1.0)
    else:
        adj = adj2 = 0.0
    like = pu.fg_likelihood(patch)
    stats = np.array([
        metal.mean(), bright.mean(), yellow.mean(), vivid.mean(), brown.mean(), green.mean(), dark.mean(),
        V.mean() / 255.0, V.std() / 255.0, S.mean() / 255.0, S.std() / 255.0,
        adj, adj2,
        float(like.mean()), float((like > 2.5).mean()), float((like > 3.5).mean()),
        float(dens_val),
    ], dtype=np.float32)
    return np.concatenate([hog, hist, spatial, stats])


def train_logistic(x: np.ndarray, y: np.ndarray, epochs: int = 500, lr: float = 0.05, l2: float = 5e-4):
    mu = x.mean(0, keepdims=True)
    sd = x.std(0, keepdims=True) + 1e-6
    xs = (x - mu) / sd
    wpos = float((y == 0).sum()) / max(1.0, float((y == 1).sum()))
    sw = np.where(y == 1, wpos, 1.0).astype(np.float32)
    sw /= sw.mean()
    w = np.zeros(xs.shape[1], dtype=np.float32)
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
        w -= lr * (m / (1 - 0.9 ** t)) / (np.sqrt(v / (1 - 0.999 ** t)) + 1e-8)
        b -= lr * gb
    return (w / sd.ravel()).astype(np.float32), float(b - (w * mu.ravel() / sd.ravel()).sum())


def main():
    labels = json.loads((pu.OUT / "ref_peak_labels.json").read_text())
    ref_peaks = json.loads((WORK / "ref_peaks.json").read_text())
    xs, ys = [], []
    rng = np.random.default_rng(1)
    for shot in pu.REF_SHOTS:
        img = cv2.imread(str(pu.SCREENSHOTS / shot))
        peaks = ref_peaks[shot]
        lab = labels[shot]
        pos = set(lab["positive"])
        unc = set(lab.get("uncertain", []))
        for i, p in enumerate(peaks):
            if i in unc:
                continue
            y = 1.0 if i in pos else 0.0
            # original
            xs.append(features(img, p["cx"], p["cy"], 0.0))
            ys.append(y)
            # shifted copies (jitter)
            for _ in range(3):
                dx = int(rng.integers(-5, 6))
                dy = int(rng.integers(-5, 6))
                xs.append(features(img, p["cx"] + dx, p["cy"] + dy, 0.0))
                ys.append(y)
    x = np.stack(xs)
    y = np.array(ys, dtype=np.float32)
    print("train data", x.shape, "pos", int((y == 1).sum()), "neg", int((y == 0).sum()))
    t0 = time.perf_counter()
    w, b = train_logistic(x, y)
    print("train time", round(time.perf_counter() - t0, 1), "s")
    np.savez(WORK / "clf_model.npz", w=w, b=b)
    pred = (x @ w + b) > 0
    print("train acc", float((pred == (y == 1)).mean()))

    caps = json.loads((pu.OUT / "evaluation_captures.json").read_text())
    gt = json.loads((WORK / "gt_colorproposal.json").read_text())
    for idx in (1, 2, 3, 4):
        img = cv2.imread(str(pu.SCREENSHOTS / caps[idx - 1]["screenshot"]))
        t1 = time.perf_counter()
        dens = pu.density_map(img)
        peaks = pu.peaks_nms(dens, 120)
        feats = np.stack([features(img, x, y, 0.0) for x, y, _ in peaks])
        scores = feats @ w + b
        dt = (time.perf_counter() - t1) * 1000
        boxes = [r["bbox"] for r in gt[str(idx)]]
        centers = [((bx0 + bx1) / 2, (by0 + by1) / 2) for bx0, by0, bx1, by1 in boxes]
        for thr in (0.0, 1.0, 2.0, 3.0):
            keep = [i for i in range(len(peaks)) if scores[i] > thr]
            matched = set()
            fp = 0
            for i in keep:
                px, py, _ = peaks[i]
                hit = None
                for k, (gx, gy) in enumerate(centers):
                    if (px - gx) ** 2 + (py - gy) ** 2 <= 26 ** 2:
                        hit = k
                        break
                if hit is None:
                    fp += 1
                else:
                    matched.add(hit)
            print(f"shot{idx} thr{thr}: pred {len(keep)} TP {len(matched)}/{len(boxes)} prec {len(matched)/max(1,len(keep)):.2f} fp {fp}")
        missed = [gt[str(idx)][k]["id"] for k in range(len(boxes)) if not any(scores[i] > 0 for i in range(len(peaks)) if (peaks[i][0] - centers[k][0]) ** 2 + (peaks[i][1] - centers[k][1]) ** 2 <= 26 ** 2)]
        print(f"  shot{idx} feature_ms {dt:.0f} missed@thr0 {missed}")
        top = np.argsort(-scores)[:8]
        print("  top:", [(peaks[i][0], peaks[i][1], round(float(scores[i]), 2)) for i in top])


if __name__ == "__main__":
    main()
