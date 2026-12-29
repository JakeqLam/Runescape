# Tooling Gap Retrospective — What Would Have Helped During Tutorial Island

**Purpose:** Handoff note for the next agent/tooling pass. It compares the attached proposed tool set with what the Tutorial Island run actually had, what failed, and what to build first.  
**Evidence base:** [`agent-performance-retrospective.md`](agent-performance-retrospective.md), session telemetry, `tutorial_island_data/live_client/actions.jsonl`, and commits through `dc28cc1` / `3b04435`.

## Executive judgement

The live run succeeded because a small 451-line client (`experiments/live_client.py`) combined four strong primitives: screenshot capture, posted background clicks, TargetFeed world/object state, and minimap projection. It stalled because those primitives were not joined into a **fresh, typed, verifiable observation/action loop**. The model repeatedly had to inspect full screenshots and guess coordinates; when an action failed, telemetry usually could not tell *why* (occluded, stale, wrong target, wrong interface, or already selected).

The 10 proposed tools below are the right direction. Build **fresh observation + interface/occlusion + action verification first**; they remove the largest failure classes with the least architecture. Then add entity localization/tracking and UI readers. Keep the implementation small and test it against the recorded failure cases.

## Proposed tools mapped to actual coverage and gaps

| Proposed tool | What already exists | Actual gap observed | Priority |
|---|---|---|---|
| `observe_environment` | `live_client.observe`, `capture_window_frame`, `TargetFeed`, `WorldObserver`, session state, chat/dialogue panel detectors | No single atomic snapshot combining world + UI + inventory + overlay/modal state + freshness; screenshot and feed have different ages; no occlusion/clickable mask | **P0** |
| `locate_entity` | TargetFeed NPC/object hulls; Target Lens overlay boxes; visual model | TargetFeed omits tutorial-only NPCs/objects; caged chicken feed hit points did not match visible sprites; moving NPCs and stale frames caused misses; no confidence/source/line-of-sight | **P0** |
| `track_entity` | TargetFeed `index` for supported NPCs only | No general cross-frame identity/velocity for Brother Brace, Magic Instructor, chickens or arbitrary objects; stale screen coordinates after movement | **P1** |
| `inspect_minimap` | `webwalk.minimap_click_point`, `world_to_minimap_delta`, yaw/world from TargetFeed | No landmark/icon/obstacle/corridor interpreter; ladder was found by visually reading minimap; no destination legality or reachability prediction | **P1** |
| `read_dialogue` | `DialogueObserver` panel bbox; `opencvbot.chat_ocr` calibrated on normal chatbox font | Fixed-classic serif Tutorial Island dialogue OCR abstained; active dialogue vs normal chatbox geometry only partially handled; quest-complete scroll not parsed | **P0** |
| `inspect_inventory` | `quest_grounding.inventory` occupancy observer; screenshot inventory tabs | Live path had no reliable item-slot/name/count/selected/equipped structure; we inspected screenshots manually for net, axe, tinderbox, shrimp, ores, hammer, dagger, runes | **P1** |
| `inspect_interface` | `layout.py`, panel detectors, fixed-classic geometry, screenshot | No active-panel/menu/overlay detection or clickable occlusion mask. Top-left control guide swallowed clicks; quest scroll persisted; menus vanished with background input | **P0** |
| `inspect_quest_guidance` | Tutorial Island curriculum JSON; `tutorialisland/reasoning.py`; manual visual reading | Live progress depended on reading top-left control-guide text and chatbox tutorial lines from screenshots; no structured current instruction/objective/blocker or instruction-change detector | **P0** |
| `verify_state_change` | `actions.jsonl` before/after player position | No semantic delta/outcome; 139/267 logged actions did not move player (mostly legitimate UI clicks), but failed clicks were indistinguishable; no before/after UI, dialogue, inventory or interface diff | **P0** |
| `retrieve_knowledge` | `experiments/knowledge/` registry; web references fetched manually; repo docs | No live query tool for “where is NPC X / how do I do task Y / what could block me”; Wiki coordinates came from ad-hoc `webfetch`; no gotcha cards for this environment | **P1** |

## Concrete tool specifications (minimal, evidence-driven)

### 1. `observe_environment` (P0)

Return one fresh, timestamped, character-scoped snapshot. Do not re-capture in a later pre-action observer call.

