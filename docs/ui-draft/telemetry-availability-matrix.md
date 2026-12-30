# OSRS Agent — telemetry availability matrix

Read-only discovery performed on the existing codebase and installed RuneLite
libraries (`%USERPROFILE%\.runelite\repository2`: `runelite-api-1.13.10-runtime.jar`,
`client-1.13.10.jar`). No runtime integration was added from this discovery;
the matrix records what is available now, what is a small read-only observation
extension, and what cannot be attributed reliably.

## Runtime contract at a glance

`opencvbot/observability.py` already provides:

- per-run snapshots `runs/<session_id>.json` + legacy `runtime_status.json`;
- `state`, `phase`, `metrics`, `details`, `metadata`, `last_error`;
- heartbeat (`heartbeat_epoch`, `heartbeat_interval_s`, `heartbeat_active`);
- explicit progress (`last_progress_epoch`, `progress_seq`, `completed_work`,
  `last_progress_note`);
- session journals `logs/sessions/session-*.jsonl` and rolling `logs/app.log`.

Existing progress callbacks in bots report verified work boundaries:
combat `kill`; woodcutting `chop`; fishing `cast`/`fish`; travel `route`;
login `login`.

## Capability matrix

| Capability | Already available | Evidence / source | Small read-only observation extension | Reliability / attribution notes |
|---|---|---|---|---|
| **All-skill XP and levels** | **No** — not exported by Target Lens. | `TargetLensPlugin.Snapshot` has player (name/world/plane/hp/hps/targeting/anim/pose), NPCs, objects, items, menu, inventory, reach, canvas/camera/tick. No skill fields. `plugin_feed.py` parses no skills. | **Yes, small.** RuneLite API has `net.runelite.api.Skill` enum (23 skills + `OVERALL`/`SAILING` in installed API), `Client.getSkillExperience(Skill)`, `getRealSkillLevel(Skill)`, `getBoostedSkillLevel(Skill)`, plus bulk arrays `getSkillExperiences()`, `getRealSkillLevels()`, `getBoostedSkillLevels()`. Export a compact `skills` map on the plugin's existing ~1 Hz/object-cache cadence (avoid per-tick bulk reads on the client thread). | Values are client-reported exact XP/levels; cache/sample freshness must be timestamped exported. `OVERALL` should not be displayed as a skill card. |
| **Per-skill XP changes** | **No** — needs at least two XP observations. | Target Lens emits no skill XP; `opencvbot/dashboard.py` already accepts optional `metrics.skills` / `details.skills` observations. | **Yes, derived in presentation adapter** once raw XP+level observations exist: compare successive snapshots per skill; ignore negative changes (snapshot reorder/relogin) as unavailable rather than fabricating negative gain. | Needs a baseline and observation timestamps; multiple clients/account changes can reset context. |
| **Application-session XP attribution** | **No** — no baseline/history. | GUI session start currently captures options/client, not skill XP; `RunTimer` started at `_on_start`. | **Yes.** Snapshot all-skill XP at Start (or first observed post-start sample) and at Stop; compute `session_xp = final - baseline` only when baseline/final share the same character/session and XP is monotonic. | Attribution is **observed during the app session**, not proof the bot alone caused it: manual play, other clients on the same account, missed samples, relogs/breaks, or plugin restart can mix XP. Mark baseline scope and never claim per-action XP attribution without verified deltas. |
| **XP/hour and level progression** | **Partial presentation support** — UI computes exact OSRS table levels, progress %, XP remaining, session XP and elapsed-based XP/hr when optional skill observations are supplied. Live producer absent. | `opencvbot/dashboard.py`: `xp_for_level`, `level_for_xp`, `xp_progress`, `build_skill_view`; tests in `test_dashboard.py` verify level 92/99 exact XP, level 20→21 `64.6%` etc. | **No new computation needed** beyond the skill observation extension. | XP/hr uses **total elapsed** and is labelled so; active-only rate is derived separately in the adapter but not shown as the main metric. Need non-zero elapsed and valid baseline; missing → unavailable, zero gain with valid baseline → actual `0`. |
| **Loot Tracker observations** | **No** — Target Lens does not subscribe to loot events; RuneLite Loot Tracker records are package-private. | Installed client jar has `loottracker` classes: `LootTrackerRecord`, `LootTrackerItem`, `LootTrackerPlugin`; `LootTrackerRecord`/`LootTrackerItem` are package-private (not public API). Public events exist: `PlayerLootReceived` (client event), `ServerNpcLoot`, `PluginLootReceived`, `LootReceived` (public getters: name, combat level, type, items, amount). | **Yes, moderate.** A read-only Target Lens/Loot observer could subscribe to public loot/event APIs and emit a small event ring (source, NPC/player, items id/qty/name, timestamp). Do **not** use reflection/private fields to reach `LootTrackerRecord` history; avoid fragile internals. | RuneLite Loot Tracker focuses on generated loot; game modes/owned drops/instanced loot and duplicate events need de-dup rules. Event contract must define observed vs generated vs collected before UI displays it. |
| **Item identifiers, quantities and pricing** | **IDs/names/quantities: yes.** Pricing: **no.** | Target Lens `items` exports ground items (`id`, `name`, `qty`, `owner`, world/plane/dist/hit) up to 128 nearest; `inventory.items` exports `{slot,id,qty,name}` for backpack. `opencvbot/loot.py` / `assets/loot_tables.json` contain OSRS Wiki drop names/rarity, no live prices. RuneLite client `ItemManager.getItemPrice(int)` is public client API (cached GE/Wiki price; offline/unknown handling needed); `ItemComposition` exposes name/price/note/stackable; `LootTrackerItem` exposes GE/HA prices but is package-private. | **Yes for IDs/qty/collection hints; pricing needs explicit contract.** Optional plugin export could use injected `ItemManager` price lookup and timestamp/source per item; keep price unavailable when service has no value; distinguish alch vs GE value. | Target Lens ground items are **nearby ground state**, not a durable generated-loot ledger. Inventory is a 28-slot aggregate; pickups/consumption/banking shift it. Item names are client definitions, IDs are authoritative; note/placeholder mappings require `canonicalize`/note handling. Pricing is network/cache-backed and can be stale/zero; never fabricate GP. |
| **Loot generated vs collected** | **No** — approximation only. | Ground `items` (`owner=0/1/2/3`) can show nearby drops; inventory `used`/items show aggregate backpack; existing combat/fishing/woodcutting code confirms specific pickup/withdraw actions for its own logic. No event ledger. | **Yes, contract-first.** Prefer public `LootReceived`/`ServerNpcLoot` for generated drops and explicit inventory diff for collected pickup confirmation; record source and confidence separately. | Attribution limits: drops can be missed between samples, vanish on despawn, be picked up by others, be stackable or noted, or be consumed/banked; XP/loot from other players must not be attributed. Keep generated/collected labels distinct and mark unverified. |
| **Estimated collected value and GP/hour** | **No.** | Requires item IDs/qty + collected classification + price source + elapsed baseline; none currently exported. `ItemManager.getItemPrice` exists in RuneLite client but is not wired into Target Lens. | **Deferred until loot/price contracts exist.** UI should omit/hide GP/value cards rather than showing placeholder `0` or unverified numbers. | Cannot be reliably attributed from ground snapshots alone; must document GE vs HA price, stale/unknown prices, untradeable items, stack values, and elapsed denominator (total vs active). |
| **Runtime heartbeat / progress / client / feed health** | **Yes.** | `Telemetry` status + journal, `RunTimer`, `TargetFeed` + `inspect_feed`, `win32` client binding, `dashboard.py` classification. | Already implemented in UI; no backend extension. | Heartbeat = liveness only; progress freshness = explicit verified callbacks; feed stale >5 s; progress stalled >120 s while running; client disconnected when bound window unavailable. |
| **Performance metrics (FPS, CPU/RSS)** | **No** — not measured. | No FPS/counter sampler or process memory metric in existing GUI/runtime. | Optional future read-only sampler if approved; do not infer from heartbeat. | UI shows `Unavailable — not measured`; never treats absence as healthy. |

