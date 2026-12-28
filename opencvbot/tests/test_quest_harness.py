"""Tests for the QH-001 offline quest reasoning/evaluation harness."""

from __future__ import annotations

import ast
import copy
import json
import shutil
from pathlib import Path

import pytest

from experiments.cooks_assistant_quest_v1.run import MANIFEST
from experiments.knowledge.registry import (
    discover_experiment_ids,
    load_knowledge,
    validate_knowledge,
)
from experiments.quest_harness.contracts import (
    BlockMeta,
    ContractError,
    DialogueState,
    EntityCollection,
    EntityState,
    EvidenceRef,
    InventoryState,
    SemanticFact,
    SpatialState,
    StateView,
    WorldState,
    sha256_file,
)
from experiments.quest_harness.dataset import DatasetError, load_episode_dataset
from experiments.quest_harness.evaluation import run_episode
from experiments.quest_harness.interpreter import (
    VERIFIED_POLICY,
    interpret_observation,
)
from experiments.quest_harness.objectives import (
    ObjectiveError,
    load_objective,
    parse_objective,
)
from experiments.quest_harness.predicates import evaluate_predicate, validate_predicate
from experiments.quest_harness.runner import run_benchmark
from experiments.quest_harness.session import (
    QuestSession,
    QuestStateStore,
    SessionError,
)

ROOT = Path(__file__).resolve().parents[2]
FIXTURE_DIR = ROOT / "experiments" / "cooks_assistant_quest_v1" / "fixtures"
OBJECTIVE = load_objective(FIXTURE_DIR / "quest_guide.json")
DATASET = load_episode_dataset(MANIFEST)


def _observation(observation_id: str) -> dict:
    for episode in DATASET.episodes:
        for observation in episode.observations:
            if observation["observation_id"] == observation_id:
                return observation
    raise AssertionError(f"missing test observation {observation_id}")


def _minimal_state(**overrides) -> StateView:
    sources = ("obs-test",)
    meta = BlockMeta(
        status="known",
        confidence=0.95,
        sources=sources,
        observed_at_ms=1000,
        valid_until_ms=6000,
    )
    defaults = {
        "now_ms": 2000,
        "observation_id": "obs-test",
        "world": WorldState(meta=meta, logged_in=True, game_state="logged_in"),
        "inventory": InventoryState(meta=meta, items={}, complete=True),
        "entities": EntityCollection(meta=meta, entities=()),
        "spatial": SpatialState(
            meta=meta,
            position=(10, 10),
            plane=0,
            region="test region",
            reachable=((10, 10), (11, 10)),
        ),
        "dialogue": DialogueState(meta=meta, active=False),
        "signals": {},
        "evidence": (
            EvidenceRef(
                observation_id="obs-test",
                source_kind="test",
                source_id="test",
                captured_at_ms=1000,
                evaluated_at_ms=2000,
            ),
        ),
    }
    defaults.update(overrides)
    return StateView(**defaults)


