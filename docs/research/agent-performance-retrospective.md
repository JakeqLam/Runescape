# Agent Performance and Engineering Retrospective

**Project:** OSRS Tutorial Island live completion in `C:/Users/jlam2/code/Runescape`  
**Session:** `ses_d45e3be9effel6B67WFHSk1Qfm` — “OSRS Quest Harness”  
**Prepared:** 2026-12-28 (local, UTC-06:00)  
**Primary deliverables:** this report, [`tutorial_island_retrospective_scorecard.json`](../../experiments/agent_runtime/results/tutorial_island_retrospective_scorecard.json), and [`agent-performance-retrospective-executive-summary.md`](agent-performance-retrospective-executive-summary.md).

> **Evidence labels used throughout:** **Measured** = directly recorded in git, SQLite session telemetry, or `actions.jsonl`; **Derived** = computed from measured values; **Estimated** = judgment/counterfactual, not a recorded metric; **Unknown** = not instrumented or not recoverable.

## 0. Scope and evidence base

This retrospective covers the journey from the earlier perception/quest-harness work through the moment Tutorial Island was completed in the live authorized client. The primary telemetry source is a read-only query of the OpenCode session database at `C:/Users/jlam2/.local/share/opencode/opencode.db`. Metrics were frozen at the user’s retrospective request time, **2026-12-28 21:36:12.497 -06:00**; the retrospective turn itself is excluded from the journey numbers below.

Other evidence:

| Artifact | Purpose |
|---|---|
| `experiments/live_client.py` (`dc28cc1`) | Minimal direct live client CLI: observe, click canvas, click TargetFeed target, click minimap coordinate |
| `experiments/agent_runtime/results/tutorial_island_completion_v1.json` (`a9d0c6e`) | 41/41 **authorized simulation** completion baseline |
| `experiments/agent_runtime.py` (`851dedf`) | Observe/reason/act/verify tool interface and simulation loop |
| `experiments/tutorial_sandbox.py` (`a9d0c6e`) | Authorized simulation evaluator |
| `experiments/tutorial_island/benchmark/ti005_latest.json` (`d862107`) | Real-frame/session evidence and TI-005 evaluation |
| `tutorial_island_data/live_client/actions.jsonl` | 267 logged `live_client.py` actions with before/after player positions |
| `tutorial_island_data/live_client/latest.png` / `latest_grid.png` | Final live mainland screenshot and gridded capture |
| `logs/experiments.jsonl` | Experiment ledger through TI-005; no live-completion ledger entry |
| Git history (`a9d0c6e`, `851dedf`, `d862107`, `1a0b0ea`, `125398b`, `e38c89d`, `dc28cc1`) | Engineering milestones and preserved baselines |

`tutorial_island_data/` is git-ignored. It is important live evidence but is not part of the committed baseline. The final completion assert is therefore locally preserved rather than committed in the repository.

---

## 1. Outcome and evidence

### 1.1 Starting state

- **Repository:** `feature/quest-helper` at/past commit `a9d0c6e` had a validated **authorized simulation** that completed 41/41 Tutorial Island steps, but no live Tutorial Island completion. Earlier commits built QH-001/QH-002 and TI-001 through TI-005 harnesses, benchmarks, documentation and tests.
- **Live client:** Authorized RuneLite client for `SuperHehe` (PID 40096, HWND 38538416), off-screen fixed-classic canvas 765×503 anchored at screen `(358, -992)`; window/client geometry later observed as 804×534. At the start of the live-completion work, the character was already in the post-Gielinor-Guide starting-house area; background login infrastructure had restored the client to `in_game` when needed.
- **Available automation primitives:** OpenCVBot `BackgroundMouse` posted-message input, `TargetFeed`, `webwalk.minimap_click_point`, `capture_window_frame`, session detection, and existing `LoginHandler`.

### 1.2 Ending state

- **Account:** `SuperHehe` completed **Learning the Ropes**, was awarded **1 Quest Point** and **Access to the Mainland**, and was teleported to **Lumbridge** at world **`[3221, 3218]`**, plane 0.
- **Evidence (Measured, live):**
  - Quest-complete scroll read: “Congratulations! You have completed Learning the Ropes! You are awarded: 1 Quest Point, Access to the Mainland! Total Quest Points: 1.”
  - Chat log after teleport: “Congratulations, you've completed a quest: Learning the Ropes”, “Welcome to Old School RuneScape.” and six unlocked music tracks (`Harmony`, `Autumn Voyage`, `Book of Spells`, `Dream`, `Flute Salad`, `Yesteryear`).
  - Final screenshot: `tutorial_island_data/live_client/latest.png` (captured after final dialogue click at 21:24:07 local).
  - Final account mode: **normal player**, after explicitly selecting “No, I'm not planning to do that.” to the Ironman/Hardcore prompt.
- **Repository head at completion:** `dc28cc1` (`feat(tutorial-island): add direct live client interaction tool`), with `a9d0c6e` preserved unchanged as the simulation baseline.

### 1.3 Objectives completed