## Contracts recommended before implementation

1. **Skill observations (smallest safe next step):** extend Target Lens
   read-only JSON with `skills: {skill_key: {xp, level, observed_at_ms}}`
   sampled on a throttled client-thread-safe cadence (or via the existing
   sample loop cache) and parse in `plugin_feed.py`. GUI captures session
   baseline/final snapshots, marks observed-not-causal attribution, and keeps
   preview fixtures for UI tests.
2. **Loot event ring (after skill contract):** public RuneLite event
   subscription or a dedicated read-only observer jar; explicit fields for
   `generated` vs `collected`, item id/name/qty, source, timestamp, and
   confidence. No private reflection.
3. **Price provider (deferred):** explicit source (`item_manager` / GE /
   high-alch), timestamp, unknown price sentinel; optional only when the loot
   contract is stable. Never compute GP/hour from unverified or zero-valued
   prices.

## Current UI capability handling

- **Actual zero:** valid baseline with equal XP or explicit count `0` renders
  `0` / `0%` (with the verified value context).
- **Unavailable:** missing telemetry shows `—` / `Unavailable` plus a reason;
  never coerced to `0`.
- **Unsupported:** Travel has no skill card attribution; combat without
  observed skill telemetry shows `Combat skills` (no Strength attribution);
  GP/loot components are hidden until real observations exist.
- **Stale:** last-known values remain visible with explicit `stale` labels and
  warning tone; heartbeat fresh does not hide stale progress/feed/data.
- **Unverified:** the UI only labels progress outcomes as verified from
  explicit progress callbacks; heartbeat/log activity is separated and is not
  presented as verified work.