def test_three_valued_predicates_evidence_and_fail_closed_behavior():
    meta_known = BlockMeta(
        status="known",
        confidence=0.9,
        sources=("obs-1",),
        observed_at_ms=1,
        valid_until_ms=10,
    )
    meta_stale = BlockMeta(
        status="stale",
        confidence=None,
        sources=("obs-2",),
        observed_at_ms=1,
        valid_until_ms=10,
    )
    state = _minimal_state(
        inventory=InventoryState(meta=meta_known, items={"egg": 2, "bucket": 1}),
        entities=EntityCollection(
            meta=meta_known,
            entities=(
                EntityState(
                    entity_id="npc:cook",
                    name="cook",
                    position=(11, 10),
                    plane=0,
                    confidence=0.95,
                ),
                EntityState(
                    entity_id="npc:goblin",
                    name="goblin",
                    position=(11, 11),
                    plane=0,
                    confidence=0.2,
                ),
            ),
        ),
        spatial=SpatialState(
            meta=meta_known,
            position=(10, 10),
            plane=0,
            region="test region",
            reachable=((10, 10), (11, 10)),
        ),
        signals={
            "quest.cooks_assistant.status": SemanticFact(
                value="in_progress", meta=meta_known
            )
        },
    )
    egg_result = evaluate_predicate(
        {"type": "has_item", "item": "Egg", "quantity": 2}, state
    )
    assert egg_result.status == "true"
    assert egg_result.evidence_ids == ("obs-1",)
    assert (
        evaluate_predicate(
            {"type": "has_item", "item": "egg", "quantity": 3}, state
        ).status
        == "false"
    )
    assert (
        evaluate_predicate(
            {
                "type": "all",
                "predicates": [
                    {"type": "entity_present", "name": "Cook"},
                    {"type": "in_region", "region": "test_region"},
                    {"type": "tile_reachable", "x": 11, "y": 10},
                    {
                        "type": "quest_status_in",
                        "quest_id": "cooks_assistant",
                        "statuses": ["in_progress"],
                    },
                ],
            },
            state,
        ).status
        == "true"
    )
    # Unknown low-confidence entity and negated unknown must stay unknown, never satisfied.
    assert (
        evaluate_predicate({"type": "entity_present", "name": "Goblin"}, state).status
        == "unknown"
    )
    assert (
        evaluate_predicate(
            {"type": "not", "predicate": {"type": "entity_present", "name": "Goblin"}},
            state,
        ).status
        == "unknown"
    )
    assert (
        evaluate_predicate(
            {
                "type": "any",
                "predicates": [
                    {"type": "entity_present", "name": "Goblin"},
                    {"type": "has_item", "item": "egg"},
                ],
            },
            state,
        ).status
        == "true"
    )
    # Stale inventory makes item predicates unknown rather than false/true.
    stale_state = _minimal_state(
        inventory=InventoryState(meta=meta_stale, items={"egg": 1})
    )
    stale_result = evaluate_predicate({"type": "has_item", "item": "egg"}, stale_state)
    assert stale_result.status == "unknown"
    assert stale_result.evidence_ids == ("obs-2",)
    assert (
        evaluate_predicate(
            {
                "type": "all",
                "predicates": [
                    {"type": "has_item", "item": "egg"},
                    {"type": "world_equals", "field": "logged_in", "value": True},
                ],
            },
            stale_state,
        ).status
        == "unknown"
    )
    with pytest.raises(ContractError):
        validate_predicate({"type": "has_item", "item": ""})


def test_objective_validation_rejects_unknown_predicates_and_duplicate_steps():
    raw = json.loads((FIXTURE_DIR / "quest_guide.json").read_text(encoding="utf-8"))
    objective = parse_objective(raw)
    assert objective.objective_id == "cooks_assistant_cleanroom_v1"
    assert objective.step_ids[0] == "talk_to_cook"
    assert len(objective.steps) == 9

    bad_predicate = copy.deepcopy(raw)
    bad_predicate["steps"][0]["completion"] = {"type": "look_at_pixels"}
    with pytest.raises(ObjectiveError):
        parse_objective(bad_predicate)

    duplicate_step = copy.deepcopy(raw)
    duplicate_step["steps"].append(copy.deepcopy(raw["steps"][0]))
    with pytest.raises(ObjectiveError, match="duplicate step id"):
        parse_objective(duplicate_step)

    bad_schema = copy.deepcopy(raw)
    bad_schema["schema_version"] = 99
    with pytest.raises(ObjectiveError, match="schema_version"):
        parse_objective(bad_schema)


