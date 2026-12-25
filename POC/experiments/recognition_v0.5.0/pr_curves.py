"""Precision-recall evaluation of the frozen v0.5 baseline over confidence thresholds.

Datasets:
  validation: the four evaluation captures used while selecting parameters
  heldout:    heldout_01.png + manually reviewed annotations (fresh capture)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from backend.app.recognition import detect  # noqa: E402

OUT = Path(__file__).resolve().parent
WORK = OUT / "gt_work"


def iou(a, b):
    x0 = max(a[0], b[0]); y0 = max(a[1], b[1]); x1 = min(a[2], b[2]); y1 = min(a[3], b[3])
    inter = max(0, x1 - x0) * max(0, y1 - y0)
    return inter / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter + 1e-9)


def collect_dataset(images, gt_by_shot):
    raw = []
    for idx, (img, gt_boxes) in enumerate(zip(images, gt_by_shot), 1):
        result = detect(img, min_confidence=-1e9)
        raw.append({"dets": result["detections"], "gt": gt_boxes, "latency_ms": result["timings"]["total_ms"]})
    return raw


def eval_threshold(raw, thr):
    tp = fp = fn = 0
    ious = []
    for item in raw:
        dets = [d for d in item["dets"] if d["confidence"] > thr]
        used = set()
        matched = set()
        for d in sorted(dets, key=lambda d: -d["confidence"]):
            best = (-1.0, -1)
            for k, g in enumerate(item["gt"]):
                if k in used:
                    continue
                v = iou(d["bbox"], g)
                if v > best[0]:
                    best = (v, k)
            if best[0] >= 0.5:
                used.add(best[1]); matched.add(id(d)); tp += 1; ious.append(best[0])
        fp += len(dets) - len(matched)
        fn += len(item["gt"]) - len(used)
    precision = tp / max(1, tp + fp)
    recall = tp / max(1, tp + fn)
    f1 = 2 * precision * recall / max(1e-9, precision + recall)
    return {"threshold": thr, "tp": tp, "fp": fp, "fn": fn, "precision": round(precision, 4),
            "recall": round(recall, 4), "f1": round(f1, 4),
            "mean_iou": round(float(np.mean(ious)), 4) if ious else 0.0}


def average_precision(points):
    """Interpolated AP: sum (r_i - r_{i-1}) * max_{r>=r_i} precision(r)."""
    pts = sorted([(float(p["recall"]), float(p["precision"])) for p in points], key=lambda p: p[0])
    envelope = []
    best = 0.0
    for r, p in reversed(pts):
        best = max(best, p)
        envelope.append((r, best))
    envelope.reverse()
    ap = 0.0
    prev_r = 0.0
    for r, p in envelope:
        if r > prev_r:
            ap += (r - prev_r) * p
            prev_r = r
    return round(ap, 4)


def plot(points, title, path):
    w, h = 640, 520
    img = np.full((h, w, 3), 255, np.uint8)
    x0, y0, x1, y1 = 70, 30, 610, 470

    def px(r):
        return int(x0 + r * (x1 - x0))

    def py(p):
        return int(y1 - p * (y1 - y0))

    cv2.rectangle(img, (x0, y0), (x1, y1), (0, 0, 0), 1)
    for v in range(0, 11):
        cv2.line(img, (px(v / 10), y0), (px(v / 10), y1), (220, 220, 220), 1)
        cv2.line(img, (x0, py(v / 10)), (x1, py(v / 10)), (220, 220, 220), 1)
        cv2.putText(img, f"{v/10:.1f}", (px(v / 10) - 12, y1 + 20), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 0), 1, cv2.LINE_AA)
        cv2.putText(img, f"{v/10:.1f}", (x0 - 34, py(v / 10) + 5), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 0), 1, cv2.LINE_AA)
    cv2.putText(img, "Recall", (300, 505), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 1, cv2.LINE_AA)
    cv2.putText(img, "Precision", (10, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 1, cv2.LINE_AA)
    cv2.putText(img, title, (190, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 1, cv2.LINE_AA)
    order = sorted(points, key=lambda p: (-p["recall"], -p["precision"]))
    for a, b in zip(order, order[1:]):
        cv2.line(img, (px(a["recall"]), py(a["precision"])), (px(b["recall"]), py(b["precision"])), (40, 80, 200), 2)
    for p in points:
        cv2.circle(img, (px(p["recall"]), py(p["precision"])), 3, (0, 0, 180), -1)
    cv2.imwrite(str(path), img)


def main():
    caps = json.loads((OUT / "evaluation_captures.json").read_text())
    gt = json.loads((WORK / "gt_simple.json").read_text())
    val_images = [cv2.imread(str(ROOT / "outputs" / "screenshots" / caps[i - 1]["screenshot"])) for i in (1, 2, 3, 4)]
    val_gt = [[r["bbox"] for r in gt[str(i)]] for i in (1, 2, 3, 4)]

    held = ROOT / "experiments" / "heldout_v0.5"
    hgt = json.loads((held / "ground_truth.json").read_text())
    held_img = [cv2.imread(str(held / "heldout_01.png"))]
    held_gt = [[r["bbox"] for r in hgt["shots"]["heldout_01"]["objects"]]]

    thresholds = [-1e9] + [round(t, 1) for t in np.arange(0, 30.5, 0.5)]
    report = {"note": "confidence = uncalibrated logistic-regression logit; similarity = masked ZNCC in [0,1]"}
    for name, images, boxes in (("validation", val_images, val_gt), ("heldout", held_img, held_gt)):
        raw = collect_dataset(images, boxes)
        points = [eval_threshold(raw, t) for t in thresholds]
        default = next(p for p in points if p["threshold"] == 0.0)
        best = max(points, key=lambda p: p["f1"])
        report[name] = {
            "gt_count": sum(len(g) for g in boxes),
            "ap": average_precision(points),
            "default_threshold_0": default,
            "best_f1": best,
            "latency_ms_median": round(float(np.median([r["latency_ms"] for r in raw])), 1),
            "curve": points,
        }
        plot([p for p in points if p["threshold"] >= 0], f"PR curve (IoU>=0.5) - {name}", OUT / f"pr_curve_{name}.png")
        print(name, "gt", report[name]["gt_count"], "AP", report[name]["ap"], "default", default, "bestF1", best)
        print("  latency median ms", report[name]["latency_ms_median"])
    (OUT / "pr_curve_results.json").write_text(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
