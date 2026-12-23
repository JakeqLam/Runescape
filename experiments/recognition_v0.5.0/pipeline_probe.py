"""Probe full pipeline: density peaks -> classifier/metal gate -> mean-shift -> box -> metrics."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clf_probe as cp  # noqa: E402
import proposal_util as pu  # noqa: E402

WORK = pu.WORK


def iou(a, b):
    x0 = max(a[0], b[0]); y0 = max(a[1], b[1]); x1 = min(a[2], b[2]); y1 = min(a[3], b[3])
    inter = max(0, x1 - x0) * max(0, y1 - y0)
    return inter / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter + 1e-9)


def build_mask(img):
    like = pu.fg_likelihood(img)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)
    mu = cv2.blur(gray, (5, 5)); mu2 = cv2.blur(gray * gray, (5, 5))
    std = np.sqrt(np.maximum(mu2 - mu * mu, 0))
    m = ((like > 2.5) & (std > 8)).astype(np.uint8)
    return cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))


def refine_center(mask, px, py, radius=44, iters=4):
    cx, cy = float(px), float(py)
    h, w = mask.shape
    for _ in range(iters):
        x0 = max(0, int(cx - radius)); x1 = min(w, int(cx + radius) + 1)
        y0 = max(0, int(cy - radius)); y1 = min(h, int(cy + radius) + 1)
        sub = mask[y0:y1, x0:x1]
        ys, xs = np.where(sub > 0)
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


def box_at(mask, cx, cy, radius=46, min_size=48):
    h, w = mask.shape
    x0 = max(0, int(cx - radius)); x1 = min(w, int(cx + radius) + 1)
    y0 = max(0, int(cy - radius)); y1 = min(h, int(cy + radius) + 1)
    sub = mask[y0:y1, x0:x1]
    ys, xs = np.where(sub > 0)
    if len(xs) < 15:
        return [int(cx - 25), int(cy - 25), int(cx + 25), int(cy + 25)]
    d2 = (xs + x0 - cx) ** 2 + (ys + y0 - cy) ** 2
    keep = d2 <= radius * radius
    if keep.sum() < 15:
        return [int(cx - 25), int(cy - 25), int(cx + 25), int(cy + 25)]
    xs = xs[keep] + x0; ys = ys[keep] + y0
    bx0, by0, bx1, by1 = int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1
    bcx, bcy = (bx0 + bx1) // 2, (by0 + by1) // 2
    bw, bh = bx1 - bx0, by1 - by0
    if bw < min_size:
        bx0, bx1 = bcx - min_size // 2, bcx + min_size // 2
    if bh < min_size:
        by0, by1 = bcy - min_size // 2, bcy + min_size // 2
    return [bx0, by0, bx1, by1]


def detect(img, w, b, score_thr=0.0, metal_thr=0.03, cluster_r=38, verbose=False):
    dens = pu.density_map(img)
    gm = pu.hud_mask(img.shape)
    peaks = [(x, y, v) for x, y, v in pu.peaks_nms(dens, 120) if gm[y, x]]
    feats = np.stack([cp.features(img, x, y, 0.0) for x, y, _ in peaks])
    scores = feats @ w + b
    mask = build_mask(img)
    cand = []
    for i in np.argsort(-scores):
        if scores[i] <= score_thr:
            break
        px, py, _ = peaks[i]
        patch = cp.crop64(img, px, py)
        hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV).astype(np.int32)
        metal = float(((hsv[:, :, 1] < 85) & (hsv[:, :, 2] > 95)).mean())
        if metal < metal_thr:
            continue
        cx, cy = refine_center(mask, px, py)
        cand.append({"peak": (px, py), "center": (cx, cy), "score": float(scores[i]), "metal": metal})
    # dedupe by refined center proximity
    kept = []
    for c in cand:
        cx, cy = c["center"]
        if any((cx - k["center"][0]) ** 2 + (cy - k["center"][1]) ** 2 <= cluster_r ** 2 for k in kept):
            continue
        kept.append(c)
    out = []
    for c in kept:
        box = box_at(mask, *c["center"])
        out.append({**c, "bbox": box})
    return out


def main():
    m = np.load(WORK / "clf_model.npz"); w, b = m["w"], float(m["b"])
    caps = json.loads((pu.OUT / "evaluation_captures.json").read_text())
    gt = json.loads((WORK / "gt_simple.json").read_text())
    tot_tp = tot_fp = tot_gt = 0
    all_ious = []
    for idx in (1, 2, 3, 4):
        img = cv2.imread(str(pu.SCREENSHOTS / caps[idx - 1]["screenshot"]))
        dets = detect(img, w, b)
        boxes = [r["bbox"] for r in gt[str(idx)]]
        used = set()
        tp = fp = 0
        ious = []
        for d in sorted(dets, key=lambda d: -d["score"]):
            best = (-1.0, -1)
            for k, g in enumerate(boxes):
                if k in used:
                    continue
                v = iou(d["bbox"], g)
                if v > best[0]:
                    best = (v, k)
            if best[0] >= 0.35:
                used.add(best[1]); tp += 1; ious.append(best[0])
            else:
                fp += 1
                print(f"  shot{idx} FP box={d['bbox']} center={tuple(round(v) for v in d['center'])} score={d['score']:.1f}")
        fn = [gt[str(idx)][k]["id"] for k in range(len(boxes)) if k not in used]
        tot_tp += tp; tot_fp += fp; tot_gt += len(boxes); all_ious += ious
        print(f"shot{idx}: gt={len(boxes)} det={len(dets)} tp={tp} fp={fp} fn={fn} P={tp/max(1,len(dets)):.2f} R={tp/len(boxes):.2f} meanIoU={np.mean(ious) if ious else 0:.2f}")
    print(f"TOTAL gt={tot_gt} tp={tot_tp} fp={tot_fp} P={tot_tp/max(1,tot_tp+tot_fp):.3f} R={tot_tp/tot_gt:.3f} meanIoU={np.mean(all_ious):.3f} iou>=0.5={np.mean(np.array(all_ious)>=0.5):.2f}")


if __name__ == "__main__":
    main()
