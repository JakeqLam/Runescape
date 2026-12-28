"""Benchmark runner, regression check and Markdown report for QH-001."""

from __future__ import annotations

import json
import platform
from pathlib import Path
from typing import Any

from .contracts import sha256_file, utc_now_iso
from .dataset import load_episode_dataset
from .evaluation import (
    derive_metrics,
    merge_raw_metrics,
    raw_metrics_template,
    run_action_acknowledgement_baseline,
    run_episode,
    run_raw_observation_baseline,
)
from .objectives import load_objective

HARNESS_VERSION = "1.0.0"
EXPERIMENT_ID = "cooks-assistant-quest-harness-v1"
DEFAULT_REL_MODULE = "experiments.quest_harness.runner"

REGRESSION_METRICS: tuple[tuple[str, str], ...] = (
    ("overall", "all_annotations_passed_accuracy"),
    ("overall", "fail_closed_accuracy"),
    ("inventory", "status_accuracy"),
    ("inventory", "item_set_exact_accuracy"),
    ("inventory", "item_f1"),
    ("inventory", "quantity_accuracy"),
    ("inventory", "occupied_slots_accuracy"),
    ("entities", "name_f1"),
    ("entities", "position_accuracy"),
    ("spatial", "position_accuracy"),
    ("spatial", "plane_accuracy"),
    ("spatial", "region_accuracy"),
    ("spatial", "reachability_accuracy"),
    ("dialogue", "status_accuracy"),
    ("dialogue", "topic_f1"),
    ("dialogue", "option_f1"),
    ("dialogue", "abstention_accuracy"),
    ("quest_progression", "status_accuracy"),
    ("quest_progression", "active_step_accuracy"),
    ("quest_progression", "completed_steps_accuracy"),
    ("quest_progression", "completion_accuracy"),
    ("quest_progression", "diagnostic_expectation_accuracy"),
)


def _compare_baseline(
    current_metrics: dict[str, Any], baseline: dict[str, Any]
) -> dict[str, Any]:
    baseline_metrics = baseline.get("aggregate", {}).get("verified_harness", {})
    comparisons: list[dict[str, Any]] = []
    for section, metric in REGRESSION_METRICS:
        baseline_value = baseline_metrics.get(section, {}).get(metric)
        current_value = current_metrics.get(section, {}).get(metric)
        if baseline_value is None or current_value is None:
            comparisons.append(
                {
                    "section": section,
                    "metric": metric,
                    "baseline": baseline_value,
                    "current": current_value,
                    "passed": False,
                    "detail": "metric missing from baseline or current result",
                }
            )
            continue
        passed = float(current_value) + 1e-9 >= float(baseline_value)
        comparisons.append(
            {
                "section": section,
                "metric": metric,
                "baseline": baseline_value,
                "current": current_value,
                "delta": round(float(current_value) - float(baseline_value), 6),
                "passed": passed,
            }
        )
    return {
        "status": "passed" if all(item["passed"] for item in comparisons) else "failed",
        "comparisons": comparisons,
    }