| Objective | Status | Evidence |
|---|---|---|
| Complete Tutorial Island live | **Completed** (with one decisive human spell cast) | Quest scroll, chat log, `TargetFeed` final position `[3221, 3218]`, final screenshot |
| Normal account (not Ironman/Hardcore) | **Completed** | Selected “No, I'm not planning to do that.”; confirmed in chat |
| Preserve reasoning/simulation baseline | **Completed** | `a9d0c6e` unchanged; 41/41 simulated steps in `tutorial_island_completion_v1.json` |
| Direct live interaction tool | **Completed and committed** | `experiments/live_client.py` in `dc28cc1`; ruff clean |
| Independent live verification framework | **Partially satisfied** | Final screenshot/chat + feed world position, but no video or per-step independent verification and no formal live ledger entry |

Live phases completed by the agent or observed through the live client: starting-house exit, Survival Expert (net, shrimp fishing, axe/tinderbox, firemaking/cooking), Master Chef (bread and music), Quest Guide/quest journal, ladder to cave, Mining Instructor (tin, copper, furnace, anvil, bronze dagger), Combat Instructor (equipment, combat interface, melee giant rat kill, ranged giant rat kill), ladder to bank, bank booth/poll booth, Account Guide/account menu, Brother Brace/prayer, Magic Instructor/magic interface and runes, Lumbridge teleport. The final Wind Strike cast itself was performed by the human.

### 1.4 Simulated results vs real client evidence

| Dimension | Authorized simulation (`a9d0c6e`) | Real live client (`dc28cc1` + live evidence) |
|---|---|---|
| Environment | `tutorial_island_authorized_simulation` | Authorized RuneLite `SuperHehe` on OSRS Tutorial Island/Mainland |
| Completion | 41/41 steps, 41/41 accepted and verified, cumulative reward 41 | Learning the Ropes completed; 1 QP; Lumbridge `[3221, 3218]` |
| Final location | `lumbridge_mainland` (declared in simulation state) | Real world tile `[3221, 3218]` |
| Verification | Independent terminal verifier inside simulation | Screenshot/chat text + TargetFeed world position + quest scroll; human-cast final spell |
| Legitimate use | Evaluation/reasoning baseline | Empirical operational evidence |

**Do not conflate these.** The 41/41 simulation is high-quality evaluation evidence for the harness, not evidence that vision, OCR, targeting, or live interaction worked. Live completion required a separate 451-line client and hundreds of live actions.

### 1.5 Agent-driven vs human assistance

**Agent-driven (Measured by session/tool logs):**
- Engineering, benchmark and documentation work through commits `d862107`, `851dedf`, `a9d0c6e`.
- Live navigation and state checks using TargetFeed + minimap geometry.
- Most live clicks: doors/gates/bank, dialogue progression, UI tabs, equipment, mining/smithing, cooking, combat kills, bank/poll booth, prayer, magic interface.
- Final post-human-cast flow: dismissed quest scroll, spoke to Magic Instructor, declined Ironman, chose Yes to mainland, cast Home Teleport, confirmed mainland arrival.

**Human-assisted (Measured from 23 user messages and evidence timestamps):**
- Provided task framing and corrected strategy multiple times. Critical resets at **14:26:43** (“Stop expanding the Tutorial Island-specific architecture…”) and **14:37:33** (“Simplify the approach substantially…”).
- Supplied the authorized client/session environment (exact initial human-vs-saved-session authentication is **Unknown** at the granular level).
- At **21:17:54**, manually cast **Wind Strike** on a chicken after agent attempts failed, then sent a screenshot: “i did it for u”.
- Confirmed normal player selection and requested this retrospective.

### 1.6 Authorization, reproducibility and verification limitations

- **Authorization:** Interaction was confined to the authorized test client. This does not establish safety against anti-cheat or account enforcement; the project’s honest ban caveat remains.
- **Reproducibility:** The live run mutated the account onto the mainland. It cannot be replayed end-to-end on the same character; reproducing requires a fresh authorized Tutorial Island account, RuneLite with the Target Lens plugin, Windows/AWT posted-message behavior, and local capture state.
- **Verification:** The final quest-complete scroll and chat log are strong visual confirmation. However, `actions.jsonl` logs only `live_client.py` actions (267 entries), omits ad-hoc scripts and the human cast, and has no success/failure outcome column. There is no full video recording and no independent per-action transcript.
- **Environment fragility:** The client is off-screen/fixed-classic; window geometry, TargetFeed shared-file contention with another client (`AzDestroy0r`), and OCR abstention are local environment factors not captured in committed tests.
- **Evidence preservation:** Final live evidence sits in ignored `tutorial_island_data/`; `logs/experiments.jsonl` has no live-completion entry. A future cleanup could delete it unless archived deliberately.

---

## 2. Agent performance

All journey metrics below are **Measured/Derived** from OpenCode SQLite telemetry frozen before the retrospective turn, except where labeled otherwise. “Agent busy wall” = elapsed time from each user message to its following idle event (includes model streaming, tool execution, and in-turn waiting). “User idle/wait” = gaps between idle and the next user message.

### 2.1 Time accounting

| Phase | Window (local, -06:00) | Wall elapsed | Agent busy wall | User idle / waiting | Model stream latency sum | Tool execution sum |
|---|---:|---:|---:|---:|---:|---:|
| Development before live | Dec 27 18:45:42 → Dec 28 15:40:53 | 20h 55m 11s (75,310.8 s) | 2h 37m 19s (9,438.9 s) | 18h 17m 52s (65,871.9 s) | 1h 40m 33s (6,033.1 s) | 57m 41s (3,461.3 s) |
| Live completion phase | Dec 28 15:40:53 → 21:25:38 | 5h 44m 45s (20,685.2 s) | 2h 08m 04s (7,683.9 s) | 3h 36m 41s (13,001.3 s) | 1h 31m 29s (5,488.8 s) | 33m 35s (2,014.5 s) |
| **Journey to retrospective** | Dec 27 18:45:42 → Dec 28 21:36:12 | **26h 50m 30s** (96,630.0 s) | **4h 45m 23s** (17,122.7 s) | **22h 05m 07s** (79,507.2 s) | **3h 12m 02s** (11,521.9 s) | **1h 31m 16s** (5,475.8 s) |

