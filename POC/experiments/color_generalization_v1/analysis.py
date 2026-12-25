"""Distribution, worst-case, failure-category and oracle-threshold analysis for Phase 3."""
from __future__ import annotations

import argparse
import importlib
import json
from pathlib import Path
from typing import Any

import numpy as np

from experiments.harness.config import load_config
from experiments.harness.fixtures import FixtureSet, load_fixture_set
from experiments.harness.metrics import average_precision, mask_metrics

FAILURE_TAGS = (
    "illumination", "brightness", "bright", "dark", "gamma", "shading", "vignette",
    "spotlight", "mixed_lighting", "color_temperature", "warm_cast", "cool_cast",
    "low_contrast", "saturation", "desaturate", "saturate", "compression", "jpeg",
    "strong_compression", "occlusion", "strong_occlusion", "resolution_tiny",
    "resolution_large", "resolution_portrait", "noise", "blur", "noise_blur",
    "decoys", "close_decoys", "real_photo", "stop_motion", "photo_composite",
    "synthetic_vfx",
)
ROOT = Path(__file__).resolve().parents[2]


def _round(value: float, digits: int = 6) -> float:
    return round(float(value), digits)


def distribution_stats(values: list[float]) -> dict[str, Any]:
    arr = np.asarray(values, dtype=np.float64)
    if arr.size == 0:
        return {"count": 0}
    return {
        "count": int(arr.size),
        "mean": _round(float(arr.mean())),
        "median": _round(float(np.median(arr))),
        "std": _round(float(arr.std(ddof=0))),
        "p10": _round(float(np.percentile(arr, 10))),
        "p25": _round(float(np.percentile(arr, 25))),
        "p75": _round(float(np.percentile(arr, 75))),
        "p90": _round(float(np.percentile(arr, 90))),
        "min": _round(float(arr.min())),
        "max": _round(float(arr.max())),
    }


def oracle_iou(score_map: np.ndarray, gt_mask: np.ndarray) -> tuple[float, float]:
    """Best IoU over all score thresholds (threshold-independent segmentation ceiling)."""
    scores = np.asarray(score_map, dtype=np.float64).ravel()
    labels = np.asarray(gt_mask, dtype=bool).ravel()
    if scores.shape != labels.shape:
        raise ValueError("score/GT shape mismatch")
    if not np.isfinite(scores).all():
        raise ValueError("score map has non-finite values")
    positives = int(labels.sum())
    if positives == 0:
        return 0.0, 0.0
    order = np.argsort(-scores, kind="stable")
    sorted_scores = scores[order]
    sorted_labels = labels[order].astype(np.int64)
    ends = np.r_[np.where(np.diff(sorted_scores) != 0)[0], sorted_scores.size - 1]
    tp = np.cumsum(sorted_labels)[ends]
    predicted = ends + 1
    fp = predicted - tp
    fn = positives - tp
    union = tp + fp + fn
    ious = np.where(union > 0, tp / np.maximum(union, 1), 1.0)
    best_index = int(np.argmax(ious))
    return _round(float(ious[best_index])), _round(float(sorted_scores[ends[best_index]]))


def _fixture_group(fixture_meta: dict[str, Any]) -> str:
    family = str(fixture_meta.get("family", "unknown"))
    if family.startswith("photo:"):
        return "photo"
    if family.startswith("stopmotion:"):
        return "stopmotion"
    return family


def _load_runner_algorithms(config: Any, fixture_set: FixtureSet) -> dict[str, Any]:
    module = importlib.import_module(config.algorithms_module)
    built = module.build_algorithms(config, fixture_set)
    if not isinstance(built, tuple) or len(built) != 2:
        raise TypeError("build_algorithms must return (algorithms, setup)")
    algorithms, _ = built
    return algorithms