def _relative_path(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def run_benchmark(
    manifest_path: str | Path,
    *,
    output_path: str | Path | None = None,
    report_path: str | Path | None = None,
    baseline_path: str | Path | None = None,
    write_baseline: bool = False,
) -> dict[str, Any]:
    dataset = load_episode_dataset(manifest_path)
    objective = load_objective(dataset.guide_path)

    verified_raw = raw_metrics_template()
    verified_episodes: list[dict[str, Any]] = []
    for episode in dataset.episodes:
        run = run_episode(
            episode,
            objective,
            reload_each_observation=True,
        )
        merge_raw_metrics(verified_raw, run["raw_metrics"])
        verified_episodes.append(run)
    verified_metrics = derive_metrics(verified_raw)

    raw_baseline = run_raw_observation_baseline(dataset.episodes, objective)
    action_baseline = run_action_acknowledgement_baseline(dataset.episodes, objective)

    verified_quest = verified_metrics["quest_progression"]
    action_quest = action_baseline["metrics"]["quest_progression"]
    raw_overall = raw_baseline["metrics"]["overall"]
    verified_overall = verified_metrics["overall"]
    comparison = {
        "verified_all_annotations_passed_accuracy": verified_overall[
            "all_annotations_passed_accuracy"
        ],
        "raw_all_annotations_passed_accuracy": raw_overall[
            "all_annotations_passed_accuracy"
        ],
        "all_annotations_passed_delta": round(
            verified_overall["all_annotations_passed_accuracy"]
            - raw_overall["all_annotations_passed_accuracy"],
            6,
        ),
        "verified_fail_closed_accuracy": verified_overall["fail_closed_accuracy"],
        "raw_fail_closed_accuracy": raw_overall["fail_closed_accuracy"],
        "fail_closed_delta": round(
            verified_overall["fail_closed_accuracy"]
            - raw_overall["fail_closed_accuracy"],
            6,
        ),
        "verified_quest_completion_accuracy": verified_quest["completion_accuracy"],
        "action_ack_quest_completion_accuracy": action_quest["completion_accuracy"],
        "quest_completion_delta": round(
            verified_quest["completion_accuracy"] - action_quest["completion_accuracy"],
            6,
        ),
        "verified_quest_status_accuracy": verified_quest["status_accuracy"],
        "action_ack_quest_status_accuracy": action_quest["status_accuracy"],
        "verified_quest_completed_steps_accuracy": verified_quest[
            "completed_steps_accuracy"
        ],
        "action_ack_quest_completed_steps_accuracy": action_quest[
            "completed_steps_accuracy"
        ],
    }
    result: dict[str, Any] = {
        "schema_version": 1,
        "experiment": {
            "id": EXPERIMENT_ID,
            "version": HARNESS_VERSION,
            "title": "QH-001 Cook's Assistant quest reasoning and observation evaluation harness",
            "description": (
                "Clean-room offline benchmark of typed objectives, three-valued declarative "
                "preconditions/completion predicates, conditional progression, persistent state, "
                "evidence-backed diagnostics and fail-closed observation interpretation on "
                "recorded/curated Cook's Assistant demonstrations."
            ),
            "note": (
                "No live-game control, capture, input, network or frozen-recognition code is "
                "imported. Fixtures are synthetic/curated semantic observations, not private captures."
            ),
        },
        "generated_at": utc_now_iso(),
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "quest_harness_version": HARNESS_VERSION,
        },
        "fixture_set": {
            "id": dataset.set_id,
            "version": dataset.version,
            "manifest": _relative_path(
                dataset.manifest_path, Path(__file__).resolve().parents[2]
            ),
            "manifest_sha256": sha256_file(dataset.manifest_path),
            "file_hashes": dataset.file_hashes,
            "description": dataset.description,
            "license": dataset.license,
            "provenance": dataset.provenance,
            "objective": {
                "objective_id": objective.objective_id,
                "version": objective.version,
                "quest_id": objective.quest_id,
                "sha256": objective.sha256(),
                "guide_path": _relative_path(
                    dataset.guide_path, Path(__file__).resolve().parents[2]
                ),
            },
            "episodes": [
                {
                    "id": episode.id,
                    "split": episode.split,
                    "title": episode.title,
                    "observation_count": len(episode.observations),
                    "provenance": episode.provenance,
                }
                for episode in dataset.episodes
            ],
        },
        "measurements": {
            "verified_raw_counts": verified_raw,
            "raw_baseline_raw_counts": raw_baseline["raw_metrics"],
            "action_ack_baseline_raw_counts": action_baseline["raw_metrics"],
        },
        "aggregate": {
            "verified_harness": verified_metrics,
            "raw_unvalidated_baseline": raw_baseline["metrics"],
            "action_acknowledgement_baseline": action_baseline["metrics"],
            "comparison": comparison,
        },
        "verified_harness": {
            "episodes": verified_episodes,
            "passed_episode_count": sum(
                1 for run in verified_episodes if run["passed"]
            ),
            "episode_count": len(verified_episodes),
        },
        "raw_unvalidated_baseline": raw_baseline,
        "action_acknowledgement_baseline": action_baseline,
    }

    output = Path(output_path) if output_path else None
    report = Path(report_path) if report_path else None
    baseline = Path(baseline_path) if baseline_path else None
    if write_baseline and baseline is not None:
        baseline.parent.mkdir(parents=True, exist_ok=True)
        baseline.write_text(
            json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        result["regression"] = {
            "status": "baseline_created",
            "baseline_path": str(baseline),
        }
    elif baseline is not None and baseline.is_file():
        previous = json.loads(baseline.read_text(encoding="utf-8"))
        result["regression"] = _compare_baseline(verified_metrics, previous)
    else:
        result["regression"] = {"status": "not_configured"}
    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(
            json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    if report is not None:
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text(render_report(result), encoding="utf-8", newline="\n")
    return result


def _format_metric(value: Any) -> str:
    if value is None:
        return "-"
    return f"{value:.6f}" if isinstance(value, float) else str(value)


def _metric_row(name: str, verified: Any, raw: Any = None, action: Any = None) -> str:
    cells = [
        name,
        _format_metric(verified),
        _format_metric(raw),
        _format_metric(action),
    ]
    return "| " + " | ".join(cells) + " |"


def render_report(result: dict[str, Any]) -> str:
    aggregate = result["aggregate"]
    verified = aggregate["verified_harness"]
    raw = aggregate["raw_unvalidated_baseline"]
    action = aggregate["action_acknowledgement_baseline"]
    fixture_info = result["fixture_set"]
    provenance_text = (
        fixture_info["provenance"]
        if isinstance(fixture_info["provenance"], str)
        else fixture_info["provenance"].get("description")
        or json.dumps(fixture_info["provenance"], ensure_ascii=False, sort_keys=True)
    )
    lines = [
        f"# {result['experiment']['title']}",
        "",
        f"- **Experiment:** `{result['experiment']['id']}` v{result['experiment']['version']}",
        f"- **Generated:** {result['generated_at']}",
        f"- **Fixture set:** `{fixture_info['id']}` v{fixture_info['version']}",
        (
            f"- **Objective:** `{fixture_info['objective']['objective_id']}` "
            f"v{fixture_info['objective']['version']} "
            f"(sha256 `{fixture_info['objective']['sha256'][:16]}...`)"
        ),
        f"- **License/provenance:** {fixture_info['license']}; {provenance_text}",
        (
            f"- **Episodes:** {result['verified_harness']['episode_count']} "
            f"({result['verified_harness']['passed_episode_count']} fully passing under verified harness)"
        ),
        f"- **Regression:** {result.get('regression', {}).get('status')}",
        "",
        "## Aggregate metrics",
        "",
        "| Metric | Verified harness | Raw unvalidated baseline | Action-ack baseline |",
        "|---|---:|---:|---:|",
    ]
    rows = [
        (
            "All annotations passed accuracy",
            "overall",
            "all_annotations_passed_accuracy",
        ),
        ("Fail-closed accuracy", "overall", "fail_closed_accuracy"),
        ("Inventory status accuracy", "inventory", "status_accuracy"),
        ("Inventory item-set exact accuracy", "inventory", "item_set_exact_accuracy"),
        ("Inventory item micro-F1", "inventory", "item_f1"),
        ("Inventory quantity accuracy", "inventory", "quantity_accuracy"),
        ("Inventory occupied-slot accuracy", "inventory", "occupied_slots_accuracy"),
        ("Entity status accuracy", "entities", "status_accuracy"),
        ("Entity name-set exact accuracy", "entities", "name_set_exact_accuracy"),
        ("Entity name micro-F1", "entities", "name_f1"),
        ("Entity position accuracy", "entities", "position_accuracy"),
        ("Spatial status accuracy", "spatial", "status_accuracy"),
        ("Spatial position accuracy", "spatial", "position_accuracy"),
        ("Spatial plane accuracy", "spatial", "plane_accuracy"),
        ("Spatial region accuracy", "spatial", "region_accuracy"),
        ("Spatial reachability accuracy", "spatial", "reachability_accuracy"),
        ("Dialogue status accuracy", "dialogue", "status_accuracy"),
        ("Dialogue topic micro-F1", "dialogue", "topic_f1"),
        ("Dialogue option micro-F1", "dialogue", "option_f1"),
        ("Dialogue abstention accuracy", "dialogue", "abstention_accuracy"),
        ("Quest status accuracy", "quest_progression", "status_accuracy"),
        ("Quest active-step accuracy", "quest_progression", "active_step_accuracy"),
        (
            "Quest completed-steps accuracy",
            "quest_progression",
            "completed_steps_accuracy",
        ),
        ("Quest completion accuracy", "quest_progression", "completion_accuracy"),
        (
            "Quest diagnostic expectation accuracy",
            "quest_progression",
            "diagnostic_expectation_accuracy",
        ),
    ]
    for label, section, metric in rows:
        raw_value = raw.get(section, {}).get(metric)
        action_value = action.get(section, {}).get(metric)
        lines.append(
            _metric_row(
                label,
                verified.get(section, {}).get(metric),
                raw_value,
                action_value,
            )
        )
    persistence = verified["overall"]["persistence_reloads"]
    lines += [
        "",
        (
            f"Persistence: `{persistence}` state JSON save/reload cycles were performed; every episode "
            "was re-instantiated from serialized persistent state between observations."
        ),
        "",
        "## Episodes",
        "",
        "| Episode | Split | Observations | Verified pass | Raw baseline pass | Action-ack pass |",
        "|---|---|---:|---|---|---|",
    ]
    raw_eps = {
        item["episode_id"]: item
        for item in result["raw_unvalidated_baseline"]["episodes"]
    }
    action_eps = {
        item["episode_id"]: item
        for item in result["action_acknowledgement_baseline"]["episodes"]
    }
    for episode in result["verified_harness"]["episodes"]:
        lines.append(
            f"| `{episode['episode_id']}` | {episode['split']} | {episode['observation_count']} | "
            f"{'yes' if episode['passed'] else 'no'} | "
            f"{'yes' if raw_eps[episode['episode_id']]['passed'] else 'no'} | "
            f"{'yes' if action_eps[episode['episode_id']]['passed'] else 'no'} |"
        )
    lines += [
        "",
        "## Measured findings",
        "",
        (
            f"- Verified harness annotated-observation pass accuracy: "
            f"**{verified['overall']['all_annotations_passed_accuracy']:.6f}**."
        ),
        (
            f"- Raw/unvalidated observation baseline annotated-observation pass accuracy: "
            f"**{raw['overall']['all_annotations_passed_accuracy']:.6f}**."
        ),
        (
            f"- Verified fail-closed case accuracy: **{verified['overall']['fail_closed_accuracy']:.6f}**; "
            f"raw baseline fail-closed accuracy: **{raw['overall']['fail_closed_accuracy']:.6f}**."
        ),
        (
            f"- Verified quest completion-predicate accuracy: "
            f"**{verified['quest_progression']['completion_accuracy']:.6f}**; "
            f"action-acknowledgement baseline completion accuracy: "
            f"**{action['quest_progression']['completion_accuracy']:.6f}**."
        ),
        (
            f"- Action-acknowledgement baseline quest status accuracy: "
            f"**{action['quest_progression']['status_accuracy']:.6f}**; completed-steps accuracy: "
            f"**{action['quest_progression']['completed_steps_accuracy']:.6f}**."
        ),
        (
            f"- Verified inventory item micro-F1 / quantity accuracy: "
            f"**{verified['inventory']['item_f1']:.6f}** / "
            f"**{verified['inventory']['quantity_accuracy']:.6f}**."
        ),
        (
            f"- Verified entity name micro-F1 / position accuracy: "
            f"**{verified['entities']['name_f1']:.6f}** / "
            f"**{verified['entities']['position_accuracy']:.6f}**."
        ),
        (
            f"- Verified spatial position / plane / region / reachability accuracy: "
            f"**{verified['spatial']['position_accuracy']:.6f}** / "
            f"**{verified['spatial']['plane_accuracy']:.6f}** / "
            f"**{verified['spatial']['region_accuracy']:.6f}** / "
            f"**{verified['spatial']['reachability_accuracy']:.6f}**."
        ),
        (
            f"- Verified dialogue topic / option micro-F1 and abstention accuracy: "
            f"**{verified['dialogue']['topic_f1']:.6f}** / "
            f"**{verified['dialogue']['option_f1']:.6f}** / "
            f"**{verified['dialogue']['abstention_accuracy']:.6f}**."
        ),
        "",
        "## Baseline failure examples",
        "",
    ]
    # Include compact examples of mismatching observations from each negative baseline.
    for label, baseline in (
        ("Raw unvalidated baseline", result["raw_unvalidated_baseline"]),
        ("Action-ack baseline", result["action_acknowledgement_baseline"]),
    ):
        failures = []
        for episode in baseline["episodes"]:
            for observation in episode["observations"]:
                if not observation["passed"] and len(failures) < 6:
                    failures.append(
                        f"  - `{episode['episode_id']}` / `{observation['observation_id']}`"
                    )
        lines.append(f"- **{label}:**")
        if failures:
            lines.extend(failures)
        else:
            lines.append("  - none")
    lines += [
        "",
        "## Scope and limitations",
        "",
        (
            "- Fixtures are deterministic, redacted semantic observation demonstrations; the dialogue "
            "and inventory layers validate interpretation of recorded fields/text, not pixel OCR or live CV."
        ),
        (
            "- WaspQuests upstream code (GPLv3) was inspected for architecture only; no upstream code, "
            "assets, webgraph or game data is copied or imported by this harness."
        ),
        (
            "- Automated live-game control, input, capture and network clients are intentionally outside "
            "this harness and are not imported."
        ),
        (
            "- The benchmark's semantic annotations are authored for Cook's Assistant; real client "
            "provider accuracy and generalization to other quests remain open empirical questions."
        ),
        "",
        "## Reproduction",
        "",
        "```powershell",
        "uv run --locked python -m experiments.cooks_assistant_quest_v1.run",
        "```",
        "",
    ]
    return "\n".join(lines)