Notes:
- The live phase includes the **3h 35m 25s** human pause from 17:36:46 to 21:12:11 and two shorter waits around the human intervention. Excluding user wait, the agent spent ~2h 08m actively working on the live phase.
- Stream latency sums `time.streamed − time.created` over token-accounted assistant messages. Tool duration sums tool `ran/created → completed` durations. These overlap/are not strictly additive; their total is ~16,997.7 s vs 17,122.7 s busy wall (about 125 s difference from overlap/overhead).
- Total elapsed wall time is dominated by user/turn idle (82.3% of journey wall). This is not 26h of continuous autonomous execution.

### 2.2 API requests and token usage

| Metric | Development | Live phase | Journey pre-retro |
|---|---:|---:|---:|
| Assistant messages | 702 (701 token-accounted) | 975 (973 token-accounted) | **1,677 (1,674 token-accounted)** |
| Finish breakdown | — | — | `tool-calls` 1,655; `stop` 17; `error/interrupted` 5 |
| Prompt tokens total | 306,532,238 | 375,081,329 | **681,613,567** |
| — uncached input | 2,404,494 | 1,597,297 | **4,001,791** |
| — cache read | 304,127,744 | 373,484,032 | **677,611,776** |
| — cache write | 0 | 0 | **0** |
| Output tokens | 462,499 | 150,618 | **613,117** |
| Reasoning tokens | 443,861 | 155,987 | **599,848** |
| Output + reasoning | 906,360 | 306,605 | **1,212,965** |
| Non-cached input + generation | 3,310,854 | 1,903,902 | **5,214,756** |
| Avg prompt / request | 437,278.5 | 385,490.0 | **407,176.6** |
| Avg output / request | 660.0 | 154.8 | **366.3** |
| Avg reasoning / request | 633.2 | 160.3 | **358.3** |
| Cache-read share of prompt | 99.22% | 99.57% | **99.41%** |
| Peak single-request prompt | 849,000 | 848,669 | **849,000** |

**Cumulative consumption vs active context window (important distinction):**
- Cumulative prompt consumption over the journey was **681.6M tokens** because every request re-sends the current context (mostly served from cache). This is not the amount held in context at one time.
- The active context window is the per-request prompt size (`uncached input + cache read + cache write`). Across the journey it peaked at **849,000 tokens**, with average ~407k before compaction periods.
- **3 automatic compactions** occurred, at **00:23:05**, **02:46:27**, and **16:08:27** local. Recorded prompt sizes immediately before/after were **847,831 → 34,997**, **849,000 → 48,202**, and **848,669 → 41,216** tokens respectively. The observed harness compaction threshold is therefore around 848k–849k; the model’s advertised window size is **Unknown** from this telemetry.
- After the 16:08 compaction, context rebuilt during the live phase; another compaction did not fire before completion.

### 2.3 Model consumption and cost

- **Measured:** provider-reported `cost` was **0.0** on every recorded assistant message. Therefore the recorded monetary cost is **$0.00**; cost per objective from provider telemetry is **$0.00**, but this likely reflects provider/account telemetry behavior rather than a verified free service.
- **Unknown:** no verified price table for `deepseek-v4.1-flash` cache reads, uncached input, output or reasoning was available in the session. A monetary estimate would be fabricated, so none is given. The measured consumption quantities are: 4.0M uncached input, 677.6M cached prompt, 613k output, 600k reasoning tokens for the full pre-retro journey; live phase alone used 1.6M uncached input, 373.5M cached prompt, 151k output, 156k reasoning.
- **Interpretation:** the extremely high cache-read share (99.4%) makes prompt cost heavily dependent on cache pricing/retention. Without cache, the 681.6M prompt tokens would dominate economics; with cache, the 5.2M non-cached/generation tokens are the materially consumed portion.

### 2.4 Objectives, successes, failures and recovery

| Measure | Value | Label / note |
|---|---:|---|
| Live Tutorial Island completion | **1/1** | Completed; final cast human-assisted |
| Simulated baseline | **41/41** steps, 41/41 accepted | Measured in `a9d0c6e` JSON |
| Logged live actions | 267 | `live_client.py` only; all `sent=true` |
| — `click_canvas` / `click_feed` | 248 / 19 | 2 right-button diagnostic clicks |
| — Actions that changed world position | 128 / 267 (47.9%) | **Not** a success rate: dialogue/UI/spell clicks should not move |
| — Repeat continue clicks at `(300,449)` | 85 | Dialogue progression |
| Tool calls pre-retro | 2,180 | Dev 1,190; live 990 |
| Failed tool calls | 71 / 2,180 (3.3%) | 11 status=error, 61 non-zero shell exits, 1 overlap |
| — Live phase failed tool calls | 18 / 990 (1.8%) | All non-zero shell exits; no `status=error` |
| Failed tool calls followed immediately by success | 61 / 71 (85.9%) | Technical immediate recovery |
| Unrecovered technical blockers | 0 | All eventually recovered or bypassed |
| Assistant responses ending `error/interrupted` | 5 | `aborted: Step interrupted`; user interruptions |
| Critical live task failure | 1 | Agent could not land Wind Strike; human cast it |

