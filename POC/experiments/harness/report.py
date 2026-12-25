"""Human-readable Markdown reports from experiment result documents."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _fmt(value: Any, digits: int = 3) -> str:
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value).replace("|", "\\|")


def _table(headers: list[str], rows: list[list[Any]]) -> list[str]:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(_fmt(value) for value in row) + " |")
    return lines


def render_markdown_report(result: dict[str, Any]) -> str:
    experiment = result.get("experiment", {})
    env = result.get("environment", {})
    fixtures = result.get("fixture_set", {}).get("fixtures", [])
    aggregate = result.get("aggregate", {})
    algorithms = result.get("algorithms", {})
    runs = result.get("runs", {})
    lines = [f"# {experiment.get('title', experiment.get('id', 'Experiment'))}", ""]

    lines += [
        f"- **Experiment:** `{experiment.get('id')}` version `{experiment.get('version')}`",
        f"- **Generated:** {result.get('generated_at')}",
        f"- **Config:** `{result.get('config_path', '')}`",
        f"- **Git commit:** `{env.get('git_commit')}`",
        f"- **Runtime:** Python {env.get('python')}, OpenCV {env.get('opencv')}, NumPy {env.get('numpy')}",
        (
            f"- **Fixture set:** `{result.get('fixture_set', {}).get('id')}` "
            f"version `{result.get('fixture_set', {}).get('version')}` "
            f"({len(fixtures)} fixtures)"
        ),
        "",
        str(experiment.get("description", "")).strip(),
        "",
    ]
    if experiment.get("note"):
        lines += [f"> {str(experiment['note']).strip()}", ""]
    lines += [
        (
            "This report contains measured outputs of offline fixtures only. It does not use live "
            "capture, input automation, or production integrations."
        ),
        "",
    ]

    lines += ["## Fixtures", ""]
    fixture_rows = [
        [
            f"`{fx['id']}`",
            fx.get("version"),
            f"{fx.get('width')}×{fx.get('height')}",
            str(fx.get("sha256", ""))[:12],
            ", ".join(f"{a['id']} ({a['kind']})" for a in fx.get("annotations", [])),
        ]
        for fx in fixtures
    ]
    lines += _table(["Fixture", "Version", "Size", "SHA-256 prefix", "Annotations"], fixture_rows)
    lines.append("")

    setup = result.get("algorithm_setup")
    if setup:
        lines += ["## Algorithm setup", "", "```json",
                  json.dumps(setup, indent=2, sort_keys=True), "```", ""]

    lines += ["## Aggregate results", ""]
    aggregate_rows = []
    for algorithm_id in sorted(aggregate):
        algo = aggregate[algorithm_id]
        mask = algo.get("mask", {})
        timing = algo.get("timing", {})
        aggregate_rows.append([
            f"`{algorithm_id}`",
            mask.get("iou"),
            mask.get("precision"),
            mask.get("recall"),
            mask.get("f1"),
            mask.get("accuracy"),
            algo.get("average_precision"),
            timing.get("median_ms"),
            timing.get("p95_ms"),
        ])
    lines += _table(
        ["Algorithm", "IoU", "Precision", "Recall", "F1", "Accuracy", "Pixel AP", "Median ms", "p95 ms"],
        aggregate_rows,
    )
    lines.append("")
    descriptions = [f"- `{algorithm_id}`: {algorithms.get(algorithm_id, {}).get('description', '')}"
                    for algorithm_id in sorted(aggregate)]
    if descriptions:
        lines += ["### Algorithm descriptions", "", *descriptions, ""]

    lines += ["## Per-fixture results", ""]
    per_fixture_rows = []
    for fixture_id in runs:
        for algorithm_id in sorted(runs[fixture_id]):
            run = runs[fixture_id][algorithm_id]
            mask = run.get("metrics", {}).get("mask", {})
            per_fixture_rows.append([
                f"`{fixture_id}`",
                f"`{algorithm_id}`",
                mask.get("iou"),
                mask.get("precision"),
                mask.get("recall"),
                mask.get("f1"),
                run.get("metrics", {}).get("average_precision"),
                run.get("timing", {}).get("median_ms"),
            ])
    lines += _table(
        ["Fixture", "Algorithm", "IoU", "Precision", "Recall", "F1", "Pixel AP", "Median ms"],
        per_fixture_rows,
    )
    lines.append("")

    regression = result.get("regression")
    lines += ["## Baseline regression", ""]
    if not regression:
        lines += ["No baseline regression configuration was present.", ""]
    else:
        lines += [f"- **Status:** `{regression.get('status')}`", ""]
        comparisons = regression.get("comparisons", [])
        if comparisons:
            rows = [
                [
                    f"`{item.get('algorithm')}`",
                    item.get("metric"),
                    item.get("baseline"),
                    item.get("current"),
                    item.get("delta"),
                    item.get("passed"),
                    item.get("note", ""),
                ]
                for item in comparisons
            ]
            lines += _table(["Algorithm", "Metric", "Baseline", "Current", "Delta", "Passed", "Note"], rows)
            lines.append("")

    diagnostics = result.get("diagnostics", {})
    if diagnostics:
        lines += ["## Diagnostic images", ""]
        lines += [f"- `{fixture_id}`: `{path}`" for fixture_id, path in sorted(diagnostics.items())]
        lines.append("")

    lines += [
        "## Scope and interpretation",
        "",
        (
            "Observations in this report are measurements on the declared fixture set and configuration. "
            "Interpretations, failed approaches, and architectural decisions are recorded in the "
            "persistent knowledge registry under `experiments/knowledge/`."
        ),
        "",
    ]
    return "\n".join(lines)


def write_markdown_report(result: dict[str, Any], path: str | Path) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(render_markdown_report(result), encoding="utf-8", newline="\n")
    return target
