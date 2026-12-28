# TI-005 - Real Tutorial Island Session Evidence

**Date:** 2026-12-28  
**Baseline:** TI-004 commit `1a0b0ea`  
**Branch:** `feature/quest-helper`

## 1. Real evidence collected through existing infrastructure

The previously blocked user-operated session became available: read-only
inspection found `RuneLite - SuperHehe` (PID 40096) logged in on Tutorial
Island at the post-Gielinor-Guide **Moving on** exit stage, showing the
"Exit through the nearby door to continue the tutorial" controls overlay and
the `Moving on` instructions ("It's time to meet your first instructor... click
on the door..."). No live login or gameplay input was sent by the agent.

Frames were collected with the existing shared session/observation recorder
(`python -m tutorialisland --capture-window --pid 40096 --title SuperHehe`,
which calls `capture_window_frame` + `record_frame_episode` in the independent
`tutorial_island_data/` workspace):

- `tutorial_island_data/recordings/ti005_live_001.json` + full-client frame
  (1046x534, read-only): development live evidence captured before the TI-005
  detector change.
- `tutorial_island_data/recordings/ti005_live_002.json` + canvas frame
  (765x503, read-only): fresh live capture taken after the detector change and
  held out from threshold design.

Both were promoted into the versioned TI dataset as
`experiments/tutorial_island/datasets/recorded/superhehe_002.png` and
`superhehe_003.png` with manual annotations (`superhehe_002.annotations.json`,
`superhehe_003.annotations.json`). Manifest v1.5.0 has 21 hash-verified files, including byte-identical copies of the real cross-layout session fixture frames for self-contained frozen evaluation.
The capture plan now records real `guide_stage_exit` evidence
(`superhehe_001/002/003`) while still listing the missing Gielinor Guide
dialogue frames.

## 2. Actual observation findings and capability gap

`observe_pixel_frame` on both live real frames showed:

- `WorldObserver` / shared `SessionState`: **`connecting` with
  `logged_in=None`** (`indeterminate_state_abstained`), because the fixed
  classic Tutorial Island palette has no logout-panel red button and its
  yellow-region fractions are below the legacy `in_game` thresholds.
  Consequently `world` semantic payload was omitted and QH-001 reported
  `blocked_unknown` (world precondition unknown) despite a clearly logged-in
  game screen.
- `DialogueObserver`: panel present at the manually verified bbox
  (`[12,372,518,502]` full client; `[8,345,514,475]` canvas), classified as
  non-modal chatbox message with chat message chrome; fixed-classic serif OCR
  abstained (0 text lines; manual annotation only).
- The frozen goblin-only entity provider returned low-confidence
  out-of-domain detections; there is no Gielinor Guide entity evidence.

## 3. Improvement implemented

Added a real-palette in-game fallback to shared `opencvbot.session`:

- `screen_features` now computes `warm_fraction`: fraction of canvas pixels
  with HSV hue 8..90, saturation >= 60 and value >= 40 (OSRS grass/earth/wood
  palette vs cool/desaturated login/choice/lobby scenes).
- `_auth_state_from_features` keeps existing explicit `logout_panel`, `lobby`,
  `play_now`/`disconnected`, legacy yellow `in_game` and `login_choice` checks
  first, then returns `in_game` when `logout red < 0.20`,
  `warm_fraction >= 0.35` and `mean_brightness >= 40`.
- This is a general pixel feature (not a frame hash/vendor branch); held-out
  live frame `superhehe_003` was not used to choose the threshold.

## 4. Before/after measurements

Artifacts: `experiments/tutorial_island/benchmark/ti005_{baseline,latest}.json`
and `ti005_report.md`.

| Metric | Before | After |
|---|---:|---:|
| Real logged-in accuracy (9 real frames: 6 in-game, 3 logged-out) | 0.777778 | **1.0** |
| Real in-game accuracy (6 real frames) | 0.666667 | **1.0** |
| Real state accuracy | 0.777778 | **1.0** |
| Held-out real live frame accuracy (`superhehe_003`) | 0.0 | **1.0** |
| False logged-in claims | 0 | 0 |
| Shared session / WorldObserver agreement | 1.0 | **1.0** |

Real observation chain (2 live SuperHehe frames `superhehe_002` full client,
`superhehe_003` held-out canvas):

- World known 0.0 -> **1.0**; logged_in true after 1.0.
- QH status `ready` 0.0 -> **1.0**; active step `locate_gielinor_guide` 1.0;
  completion claims **0**.
- Safe abstract plan (`observe`, no live control) 1.0
  ("Gielinor Guide not yet verified in observed entities").
- Dialogue panel present 1.0; exact manual panel bbox match 1.0; dialogue OCR
  abstention 1.0; text available 0.0 (unchanged gap).

Authorized execution simulation (scripted semantics, not real perception):
11/11 expected actions matched, 0 unsafe actions, full-success episode
completed 1/1, negative episodes preserved 3/3, `live_control_allowed=false`.

## 5. Objective progression and remaining blocked state

Real **objective completion is still not verified**. The current real frames
only show the post-guide `guide_stage_exit` stage; the user-operated SuperHehe
character is already past the Gielinor Guide welcome/experience/settings
dialogues, and no real annotated frames for those stages exist (`real guide
dialogue frames available = 0`). The shared improvement demonstrates real
perception gain (logged-in world known, QH objective precondition satisfied,
correct active step `locate_gielinor_guide`) and fail-closed behavior, but QH
does not claim guide-stage completion.

Remaining required evidence/blockers:

- Real annotated `guide_in_world`, `guide_welcome_dialogue`,
  `guide_experience_question`, `guide_settings_briefing` and
  `guide_ambiguous_negative` frames; SuperHehe would need a fresh character or
  separate user-operated playthrough to collect the guide dialogues.
- Dedicated real calibrated fixed-classic dialogue font OCR/segmentation (still
  OOD and abstaining).
- Gielinor Guide entity detection (current frozen provider is goblin-only and
  produces OOD false positives on Tutorial Island).

## 6. Validation

- Source tests/ruff and rebuilt frozen `dist/TutorialIsland.exe` smoke passed
  (see ledger record; no synthetic frame was substituted for real evidence).