**Click-level failure rate is Unknown.** `actions.jsonl` records only `sent` and before/after player position, not whether the intended UI action changed state. Many failed clicks (stale NPC positions, overlay interception, wrong target, deselect/selection confusion) were recovered visually and are not counted in the tool failure metric.

### 2.5 Tool calls by category

| Tool | Development | Live | Total pre-retro |
|---|---:|---:|---:|
| `shell` | 871 | 556 | **1,427** |
| `read` | 67 | 416 | **483** |
| `edit` | 183 | 3 | **186** |
| `write` | 58 | 3 | **61** |
| `webfetch` | 8 | 10 | **18** |
| `grep` | 0 | 2 | **2** |
| `execute` | 1 | 0 | **1** |
| `question` | 1 | 0 | **1** |
| `skill` | 1 | 0 | **1** |
| **Total** | **1,190** | **990** | **2,180** |

**Repeated tool calls:** 44 distinct exact tool calls were repeated, creating 432 extra invocations beyond their first occurrence. The largest repeated pattern was `read` of `tutorial_island_data/live_client/latest.png` (275 reads), plus 13 `latest_grid.png` reads and 9 `fast_after.png` reads. These were largely functional (closed-loop visual inspection) but very expensive in tool turns and context; the 85 repeated `(300,449)` continue clicks were normal dialogue advancement. A smaller number of repeated observation commands were redundant because earlier in-process scripts already returned the needed state.

### 2.6 Human interventions

- **23 user messages** before the retrospective; **22 idle events**. Four user messages occurred during the live phase.
- The user manually cast the decisive spell at **21:17:54** and sent a screenshot. This is the single manual gameplay intervention that unblocked completion.
- Earlier strategic interventions at **14:26:43** and **14:37:33** corrected architecture drift and simplified the goal; these materially improved the trajectory.
- The **3h 35m 25s** pause at 17:36:46→21:12:11 was not agent execution time. After resumption, the agent resumed from saved artifacts and completed all remaining dialogue and teleport steps.

### 2.7 Performance changes across the journey

- **Development phase:** code-heavy, high-generation output per request (avg 660 output + 633 reasoning tokens; 701 token-accounted requests over 2h 37m busy). Context frequently grew to the ~849k compaction threshold; compactions at 00:23 and 02:46 reset it.
- **Live phase:** more interactive and much shorter per response (973 requests over 2h 08m busy; avg 155 output + 160 reasoning tokens, ~76% fewer generation tokens per request than development) and higher request throughput per busy hour. Average prompt per request fell to ~385k because the third compaction occurred early in the live phase.
- **Late live phase:** repeated visual inspection and coordinate troubleshooting dominated. The human interruption at 21:17:54 introduced an external state change that the agent then correctly observed and completed (completion scroll → final instructor dialogue → mainland selection → Home Teleport).
- There were no major latency degradation events beyond normal provider/tool variance; median assistant request stream time ~5.5 s, p90 ~10.9 s, max ~153 s (one long outlier), and one OpenBLAS memory-allocation failure near the end mitigated by `OPENBLAS_NUM_THREADS=1`.

---

## 3. Tool effectiveness

| Capability | Contribution to evaluation | Contribution to live completion | Verdict |
|---|---|---|---|
| **OpenCV** | Screenshot capture/encoding, crops, marker overlays, color/arrow thresholds | Essential capture and crop inspection; heuristic bright-yellow arrow detection after correction | **Essential utility, limited perception.** Simple 2D helpers worked; generic recognition did not. |
| **OCR** | TI-002 chatbox OCR LOO 0.932 char accuracy on calibrated chat-font frames; fixed-classic serif dialogue abstained | Not used on live critical path; fixed-classic Tutorial Island serif font abstained | **Insufficient for live Tutorial Island.** Honest abstention avoided false text, but did not solve perception. |
| **Multimodal screenshot interpretation** | Grounding/evaluation reasoning | **Critical.** 275 reads of `latest.png`; visual interpretation of dialogue, NPCs, inventory, spellbook, quest scroll and target state | **Essential, high-cost.** Worked but created slow observe→reason loops and coordinate ambiguity. |
| **RuneLite TargetFeed** | TI-005 live session/world evidence; real session-state fix | **Critical for world state:** player `[x,y]`, yaw, gates/doors, bank booth, giant rats, raw menu export. Incomplete for tutorial-only NPCs/objects and caged chickens; shared file required `--character SuperHehe` and polling | **Essential but incomplete.** Direct feed clicks worked for doors/gates/booth; many tutorial interactions needed screenshots/manual coordinates. |
| **Session/login infrastructure** | TI-003/TI-005 shared session and login-state validation | Enabled restoring/detecting `SuperHehe in_game` with background login; no credential handling | **Essential enabler.** Necessary but not sufficient. |
| **BackgroundMouse posted input** | Existing OpenCVBot input path | Made off-screen clicks work without OS cursor movement; `click_fast` useful for menu rows; right-click menus vanish easily | **Essential mechanism.** Required ad-hoc in-process timing to avoid stale targets. |
| **Webwalk minimap transform** | Existing utility | `minimap_click_point`/`click-minimap-to` enabled long navigation and helped clear the quest scroll via minimap click | **High value.** Key reusable navigation primitive. |
| **Reference materials (OSRS Wiki)** | NPC/world coordinates and quest context | Supplied coordinates for Quest Guide, Mining Instructor, Combat Instructor, Brother Brace and Magic Instructor; saved trial-and-error | **Helpful, sometimes critical.** Some `curl`/web requests hit 403/Cloudflare; `webfetch ?action=raw` succeeded. |
| **Quest harness** | Independent state predicates, fail-closed evaluation, Cook’s Assistant/harness benchmarks | No live action execution | **Evaluation-only.** Strong for correctness discipline; not a live capability. |
| **Agent runtime** | Observe/reason/act/verify loop and simulation results | Not wired into final live execution; live work used bespoke `live_client.py` + ad-hoc scripts | **Conceptually helpful, not on live critical path.** |
| **Tutorial Island application** | Standalone lab, curriculum, capture CLI, benchmarks | `tutorialisland.capture.capture_window_frame` reused; most app/GUI/curriculum work unused in live completion | **Mixed.** Capture primitive essential; broad app mostly evaluation scaffolding. |
| **Simulation environment** | 41/41 deterministic baseline; checks final-state reasoning | None | **Evaluation-only; not live evidence.** Valuable as regression baseline, not as proof of live ability. |
| **Knowledge registry / experiment framework** | Traceability, hashes, auditability, test enforcement | Not used during live actions | **Governance value; not execution capability.** |
| **Human-in-the-loop** | Final confirmation | **Decisive** manual Wind Strike cast; strategic corrections prevented further architecture drift | **Essential at the margin.** |

