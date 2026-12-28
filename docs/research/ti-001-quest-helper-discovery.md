# TI-001 Phase 0 — Quest Helper and RuneLite Integration Discovery

**Date:** 2026-12-28  
**Scope:** Read-only static discovery of existing local RuneLite integration, upstream Quest Helper and the referenced tsps quest-helper-bridge; no production/timeline/game changes.  
**Evidence labels:** ARTIFACT = observed local files/API readback or source; REPORTED = upstream documentation; PROPOSED = recommendation; all upstream claims below are static, not executed.

## Existing RuneLite integration audit

- Local target-lens plugin is read-only and exports JSON at ~20 Hz to `%USERPROFILE%\.runelite\target-lens.json`; Python reader is `opencvbot/plugin_feed.py` (`parse_snapshot`).
- Plugin supports RuneLite API 1.13.10 runtime jar (`runelite-api-1.13.10-runtime.jar` in `%USERPROFILE%\.runelite\repository2`); plugin build compiles Java 11 against all local repository jars (`runelite_plugin/build.ps1`).
- Exported observation surface: canvas geometry/camera (`w/h/screen_x/screen_y/viewport/camera_yaw/camera_pitch/tick`), player name/world/plane/hp/targeting/animation/hull/hit, nearby NPCs/objects/ground items with ids/names/categories/actions/world/canvas/despawn/owner/reachability, open right-click menu entries, and collision flood-fill reachable tile grid. It does **not** export inventory containers, dialogue/widget text, chat events, quest varps or generic widget trees.
- Local live readback on 2026-12-28: `RuneLite - SuperHehe` (PID 40096) and `RuneLite - AzDestroy0r` (PID 20888) were visible; target-lens feed reported `LOGGED_IN`, SuperHehe player at Tutorial Island world tile `(?,?)` with `canvas w=765 h=503`, no NPCs exported at sample time. `Runelite - SuperHehe` screenshot shows Tutorial Island `Moving on` dialogue and the Quest Helper plugin sidebar, confirming the optional Quest Helper plugin is installed locally as a Plugin Hub jar (`~/.runelite/plugins/quest-helper_*.jar`). File-level plugin API/console visibility was not assumed.
- The archived POC RuneLite bridge (`POC/backend/app/runelite_bridge.py` + POC bridge plugin) exposes a richer snapshot (game_state, canvas, camera, player, npcs, players, ground_items, skills, inventory, equipment, menu, event ring) but is archived and not the active app; it is useful as a contract example only.
- External Resolve/Fusion/RuneLite external scripting is not assumed; the active app treats RuneLite as an optional read-only pixel window + optional target-lens feed, never mandatory.

## Upstream Quest Helper review

- Repository `https://github.com/Zoinkwiz/quest-helper`, shallow clone inspected at commit `b7cd9948b4c8ecadaa6856e5b9df5c089f75bc33` (version `4.19.0`, 2026-12-13).
- License: **BSD-2-Clause**, Copyright (c) 2020, Zoinkwiz (`LICENSE`). No upstream source/assets copied into this repository; only architectural facts/roadmap informed clean-room contracts. If any code/assets are ever reused, BSD-2-Clause notice/redistribution conditions apply.
- Build/dependency architecture: Gradle Java project, RuneLite `net.runelite:client` compileOnly (`latest.release`), Lombok, JetBrains annotations; test JUnit/Mockito; Java 11 release. Plugin classes rely on RuneLite client/event/widget APIs and are tightly coupled to `gameval`/client types, not an external headless API.
- Quest definitions: `QuestHelperQuest` enum maps quests to helper classes, RuneLite `Quest`/varbit data, quest details metadata (type/difficulty). Requirements include item/quantity/container, skill, quest, varp/varbit, zone/rectangle, NPC/object conditions, widget/chat conditions, and composite logic. Steps use conditional applicability + `Requirement` checks and a mutable helper/quest manager lifecycle.
- **Tutorial Island coverage:** `QuestHelperQuest.java` and helpers contain Cook's Assistant (`CooksAssistant`, `COOKS_ASSISTANT`) but **no Tutorial Island helper class or enum entry**. Static grep of upstream main/test tree for Tutorial Island returned no matches. Therefore upstream Quest Helper v4.19.0 does not provide a Tutorial Island reference route.
- The installed local Quest Helper Plugin Hub jar was not decompiled or invoked; no supported external API was discovered. Plugin UI/sidebar is visible in the real SuperHehe frame, but we do not treat UI presence as an API.

