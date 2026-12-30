"""Compact agent views, local case retrieval, replay benchmarks and visual fallback."""

import json
import statistics
import time
from collections import Counter
from pathlib import Path

from .observation import ObservationError, coherent, read_json, source_ref, validate


def compact(data):
    dialog = data.get("dialogue") or {}
    widgets = dialog.get("widgets") or []
    ui = data.get("interface") or {}
    coverage = data["coverage"]
    inv = data.get("inventory")
    errors = {k: v for k, v in coverage.items() if k.endswith("_errors") and v}
    return {
        "source": source_ref(data),
        "position": data["player"]["world"],
        "target": data.get("target"),
        "coordinates_consistent": coherent(data),
        "inventory": inv.get("occupied") if inv else None,
        "interface": {
            k: ui.get(k)
            for k in (
                "top_level",
                "world_map",
                "quest_reward",
                "level_up",
                "selection",
                "notices",
            )
        },
        "menu_open": (data.get("menu") or {}).get("open"),
        "dialogue": [w["text"][:240] for w in widgets[:10]],
        "dialogue_count": len(widgets),
        "dialogue_evidence": "text" if widgets else "unknown",
        "coverage_errors": errors,
        "counts": {k: len(data[k]) for k in ("objects", "npcs", "ground_items")},
    }


def profile(paths):
    observations = []
    for path in paths:
        start = time.perf_counter()
        data = validate(read_json(path))
        view = compact(data)
        ms = (time.perf_counter() - start) * 1000
        observations.append(
            {
                "read_and_compact_ms": round(ms, 3),
                "capture_ms": data.get("capture_ms"),
                "bytes": path.stat().st_size,
                "compact_bytes": len(json.dumps(view, separators=(",", ":")).encode()),
                "consistent": view["coordinates_consistent"],
                "counts": view["counts"],
                "dialogue_count": view["dialogue_count"],
            }
        )
    return {
        "samples": observations,
        "median_ms": statistics.median(x["read_and_compact_ms"] for x in observations),
    }


def scorecard(path):
    records = [
        json.loads(x)
        for x in path.read_text(encoding="utf-8-sig").splitlines()
        if x.strip()
    ]
    phases = [p for r in records for p in r.get("phases", [])]
    if not phases:
        fields = {
            "assistant_requests": "requests",
            "output_tokens": "output",
            "reasoning_tokens": "reasoning",
            "human_input_messages": "human_msgs",
            "full_frame_image_reads": "image_reads",
        }
        for row in records:
            if "telemetry" in row and "completed" not in row and "duration_s" in row:
                counts = {
                    fields.get(k, k): v
                    for k, v in row["telemetry"].items()
                    if isinstance(v, (int, float))
                }
                phases.append(
                    {"phase": row.get("phase"), "wall_s": row["duration_s"], **counts}
                )
    totals = Counter()
    for p in phases:
        for name in (
            "wall_s",
            "requests",
            "prompt_tokens_total",
            "input_tokens_uncached",
            "cache_read_tokens",
            "tool_calls",
            "output",
            "reasoning",
            "image_reads",
            "human_msgs",
        ):
            if name in p:
                totals[name] += p[name]
    if "wall_s" in totals:
        totals["wall_s"] = round(totals["wall_s"], 3)
    return {
        "records": len(records),
        "phase_totals": dict(totals),
        "phases": phases,
        "kinds": dict(
            Counter(
                r.get("kind") or (r.get("action") or {}).get("kind", "other")
                if isinstance(r.get("action", {}), dict)
                else "other"
                for r in records
            )
        ),
        "verdicts": dict(Counter(r.get("verdict", "unclassified") for r in records)),
        "human_flags": sum(r.get("human_input") is True for r in records),
        "note": "Tokens are reported per available phase. Missing verdicts stay unclassified.",
    }


def recall(query, journal=None):
    cases = json.loads(
        Path(__file__).with_name("cases.json").read_text(encoding="utf-8")
    )
    if journal and journal.exists():
        cases.extend(
            json.loads(x)
            for x in journal.read_text(encoding="utf-8").splitlines()
            if x.strip()
        )
    words = query.casefold().split()
    ranked = sorted(
        ((sum(w in str(r).casefold() for w in words), i) for i, r in enumerate(cases)),
        reverse=True,
    )
    return [cases[i] for score, i in ranked if score][:8]


def vision(path, reference=None):
    import cv2
    import numpy as np

    def load(p):
        img = cv2.imdecode(np.fromfile(p, dtype=np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            raise ObservationError("cannot decode image")
        return img

    frame = load(path)
    h, w = frame.shape[:2]
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)

    def regions(mask, area):
        n, _, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
        rows = [list(map(int, row)) for row in stats[1:n] if row[4] >= area]
        return sorted(rows, key=lambda r: -r[4])[:8]

    out = {
        "size": [w, h],
        "cyan_regions": regions(cv2.inRange(hsv, (82, 155, 150), (98, 255, 255)), 12),
        "yellow_regions": regions(cv2.inRange(hsv, (24, 190, 200), (34, 255, 255)), 12),
        "note": "Color candidates only. Identity, progress and clickability unknown.",
    }
    if reference:
        other = load(reference)
        if other.shape != frame.shape:
            raise ObservationError("frame size changed")
        mask = cv2.threshold(
            cv2.cvtColor(cv2.absdiff(frame, other), cv2.COLOR_BGR2GRAY),
            25,
            255,
            cv2.THRESH_BINARY,
        )[1]
        out["changed_fraction"] = round(float(np.count_nonzero(mask)) / mask.size, 6)
        out["change_regions"] = regions(cv2.dilate(mask, np.ones((3, 3), np.uint8)), 24)
    return out