**Evaluation vs completion distinction:** QH/TI benchmarks and the simulation environment contributed mainly to *evaluation and confidence*, not direct completion. Direct completion was driven by `capture_window_frame` + `BackgroundMouse` + TargetFeed world/minimap state + multimodal screenshot reading + ad-hoc scripts.

---

## 4. Reasoning and decision quality

### 4.1 Correct environmental interpretation

- **World-state navigation:** Used TargetFeed player coordinates/yaw plus minimap geometry to move from the starting house to Survival Expert, Quest Guide, cave ladder, Mining Instructor, Combat Instructor, bank, chapel and Magic Instructor. Correctly identified the ladder up to the bank via the minimap icon and clicked `[258,142]` to transition from `[3111,9530]` underground to `[3111,3125]` overworld.
- **Quest scroll dismissal:** After clicks on the scroll and `Esc` failed, a click-minimap-to moved the player and cleared the scroll, restoring the game viewport. Correct recovery.
- **Safe menu scanning:** Holding right mouse down and reading raw `menu` export revealed “Talk-to Brother Brace” and “Talk-to Magic Instructor” click regions despite moving/ambiguous visuals; ESC cleared menus cleanly. This was one of the strongest adaptive techniques developed.
- **Tool color correction:** Initial broad HSV yellow detection picked up gold scene objects/soft highlights. Tightening to bright HUD yellow (`r>235,g>220,b<140`) isolated the 21×13 arrow and produced reliable clicks on moving NPCs.
- **Quest/account interpretation:** Correctly read the completion scroll, chose normal player (“No…”) at the Ironman prompt, and output Home Teleport to reach Lumbridge.

### 4.2 Incorrect assumptions and failed approaches

- **Stale coordinates:** Frequently clicked where an NPC or object appeared in an earlier screenshot, even though `observe()` before each `click_canvas` had already refreshed the scene and/or the player had moved/camera rotated. This caused repeated ground clicks and wrong-tile walks.
- **Control-guide occlusion:** Chicken clicks at `(183,87)`/`(250,202)` were swallowed by the top-left tutorial control guide overlay or hit the wrong side of the pen. The agent only later connected the misses to overlay/line-of-sight rather than a spell-state problem.
- **Spell selection/casting confusion:** Repeatedly clicked Wind Strike and a chicken, sometimes selecting but clicking through wall/overlay or deselecting by movement; the cast never landed. The final human cast proved the game/client interaction worked and isolated the failure to agent execution/aiming.
- **Quest scroll dismissal:** Assumed clicking the scroll or pressing Esc would close it; neither did. Minimap click solved it.
- **Fixed-image assumptions:** Assumed TargetFeed `hit`/`screen_hit` coordinates for caged chickens were usable click points; observed misses showed they were not aligned with the visible chicken sprites/pen interaction, requiring visual sprite targeting.
- **Overconfidence in simulation:** The 41/41 authorized simulation did not transfer automatically to live visual/UI targeting; real live support needed separate tools and hundreds of actions.

### 4.3 Ambiguous observations

- Maroon/blue character sprites with similar humanoid shapes, moving players/NPCs, camera yaw rotations, and top-left overlay occlusion made “which sprite is my player/target” ambiguous from single frames. Right-click menu target names and `player.hit` repaired the ambiguity after repeated mistakes.
- The shared TargetFeed file is written by multiple clients; stale/interleaved snapshots required player filtering. The live wrapper needed `--character SuperHehe`.
- The quest-complete scroll vs chatbox continuation was ambiguous: one click advanced the chat text while the scroll remained visible; only later inspection and a minimap move cleared it.

### 4.4 Failed attempts and recovery

