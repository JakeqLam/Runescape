# Executive Summary — Agent Performance and Engineering Retrospective

**Scope:** Tutorial Island development and live completion in `C:/Users/jlam2/code/Runescape`  
**Session:** `ses_d45e3be9effel6B67WFHSk1Qfm` (model `deepseek-v4.1-flash`, provider `opencode-go`, agent `build`)  
**Detailed report:** [`agent-performance-retrospective.md`](agent-performance-retrospective.md)  
**Scorecard:** [`tutorial_island_retrospective_scorecard.json`](../../experiments/agent_runtime/results/tutorial_island_retrospective_scorecard.json)

## Bottom line

The project achieved its live outcome: **SuperHehe completed Learning the Ropes**, earned **1 Quest Point**, was confirmed as a **normal player**, and teleported to **Lumbridge `[3221, 3218]`**. The preserved simulation baseline (`a9d0c6e`) also remains valid at **41/41 steps**, but it is evaluation-only and did not substitute for live execution.

Completion was **not fully autonomous**. The agent handled nearly all navigation, dialogue, skilling, combat, banking and final Home Teleport flow, but the decisive **Wind Strike cast on a chicken was performed manually by the user** at 21:17:54. Earlier, the user also had to stop architecture drift and simplify the goal.

## Measured performance (through final answer, excluding this retrospective turn)

- **Elapsed wall clock:** 26h 50m 30s (96,630 s) from first task message to final completion reply.
- **Agent busy time:** 4h 45m 23s (17,123 s) — 17.7% of elapsed.
- **User idle/waiting:** 22h 05m 07s (79,507 s) — 82.3% of elapsed.
- **Live-completion phase:** 5h 44m 45s wall; **2h 08m 04s active**; 3h 36m 41s waiting, including a 3h 35m 25s human pause.
- **API requests / assistant messages:** 1,677 assistant messages; 1,674 token-accounted requests; 5 `error/interrupted` finishes.
- **Tokens pre-retrospective:** 681,613,567 prompt tokens (4,001,791 uncached input; 677,611,776 cache reads; 99.41% cache share), 613,117 output tokens, 599,848 reasoning tokens.
- **Live phase tokens:** 973 requests; 375.1M prompt tokens (373.5M cached), 1.60M uncached input, 150.6k output, 156.0k reasoning.
- **Context:** 3 auto-compactions at 00:23:05, 02:46:27 and 16:08:27, all triggered around **847,831–849,000** prompt tokens and resetting to ~35k–48k. Peak single-request context: **849,000 tokens**; cumulative 681.6M is consumption over many requests, not one context.
- **Provider-reported cost:** **$0.00** on all messages. No verified rate card was available, so monetary cost per objective is **Unknown** (do not fabricate an estimate).
- **Tool calls:** 2,180 (dev 1,190; live 990): shell 1,427; read 483; edit 186; write 61; webfetch 18; grep 2; execute/question/skill 1 each.
- **Tool failures:** 71/2,180 (3.3%); 61/71 immediately followed by success (85.9%); no permanent tool blocker. Live phase: 18 failed shell calls / 990 (1.8%).
- **Logged live interactions:** 267 `live_client.py` actions (248 click-canvas, 19 click-feed); 128 changed world position; 85 repeat dialogue `Continue` clicks. These logs omit ad-hoc scripts and the human cast, and cannot yield an exact click-success rate.
- **Human interventions:** 23 user messages before retrospective (4 during live phase); 1 required manual spell cast; 2 critical strategic resets (14:26 and 14:37).

## What helped and what hurt

**Essential or high-value:** existing capture/session/BackgroundMouse infrastructure, TargetFeed world/yaw/gates/doors/booth data, webwalk minimap projection, multimodal screenshot interpretation, OSRS Wiki coordinates, and a small 451-line direct live client. The right-click hold + raw menu scan, strict HUD-arrow color detector, and minimap-click recovery were the key adaptive techniques.

**Insufficient or evaluation-only:** fixed-classic serif OCR abstained; TargetFeed omitted generic tutorial NPCs/objects; the quest harness, simulation environment, agent runtime, knowledge registry and most TI app/curriculum layers did not directly complete the live task. Simulation 41/41 never proved live perception or control.

**Main causes of delay:** building broad architecture/benchmarks before a minimal live vertical slice; treating live login/capture as a blocker longer than necessary; stale screenshot coordinates against moving NPCs/camera; top-left control-guide overlay and quest-scroll occlusion; lack of outcome-labeled action telemetry; and repeated full-screenshot reads (275 reads of `latest.png`) driving context/token overhead.

**Verdict on reasoning:** genuine closed-loop adaptation and tool construction were demonstrated, plus persistence across a 26h elapsed/4h45m active session. Reliability and meta-control were weaker: repeated coordinate guessing, architecture drift, and final execution failure required human correction.

## Counterfactual and scalability lessons (estimates clearly labeled)

- **Estimated counterfactual:** for live completion alone, building the minimal live client and fresh-frame action loop first could have saved **50–70% of pre-live development busy time** (~1.5–2.5 of 2h 37m active development hours); an earlier menu/hover scanner could have saved **15–30% of live active time**. These are judgments, not measured savings.
- **Scalability:** 973 live requests and 375M prompt tokens for one tutorial are too expensive for larger tasks without compact state delivery, screenshot cropping/diffing, tighter in-process loops, reusable UI/menu primitives, automated verifiers, and bounded retry/escalation policies.
- **Smallest reusable architecture:** environment adapter (client/capture/coords) + state adapter (world/feed/UI + fresh screenshot) + action adapter (canvas/feed/minimap/menu/hover with outcome logging) + closed-loop verifier + artifact journal. Keep simulation/evaluation harness separate and opt-in.
- **Reproducibility:** code artifacts are reproducible from commits/tests; exact live completion is not replayable on the same account and currently depends on git-ignored local evidence in `tutorial_island_data/`.

## Final caveat

This retrospective measures engineering and session performance, not safety or compliance with game terms. Automating OSRS/RuneLite still carries unmitigable account risk; no tooling makes botting safe.
