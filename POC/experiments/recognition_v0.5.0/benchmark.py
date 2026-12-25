"""Benchmark the production recognition engine on four independent screenshots.

Writes metrics JSON plus prediction and ground-truth comparison overlays.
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
from backend.app.ocr import read_uptext  # noqa: E402

OUT = Path(__file__).resolve().parent
WORK = OUT / "gt_work"
SHOTS = ROOT / "outputs" / "screenshots"


def iou(a, b):
    x0 = max(a[0], b[0]); y0 = max(a[1], b[1]); x1 = min(a[2], b[2]); y1 = min(a[3], b[3])
    inter = max(0, x1 - x0) * max(0, y1 - y0)
    return inter / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter + 1e-9)


def draw_boxes(img, items, color, label_prefix=""):
    out = img.copy()
    for it in items:
        x0, y0, x1, y1 = [int(v) for v in it["bbox"]]
        cv2.rectangle(out, (x0, y0), (x1, y1), color, 3)
        text = label_prefix + it.get("label", "")
        if text:
            cv2.putText(out, text, (x0, max(14, y0 - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2, cv2.LINE_AA)
    return out


def main():
    caps = json.loads((OUT / "evaluation_captures.json").read_text())
    gt = json.loads((WORK / "gt_simple.json").read_text())
    report = {"per_shot": {}, "totals": {}, "failures": []}
    tot_tp = tot_fp = tot_fn = tot_gt = 0
    all_ious = []
    latencies = []
    for idx in (1, 2, 3, 4):
        shot = caps[idx - 1]["screenshot"]
        img = cv2.imread(str(SHOTS / shot))
        result = detect(img)
        dets = result["detections"]
        latencies.append(result["timings"]["total_ms"])
        gt_boxes = [r["bbox"] for r in gt[str(idx)]]
        used = set()
        tp = 0
        ious = []
        matched_dets = set()
        for di, d in enumerate(sorted(dets, key=lambda d: -d["confidence"])):
            best = (-1.0, -1)
            for k, g in enumerate(gt_boxes):
                if k in used:
                    continue
                v = iou(d["bbox"], g)
                if v > best[0]:
                    best = (v, k)
            if best[0] >= 0.5:
                used.add(best[1]); tp += 1; ious.append(best[0]); matched_dets.add(id(d))
        fp_dets = [d for d in dets if id(d) not in matched_dets]
        fn = [gt[str(idx)][k] for k in range(len(gt_boxes)) if k not in used]
        tot_tp += tp; tot_fp += len(fp_dets); tot_fn += len(fn); tot_gt += len(gt_boxes)
        all_ious += ious
        prec = tp / max(1, tp + len(fp_dets)); rec = tp / max(1, len(gt_boxes))
        report["per_shot"][f"shot{idx}"] = {
            "screenshot": shot, "gt": len(gt_boxes), "detections": len(dets), "tp": tp,
            "fp": len(fp_dets), "fn": len(fn), "precision": round(prec, 3), "recall": round(rec, 3),
            "mean_iou": round(float(np.mean(ious)), 3) if ious else 0.0,
            "latency_ms": result["timings"]["total_ms"], "timings": result["timings"],
        }
        for d in fp_dets:
            report["failures"].append({"shot": idx, "type": "fp", "bbox": d["bbox"], "asset_id": d["asset_id"], "similarity": d["similarity"], "confidence": d["confidence"]})
        for f in fn:
            report["failures"].append({"shot": idx, "type": "fn", "gt_id": f["id"], "bbox": f["bbox"]})
        # overlays
        pred_items = [{"bbox": d["bbox"], "label": f"{d['asset_id']} {d['similarity']:.2f}"} for d in dets]
        pred_img = draw_boxes(img, pred_items, (0, 255, 255))
        cv2.imwrite(str(WORK / f"benchmark_shot{idx}_predictions.png"), pred_img)
        # ground truth (green) + predictions (yellow) for comparison
        comp = img.copy()
        for r in gt[str(idx)]:
            x0, y0, x1, y1 = r["bbox"]
            cv2.rectangle(comp, (x0, y0), (x1, y1), (0, 220, 0), 2)
            cv2.putText(comp, r["id"], (x0, max(14, y0 - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 220, 0), 1, cv2.LINE_AA)
        for d in dets:
            x0, y0, x1, y1 = d["bbox"]
            ok = id(d) in matched_dets
            col = (0, 255, 255) if ok else (0, 0, 255)
            cv2.rectangle(comp, (x0, y0), (x1, y1), col, 2)
        cv2.imwrite(str(WORK / f"benchmark_shot{idx}_compare.png"), comp)
        ocr = read_uptext(img)
        report["per_shot"][f"shot{idx}"]["uptext_ocr"] = {"text": ocr["text"], "confidence": ocr["confidence"], "recognized": ocr["recognized"]}
    prec = tot_tp / max(1, tot_tp + tot_fp); rec = tot_tp / max(1, tot_gt)
    report["totals"] = {
        "gt": tot_gt, "tp": tot_tp, "fp": tot_fp, "fn": tot_fn,
        "precision": round(prec, 3), "recall": round(rec, 3),
        "f1": round(2 * prec * rec / max(1e-9, prec + rec), 3),
        "mean_iou": round(float(np.mean(all_ious)), 3) if all_ious else 0.0,
        "iou_ge_0_5_rate": round(float(np.mean(np.array(all_ious) >= 0.5)), 3) if all_ious else 0.0,
        "latency_ms_median": round(float(np.median(latencies)), 1),
        "latency_ms_max": round(float(np.max(latencies)), 1),
    }
    report["model"] = "density proposals + HOG/colour logistic classifier + metal gate + HUD mask + component boxes; 13 reference assets"
    report["ocr_scope"] = "glyph atlas bootstrapped from saved screenshots; only W a l k h e r glyphs known"
    (OUT / "benchmark_results.json").write_text(json.dumps(report, indent=1))
    print(json.dumps(report["totals"], indent=1))
    for k, v in report["per_shot"].items():
        print(k, {kk: v[kk] for kk in ("gt", "detections", "tp", "fp", "fn", "precision", "recall", "mean_iou", "latency_ms")}, v["uptext_ocr"])


if __name__ == "__main__":
    main()
