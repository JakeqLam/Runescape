# TI-002 - Autonomous Development and Practical Evaluation

**Date:** 2026-12-28  
**Baseline:** TI-001 commit `a2f55c2` (TI-001 benchmark baseline preserved in `experiments/tutorial_island/benchmark/baseline.json`)  
**Branch:** `feature/quest-helper`

## 1. Quest Helper integration investigation

Read-only checks performed for TI-002:

- Upstream `Zoinkwiz/quest-helper` default branch `master` still points at
  `b7cd9948b4c8ecadaa6856e5b9df5c089f75bc33` ("Update to 4.19.0",
  2026-12-13, BSD-2-Clause). The GitHub releases/tags endpoints returned no
  releases/tags, so `4.19.0` is the latest upstream commit observed.
- Local Plugin Hub jar observed at
  `%USERPROFILE%\.runelite\plugins\quest-helper_BKPlbh_PrRqwiJL7ieAJFGOCwPhuxUKRoC9vOYDBbSg.jar`
  (3,799,921 bytes, 1,163 zip entries, `META-INF/MANIFEST.MF` minimal):
  - contains `com/questhelper/QuestHelperPlugin.class`;
  - contains no `META-INF/services/*` provider entries and no packaged
    `.properties` metadata;
  - contains **no** class/path matching `tutorial`;
  - classes are under `com/questhelper/...` and depend on RuneLite client /
    widget / event APIs rather than an exported headless API.
- Coverage/interface conclusion unchanged from TI-001 but revalidated:
  Quest Helper has no Tutorial Island helper class or enum route and no
  verified supported external API. The optional TI reference provider remains
  a locally recorded, wiki-derived artifact (`tutorialisland/reference.py`),
  never used as completion evidence. A tsps-style bridge would be a separate
  Java plugin/bridge build and is not required by TI-001/TI-002.
- Compatibility limitation: local Plugin Hub jar cannot be assumed to match a
  future RuneLite API; JS/Java API changes require rebuilding/restarting
  RuneLite. TI's own observation path remains read-only pixel capture plus the
  optional local reference artifact, so Quest Helper version drift cannot
  silently alter agent state.

## 2. Standalone executable / workspace verification

- Launched `dist\TutorialIsland.exe` with an isolated
  `TUTORIAL_ISLAND_DATA` temp directory. The Tk window
  `Tutorial Island Agent Lab 1.0.0` opened, showed the read-only viewport,
  curriculum tree, reference/discrepancy panel and replay/benchmark tabs, and
  closed cleanly (exit 0). Screenshot inspection also caught and fixed
  non-ASCII dash rendering in labels (now ASCII separators).
- Verified read-only live capture from the running SuperHehe window via the
  built exe (`--capture-window --title SuperHehe --full-client`): recorded a
  real 1046x534 frame into the isolated workspace at
  `<TUTORIAL_ISLAND_DATA>\recordings\exe_live_probe.json` plus frame PNG, with
  `world.logged_in=false`, `world.visual_state="play_now"`, and
  `dialogue_panel_present=false`.
- Fresh isolated-workspace smoke test of the built exe passed:
  `smoke.json` `ok=true`, TI-001 regression `passed`, TI-002 experiment
  `ti-002-tutorial-island-evaluation-v1`, TI-002 regression `passed`.

## 3. Real visual observations added

- SuperHehe is currently logged out at the RuneLite login screen. This is an
  honest environment blocker for manually operated Gielinor Guide capture:
  no login/game input was automated.
- Captured and bundled a redacted real negative frame:
  `experiments/tutorial_island/datasets/recorded/superhehe_login_001.png`
  (1042x503, title bar cropped, character name under Play Now redacted;
  independently annotated `logged_in=false`, `play_now`, no dialogue panel,
  no inventory panel).
- Added independent manual labels to the TI-001 real frame
  `superhehe_001.png`: dialogue panel bbox `[2,331,508,461]`, chatbox
  modality (`chatbox_message_not_npc_modal`), and world state
  (`logged_in=true`, `logout_panel`).
- Added real chatbox OCR calibration/validation frames (byte-identical copies
  of tracked real OpenCVBot chatbox fixtures) under
  `experiments/tutorial_island/datasets/ocr/frames/` with manual line
  transcriptions in `chat_font_calibration_v1.json`. This is real chatbox
  evidence, **not** Gielinor Guide dialogue evidence.
- Gielinor Guide welcome/experience/settings frames remain missing; capture
  plan status remains `required_missing_real_guide_frames`.

## 4. Capability gaps and implemented improvements

