# OSRS Agent — telemetry availability matrix

Read-only discovery performed on the existing codebase and installed RuneLite
libraries (`%USERPROFILE%\.runelite\repository2`: `runelite-api-1.13.10-runtime.jar`,
`client-1.13.10.jar`). The discovery itself added no runtime integration; the
matrix records what is available now, what is a small read-only observation
extension, and what cannot be attributed reliably. **OBS-001 update
(2026-12-30):** the read-only all-skill Target Lens export and Modern V2
presentation described below are now implemented (Legacy V1 remains
feature-frozen without skill telemetry).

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
| **All-skill XP and levels** | **Yes (OBS-001)** - exported read-only by Target Lens `skills` block. | `TargetLensPlugin` samples/caches `Skill.values()` (excludes `OVERALL`) at ~1 Hz on client tick: `{ts, entries: {skill: {xp, level, boosted}}}`; `plugin_feed.py` parses optional `FeedSnapshot.skills`, `skills_timestamp`, `skills_supported` with malformed/negative/non-finite entries skipped. | **Implemented.** No further API extension needed; older jar/feed without `skills` remains compatible. | Values are exact client-reported XP/real/boosted levels with cache timestamp; constant client-thread cost (1 Hz), no input/game-state changes. Legacy V1 does not show them. |
| **Per-skill XP changes** | **Yes (OBS-001, derived presentation)** - live feed observations compared against a session baseline. | `opencvbot/dashboard.py` `normalize_skill_observations` / `build_skill_view` / `_select_combat_skill`; `gui.py` `_feed_skill_observations` tracks last-known values and stale feed state. | **Implemented in Modern V2.** Uses per-session/character baseline; invalid/negative baseline becomes `No baseline` rather than negative gain; stitched observations across relogs are not attributed. | Needs baseline and observation timestamps; new session or character change resets context; stale last-known values remain explicitly marked stale. |
| **Application-session XP attribution** | **Yes (OBS-001)** - first fresh observation after session start is the baseline; final/review state retains it. | Modern V2 `_feed_skill_observations` keyed by telemetry `session_id` and character name; dashboard computes `session_xp = xp - baseline` only for matching session/player. | **Implemented.** No per-action attribution; baseline is captured only from fresh supported observations; pre-session views show real XP/levels without fabricated session gain. | Attribution is **observed during the app session**, not proof the bot alone caused it: manual play, other clients on the same account, missed samples, relogs/breaks, or plugin restart can mix XP. |
| **XP/hour and level progression** | **Yes (OBS-001)** - exact OSRS table levels, progress %, XP remaining, session XP and elapsed-based XP/hr are computed from live feed observations. | `opencvbot/dashboard.py`: `xp_for_level`, `level_for_xp`, `xp_progress`, `build_skill_view`; tests verify level 92/99 exact XP, 20->21 `64.6%`, live/multi-skill baselines, stale/unavailable handling. | **Implemented in Modern V2** with plugin `skills` export; optional `metrics.skills` fixtures remain supported. | XP/hr uses **total elapsed** and is labelled so; active-only rate is derived separately in the adapter but not shown as the main metric. Zero gain with valid baseline renders actual `0`; missing/invalid baseline stays unavailable. |
| **Loot Tracker observations** | **No** — Target Lens does not subscribe to loot events; RuneLite Loot Tracker records are package-private. | Installed client jar has `loottracker` classes: `LootTrackerRecord`, `LootTrackerItem`, `LootTrackerPlugin`; `LootTrackerRecord`/`LootTrackerItem` are package-private (not public API). Public events exist: `PlayerLootReceived` (client event), `ServerNpcLoot`, `PluginLootReceived`, `LootReceived` (public getters: name, combat level, type, items, amount). | **Yes, moderate.** A read-only Target Lens/Loot observer could subscribe to public loot/event APIs and emit a small event ring (source, NPC/player, items id/qty/name, timestamp). Do **not** use reflection/private fields to reach `LootTrackerRecord` history; avoid fragile internals. | RuneLite Loot Tracker focuses on generated loot; game modes/owned drops/instanced loot and duplicate events need de-dup rules. Event contract must define observed vs generated vs collected before UI displays it. |
| **Item identifiers, quantities and pricing** | **IDs/names/quantities: yes.** Pricing: **no.** | Target Lens `items` exports ground items (`id`, `name`, `qty`, `owner`, world/plane/dist/hit) up to 128 nearest; `inventory.items` exports `{slot,id,qty,name}` for backpack. `opencvbot/loot.py` / `assets/loot_tables.json` contain OSRS Wiki drop names/rarity, no live prices. RuneLite client `ItemManager.getItemPrice(int)` is public client API (cached GE/Wiki price; offline/unknown handling needed); `ItemComposition` exposes name/price/note/stackable; `LootTrackerItem` exposes GE/HA prices but is package-private. | **Yes for IDs/qty/collection hints; pricing needs explicit contract.** Optional plugin export could use injected `ItemManager` price lookup and timestamp/source per item; keep price unavailable when service has no value; distinguish alch vs GE value. | Target Lens ground items are **nearby ground state**, not a durable generated-loot ledger. Inventory is a 28-slot aggregate; pickups/consumption/banking shift it. Item names are client definitions, IDs are authoritative; note/placeholder mappings require `canonicalize`/note handling. Pricing is network/cache-backed and can be stale/zero; never fabricate GP. |
| **Loot generated vs collected** | **No** — approximation only. | Ground `items` (`owner=0/1/2/3`) can show nearby drops; inventory `used`/items show aggregate backpack; existing combat/fishing/woodcutting code confirms specific pickup/withdraw actions for its own logic. No event ledger. | **Yes, contract-first.** Prefer public `LootReceived`/`ServerNpcLoot` for generated drops and explicit inventory diff for collected pickup confirmation; record source and confidence separately. | Attribution limits: drops can be missed between samples, vanish on despawn, be picked up by others, be stackable or noted, or be consumed/banked; XP/loot from other players must not be attributed. Keep generated/collected labels distinct and mark unverified. |
| **Estimated collected value and GP/hour** | **No.** | Requires item IDs/qty + collected classification + price source + elapsed baseline; none currently exported. `ItemManager.getItemPrice` exists in RuneLite client but is not wired into Target Lens. | **Deferred until loot/price contracts exist.** UI should omit/hide GP/value cards rather than showing placeholder `0` or unverified numbers. | Cannot be reliably attributed from ground snapshots alone; must document GE vs HA price, stale/unknown prices, untradeable items, stack values, and elapsed denominator (total vs active). |
| **Runtime heartbeat / progress / client / feed health** | **Yes.** | `Telemetry` status + journal, `RunTimer`, `TargetFeed` + `inspect_feed`, `win32` client binding, `dashboard.py` classification. | Already implemented in UI; no backend extension. | Heartbeat = liveness only; progress freshness = explicit verified callbacks; feed stale >5 s; progress stalled >120 s while running; client disconnected when bound window unavailable. |
| **Performance metrics (FPS, CPU/RSS)** | **No** — not measured. | No FPS/counter sampler or process memory metric in existing GUI/runtime. | Optional future read-only sampler if approved; do not infer from heartbeat. | UI shows `Unavailable — not measured`; never treats absence as healthy. |

## Contracts recommended before implementation

1. **Skill observations (implemented in OBS-001):** Target Lens exports
   read-only `skills: {ts, entries: {skill_key: {xp, level, boosted}}}`
   sampled/cached at ~1 Hz on client tick (excludes `OVERALL`); `plugin_feed.py`
   parses it as an optional backward-compatible field. The Modern V2 GUI
   captures a per-session/per-character baseline from the first fresh
   observation, retains last-known values marked stale while the feed is
   absent, and presents observed-not-causal XP/level/XP-per-hour with existing
   preview fixtures and tests. Legacy V1 is unchanged/feature-frozen.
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
