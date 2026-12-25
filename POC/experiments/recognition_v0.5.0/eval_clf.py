"""Evaluate the probe classifier on the held-out evaluation screenshots."""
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


def load_gt():
    return json.loads((WORK / "gt_simple.json").read_text())


def main():
    m = np.load(WORK / "clf_model.npz")
    w, b = m["w"], float(m["b"])
    caps = json.loads((pu.OUT / "evaluation_captures.json").read_text())
    gt = load_gt()
    total_tp = total_det = total_gt = 0
    for idx in (1, 2, 3, 4):
        img = cv2.imread(str(pu.SCREENSHOTS / caps[idx - 1]["screenshot"]))
        dens = pu.density_map(img)
        gm = pu.hud_mask(img.shape)
        peaks = [(x, y, v) for x, y, v in pu.peaks_nms(dens, 120) if gm[y, x]]
        feats = np.stack([cp.features(img, x, y, dens[y, x]) for x, y, _ in peaks])
        scores = feats @ w + b
        order = np.argsort(-scores)
        kept = []
        for i in order:
            if scores[i] <= 0:
                break
            px, py, _ = peaks[i]
            if any((px - kx) ** 2 + (py - ky) ** 2 <= 42 ** 2 for kx, ky, _ in kept):
                continue
            kept.append((px, py, float(scores[i])))
        boxes = [r["bbox"] for r in gt[str(idx)]]
        centers = [((x0 + x1) / 2, (y0 + y1) / 2) for x0, y0, x1, y1 in boxes]
        matched = set()
        fp = []
        for px, py, s in kept:
            hit = None
            for k, (gx, gy) in enumerate(centers):
                if (px - gx) ** 2 + (py - gy) ** 2 <= 45 ** 2:
                    hit = k
                    break
            if hit is None:
                fp.append((px, py, round(s, 1)))
            else:
                matched.add(hit)
        total_tp += len(matched)
        total_det += len(kept)
        total_gt += len(boxes)
        print(f"shot{idx}: gt={len(boxes)} det={len(kept)} matched={len(matched)} fp={len(fp)} "
              f"prec={len(matched)/max(1,len(kept)):.2f} rec={len(matched)/len(boxes):.2f}")
        print("  fp:", fp)
        print("  low tp scores:", sorted([round(s) for px, py, s in kept if any((px - gx) ** 2 + (py - gy) ** 2 <= 45 ** 2 for gx, gy in centers)])[:6])
    print(f"TOTAL: gt={total_gt} det={total_det} tp={total_tp} prec={total_tp/max(1,total_det):.3f} rec={total_tp/total_gt:.3f}")


if __name__ == "__main__":
    main()
