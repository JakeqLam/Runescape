"""Persistent, validated knowledge registry for offline CV research."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
ENTRY_TYPES = (
    "research_finding",
    "algorithm_description",
    "hypothesis",
    "validated_finding",
    "failed_approach",
    "known_limitation",
    "architectural_decision",
    "open_question",
)
ENTRY_TYPE_LABELS = {
    "research_finding": "Research findings",
    "algorithm_description": "Algorithm descriptions",
    "hypothesis": "Experimental hypotheses",
    "validated_finding": "Validated findings",
    "failed_approach": "Failed approaches and negative results",
    "known_limitation": "Known limitations",
    "architectural_decision": "Architectural decisions",
    "open_question": "Outstanding research questions",
}
STATUSES = ("proposed", "supported", "refuted", "inconclusive", "recorded")
EVIDENCE_KINDS = ("observation", "interpretation")


class KnowledgeError(RuntimeError):
    """Raised when knowledge registry content is malformed or misreferenced."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise KnowledgeError(message)


def discover_experiment_ids(repo_root: Path = ROOT) -> set[str]:
    """Find experiment IDs from persisted result JSON documents under experiments/.

    The active root ``experiments/`` tree is scanned first.  The archived
    ``POC/experiments/`` tree is also scanned read-only so reconciled historical
    registry entries keep validating against their immutable result files.
    """
    experiment_roots = [repo_root / "experiments"]
    archived = repo_root / "POC" / "experiments"
    if archived.is_dir():
        experiment_roots.append(archived)
    found: set[str] = set()
    for experiment_root in experiment_roots:
        if not experiment_root.is_dir():
            continue
        for path in sorted(experiment_root.rglob("*.json")):
            lowered = path.as_posix().lower()
            if any(
                part in lowered
                for part in ("/fixtures/", "/knowledge/", "package-lock")
            ):
                continue
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if not isinstance(raw, dict):
                continue
            experiment = raw.get("experiment")
            if (
                raw.get("schema_version") == 1
                and isinstance(experiment, dict)
                and isinstance(experiment.get("id"), str)
                and isinstance(raw.get("aggregate"), dict)
            ):
                found.add(experiment["id"])
    return found


def load_knowledge(path: str | Path) -> dict[str, Any]:
    registry_path = Path(path)
    _require(registry_path.is_file(), f"Missing knowledge registry: {registry_path}")
    try:
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise KnowledgeError(
            f"Invalid knowledge JSON in {registry_path}: {exc}"
        ) from exc
    _require(isinstance(registry, dict), "Knowledge registry root must be an object")
    _require(
        registry.get("schema_version") == 1, "Unsupported knowledge schema_version"
    )
    _require(
        isinstance(registry.get("entries"), list),
        "Knowledge registry entries must be a list",
    )
    return registry


def validate_knowledge(
    registry: dict[str, Any],
    *,
    experiment_ids: set[str] | None = None,
    repo_root: Path = ROOT,
    check_experiment_files: bool = True,
) -> dict[str, Any]:
    """Validate registry schema, evidence separation, and required experiment links."""
    now_ids = (
        experiment_ids
        if experiment_ids is not None
        else (discover_experiment_ids(repo_root) if check_experiment_files else set())
    )
    entries = registry.get("entries")
    _require(isinstance(entries, list), "Knowledge registry entries must be a list")
    errors: list[str] = []
    ids: set[str] = set()
    known_ids = {
        entry.get("id")
        for entry in entries
        if isinstance(entry, dict) and isinstance(entry.get("id"), str)
    }
    type_counts = {entry_type: 0 for entry_type in ENTRY_TYPES}
    for index, entry in enumerate(entries):
        prefix = f"entry[{index}]"
        if not isinstance(entry, dict):
            errors.append(f"{prefix}: must be an object")
            continue
        entry_id = entry.get("id")
        if not isinstance(entry_id, str) or not entry_id.strip():
            errors.append(f"{prefix}: id must be non-empty")
            continue
        prefix = f"{entry_id}"
        if entry_id in ids:
            errors.append(f"{prefix}: duplicate id")
        ids.add(entry_id)
        entry_type = entry.get("type")
        if entry_type not in ENTRY_TYPES:
            errors.append(f"{prefix}: unknown type {entry_type!r}")
        else:
            type_counts[entry_type] += 1
        for key in ("title", "statement", "created_at", "updated_at"):
            if not isinstance(entry.get(key), str) or not entry[key].strip():
                errors.append(f"{prefix}: {key} must be a non-empty string")
        evidence_kind = entry.get("evidence_kind")
        if evidence_kind not in EVIDENCE_KINDS:
            errors.append(
                f"{prefix}: evidence_kind must be observation or interpretation"
            )
        status = entry.get("status")
        if status not in STATUSES:
            errors.append(f"{prefix}: status must be one of {STATUSES}")
        for key in ("source_refs", "experiment_refs", "related", "limitations"):
            value = entry.get(key, [])
            if not isinstance(value, list) or not all(
                isinstance(item, str) and item for item in value
            ):
                errors.append(f"{prefix}: {key} must be a list of non-empty strings")
        source_refs = entry.get("source_refs", [])
        experiment_refs = entry.get("experiment_refs", [])
        limitations = entry.get("limitations", [])
        observation = entry.get("observation", "")
        interpretation = entry.get("interpretation", "")
        if "observation" in entry and not isinstance(observation, str):
            errors.append(f"{prefix}: observation must be a string")
        if "interpretation" in entry and not isinstance(interpretation, str):
            errors.append(f"{prefix}: interpretation must be a string")
        for experiment_ref in experiment_refs:
            if experiment_ref not in now_ids:
                errors.append(
                    f"{prefix}: references unknown experiment {experiment_ref!r}"
                )
        for related_ref in entry.get("related", []):
            if related_ref not in known_ids:
                errors.append(
                    f"{prefix}: references unknown related entry {related_ref!r}"
                )

        if entry_type == "validated_finding":
            if evidence_kind != "observation":
                errors.append(f"{prefix}: validated findings must be observations")
            if not isinstance(observation, str) or not observation.strip():
                errors.append(
                    f"{prefix}: validated findings require a non-empty observation"
                )
            if not experiment_refs:
                errors.append(
                    f"{prefix}: validated findings require at least one experiment_ref"
                )
            if not limitations:
                errors.append(
                    f"{prefix}: validated findings require at least one limitation"
                )
            if status not in {"supported", "refuted", "inconclusive"}:
                errors.append(
                    f"{prefix}: validated findings need supported/refuted/inconclusive status"
                )
        if entry_type == "failed_approach":
            if not experiment_refs:
                errors.append(f"{prefix}: failed approaches require experiment_refs")
            if status not in {"recorded", "refuted", "inconclusive", "supported"}:
                errors.append(f"{prefix}: failed approach has invalid status")
        if (
            entry_type
            in {"research_finding", "algorithm_description", "validated_finding"}
            and not source_refs
        ):
            errors.append(f"{prefix}: {entry_type} requires at least one source_ref")
        if (
            entry_type in {"research_finding", "algorithm_description"}
            and not limitations
        ):
            errors.append(f"{prefix}: {entry_type} requires at least one limitation")
    if errors:
        raise KnowledgeError("Knowledge validation failed:\n- " + "\n- ".join(errors))
    return {
        "valid": True,
        "entry_count": len(entries),
        "type_counts": type_counts,
        "experiment_ids": sorted(now_ids),
    }