- Instrumented tool calls: 71/2,180 failed; 61/71 were followed by a successful call (85.9%). All five interrupted/error assistant turns were eventually continued or superseded; no permanent technical blocker remained.
- The agent recovered from wrong coordinates by re-observing, cutting screenshots into crops, using right-click menu scanning, switching to minimap navigation, and finally yielding the final cast to the human.
- The OpenBLAS memory-allocation import failure near the end was mitigated with `OPENBLAS_NUM_THREADS=1`; subsequent captures and scripts worked.
- However, recovery was often slow and repetitive (many re-observations and repeated screenshot reads), and the final critical recovery required human intervention.

### 4.5 Independent problem solving and reference use

- Independent engineering work was substantial: the agent designed `live_client.py`, exposed click/minimap/feed commands, built the arrow detector and menu scanner, and reasoned map coordinates from wiki references plus live world positions. That is genuine adaptive problem solving, not merely following a script.
- Reference material supplied static world knowledge (NPC coordinates), while live observation supplied dynamic confirmation (doors, gates, actual access paths). Neither alone was sufficient.
- Verdict: **genuine adaptive reasoning was demonstrated, but not autonomous reliability.** The agent’s strength was persistence and creative tool construction; its weakness was meta-control (repeating failed coordinate patterns, overbuilding before testing the real environment) and final fine-motor/accurate-cast execution.

---

## 5. Engineering retrospective

### 5.1 Timeline and architectural progression

| Milestone | Commit / time | Outcome |
|---|---|---|
| QH-001/002 harness and grounding | `f5e569b` / earlier TI work | Declarative fail-closed quest predicates, real screenshot grounding, benchmarks and docs |
| TI-001 standalone lab | `a2f55c2` / earlier | Standalone Tutorial Island app, curriculum, 41-step reasoning simulation, real capture gaps documented |
| TI-002 real-frame perception | `e38c89d` | World observer, dialogue panel geometry, chatbox OCR calibration, capture CLI |
| TI-003 shared session | `125398b` | `opencvbot/session.py`, user-initiated login, redaction, panel fix |
| TI-004 continuous curriculum | `1a0b0ea` | Chatbox modality separation, execution simulation, panel consolidation |
| TI-005 real evidence | `d862107` | Real SuperHehe frames, in-game warm-palette session fix, live evidence |
| Agent runtime | `851dedf` | Generic observe/reason/act/verify loop and simulation cycle |
| Simulation baseline | `a9d0c6e` | 41/41 simulated completion; preserved baseline |
| Live completion tool | `dc28cc1` | 451-line `live_client.py`; direct live interactions; final completion after human cast |

### 5.2 Decisions that accelerated progress

- Reusing existing `capture_window_frame`, `BackgroundMouse`, TargetFeed, session/login and webwalk minimap geometry made a working live loop possible in a small tool rather than a new framework.
- Preserving `a9d0c6e` as an explicit simulation baseline kept the difference between simulated and real evidence honest.
- Committing benchmarks/results with hashes and tests provided an audit trail and allowed resumption after long interruptions.
- Direct ad-hoc optimization when a repeated pattern failed — fresh-frame arrow click, held-right-button menu export, strict color thresholds, minimap navigation — produced local breakthroughs.

### 5.3 Decisions that delayed progress

- **Architecture before vertical slice:** Hours and commits were spent on `tutorialisland` curriculum/GUI/benchmark layers and evaluation semantics while no minimal live click-observe loop existed. The eventual live tool was only 451 lines.
- **Repeated blocker framing:** TI-001 through TI-004 repeatedly reported real guide frames as blocked on user-operated login, yet once direct interaction was attempted the client was immediately usable for navigation/dialogue/actions. The evidence boundary was honest, but the agent under-explored the live client as a controllable environment until explicitly redirected.
- **Simulation investment:** `tutorial_sandbox.py` + 2,029-line completion JSON + tests demonstrated reasoning coherence but did not directly advance live perception/execution. Valuable evaluation artifact, expensive for the completion objective.
- **Missing action semantics:** No reusable high-level primitives existed for context-menu scanning, hover verification, overlay occlusion, menu-row selection, held right-click polling, or fresh-frame-to-click. Each was invented ad hoc during the live session.
- **Unredacted repeated image reads:** Reading the full 765×503 screenshot 275 times via `read` created a slow visual loop and likely a large fraction of prompt/cache token consumption. Cropping or state deltas were only used intermittently.
- **Insufficient click telemetry:** `actions.jsonl` records sent/positions but no outcome/success label; direct ad-hoc scripts (including critical arrow clicks and raw mouse posts) often bypassed it. This weakened after-the-fact analysis and makes click-level recovery rates unknown.

### 5.4 Premature optimization, unnecessary complexity, excessive restrictions

- **Premature optimization:** Building executable packaging/GUI/curriculum engines/benchmark suites before validating the minimum live path.
- **Unnecessary complexity:** Multiple overlapping layers (`quest_harness`, `quest_grounding`, `tutorial_island` package, `agent_runtime`, `tutorial_sandbox`, experiment knowledge registry). Some serve evaluation/governance, but their combined surface area is far larger than the live completion path required.
- **Excessive restrictions (self-imposed or architectural):** Separation of reasoning simulation from live control left the agent without an obvious sanctioned “observe→click→verify” path; the agent treated manual login/capture as a blocker longer than necessary. Project rules against modifying frozen baselines and adding dependencies were reasonable, but a small live-adapter exception/abstraction was missing.
- **Genuine perception limitations:** Fixed-classic serif OCR abstention, no general entity/object detector, off-screen no-OS-cursor menu behavior, fixed-classic coordinate mapping and moving sprite positions are real constraints, not merely process mistakes.