def analyze_experiment(
    config_path: str | Path,
    *,
    result_path: str | Path | None = None,
    analysis_path: str | Path | None = None,
    report_path: str | Path | None = None,
    focus_algorithms: list[str] | None = None,
) -> dict[str, Any]:
    cfg = load_config(config_path)
    result_file = Path(result_path) if result_path else cfg.output.result
    result = json.loads(result_file.read_text(encoding="utf-8"))
    fixture_set = load_fixture_set(cfg.fixture_manifest)
    if fixture_set.set_id != cfg.fixture_set_id or fixture_set.version != cfg.fixture_set_version:
        raise ValueError("Config/fixture set mismatch")
    algorithms = _load_runner_algorithms(cfg, fixture_set)
    config_params = {entry.id: dict(entry.params) for entry in cfg.algorithms}
    algorithm_ids = sorted(result.get("aggregate", {}))

    per_fixture_analysis: dict[str, dict[str, Any]] = {}
    for fixture in fixture_set:
        image = fixture.load_image()
        gt_mask = fixture.load_mask("target_mask")
        meta = fixture.metadata
        per_fixture_analysis[fixture.id] = {
            "fixture_id": fixture.id,
            "split": str(meta.get("split", "unknown")),
            "family": _fixture_group(meta),
            "background": meta.get("background"),
            "geometry": meta.get("geometry"),
            "perturbation": meta.get("perturbation"),
            "source_kind": meta.get("source_kind"),
            "resolution_bucket": meta.get("resolution_bucket"),
            "width": fixture.width,
            "height": fixture.height,
            "tags": list(meta.get("tags", [])),
            "occlusion_actual": meta.get("occlusion_actual", 0.0),
            "target_fraction_before_occlusion": meta.get("target_fraction_before_occlusion"),
            "jpeg_quality": meta.get("jpeg_quality"),
            "metrics": {},
        }
        for algorithm_id in algorithm_ids:
            if algorithm_id not in algorithms:
                raise ValueError(f"Algorithm {algorithm_id!r} not present in module build")
            run = result["runs"][fixture.id][algorithm_id]
            algorithm_result = algorithms[algorithm_id].run(
                image, fixture, config_params.get(algorithm_id, {})
            )
            if algorithm_result.mask is None or algorithm_result.score is None:
                raise ValueError(f"Algorithm {algorithm_id} must return mask and score for analysis")
            recomputed = mask_metrics(algorithm_result.mask, gt_mask)
            recorded = run["metrics"]["mask"]
            for key in ("tp", "fp", "fn", "tn"):
                if int(recomputed[key]) != int(recorded[key]):
                    raise ValueError(
                        f"Recomputation mismatch for {fixture.id}/{algorithm_id}/{key}: "
                        f"{recomputed[key]} != {recorded[key]}"
                    )
            ap_recomputed = _round(average_precision(algorithm_result.score, gt_mask))
            if abs(ap_recomputed - float(run["metrics"]["average_precision"])) > 1e-6:
                raise ValueError(f"AP recomputation mismatch for {fixture.id}/{algorithm_id}")
            best_iou, best_threshold = oracle_iou(algorithm_result.score, gt_mask)
            record = {
                "iou": _round(recorded["iou"]),
                "f1": _round(recorded["f1"]),
                "precision": _round(recorded["precision"]),
                "recall": _round(recorded["recall"]),
                "accuracy": _round(recorded["accuracy"]),
                "average_precision": _round(float(run["metrics"]["average_precision"])),
                "oracle_iou": best_iou,
                "oracle_threshold": best_threshold,
                "threshold_gap": _round(best_iou - float(recorded["iou"])),
                "median_ms": float(run["timing"]["median_ms"]),
                "algorithm_metadata": run.get("metadata", {}),
            }
            per_fixture_analysis[fixture.id]["metrics"][algorithm_id] = record

    splits = sorted({entry["split"] for entry in per_fixture_analysis.values()})
    evaluation_ids = [
        fid for fid, entry in per_fixture_analysis.items()
        if entry["split"] in {"development", "heldout"}
    ]
    summary: dict[str, Any] = {
        "experiment_id": cfg.experiment_id,
        "version": cfg.version,
        "result_path": str(result_file),
        "fixture_set": {
            "id": fixture_set.set_id,
            "version": fixture_set.version,
            "manifest": str(fixture_set.manifest_path),
            "split_counts": {
                split: sum(1 for entry in per_fixture_analysis.values() if entry["split"] == split)
                for split in splits
            },
            "total_fixtures": len(per_fixture_analysis),
        },
        "calibration": result.get("algorithm_setup", {}),
        "algorithms": {},
        "fixtures": per_fixture_analysis,
    }

    for algorithm_id in algorithm_ids:
        entries = per_fixture_analysis
        all_metrics = [entry["metrics"][algorithm_id] for entry in entries.values()]
        algo_summary: dict[str, Any] = {
            "description": result["algorithms"][algorithm_id]["description"],
            "params": result["algorithms"][algorithm_id]["params"],
            "overall": {
                "iou": distribution_stats([m["iou"] for m in all_metrics]),
                "f1": distribution_stats([m["f1"] for m in all_metrics]),
                "precision": distribution_stats([m["precision"] for m in all_metrics]),
                "recall": distribution_stats([m["recall"] for m in all_metrics]),
                "average_precision": distribution_stats([m["average_precision"] for m in all_metrics]),
                "oracle_iou": distribution_stats([m["oracle_iou"] for m in all_metrics]),
                "threshold_gap": distribution_stats([m["threshold_gap"] for m in all_metrics]),
                "fixture_median_ms": distribution_stats([m["median_ms"] for m in all_metrics]),
                "runner_timing": result["aggregate"][algorithm_id]["timing"],
            },
            "splits": {},
            "failure_categories": {},
            "worst_fixtures": [],
            "failure_counts": {},
        }
        # Worst fixtures across evaluation splits (dev+heldout), sorted by low IoU then low AP.
        eval_entries = [(fid, entries[fid]) for fid in evaluation_ids]
        sorted_eval = sorted(
            eval_entries,
            key=lambda pair: (pair[1]["metrics"][algorithm_id]["iou"],
                              pair[1]["metrics"][algorithm_id]["average_precision"]),
        )
        algo_summary["worst_fixtures"] = [
            {
                "fixture_id": fid,
                "split": entry["split"],
                "iou": entry["metrics"][algorithm_id]["iou"],
                "average_precision": entry["metrics"][algorithm_id]["average_precision"],
                "oracle_iou": entry["metrics"][algorithm_id]["oracle_iou"],
                "tags": entry["tags"],
                "family": entry["family"],
                "perturbation": entry["perturbation"],
            }
            for fid, entry in sorted_eval[:8]
        ]

        for split in splits:
            split_entries = [entry for entry in entries.values() if entry["split"] == split]
            metrics_list = [entry["metrics"][algorithm_id] for entry in split_entries]
            iou_values = [m["iou"] for m in metrics_list]
            ap_values = [m["average_precision"] for m in metrics_list]
            oracle_values = [m["oracle_iou"] for m in metrics_list]
            worst_iou_fixture = min(
                split_entries,
                key=lambda entry: entry["metrics"][algorithm_id]["iou"],
            )["fixture_id"]
            worst_ap_fixture = min(
                split_entries,
                key=lambda entry: entry["metrics"][algorithm_id]["average_precision"],
            )["fixture_id"]
            split_summary = {
                "count": len(split_entries),
                "iou": distribution_stats(iou_values),
                "f1": distribution_stats([m["f1"] for m in metrics_list]),
                "precision": distribution_stats([m["precision"] for m in metrics_list]),
                "recall": distribution_stats([m["recall"] for m in metrics_list]),
                "average_precision": distribution_stats(ap_values),
                "oracle_iou": distribution_stats(oracle_values),
                "threshold_gap": distribution_stats([m["threshold_gap"] for m in metrics_list]),
                "worst_iou_fixture": worst_iou_fixture,
                "worst_average_precision_fixture": worst_ap_fixture,
                "failure_counts": {
                    "iou_lt_0_1": int(sum(1 for value in iou_values if value < 0.1)),
                    "iou_lt_0_5": int(sum(1 for value in iou_values if value < 0.5)),
                    "iou_lt_0_8": int(sum(1 for value in iou_values if value < 0.8)),
                    "ap_lt_0_5": int(sum(1 for value in ap_values if value < 0.5)),
                    "ap_lt_0_9": int(sum(1 for value in ap_values if value < 0.9)),
                },
            }
            algo_summary["splits"][split] = split_summary
            if split in {"development", "heldout"}:
                algo_summary["failure_counts"][split] = split_summary["failure_counts"]

        # Failure-category aggregation on held-out split (fallback: development+heldout if absent).
        category_entries = [entry for entry in entries.values() if entry["split"] == "heldout"]
        if not category_entries:
            category_entries = [entries[fid] for fid in evaluation_ids]
        for tag in FAILURE_TAGS:
            tagged = [entry for entry in category_entries if tag in entry["tags"]]
            if not tagged:
                continue
            metrics_list = [entry["metrics"][algorithm_id] for entry in tagged]
            algo_summary["failure_categories"][tag] = {
                "count": len(tagged),
                "mean_iou": _round(float(np.mean([m["iou"] for m in metrics_list]))),
                "median_iou": _round(float(np.median([m["iou"] for m in metrics_list]))),
                "min_iou": _round(float(np.min([m["iou"] for m in metrics_list]))),
                "mean_ap": _round(float(np.mean([m["average_precision"] for m in metrics_list]))),
                "mean_oracle_iou": _round(float(np.mean([m["oracle_iou"] for m in metrics_list]))),
                "fixture_ids": [entry["fixture_id"] for entry in tagged],
            }
        # Family grouping on held-out split too.
        for family in sorted({entry["family"] for entry in category_entries}):
            family_entries = [entry for entry in category_entries if entry["family"] == family]
            metrics_list = [entry["metrics"][algorithm_id] for entry in family_entries]
            algo_summary["failure_categories"][f"family:{family}"] = {
                "count": len(family_entries),
                "mean_iou": _round(float(np.mean([m["iou"] for m in metrics_list]))),
                "median_iou": _round(float(np.median([m["iou"] for m in metrics_list]))),
                "min_iou": _round(float(np.min([m["iou"] for m in metrics_list]))),
                "mean_ap": _round(float(np.mean([m["average_precision"] for m in metrics_list]))),
                "mean_oracle_iou": _round(float(np.mean([m["oracle_iou"] for m in metrics_list]))),
                "fixture_ids": [entry["fixture_id"] for entry in family_entries],
            }
        summary["algorithms"][algorithm_id] = algo_summary

    if analysis_path is not None:
        target = Path(analysis_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
                          encoding="utf-8", newline="\n")
    if report_path is not None:
        markdown = render_analysis_report(summary, focus_algorithms=focus_algorithms)
        target = Path(report_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(markdown, encoding="utf-8", newline="\n")
    return summary


def _fmt(value: Any, digits: int = 3) -> str:
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def _table(headers: list[str], rows: list[list[Any]]) -> list[str]:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(_fmt(value) for value in row) + " |")
    return lines


