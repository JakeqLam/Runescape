# Offline Experiments

Isolated, standard-library-only research infrastructure hosted at the repository root.
Nothing here imports live capture/input/network code or modifies the archived `POC/` tree.

## QH-001 quest reasoning harness

- `quest_harness/` — clean-room offline quest reasoning/evaluation contracts: typed objectives,
  three-valued declarative predicates, independent completion predicates, conditional progression,
  atomic persistent JSON state, fail-closed observation validation and evidence-backed diagnostics.
  See `quest_harness/README.md` and `docs/research/qh-001-waspquests-architecture.md`.
- `cooks_assistant_quest_v1/` — Cook's Assistant reference benchmark with 11 synthetic/curated
  demonstration episodes (39 observations), negative baselines, regression baseline and generated
  report. See `cooks_assistant_quest_v1/README.md`.
- `quest_grounding/` — QH-002 read-only pixel-to-semantics grounding: layout-independent inventory
  occupancy contracts/observer, chatbox/dialogue abstention observer, frozen POC v0.5 entity wrapper,
  minimap/layout spatial observer, QH-001 adapter and deterministic real-screenshot benchmark. See
  `quest_grounding/README.md` and `docs/research/qh-002-grounding-audit.md`.
- `knowledge/` — persistent machine-validated reconciled knowledge registry (`knowledge.json`, 114
  entries), generated `REPORT.md`, and validation/report CLI. See `knowledge/README.md`.
- `../opencvbot/tests/test_quest_harness.py` and `../opencvbot/tests/test_quest_grounding.py` — tests
  for QH contracts, grounding observers, benchmark, import isolation and frozen POC artifact hashes.

Experiment ledger records QH experiments live locally in `logs/experiments.jsonl` (git-ignored).

## TI-001 Tutorial Island Agent Lab

- `tutorial_island/` contains the manifest-hashed RuneScape/Gielinor Guide curriculum, optional
  recorded reference guidance, explicitly labeled authorized reasoning simulation, real
  `RuneLite - SuperHehe` post-guide capture/annotations, capture plan and benchmark results.
- The standalone application lives in `../tutorialisland/` and persists user data outside the
  repo/exe (`TUTORIAL_ISLAND_DATA`, `%LOCALAPPDATA%\Tutorial Island Agent Lab\data` when frozen).
- Real guide-stage perception is unmeasured (`real_guide_stage_perception_measured=false`);
  see `tutorial_island/datasets/capture_plan/runescape_guide_capture_plan_v1.json`.
- TI-002 additions: real redacted SuperHehe login negative frame, real chatbox OCR
  calibration frames/annotations and bundled glyph atlas, TI-002 before/after benchmark
  (`benchmark/ti002_{latest,baseline}.json`, `ti002_report.md`), and updated
  `../docs/research/ti-002-quest-helper-integration.md`.
- TI-003 adds shared session infrastructure evaluation (`benchmark/ti003_*`) and
  updated panel geometry measurement; see `../docs/research/ti-003-shared-session.md`.
- TI-004 adds continuous curriculum evaluation (`benchmark/ti004_*`) for
  chatbox-vs-modal false-topic safety and authorized action execution
  simulation; see `../docs/research/ti-004-continuous-curriculum.md`.
- TI-005 adds real live SuperHehe Tutorial Island evidence and session-state
  evaluation (`benchmark/ti005_*`; recorded frames `superhehe_002/003`); see
  `../docs/research/ti-005-real-session-evidence.md`.
- Tests: `../opencvbot/tests/test_tutorial_island.py`. See `../tutorialisland/README.md` and
  `../docs/research/ti-001-quest-helper-discovery.md`.

## Commands

```powershell
# Run the Cook's Assistant benchmark with baseline regression check
uv run --locked python -m experiments.cooks_assistant_quest_v1.run

# Run the QH-002 real-screenshot grounding benchmark
uv run --locked python -m experiments.quest_grounding

# Validate / regenerate the knowledge registry
uv run --locked python -m experiments.knowledge validate --registry experiments/knowledge/knowledge.json
uv run --locked python -m experiments.knowledge report --registry experiments/knowledge/knowledge.json --output experiments/knowledge/REPORT.md

# Run the quest tests
uv run --locked pytest -q opencvbot/tests/test_quest_harness.py opencvbot/tests/test_quest_grounding.py opencvbot/tests/test_tutorial_island.py
```

## Boundaries

- QH-001 fixtures are project-owned synthetic/curated semantic observations, not pixel CV/OCR or
  live-game control. The harness interprets structured observations only.
- Frozen v0.5 recognition artifacts remain under `POC/backend/app/` and
  `POC/experiments/recognition_v0.5.0/`; the import-isolation test checks their hashes unchanged.