| Gap observed | Improvement implemented | Evidence |
|---|---|---|
| World block always unknown from pixels | New reusable `experiments/quest_grounding/world.py` `WorldObserver` maps explicit login-screen states to QH-001 `world` payload (`logged_in`, `game_state`) with abstention on indeterminate states; wired into `tutorialisland.observations` and QH-002 adapter | World accuracy 1.0 (2 bundled real frames, 0 false logged-in); existing real login fixtures also covered in tests |
| Dialogue panel had detection boolean but no geometry | `DialogueObserver` now detects and reports `panel_rect`, layout-independent colour-run geometry | Presence accuracy 1.0; mean bbox IoU 0.992366 on real SuperHehe frame |
| Dialogue text recall 0 / no OCR seam | New clean-room `opencvbot/chat_ocr.py` bundled atlas (`opencvbot/assets/chat_ocr/font_atlas_v1.npz`, 65 templates, 49 observed glyph classes) + optional OCR provider slot in `DialogueObserver`; real chatbox frames measured; fixed-classic Tutorial Island serif font deliberately abstains OOD | Baseline char accuracy 0.0/abstention 1.0 -> held-out line LOO char accuracy 0.932292 (537/576, 11 unknown), cross-frame no_fail->reach 0.940653, reach->no_fail 0.849372; fixed font abstained true |
| No reproducible real-frame capture CLI | Added read-only `tutorialisland/capture.py` and `--capture-window` CLI (also `--full-client`, PID/title selection, result JSON) usable in source and frozen exe | Live capture verified with built exe into independent workspace |
| TI-001 benchmark would change if observation improved | Kept TI-001 `run_benchmark` path frozen (real capture uses `include_world=False` legacy observation) so TI-001 baseline regression stays valid; added separate `tutorialisland/ti002.py` before/after evaluation and `--run-ti002` CLI | TI-001 regression passed; TI-002 baseline/latest/report committed |

### Rejected / constrained approaches

- Applying the chatbox OCR atlas directly to the fixed-classic Tutorial Island
  dialogue serif font without validation was rejected: OOD decode produced
  low-confidence garbage and now correctly abstains; we did not claim recall
  from a calibration-fit-only measurement.
- Substituting synthetic reasoning episodes or login-screen frames for guide
  stage perception was rejected; simulation remains explicitly
  non-perception evidence and real guide metrics remain unmeasured.

## 5. Measured before/after replay (real SuperHehe 001)

- Before (TI-001 style observation, no world):
  decision `blocked_unknown`, world block `unknown`, completion `false`.
- After (TI-002): world block `known` (`logged_in=true` from pixel login/logout
  panel detection), QH-001 decision `ready`, active step
  `locate_gielinor_guide`, completion `false` (entities/dialogue still unknown,
  so no guide completion is claimed).
- Login frame: world `known` false; QH precondition not met; no completion.
- Fix-classic Tutorial Island dialogue OCR remains abstained on the real
  `superhehe_001` chat ("Moving on") frame; the remaining blocker is the
  distinct bold serif font and missing annotated guide dialogue frames.

## 6. Acceptance criteria and current status

- Quest Helper investigation documented with latest commit/jar checks:
  **met**.
- Built exe launches, isolated workspace + read-only capture/record verified:
  **met**.
- Real negative world frame and independent annotations added; real chatbox
  OCR dataset/evidence added: **met (limited to available frames)**.
- Reusable world/panel/OCR improvements implemented and measured before/after:
  **met within measured domains**.
- Real Gielinor Guide stage perception / completion measured: **not met -
  blocked** (SuperHehe logged out; no manually operated guide dialogue
  frames).
- Knowledge registry and experiment ledger updated: **met**.

## 7. Next capture procedure (when SuperHehe is manually logged in)

```powershell
# Source or built exe; read-only, no input sent to the game.
python -m tutorialisland --capture-window --title SuperHehe --full-client `
  --episode-id guide_welcome --result-output "$env:TEMP\guide_welcome.json"

# Frozen exe equivalent
dist\TutorialIsland.exe --capture-window --title SuperHehe --full-client `
  --episode-id guide_welcome --result-output "$env:TEMP\guide_welcome.json"
```

Collect the frames listed in
`experiments/tutorial_island/datasets/capture_plan/runescape_guide_capture_plan_v1.json`
(world NPC, welcome dialogue, experience question/options, settings briefing,
stage exit, ambiguous negative), annotate independently, add them to the TI
manifest, and rerun `python -m tutorialisland.ti002` for real guide-stage
metrics before progressing to later tutorial stages.