def render_analysis_report(summary: dict[str, Any], *, focus_algorithms: list[str] | None = None) -> str:
    algorithms = summary["algorithms"]
    all_ids = sorted(algorithms)
    focus = [aid for aid in (focus_algorithms or all_ids) if aid in algorithms]
    splits = sorted(next(iter(algorithms.values()))["splits"])
    fs = summary["fixture_set"]
    lines = [
        f"# {summary['experiment_id']} — distribution and failure analysis",
        "",
        f"- Fixture set: `{fs['id']}` version `{fs['version']}` ({fs['total_fixtures']} fixtures)",
        "- Split counts: " + ", ".join(f"`{k}`={v}" for k, v in sorted(fs["split_counts"].items())),
        f"- Result file: `{summary['result_path']}`",
        "",
        "Generated companion analysis for the Phase 3 experiment. Metrics are offline fixture",
        "measurements only. `oracle_iou` is the best mask IoU over all score thresholds for that",
        "fixture (threshold-independent ceiling); `threshold_gap = oracle_iou - fixed_iou`.",
        "",
        "## Overall distributions (all splits)",
        "",
    ]
    rows = []
    for aid in focus:
        algo = algorithms[aid]
        overall = algo["overall"]
        rows.append([
            f"`{aid}`",
            overall["iou"]["mean"],
            overall["iou"]["median"],
            overall["iou"]["p10"],
            overall["iou"]["min"],
            overall["average_precision"]["median"],
            overall["average_precision"]["min"],
            overall["oracle_iou"]["median"],
            overall["threshold_gap"]["median"],
            overall["runner_timing"]["median_ms"],
            overall["runner_timing"]["p95_ms"],
        ])
    lines += _table(
        ["Algorithm", "IoU mean", "IoU med", "IoU p10", "IoU worst", "AP med", "AP worst",
         "Oracle IoU med", "Thr. gap med", "Time med ms", "Time p95 ms"],
        rows,
    )
    lines.append("")

    for split in splits:
        lines += [f"## Split: `{split}`", ""]
        rows = []
        for aid in focus:
            sp = algorithms[aid]["splits"][split]
            rows.append([
                f"`{aid}`",
                sp["count"],
                sp["iou"]["mean"],
                sp["iou"]["median"],
                sp["iou"]["p10"],
                sp["iou"]["min"],
                sp["average_precision"]["mean"],
                sp["average_precision"]["median"],
                sp["average_precision"]["min"],
                sp["oracle_iou"]["median"],
                sp["threshold_gap"]["median"],
                f"{sp['failure_counts']['iou_lt_0_5']} / {sp['failure_counts']['ap_lt_0_5']}",
                f"`{sp['worst_iou_fixture']}`",
            ])
        lines += _table(
            ["Algorithm", "N", "IoU mean", "IoU med", "IoU p10", "IoU worst", "AP mean",
             "AP med", "AP worst", "Oracle med", "Thr. gap med", "Fail IoU<.5 / AP<.5",
             "Worst IoU fixture"],
            rows,
        )
        lines.append("")

    lines += ["## Calibration-only selection summary", ""]
    calibration = summary.get("calibration", {})
    cal_algorithms = calibration.get("algorithms", {})
    if cal_algorithms:
        rows = []
        for aid in focus:
            entry = cal_algorithms.get(aid)
            if not entry:
                continue
            rows.append([
                f"`{aid}`",
                entry.get("selection_method"),
                entry.get("tolerance_pct", entry.get("ratio")),
                entry.get("calibration_macro_iou", entry.get("calibration_iou")),
                entry.get("calibration_min_iou"),
                len(entry.get("per_fixture", [])),
            ])
        lines += _table(
            ["Algorithm", "Method", "Selected", "Cal macro IoU", "Cal min IoU", "Cal fixtures"],
            rows,
        )
        lines.append("")

    lines += ["## Held-out failure-category breakdown (mean IoU / mean AP)", ""]
    tags = sorted({
        tag
        for aid in focus
        for tag in algorithms[aid].get("failure_categories", {})
    })
    if tags:
        rows = []
        for tag in tags:
            row = [f"`{tag}`"]
            for aid in focus:
                entry = algorithms[aid].get("failure_categories", {}).get(tag)
                if entry:
                    row.append(f"{entry['mean_iou']:.2f} / {entry['mean_ap']:.2f} (n={entry['count']})")
                else:
                    row.append("—")
            rows.append(row)
        lines += _table(["Category"] + [f"`{aid}`" for aid in focus], rows)
        lines.append("")

    lines += ["## Worst held-out/development fixtures per algorithm", ""]
    for aid in focus:
        lines.append(f"### `{aid}`")
        rows = []
        for item in algorithms[aid]["worst_fixtures"][:5]:
            rows.append([
                f"`{item['fixture_id']}`",
                item["split"],
                item["iou"],
                item["average_precision"],
                item["oracle_iou"],
                item["family"],
                item["perturbation"],
                ", ".join(item["tags"]),
            ])
        lines += _table(["Fixture", "Split", "IoU", "AP", "Oracle IoU", "Family", "Perturbation", "Tags"], rows)
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--result", default=None)
    parser.add_argument("--json", default=None)
    parser.add_argument("--report", default=None)
    parser.add_argument("--focus-algorithms", default=None,
                        help="Comma-separated algorithm ids for Markdown tables (JSON keeps all).")
    args = parser.parse_args(argv)
    focus = [item.strip() for item in args.focus_algorithms.split(",") if item.strip()] if args.focus_algorithms else None
    summary = analyze_experiment(
        args.config,
        result_path=args.result,
        analysis_path=args.json,
        report_path=args.report,
        focus_algorithms=focus,
    )
    print(json.dumps({
        "experiment_id": summary["experiment_id"],
        "fixture_count": summary["fixture_set"]["total_fixtures"],
        "split_counts": summary["fixture_set"]["split_counts"],
        "analysis_json": args.json,
        "analysis_report": args.report,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