def test_observation_interpretation_gates_integrity_freshness_conflicts_and_dialogue():
    topics = OBJECTIVE.dialogue_topics

    stale = interpret_observation(
        _observation("obs_stale_01_stale_completion_claim"), topics
    )
    assert stale.state.inventory.meta.status == "stale"
    assert stale.state.entities.meta.status == "stale"
    assert stale.state.signals["quest.cooks_assistant.status"].meta.status == "stale"
    assert "observation_stale" in {d.code for d in stale.diagnostics}

    corrupt = interpret_observation(
        _observation("obs_corrupt_01_payload_hash_mismatch"), topics
    )
    assert corrupt.state.inventory.meta.status == "unknown"
    assert "payload_integrity_mismatch" in {d.code for d in corrupt.diagnostics}

    conflict = interpret_observation(
        _observation("obs_conflict_02_duplicate_slot"), topics
    )
    assert conflict.state.inventory.meta.status == "contradicted"
    assert "inventory_slot_conflict" in {d.code for d in conflict.diagnostics}
    assert conflict.state.spatial.meta.status == "known"

    ambiguous = interpret_observation(_observation("obs_dialogue_01_abstained"), topics)
    assert ambiguous.state.dialogue.meta.status == "unknown"
    assert ambiguous.state.dialogue.abstained is True
    assert "dialogue_comprehension_abstained" in {d.code for d in ambiguous.diagnostics}

    noisy = interpret_observation(_observation("obs_dialogue_02_noisy_ocr"), topics)
    assert noisy.state.dialogue.meta.status == "known"
    assert noisy.state.dialogue.topics == ("cook_requests_ingredients",)
    assert noisy.state.dialogue.options == ("i can help", "whats wrong")

    normalized_inv = interpret_observation(
        _observation("obs_inv_01_normalization_and_stack"), topics
    )
    assert normalized_inv.state.inventory.items == {
        "egg": 1,
        "bucket of milk": 1,
        "pot": 2,
    }
    assert normalized_inv.state.inventory.occupied_slots == 3

    decoy_entity = interpret_observation(
        _observation("obs_entity_01_low_confidence_decoy"), topics
    )
    assert decoy_entity.state.entities.matches("Cook")
    assert not decoy_entity.state.entities.matches("Goblin")
    assert (
        evaluate_predicate(
            {"type": "entity_present", "name": "Cook"}, decoy_entity.state
        ).status
        == "true"
    )
    assert (
        evaluate_predicate(
            {"type": "entity_present", "name": "Goblin"}, decoy_entity.state
        ).status
        == "unknown"
    )

    malformed_spatial = interpret_observation(
        _observation("obs_spatial_04_malformed"), topics
    )
    assert malformed_spatial.state.spatial.meta.status == "unknown"
    assert "spatial_malformed" in {d.code for d in malformed_spatial.diagnostics}


def test_engine_independent_completion_conditional_skips_and_ack_ignored():
    noop_episode = DATASET.get_episode("cooks_noop_action_ack")
    noop = run_episode(noop_episode, OBJECTIVE)
    assert noop["passed"] is True
    noop_obs = noop["observations"]
    assert noop_obs[1]["decision"]["status"] == "ready"
    assert noop_obs[1]["decision"]["active_step"] == "talk_to_cook"
    assert noop_obs[1]["decision"]["completed_steps"] == []
    assert noop_obs[1]["decision"]["completion"] is False
    assert "action_ack_without_completion" in {
        diagnostic["code"] for diagnostic in noop_obs[1]["decision"]["diagnostics"]
    }
    # Attempts persist, and the later genuine dialogue observation completes the step.
    assert noop["final_state"]["attempts"]["talk_to_cook"] == 1
    assert noop_obs[2]["decision"]["completed_steps"] == ["talk_to_cook"]
    assert noop_obs[2]["decision"]["active_step"] == "obtain_egg"

    partial_episode = DATASET.get_episode("cooks_partial_inventory_resume")
    partial = run_episode(partial_episode, OBJECTIVE)
    assert partial["passed"] is True
    assert set(partial["final_state"]["skipped_steps"]) == {
        "talk_to_cook",
        "obtain_bucket",
        "obtain_pot",
        "pick_grain",
    }
    assert [obs["decision"]["status"] for obs in partial["observations"]] == [
        "ready",
        "awaiting_final_completion",
        "completed",
    ]
    # Conditional skips remain resolved after inventory is consumed by delivery.
    assert set(partial["final_state"]["completed_steps"]) == {
        "obtain_egg",
        "milk_dairy_cow",
        "mill_flour",
        "return_to_cook",
        "give_ingredients",
    }

    external_episode = DATASET.get_episode("cooks_external_completion")
    external = run_episode(external_episode, OBJECTIVE)
    assert external["passed"] is True
    decision = external["observations"][0]["decision"]
    assert decision["status"] == "completed"
    assert decision["completion"] is True
    assert decision["completed_steps"] == []
    assert "objective_completed" in {d["code"] for d in decision["diagnostics"]}