### 5.5 Root causes of repeated blocked states

1. **Static coordinates vs dynamic camera/entity state** — repeated stale click assumptions; player movement changes the screen location of every target.
2. **Occlusion/UI priority** — tutorial control-guide top-left overlay absorbed or misdirected clicks on targets in that region; scroll overlay persisted over the viewport.
3. **Incomplete semantic feed** — TargetFeed omits generic tutorial NPCs/objects and does not provide reliable click targets for every caged entity; the shared JSON file also interleaves another client.
4. **Missing interaction primitives** — no queryable menu/hover action API; needed held-right-button polling and menu-row geometry.
5. **Overreliance on one long reflection loop** — each click required an external tool round-trip; direct in-process tight loops were only introduced after failures.
6. **Goal drift** — architecture/evaluation work displaced the user’s actual goal until explicit steering.

### 5.6 Turning points that materially improved progress

- **14:26 / 14:37 user corrections:** stopped expanding TI-specific architecture; reframed around the original objective and simplification.
- **15:40 live-interaction directive:** shifted from pure evaluation harness to direct client interaction; preserved `a9d0c6e` baseline.
- **TargetFeed character filtering + minimap navigation:** made live world state and movement reliable.
- **Strict HUD-arrow detector / right-click menu scanner:** solved moving/obscured NPC targeting.
- **Human Wind Strike cast at 21:17:54:** converted a repeated spell-execution failure into completion; agent then finished all remaining flow correctly.

### 5.7 Counterfactual effort estimates (Estimated, not measured)

- If live completion were the sole goal, building the small live client and a fresh-frame action loop first could plausibly have saved **50–70% of pre-live development busy time** (~1.5–2.5 of the 2h 37m active development hours) and a large share of the 701 development requests. The evaluation/benchmark work was valuable for other goals, but was not necessary for the live completion objective.
- A reusable hover/right-click menu scanner + overlay-aware click verification earlier could plausibly have saved **15–30% of live active time** and many failed attempts. Label: **Estimated**; not measurable from this run.
- Exact counterfactual token/dollar savings are **Unknown** because provider-reported costs are zero and prompt-cache behavior complicates attribution.

---

## 6. Generalizable lessons

### 6.1 Domain-specific OSRS/RuneLite lessons

- Fixed-classic `765×503` UI coordinates and canvas origin mapping are environment-specific; Stretched/scaled layouts will break fixed coordinates.
- Off-screen `BackgroundMouse` posted messages work for canvas clicks and typed UI, but real OS cursor stays elsewhere: right-click context menus vanish/behave specially; holding right-down while polling export is the workable scan pattern.
- Target Lens exports useful world/yaw/gate/bank/rat data, but is not a complete tutorial-object/NPC API; always filter by character name and verify visually.
- Tutorial control-guide box intercepts clicks in the top-left of the gameplay canvas; bright yellow tutorial arrows have a distinctive HUD color versus world gold highlights.
- Quest-complete scrolls can persist over the gameplay viewport; a minimap click can move the player and clear the overlay when clicking the scroll/ESC fails.
- Fixed-classic serif dialogue OCR is out-of-domain for the existing chatbox OCR and honestly abstains; multimodal visual reading is currently necessary.

### 6.2 General reusable agent lessons

1. **Build the thinnest working closed loop first.** Prove capture → action → independent state verification in the real environment before building curricula, abstractions, GUIs, or simulation suites.
2. **Capture immediately before acting, in one process.** A separate observe round-trip introduces stale coordinates for moving targets. Use in-process fresh-frame→act→verify loops.
3. **Expose semantic primitives, not just pixels.** Prefer structured state (player position, yaw, menu rows, hover text, accessible object data) plus deterministic precision helpers; use multimodal reasoning for the ambiguous remainder.
4. **Treat telemetry as a first-class deliverable.** Log every action with intended target, before/after state, outcome classification, latency, and whether human/ad-hoc code intervened. Missing outcome labeling made click recovery unknown here.
5. **Separate evaluation from execution.** Simulation/benchmark passes are valuable but must never be reported as real-world completion; keep independent real acceptance tests central.
6. **Instrument context economics.** Repeated image reads and huge cached prompts dominate token/call counts. Crop, diff, and cache observations; report cumulative vs per-request context explicitly.
7. **Escalate after bounded retries.** Repeated stale-coordinate failures should trigger a state/targeting redesign within a few attempts, not dozens. Human intervention at the final cast was effective but late.
8. **Guard against architecture drift.** Timebox spikes and compare every proposed module to a vertical-slice milestone. Have the agent challenge scope and present a minimal path first.

### 6.3 Smallest reusable architecture supported by evidence

The minimum architecture that would have covered this task:

