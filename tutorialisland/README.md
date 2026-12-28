# Tutorial Island Agent Lab (TI-001)

Standalone Tutorial Island application. Live observation is read-only; the only input-capable workflow is an explicit, confirmed, user-initiated login action using the shared OpenCVBot login handler (no credential entry, no automated gameplay/quest actions). Live observations are captured from a human-operated RuneLite window, and all quest progression comes from QH-001 independent predicates over QH-002-grounded observations. Cook's Assistant remains a separate future transfer benchmark.

## Ownership and isolation

- Application/UI/entry point: `tutorialisland/`
- Isolated datasets/curriculum/reference/capture plan/benchmark: `experiments/tutorial_island/`
- Independent writable workspace: `%TUTORIAL_ISLAND_DATA%`, else `%LOCALAPPDATA%\Tutorial Island Agent Lab\data` for the frozen exe, else repo `tutorial_island_data/` from source (ignored). Do not store user data in the exe bundle.
- Shared reused components: `experiments/quest_harness/` (QH-001 reasoning), `experiments/quest_grounding/` (QH-002 read-only observers/adapter), `opencvbot/layout.py` / `chat.py` / `minimap.py` / `win32.py` (window/capture/UI sensing). No models/OCR baselines were changed.

## TI-002 additions (2026-12-28)

- Pixel world-state observer (`WorldObserver`) supplies QH-001 `world.logged_in`
  from real login/game frames with abstention on indeterminate screens.
- `DialogueObserver` reports the dialogue/chat panel rectangle; an optional
  clean-room chatbox OCR (`opencvbot/chat_ocr.py`) is calibrated from real
  chatbox fixtures and abstains on the fixed-classic Tutorial Island serif
  font until dedicated validated data exists.
- Read-only live capture CLI writes into the independent data workspace:
  `python -m tutorialisland --capture-window --title SuperHehe --full-client --result-output capture.json`
  (also `--run-ti002`, `--smoke-test`).
- TI-002 evaluation metrics live in
  `experiments/tutorial_island/benchmark/ti002_{latest,baseline}.json` and
  `ti002_report.md`; see `docs/research/ti-002-quest-helper-integration.md`.
- Real SuperHehe login negative frame and chatbox OCR calibration frames are
  hash-verified in `experiments/tutorial_island/manifest.json` (11 files,
  manifest v1.2.0). Real Gielinor Guide welcome/experience/settings frames are
  still required; the capture plan remains blocked.

## TI-005 real session evidence and session-state fix (2026-12-28)

- Live read-only SuperHehe Tutorial Island frames were collected through the
  existing capture/observation recorder (`superhehe_002` full client,
  `superhehe_003` held-out canvas; manifest v1.5.0, 21 hash-verified files) at
  the post-guide `Moving on` / `guide_stage_exit` stage.
- Fixed shared session/world perception: a warm-palette `warm_fraction` feature
  + fallback now classifies fixed-classic Tutorial Island in-game frames as
  `in_game`/`logged_in=true` (real in-game accuracy 0.6667 -> 1.0; held-out live
  frame 0 -> 1.0; false logged-in claims 0).
- On real live frames, QH-001 moved from `blocked_unknown` to `ready` at
  `locate_gielinor_guide` with `world.logged_in=true`, 0 completion claims and
  safe `observe` plans; dialogue OCR still abstains.
- Real Gielinor Guide welcome/experience/settings frames remain missing and
  guide-stage objective completion is not claimed; see
  `docs/research/ti-005-real-session-evidence.md`.

## TI-004 continuous curriculum additions (2026-12-28)

- Normal chatbox chrome is distinguished from NPC dialogue modals: normal
  system/player chat OCR produces non-active dialogue and cannot falsely match
  Gielinor Guide topics (real-frame spurious `guide_welcome` topic eliminated).
- Shared panel detection consolidated in `opencvbot.chat.detect_chat_panel_rect`
  and used by QH-002 observer, ChatOcr and atlas builder.
- Added offline `tutorialisland/execution.py` action-intent planner and
  `--run-ti004`; authorized simulation scores 11/11 expected safe actions (0
  unsafe), full-success completed and negative episodes fail closed.
- CLI also exposes `--run-ti005` for the real-session evidence evaluation.
- Real chatbox calibration frames are annotated with explicit non-modal chatbox
  modality in manifest v1.3.0 (11 hash-verified files).
- Real Gielinor Guide capture remains blocked by SuperHehe being at the login
  screen; see `docs/research/ti-004-continuous-curriculum.md`.

## TI-003 shared session additions (2026-12-28)

- Shared `opencvbot/session.py` is now the single source of truth for auth
  screen classification, `SessionState`, canvas geometry and game-client
  discovery/selection; OpenCVBot login handler, QH-002 `WorldObserver` and TI
  all delegate to it.
- TI GUI shows shared session state, exposes a read-only **Check session**
  control and an explicit user-initiated **Log in to game...** workflow with
  confirmation, background-input checkbox and no credential handling. Login
  captures redact the Play Now character-name strip by default.
- New CLI: `python -m tutorialisland --session-state --title SuperHehe` and
  `--run-ti003`. `--capture-window` now reports shared session state/redaction.
- TI-003 metrics/report: `experiments/tutorial_island/benchmark/ti003_*` and
  `docs/research/ti-003-shared-session.md`; real guide-frame blocker remains.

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