def test_persistent_state_save_load_resume_and_objective_mismatch(tmp_path):
    episode = DATASET.get_episode("cooks_full_from_scratch")
    topics = OBJECTIVE.dialogue_topics
    session = QuestSession(OBJECTIVE)
    first_phase_decisions = []
    for observation in episode.observations[:8]:
        interpretation = interpret_observation(
            observation, topics, policy=VERIFIED_POLICY
        )
        first_phase_decisions.append(
            session.observe(interpretation.state, interpretation.diagnostics).to_dict()
        )
    state_path = tmp_path / "quest_state.json"
    session.store.save(state_path)
    assert state_path.is_file()
    assert not state_path.with_name("quest_state.json.tmp").exists()
    saved = QuestStateStore.load(state_path)
    assert saved.to_dict() == session.store.to_dict()
    assert saved.to_json() == session.store.to_json()

    resumed = QuestSession(OBJECTIVE, state_path=state_path)
    second_phase_decisions = []
    for observation in episode.observations[8:]:
        interpretation = interpret_observation(
            observation, topics, policy=VERIFIED_POLICY
        )
        second_phase_decisions.append(
            resumed.observe(interpretation.state, interpretation.diagnostics).to_dict()
        )
    combined = first_phase_decisions + second_phase_decisions
    baseline_run = run_episode(episode, OBJECTIVE)
    baseline_decisions = [obs["decision"] for obs in baseline_run["observations"]]
    for persisted, baseline in zip(combined, baseline_decisions, strict=True):
        assert persisted["status"] == baseline["status"]
        assert persisted["active_step"] == baseline["active_step"]
        assert persisted["completed_steps"] == baseline["completed_steps"]
        assert persisted["completion"] == baseline["completion"]
        assert persisted["evidence_ids"] == baseline["evidence_ids"]
    assert resumed.store.objective_completed is True

    with pytest.raises(SessionError, match="objective_id"):
        QuestSession(
            OBJECTIVE,
            store=QuestStateStore(
                objective_id="different_objective",
                objective_version=OBJECTIVE.version,
                quest_id=OBJECTIVE.quest_id,
            ),
        )
    bad_state = json.loads(state_path.read_text(encoding="utf-8"))
    bad_state["completed_steps"]["not_a_step"] = next(
        iter(bad_state["completed_steps"].values())
    )
    with pytest.raises(SessionError, match="unknown step ids"):
        QuestSession(OBJECTIVE, store=QuestStateStore.from_dict(bad_state))


def test_fixture_manifest_hash_verification_and_deterministic_benchmark(tmp_path):
    dataset = load_episode_dataset(MANIFEST)
    assert dataset.set_id == "cooks_assistant_recorded_demonstrations_v1"
    assert len(dataset.episodes) == 11
    assert sum(len(episode.observations) for episode in dataset.episodes) == 39
    assert dataset.file_hashes["quest_guide"] == sha256_file(dataset.guide_path)

    tampered_dir = tmp_path / "fixtures"
    shutil.copytree(FIXTURE_DIR, tampered_dir)
    episodes_path = tampered_dir / "episodes.json"
    episodes_path.write_text(
        episodes_path.read_text(encoding="utf-8") + "\n", encoding="utf-8"
    )
    with pytest.raises(DatasetError, match="hash mismatch"):
        load_episode_dataset(tampered_dir / "manifest.json")

    first = run_benchmark(
        MANIFEST,
        output_path=tmp_path / "latest.json",
        report_path=tmp_path / "report.md",
        baseline_path=tmp_path / "baseline.json",
        write_baseline=True,
    )
    second = run_benchmark(
        MANIFEST,
        output_path=tmp_path / "latest2.json",
        report_path=tmp_path / "report2.md",
        baseline_path=tmp_path / "baseline.json",
    )
    assert first["regression"]["status"] == "baseline_created"
    assert second["regression"]["status"] == "passed"
    assert first["aggregate"] == second["aggregate"]
    verified = second["aggregate"]["verified_harness"]
    raw = second["aggregate"]["raw_unvalidated_baseline"]
    action = second["aggregate"]["action_acknowledgement_baseline"]
    assert second["verified_harness"]["passed_episode_count"] == 11
    assert verified["overall"]["all_annotations_passed_accuracy"] == 1.0
    assert verified["overall"]["fail_closed_accuracy"] == 1.0
    assert verified["overall"]["persistence_reloads"] == 28
    assert verified["inventory"]["item_f1"] == 1.0
    assert verified["entities"]["name_f1"] == 1.0
    assert verified["spatial"]["reachability_accuracy"] == 1.0
    assert verified["dialogue"]["topic_f1"] == 1.0
    assert verified["dialogue"]["abstention_accuracy"] == 1.0
    assert verified["quest_progression"]["status_accuracy"] == 1.0
    assert verified["quest_progression"]["completion_accuracy"] == 1.0
    # Negative baselines must measure strictly worse than independent state predicates.
    assert (
        raw["overall"]["all_annotations_passed_accuracy"]
        < verified["overall"]["all_annotations_passed_accuracy"]
    )
    assert (
        raw["overall"]["fail_closed_accuracy"]
        < verified["overall"]["fail_closed_accuracy"]
    )
    assert (
        action["quest_progression"]["status_accuracy"]
        < verified["quest_progression"]["status_accuracy"]
    )
    assert (
        action["quest_progression"]["completed_steps_accuracy"]
        < verified["quest_progression"]["completed_steps_accuracy"]
    )
    assert action["overall"]["fail_closed_accuracy"] == 0.0
    # Result document shape is discoverable by the existing knowledge registry.
    assert second["schema_version"] == 1
    assert second["experiment"]["id"] == "cooks-assistant-quest-harness-v1"
    assert isinstance(second["aggregate"], dict)
    report = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "QH-001" in report
    assert "Baseline failure examples" in report
    assert "Scope and limitations" in report