## tsps quest-helper-bridge architectural reference

- Reviewed `https://github.com/RSPSApp/tsps/tree/main/tools/quest-helper-bridge` (cloned read-only to temp).
- Bridge pins upstream Quest Helper at commit `06da90f982518a093f2fe1c9cfac5547fa7053d3`, compiles it headless against RuneLite `1.13.3`, Java 21, and serves loopback-only protocol 1 HTTP (`GET /health`, authenticated `GET /catalog`, `POST /evaluate`, `POST /close`) with session UUIDs, sequence numbers, bounded 4 MiB requests and 128 sessions.
- Request carries sparse varps/varbits/questStates, player inventory/equipment/bank/skills, scene npcs/objects/ground items/widgets/cache definitions, camera geometry; result returns active step, requirements statuses, dialogue choices, highlights, overview/sections, plugin messages, bank tab. Missing state returns `MISSING_STATE`, unsupported API returns `UNSUPPORTED_API` rather than null/zero fallback.
- **Coverage finding (REPORTED by bridge README/catalog):** 199 server quests map to Java Quest Helper routes plus a **native Tutorial Island route supplied by the server**, not by upstream Quest Helper. The bridge's own `catalog.json` contains Cook's Assistant (`native:false`) and no `tutorial_island` row found in the reviewed file.
- Architectural takeaway (PROPOSED/reused as pattern, no code copied): explicit read-only snapshot contract, per-session state, versioned catalog, fail-closed `MISSING_STATE`/`UNSUPPORTED_API`, loopback/secret/size bounds, and provider independence. For TI-001 we use a much smaller locally recorded optional reference provider; a bridge-style provider could be added later without changing QH-001 reasoning.

## Compatibility with QH-001/QH-002 and ownership boundaries

| Layer | Owner | Contract | Notes |
|---|---|---|---|
| Optional reference guidance | `tutorialisland/reference.py` + `experiments/tutorial_island/reference/*.json` | recorded reference entries (step guidance, expected-observation hint, confidence, source) | Distinguishable label `REFERENCE_GUIDANCE`; never used by completion predicates; can be disabled. |
| Environmental observations | `tutorialisland/observations.py` + QH-002 observers | QH-001 observation envelope with payload SHA-256, source/provider provenance, confidence, evidence | Pixel-only; abstains/omits unknown blocks; fail-closed. Existing local RuneLite target-lens feed is optional capability boundary, not wired as quest truth. |
| Independent reasoning | `tutorialisland/reasoning.py` + QH-001 | `QuestSession.observe` / declarative predicates | Completion verified by independent objective/step predicates; action ack diagnostic only. |
| Reference comparison | `tutorialisland/reasoning.py` comparative mode | Compare reference expected predicate against observed StateView | Produces `aligned` / `unconfirmed` / `contradicted` discrepancies with evidence ids; never mutates completion. |
| Dataset/eval lifecycle | `experiments/tutorial_island/` | versioned manifest with SHA-256, curriculum, reference, simulation label, real capture annotations, capture plan, benchmark baseline/report | Separate from Cook's Assistant and shared QH datasets. |

## Permitted integration method chosen

1. Keep core reasoning independent of Quest Helper; use a locally recorded optional reference provider POC with explicit provenance and limitations.
2. Do not claim a supported Quest Helper API/Tutorial Island route; do not decompile or invoke the Plugin Hub jar.
3. Use existing read-only RuneLite window capture for human-operated real evidence; use QH-002 observers/QH-001 interpreter for perception/reasoning; keep simulation datasets explicitly labeled as reasoning-only, never perception measurements.
4. If a bridge-style provider is desired later, it would require a separately reviewed/approved Java/RuneLite build and security/token contract; not necessary for TI-001.

## Verified/measured outcomes

- Upstream Quest Helper `4.19.0` (BSD-2-Clause) has no Tutorial Island helper route; Tutorial Island is a native route only in tsps bridge ecosystem (REPORTED).
- TI-001 optional local reference provider loads with provenance, can be disabled, and in benchmark never changes independent progression (`independent_vs_reference_progression_identical = true`, `reference_never_changes_completion = true`).
- Real `RuneLite - SuperHehe` capture is observed read-only; QH-002 dialogue panel detected, text extraction abstains (existing OCR lacks general dialogue), and QH-001 fails closed without manual world evidence.
- Remaining real-data blocker: annotated Gielinor Guide welcome/experience/settings dialogue frames; see `experiments/tutorial_island/datasets/capture_plan/runescape_guide_capture_plan_v1.json`.