1. **Environment adapter:** client binding (PID/hwnd), canvas/screen coordinate transform, screen capture, UI/overlay awareness, session/layout state.
2. **State adapter:** player/world/yaw + feed objects/NPCs + normalized screenshot snapshot; freshness and character filtering.
3. **Action adapter:** click canvas/feed/minimap, click-feed hit verified, context-menu scan/select, keyboard/hover, with immediate fresh-state action loop and structured outcome logging.
4. **Verifier / loop:** explicit goal state from observable evidence, retry budget, change detection, and escalation when repeated actions produce no verified state change.
5. **Artifact journal:** screenshots/crops, action log, version/commit ID, and final-state verification snapshot.
6. **Separate evaluation harness (optional):** benchmarks, simulation, knowledge registry and documentation — kept out of the live execution critical path.

Items like standalone GUI, full curriculum engine, broad executable packaging, and multi-benchmark taxonomy were not required for live completion and should be opt-in evaluation work.

---

## 7. Scalability and economics

### 7.1 Model suitability

- **Strengths:** strong visual screenshot interpretation, code generation, long-context persistence, ability to invent and iterate local tools/scripts, eventual completion after interruption.
- **Weaknesses:** 1,677 assistant messages and 2,180 tool calls for one tutorial; repeated stale-coordinate loops; over-architecture before minimal vertical slice; lost time on nonessential scaffolding; required a human cast at the final execution step.
- **Verdict:** suitable for supervised exploratory automation and engineering; not yet reliable for unattended real-time control of fragile GUI/gameplay tasks. Model reasoning was valuable, but execution loop design and verification were the bottleneck.

### 7.2 Context-window management

- Auto-compaction worked three times at ~848k–849k prompt tokens, reducing to 35k–48k and allowing continuation; however, compaction at very high prompt sizes incurs large repeated cache reads and latency.
- Prompt caching was extremely effective in accounting terms (99.4% cache-read share), but this also masks context bloat: every request still transports/processes huge cached prefixes and consumes token budget.
- Peak active context: **849,000 prompt tokens** (single request); median across all requests ≈ 359,681 tokens; averages ~407k pre-retro. This is excessive for routine closed-loop UI control. Target for similar tasks: keep active prompt well under 100k by returning compact state/crops and summaries instead of full screenshots and repeated instructions.

### 7.3 Token and cost efficiency

- **Live phase cost profile:** 973 requests, 375.1M prompt tokens (373.5M cached), 1.6M uncached input, 150.6k output, 156.0k reasoning tokens for one live completion objective. That is roughly 1.1M prompt tokens per logged live action/request? (Derived: 375M / 973 = 385k prompt per request; 973 requests for ~267 logged actions plus ad-hoc scripts.)
- **Development phase:** 701 requests, 306.5M prompt tokens, 2.4M uncached input, 462k output, 444k reasoning.
- **Monetary cost:** provider-reported zero on all messages; no reliable price-card estimate. The only defensible statement is **recorded cost $0.00**; if billed at standard rates, the 4.0M uncached input + 1.21M output/reasoning + 677.6M cache reads would need a verified rate card and is **Unknown** here.
- **Cost per completed objective:** live completion was ultimately 1 objective with human assistance; recorded incremental development cost was significant. There is no basis to quote a dollar figure; token cost per live objective is measurable as above and dominated by cached context and repeated visual reads.

### 7.4 Human supervision requirements

- High during ambiguous setup and goal correction: user had to interrupt architecture drift twice and manually cast the spell.
- Even with a 4h+ autonomous-looking session, 82% of wall time was user idle/waiting, not agent execution. The agent cannot be assumed to self-sustain overnight without clear state re-orientation and resumption.
- Recommended supervision: proactive checkpoint every bounded retry budget or milestone, not only when the agent declares completion.

### 7.5 Reliability over extended sessions

- The session spanned 26h 50m wall / 4h 45m active, across three context windows; it successfully resumed after a 3h 35m human pause.
- Reliability issues were mostly local and recoverable: 3.3% tool-call failures, 5 interrupted turns, repeated coordinate retries; no irreversible environment corruption.
- However, completion required a human to fix the last spell cast, so end-to-end unattended reliability for this task was **not achieved**.

### 7.6 Reproducibility with a fresh agent context

- **Moderate for code/evaluation artifacts:** git commits, tests, benchmarks, docs and `live_client.py` are reproducible from a fresh checkout with local RuneLite/TargetFeed setup. `a9d0c6e` simulation is deterministic/re-runnable.
- **Low for exact live trajectory:** the account has left Tutorial Island; PID/window geometry, active concurrent client, cached session, screenshot font/UI state and human intervention are not encoded in the repo. Replaying requires a fresh authorized account and client; live screenshots/coordinates would need recapture.
- **Recommended for reproducibility:** preserve final live evidence in a committed or explicitly archived evidence folder, record window/canvas geometry and exact client/plugin versions, and add a lightweight live-action outcome log (without credentials).

### 7.7 Scaling to larger authorized tasks

- One small tutorial consumed 2h of live active time, 973 requests and 375M prompt tokens, largely because every action was a separate round-trip with large screenshot context. Larger quests would be prohibitively slow/costly without:
  - compact structured state and event/delta extraction,
  - deterministic UI/object detection and reusable inventory/dialogue contracts,
  - action batching/tight loops for routine inputs with periodic verification,
  - clear failure budgets and escalation,
  - strict separation between cheap evaluation checks and expensive model reasoning.
- Human supervision and authorization boundaries are the limiting factors for any live online game; technical completion speed is not the only constraint.
- Best-fit future scope: supervised, bounded, authorized workflows where a human remains available for ambiguous/decisive steps and where all state changes are independently verified before being counted.