def render_knowledge_report(
    registry: dict[str, Any],
    validation: dict[str, Any] | None = None,
) -> str:
    """Render a human-readable report grouped by knowledge type."""
    entries = registry.get("entries", [])
    lines = [
        "# Offline CV Knowledge Report",
        "",
        f"- **Schema version:** {registry.get('schema_version')}",
        f"- **Updated:** {registry.get('updated_at', '')}",
    ]
    if validation:
        counts = ", ".join(
            f"{key}={value}" for key, value in validation.get("type_counts", {}).items()
        )
        lines += [
            f"- **Entries:** {validation.get('entry_count')} ({counts})",
            f"- **Experiments referenced:** {', '.join(validation.get('experiment_ids', [])) or 'none'}",
        ]
    lines += [
        "",
        (
            "This registry separates observations from interpretations. Entries marked `validated_finding` "
            "must cite one or more persisted experiments; failed approaches and negative results are preserved."
        ),
        "",
    ]
    by_type: dict[str, list[dict[str, Any]]] = {
        entry_type: [] for entry_type in ENTRY_TYPES
    }
    for entry in entries:
        by_type.setdefault(entry.get("type", ""), []).append(entry)
    for entry_type in ENTRY_TYPES:
        group = by_type.get(entry_type, [])
        if not group:
            continue
        lines += [f"## {ENTRY_TYPE_LABELS[entry_type]}", ""]
        for entry in sorted(group, key=lambda item: item.get("id", "")):
            lines.append(f"### {entry.get('id')} — {entry.get('title')}")
            lines.append("")
            lines.append(
                f"- **Evidence kind:** `{entry.get('evidence_kind')}` | "
                f"**Status:** `{entry.get('status')}`"
            )
            lines.append(f"- **Statement:** {entry.get('statement')}")
            if entry.get("observation"):
                lines.append(f"- **Observation:** {entry['observation']}")
            if entry.get("interpretation"):
                lines.append(f"- **Interpretation:** {entry['interpretation']}")
            if entry.get("source_refs"):
                lines.append(
                    "- **Source refs:** "
                    + ", ".join(f"`{ref}`" for ref in entry["source_refs"])
                )
            if entry.get("experiment_refs"):
                lines.append(
                    "- **Experiment refs:** "
                    + ", ".join(f"`{ref}`" for ref in entry["experiment_refs"])
                )
            if entry.get("related"):
                lines.append(
                    "- **Related:** "
                    + ", ".join(f"`{ref}`" for ref in entry["related"])
                )
            if entry.get("limitations"):
                lines.append("- **Limitations:** " + "; ".join(entry["limitations"]))
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def write_knowledge_report(
    registry: dict[str, Any],
    path: str | Path,
    validation: dict[str, Any] | None = None,
) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        render_knowledge_report(registry, validation), encoding="utf-8", newline="\n"
    )
    return target