```json
{
  "ts": 1798510000.123,
  "fresh_ms": 35,
  "client": {"pid": 40096, "hwnd": 38538416, "canvas": [765, 503], "character": "SuperHehe"},
  "session": {"logged_in": true, "state": "in_game", "plane": 0},
  "player": {"world": [3141, 3089], "yaw": 12555, "pitch": 2936, "anim": -1, "targeting": -1},
  "interface": {"panel": "magic", "modal": null, "menus": [], "occlusions": [{"rect": [12, 33, 270, 102], "kind": "tutorial_control_guide"}]},
  "chat": {"mode": "dialog", "speaker": "Magic Instructor", "text": "...", "options": [], "continue_link": [300, 449]},
  "inventory": {"open": false, "slots": [], "selected": null},
  "world": {"objects": [], "npcs": []},
  "screen_ref": {"full": "latest.png", "phash": "..."}
}
```

Acceptance: one call after a movement tick never returns coordinates projected for the previous camera/player state. Must expose screenshot/feed ages.

### 2. `locate_entity` (P0)

Fuse TargetFeed, visual detection, menu/hover evidence and OCR/name boxes. Return ranked candidates with source and clickability.

```json
{
  "query": {"name": "Brother Brace", "kind": "npc"},
  "candidates": [{
    "name": "Brother Brace", "kind": "npc", "world": [3124, 3105],
    "screen_bbox": [210, 158, 28, 38], "click_point": [224, 176],
    "visible": true, "occluded_by": "none", "reachable": true,
    "line_of_sight": true, "source": ["menu_scan", "target_feed", "sprite"],
    "confidence": 0.92, "action": "Talk-to"
  }]
}
```

Acceptance cases from this run:
- `Brother Brace` and `Magic Instructor` must be locatable even when stationary/moving/partially behind the top-left overlay and absent from TargetFeed.
- Caged chickens must return the visible sprite click point or `blocked_by_overlay`, never a floor tile from a stale feed hit point.
- If a TargetFeed hit point disagrees with the visible sprite by more than a small threshold, emit ambiguity rather than clicking blindly.

### 3. `track_entity` (P1)

Maintain entity IDs across frames using TargetFeed `index` where available and visual/menu re-identification otherwise. Expose `last_seen`, velocity, predicted click point and uncertainty.

Acceptance: dollies/pans/player movement should update screen points and mark lost tracks instead of returning stale coordinates. Moving chickens/NPCs should be tracked for a click within one fresh frame; if prediction age exceeds ~150 ms, require re-observe.

### 4. `inspect_minimap` (P0/P1)

Return orientation, player pixel/tile, clickable walkable mask, detected icons (ladder, gate, bank, quest, etc.), obstacle mask, obstacles/corridors, and safe destination validation. A `click_tile` helper should convert a tile to minimap pixel and reject blocked/unreachable clicks.

Acceptance: ladder icon in the minimap room should be recognized without the model visually scanning the screenshot; a click that maps to an unreachable tile must be rejected before posting.

### 5. `read_dialogue` (P0)

Return structured dialogue state with explicit abstention. Support active NPC dialogue, tutorial instruction lines, option lists, clickable continue links, and quest-complete scroll text separately. Use multimodal OCR/template fallback when deterministic OCR abstains on the fixed-classic serif font; never emit fabricated text.

Acceptance: on a fixed-classic dungeon dialog, either return exact speaker/options/text with confidence or `abstained=true` with reason; must not confuse normal chatbox with tutorial instruction modal.

### 6. `inspect_inventory` (P1)

Report 28 slot occupancy, item names/quantities, selected item, equipped items and hover/selection highlight; include evidence crop. Combine known item icon templates with OCR/item-name hover; if identity uncertain, return `unknown`.

Acceptance: distinguish bronze dagger vs bronze shortsword, raw vs cooked shrimp, air vs mind runes, and detect equipped shortbow + arrows vs unequipped shield/dagger.

### 7. `inspect_interface` (P0)

Detect active panel/tab, modal/scroll, open context menu, top-left tutorial overlay, bank/quest/dialog/skill/equipment/magic/prayer panels, and an occlusion mask of cells that swallow gameplay clicks. This is the single highest-value fix for the observed no-op clicks.

Acceptance:
- A gameplay click whose target intersects the tutorial control-guide overlay must be rejected or routed to a safe alternate point.
- A quest-complete scroll overlay must be reported as modal; a normal ground click must not be sent through it as if gameplay were visible.

### 8. `inspect_quest_guidance` (P0)

Parse the current tutorial instruction from top-left guide box, chatbox tutorial lines and quest-complete scroll into `{stage_id, objective, allowed_actions, next_step_hint, blocked_reason}`. Tie to verified state predicates (not action acknowledgement).

Acceptance: instruction changes should be detected from pixels/state and recorded as progress only when supported by a real state delta (e.g., item gained, door opened, NPC dialogue advanced, location/UI changed).

