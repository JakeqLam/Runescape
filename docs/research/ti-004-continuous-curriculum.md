# TI-004 - Continuous Curriculum Learning

**Date:** 2026-12-28  
**Baseline:** TI-003 commit `125398b`  
**Branch:** `feature/quest-helper`

## 1. Real observation status

- Read-only check of running clients showed `RuneLite - SuperHehe` (PID
  40096) still logged out; it was earlier at the `Play Now` login screen
  (`play_now`, `logged_in=false`), and by the final frozen-exe check its window
  was off-screen (rect y=-1034) with shared session detection reporting
  `disconnected`, `logged_in=false`. `RuneLite - AzDestroy0r` is logged in in a
  separate normal gameplay window, and there is no logged-in Tutorial Island
  client.
- No live login/gameplay input was sent; no new real Gielinor Guide frames were
  captured (`new_real_guide_frames=0`). The capture plan remains
  `required_missing_real_guide_frames`. This is an honest human-interaction
  blocker: the operator must authenticate/play SuperHehe through the Tutorial
  Island Gielinor Guide stage before real guide-stage perception can be
  measured.
- Existing real TI dataset remains available: `superhehe_001` (post-guide
  Moving-on chatbox frame), redacted `superhehe_login_001` login negative, and
  the real OpenCVBot chatbox OCR calibration/validation frames.

## 2. Perception/reasoning failure found and fixed

### Normal chatbox messages could masquerade as active NPC dialogue

`DialogueObserver` previously left `is_dialogue_modal=None` for every panel.
When optional chatbox OCR recognized normal player/system chat, the semantic
payload treated `active` as true (`is_dialogue_modal is None -> bool(lines)`),
so real normal chat line `"Welcome to Old School RuneScape."` matched the
`guide_welcome` topic (terms `welcome` + `runescape`) and could falsely advance
the Gielinor Guide step without any NPC dialogue modal.

Fix:

- Added explicit normal-chatbox chrome detection (`chat tab bar` below full
  frames and scrollbar strip beside the panel) so normal chatbox observations
  are marked `is_dialogue_modal=False`; unknown layouts remain `None`
  (fail-closed, no positive modal claim without evidence).
- Normal chatbox OCR lines remain recorded for inspection but produce
  `active=False` semantic dialogue and therefore cannot satisfy NPC guide
  dialogue topics.
- Consolidated duplicate panel geometry code into shared
  `opencvbot.chat.detect_chat_panel_rect`; QH-002 `DialogueObserver`,
  `opencvbot.chat_ocr`/atlas builder now all delegate to the same detector.

Measured on real frames:

- Non-modal chatbox specificity **1.0 (3/3 bundled real frames)**;
  positive NPC-modal recall remains unmeasured because no annotated real
  positive modal frame is available (honest limitation).
- On real `chat_no_fail` frame with real ChatOcr: spurious `guide_welcome`
  topic **before TI-004 = true**, **after = false**; semantic dialogue
  `active=False`; false topic eliminated **true**.
- Shared panel detector agreement **1.0 (3/3)** across DialogueObserver,
  shared `detect_chat_panel_rect` and ChatOcr.

## 3. Authorized autonomous execution simulation

Added `tutorialisland/execution.py`:

- `ActionIntent` is an abstract, offline action plan only
  (`live_control_allowed=False` always); it never sends live game input.
- `plan_next_action(result)` uses verified QH-001 state/active step:
  - world/login unknown or logged out -> `observe`;
  - guide location -> `interact_npc` only when a verified Gielinor Guide
    entity is present, else observe;
  - talk step -> interact only when dialogue is inactive and known; unknown/
    active/abstained dialogue -> observe;
  - experience/settings steps -> choose a verified observed option containing
    the configured new-player preference (`brand new`) or continue verified
    active dialogue only when no options; otherwise observe/fail closed;
  - awaiting final completion -> observe/wait, never a target click;
  - completion true -> stop; action acknowledgement alone never completes.
- Evaluated on the existing authorized simulation episodes (11 observations,
  4 episodes; not real perception evidence):
  - expected action accuracy **1.0 (11/11)**;
  - unsafe actions **0**;
  - full-success episode completed by independent completion predicate **1/1**;
  - negative/abstained/ack-only/reference-mismatch episodes preserved
    fail-closed **3/3**;
  - live control allowed **false**.

## 4. Remaining capability gaps / blockers

- Real Gielinor Guide dialogue frames (welcome/experience/settings/options/
  exit/negative) still require manually operated SuperHehe gameplay; capture
  CLI/GUI and capture plan are ready.
- No real positive NPC dialogue-modal frame exists yet, so modal recall cannot
  be claimed; only non-modal specificity was measured.
- Fixed-classic Tutorial Island serif dialogue OCR still abstains OOD; chatbox
  OCR does not cover that font.
- Action execution is proven only in authorized scripted simulation, not live
  client control; live game input remains user-initiated/user-operated.
- Next human step: log in SuperHehe manually, play to the Gielinor Guide
  dialogues, and capture frames via `TutorialIsland.exe --capture-window` or
  the GUI before extending the dataset/benchmark.
