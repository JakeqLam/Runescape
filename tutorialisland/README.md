# Tutorial Island Agent Lab (TI-001)

Standalone read-only Tutorial Island application. It **does not perform automated gameplay input**; live observations are captured from a human-operated RuneLite window, and all quest progression comes from QH-001 independent predicates over QH-002-grounded observations. Cook's Assistant remains a separate future transfer benchmark.

## Ownership and isolation

- Application/UI/entry point: `tutorialisland/`
- Isolated datasets/curriculum/reference/capture plan/benchmark: `experiments/tutorial_island/`
- Independent writable workspace: `%TUTORIAL_ISLAND_DATA%`, else `%LOCALAPPDATA%\Tutorial Island Agent Lab\data` for the frozen exe, else repo `tutorial_island_data/` from source (ignored). Do not store user data in the exe bundle.
- Shared reused components: `experiments/quest_harness/` (QH-001 reasoning), `experiments/quest_grounding/` (QH-002 read-only observers/adapter), `opencvbot/layout.py` / `chat.py` / `minimap.py` / `win32.py` (window/capture/UI sensing). No models/OCR baselines were changed.

## Features

- Gameplay observation viewport with read-only `Capture` and `Record + Observe` from a selected RuneLite window (prefers `RuneLite - SuperHehe` when present).
- Versioned RuneScape/Gielinor Guide curriculum with independent step state and completion verification.
- Semantic environment inspector, inventory/dialogue observations, confidence/evidence/diagnostics.
- Optional Quest Helper-style reference guidance panel (recorded wiki-derived data; provider can be disabled via `TUTORIAL_ISLAND_DISABLE_REFERENCE=1`).
- Independent reasoning diagnostics plus reference-versus-observation discrepancy list.
- Episode recording/replay in the independent data directory and bundled authorized reasoning simulation replay.
- Manual annotation workflow, benchmark results, capability-gap/uncertainty reporting and capture plan view.
- Three modes: independent visual reasoning, reference-assisted reasoning, comparative evaluation. Reference guidance never drives completion.

## Run and test

```powershell
# Standalone GUI from source
uv run --locked python -m tutorialisland

# Offline self-test
uv run --locked python -m tutorialisland --smoke-test --smoke-output tutorial_island_data/smoke.json

# Initial benchmark (reasoning simulation + real SuperHehe capture smoke)
uv run --locked python -m tutorialisland --run-benchmark

# Tests
uv run --locked pytest -q opencvbot/tests/test_tutorial_island.py
```

## Build Windows executable

Existing build tool only (`PyInstaller` already in dev environment; no new runtime dependency). This script does **not** wipe `dist\OSRS OpenCV Bot.exe` or other apps.

```powershell
powershell -ExecutionPolicy Bypass -File tutorialisland\build_exe.ps1
```

Outputs `dist\TutorialIsland.exe` and runs `--smoke-test` automatically to verify standalone startup, bundled datasets and benchmark execution.

## Initial measured result

See `experiments/tutorial_island/benchmark/latest.json`, `baseline.json`, `report.md`.

- Authorized reasoning simulation (explicitly **not perception evidence**): **11 observations / 4 episodes**; independent/reference-assisted/comparative decision accuracy **1.0**; comparative discrepancy accuracy **1.0**; reference hint availability **1.0**; independent vs reference progression identical **true**; reference never changes completion **true**.
- Real `RuneLite - SuperHehe` captured frame (`superhehe_001.png`, post-guide `Moving on`): dialogue panel accuracy **1.0**, dialogue semantics abstention **1.0**, dialogue text recall **0.0** (capability gap: no general dialogue OCR; did not fabricate text), inventory panel accuracy **1.0**, QH-001 fails closed without world evidence **true**, manual semantic input used **false**.
- `real_guide_stage_perception_measured` is **false**: real annotated Gielinor Guide welcome/experience/settings dialogue frames are still required per `datasets/capture_plan/runescape_guide_capture_plan_v1.json`.

## Phase 0 findings

See `docs/research/ti-001-quest-helper-discovery.md`: upstream Quest Helper v4.19.0 is BSD-2-Clause and has no Tutorial Island helper; the referenced tsps bridge treats Tutorial Island as a server-native route; no supported external Quest Helper API was assumed. The optional reference provider is deliberately a local recorded artifact, not a mandatory dependency.