### 9. `verify_state_change` (P0)

Wrap every action as `capture_before → act → capture_after` with an action journal. Produce a semantic verdict: `advanced`, `no_change`, `blocked`, `ambiguous`, with evidence crops and diffs. Include expected effect descriptor.

```json
{
  "action_id": "act_001",
  "intent": "talk_to_npc",
  "target": "Brother Brace",
  "verdict": "advanced",
  "deltas": {"dialogue_speaker": "Brother Brace", "dialogue_text_changed": true, "player_moved": false},
  "evidence": {"before": "obs_001.png", "after": "obs_002.png"},
  "retry_budget": 2
}
```

Acceptance: distinguishing a successful dialogue click (position unchanged) from a failed ground click (no semantic change) must be automatic. After 2–3 `no_change` verdicts, force a new observation/strategy rather than repeating the same click.

### 10. `retrieve_knowledge` (P1)

Local searchable cards with citations: NPC coordinates, route/map tips, object interactions, gotchas, command recipes. Return short snippets, not entire wiki pages. Curated seed cards should include the playbook lessons from this run:

- TargetFeed is character-filtered; shared file alternates with other clients.
- Top-left control guide intercepts clicks.
- Strict HUD-arrow color; golden scene highlights are not arrows.
- Right-click menu export requires holding right button and polling; ESC clears.
- Quest scroll dismissal behavior; minimap navigation; fixed-classic OCR abstention.
- OSRS Wiki raw fetch pattern and known 403 caveat.

## Additional small tools the evidence says to add

1. **`menu_probe` / `hover_probe`:** Post `WM_MOUSEMOVE` or hold `WM_RBUTTONDOWN`, poll raw `target-lens.json` menu, return entries/geometry, release and ESC. This single technique solved ambiguous NPC targeting late in the run.
2. **`fresh_click`:** One function that captures state, validates occlusion/entity freshness, posts click, waits briefly, captures again, and calls `verify_state_change`. Never let a caller separate screenshot coordinates from the click across time.
3. **`camera_control`:** Rotate/tilt yaw with feedback; invalidate all cached screen coordinates. Needed because camera orientation changed screen positions and caused repeated misses.
4. **`navigate_to`:** World-tile route using minimap/feed/reachability; opens doors/gates, verifies movement, supports fallback. Manual `click-minimap-to` worked for short routes but required retries.
5. **`crop_and_annotate`:** Return small targeted crops with coordinate axes/overlays instead of whole screenshots; cap repeated full-frame reads. This directly addresses 275 `latest.png` reads.
6. **`record_episode`:** Automatically persist before/after snapshots, structured action journal, character/PID/canvas metadata and final-state verification. `actions.jsonl` is insufficient (no outcome, misses ad-hoc scripts and human input).

## Implementation order and acceptance gates

1. **P0 vertical slice:** `observe_environment` + `inspect_interface` + `verify_state_change` + `fresh_click` + `record_episode`. Gate: replay the recorded failure classes against still/synthetic frames and show no clicks sent into occluding overlays; every action gets an explicit `advanced/no_change/blocked` verdict.
2. **P0 targeting:** `menu_probe`/`hover_probe` + `locate_entity` + `read_dialogue` + `inspect_quest_guidance`. Gate: identify and interact with a tutorial NPC in the top-left/behind overlay region, and one moving entity, without full-screenshot manual reading.
3. **P1:** `track_entity`, `inspect_inventory`, `inspect_minimap`, `retrieve_knowledge`, `navigate_to`, `camera_control`. Gate: complete a multi-step route/dialogue/inventory/quest transition with zero stale-coordinate clicks and at least 90% actions producing verified semantic advancement.
4. **Separate evaluation only:** keep QH/TI harnesses, simulations, benchmarks and knowledge registry as evaluation/regression layers, not in the live action critical path.

## Success metrics for the next tool pass

- **Semantic action success rate:** % actions with `verify_state_change` verdict `advanced` (replaces meaningless position-change proxy).
- **Wasted-click rate:** clicks producing `no_change`/`blocked`; target <5%.
- **Freshness/stale-click rate:** clicks using coordinates older than the latest frame; target 0.
- **Occlusion/no-op rate:** clicks targeting overlays/occluded objects; target 0.
- **Requests/tool calls per verified objective:** current live run ~973 requests / one tutorial completion; target substantial reduction.
- **Full-screenshot reads per verified action:** currently 275 reads of `latest.png` overall; target <1 per 5–10 actions using crops/structured state.
- **Recovery latency:** turns from first failed attempt to a different successful strategy; bounded by retry budget.
