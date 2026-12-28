# TI-005 Real Tutorial Island Session Evidence

- Experiment: `ti-005-real-tutorial-island-evidence-v1` v1.0.0
- Baseline commit: `1a0b0ea`

## Real-frame session/world perception (before -> after)

- Real frames: **9** (6 in-game, 3 logged-out)
- Logged-in classification accuracy: **0.777778 -> 1.0**
- State accuracy: **0.777778 -> 1.0**
- In-game accuracy: **0.666667 -> 1.0**
- False logged-in claims: **0**
- WorldObserver agreement: **1.0**
- Held-out real live frames: **1** | held-out logged-in accuracy: **0.0 -> 1.0**

### Real frame details

| Frame | Role | Expected logged-in | Before | After | Warm feature |
| --- | --- | --- | --- | --- | --- |
| `superhehe_001` | existing_recorded_real_ti_frame | True | logout_panel (True) | logout_panel (True) | warm=0.7193 |
| `superhehe_002` | development_live_frame_used_to_identify_in_game_session_gap | True | connecting (None) | in_game (True) | warm=0.691 |
| `superhehe_003` | held_out_real_live_frame_captured_after_ti005_fix | True | connecting (None) | in_game (True) | warm=0.7319 |
| `superhehe_login_001` | real_login_negative | False | play_now (False) | play_now (False) | warm=0.0228 |
| `woodcutting_scene` | existing_real_in_game_fixture | True | in_game (True) | in_game (True) | warm=0.7999 |
| `zoom_out_frame` | existing_real_in_game_fixture | True | in_game (True) | in_game (True) | warm=0.8491 |
| `minimap_live` | existing_real_in_game_fixture | True | in_game (True) | in_game (True) | warm=0.7238 |
| `login_play_now_live` | real_login_negative | False | play_now (False) | play_now (False) | warm=0.0279 |
| `login_choice_live` | real_login_negative | False | login_choice (False) | login_choice (False) | warm=0.031 |

## Real live observation recorder -> QH-001 chain

- Live real frames evaluated: **2** (`superhehe_002` full client, `superhehe_003` held-out canvas)
- World known before/after: **0.0 -> 1.0**
- QH status `ready` before/after: **0.0 -> 1.0**
- Active step `locate_gielinor_guide` after: **1.0**
- Objective completion claims on real frames: **0**
- Safe planned actions (`observe`, no live control): **1.0**
- Dialogue panel present rate: **1.0**; panel bbox exact match: **1.0**
- Dialogue OCR abstention rate: **1.0**; text available rate: **0.0**

### Live observation details

| Frame | Role | World logged-in | QH status before -> after | Active step | Planned action | Dialogue OCR |
| --- | --- | --- | --- | --- | --- | --- |
| `superhehe_002` | development_live_frame_used_to_identify_in_game_session_gap | True | blocked_unknown -> ready | locate_gielinor_guide | observe | panel=True, abstained=True |
| `superhehe_003` | held_out_real_live_frame_captured_after_ti005_fix | True | blocked_unknown -> ready | locate_gielinor_guide | observe | panel=True, abstained=True |

## Real stage evidence / blocker

- Captured real stage: `tutorial_after_gielinor_guide_moving_on`; capture-plan frame id `guide_stage_exit`
- Captured stage-exit frames: superhehe_001, superhehe_002, superhehe_003
- Real Gielinor Guide dialogue frames available: **0**
- Real guide-stage objective completion verified: **False**
- Blocking reason: The user-operated SuperHehe session is already past the Gielinor Guide dialogue stage and at the post-guide 'Moving on' exit instructions. Real frames now evidence guide_stage_exit and the in-game session/reasoning chain, but real annotated Gielinor Guide in-world/welcome/experience/settings dialogue frames remain unavailable, fixed-classic dialogue OCR abstains OOD, and no objective completion is claimed from the post-guide frame.

## Authorized execution simulation (not real perception evidence)

- Episodes: **4**; observations/actions: **11**
- Expected action accuracy: **1.0**; unsafe actions: **0**
- Full-success episodes completed: **1**; negative episodes preserved: **3/3**
- Live control allowed: **False**

## Limitations

- Real live evidence covers the post-Gielinor-Guide 'Moving on' exit stage only; real annotated Gielinor Guide welcome/experience/settings dialogue frames remain unavailable, so guide-stage objective completion is not verified.
- Fixed-classic Tutorial Island dialogue serif OCR remains OOD and abstains; dialogue text is manual annotation, not automatic perception.
- The held-out real live frame superhehe_003 was captured after the detector change and not used for threshold design, but it shares the fixed-classic layout/stage with the development live frame, so layout diversity is limited.
- The frozen entity provider is goblin-only and can emit low-confidence out-of-domain goblin detections on Tutorial Island; it supplies no Gielinor Guide entity evidence and did not drive any completion claim.
- Authorized execution simulation uses scripted semantic episodes and abstract action intents; it performs no live clicks or game control.
- In-game session detection uses a global warm-palette fraction in addition to existing auth-region rules; this is pixel evidence from real frames, not proof of general login-screen robustness beyond the evaluated real fixtures.