def test_import_isolation_and_frozen_baseline_hashes():
    allowed_stdlib = {
        "__future__",
        "argparse",
        "ast",
        "copy",
        "dataclasses",
        "datetime",
        "difflib",
        "hashlib",
        "json",
        "os",
        "pathlib",
        "platform",
        "re",
        "sys",
        "typing",
    }
    package_dirs = [
        ROOT / "experiments" / "quest_harness",
        ROOT / "experiments" / "cooks_assistant_quest_v1",
    ]
    forbidden_roots = {
        "backend",
        "cv2",
        "numpy",
        "fastapi",
        "uvicorn",
        "mss",
        "pyautogui",
        "win32",
        "win32api",
        "win32con",
        "win32gui",
        "socket",
        "urllib",
        "requests",
        "http",
        "subprocess",
        "capture",
        "input",
        "recognition",
    }
    checked = 0
    for directory in package_dirs:
        for path in sorted(directory.glob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        root = alias.name.split(".")[0]
                        assert root not in forbidden_roots, (
                            f"{path}: forbidden import {alias.name}"
                        )
                        assert root in allowed_stdlib or alias.name.startswith(
                            "experiments."
                        ), f"{path}: unexpected dependency {alias.name}"
                elif (
                    isinstance(node, ast.ImportFrom) and node.level == 0 and node.module
                ):
                    root = node.module.split(".")[0]
                    assert root not in forbidden_roots, (
                        f"{path}: forbidden import {node.module}"
                    )
                    assert root in allowed_stdlib or node.module.startswith(
                        "experiments."
                    ), f"{path}: unexpected dependency {node.module}"
            checked += 1
    assert checked >= 10

    frozen_prefixes = {
        "POC/backend/app/recognition_model.npz": "df66e12941600c37",
        "POC/backend/app/uptext_atlas.npz": "82ef4d15dc29dd91",
        "POC/backend/app/xp_template.png": "ddffb1e82ba647fd",
        "POC/experiments/recognition_v0.5.0/benchmark_results.json": "03a5374a7f1334af",
    }
    for relative, prefix in frozen_prefixes.items():
        assert sha256_file(ROOT / relative).startswith(prefix), (
            f"frozen artifact changed: {relative}"
        )


def test_quest_experiment_is_discoverable_by_knowledge_registry():
    discovered = discover_experiment_ids(ROOT)
    assert "cooks-assistant-quest-harness-v1" in discovered
    registry_path = ROOT / "experiments" / "knowledge" / "knowledge.json"
    registry = load_knowledge(registry_path)
    validation = validate_knowledge(registry, repo_root=ROOT)
    assert validation["valid"] is True
    assert validation["entry_count"] >= 98
    assert validation["experiment_ids"] == sorted(discovered)
    registry_ids = {entry["id"] for entry in registry["entries"]}
    assert {"QH-VAL-001", "QH2-VAL-001", "QH2-LIM-001"}.issubset(registry_ids)
    assert "quest-grounding-benchmark-v1" in validation["experiment_ids"]
