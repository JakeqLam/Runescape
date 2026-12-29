# Independent Quest Lens (v1)

Read-only developer-mode RuneLite observation plugin and Python query interface.
It is independent of the combat Target Lens plugin: different Java package,
configuration group, JAR and per-process output directory. Nothing issues game
input, modifies game state, or takes over the existing session/login handler.

Use only where this type of telemetry is authorized. Do not assume a developer
plugin or automating a live game is allowed under game rules.

## Windows build and permitted client validation

From the repository root with a JDK 11+ and the client's existing matching
RuneLite runtime jars:

```powershell
powershell -NoProfile -File .\quest_lens_plugin\build.ps1
```

Actual RuneLite API/runtime compilation is a required local gate; the supplied
Java smoke test uses handwritten doubles and cannot establish compatibility.
Build script follows the existing Target Lens toolchain discovery. It assumes
the current repository2 jars are compatible with each other. If several
versions coexist, inspect the local original build and running client version
before correcting the classpath. Do not remove existing JARs.

After compilation and local authorization:

```powershell
powershell -NoProfile -File .\quest_lens_plugin\build.ps1 -Install
```

Restart the permitted development client normally; enable the independent
Quest Lens entry in its plugin configuration. Leave Target Lens and its
combat filters alone. A separate JAR is installed at
`%USERPROFILE%\.runelite\sideloaded-plugins\quest-lens.jar`.
The default plugin is disabled until enabled by the user.

## Query contract

Python package `questlens` is standard-library only. From repo root:

```powershell
uv run --locked python -m questlens --character "CHARACTER" observe
uv run --locked python -m questlens --character "CHARACTER" locate --name "Cook" --kind npcs
uv run --locked python -m questlens --character "CHARACTER" inventory
uv run --locked python -m questlens --character "CHARACTER" dialogue
uv run --locked python -m questlens --character "CHARACTER" varbits
```

Replace CHARACTER with the chosen test character. Add `--pid PID` before the
subcommand if multiple producers match. Fresh logged-in data for the named
character is mandatory; stale/ambiguous data fails with exit 2. Configurable
`--max-age-ms` is 1000 by default. Each successful snapshot includes a session,
sequence, and capture interval. Use `--snapshot PATH` explicitly for historical
observations. Historical observations cannot be confused with fresh state.

Other query commands:
* `locate --id ID`, `locate --at X Y PLANE`, `locate --name NAME`. Search exact
  name, base or active object ID, or tile. All results are scoped to the current
  observation. `--limit` controls query output, not collection.
* `route X Y PLANE [--adjacent]`. Read-only cardinal route on observed,
  current-plane collision flags. Adjacent means an adjacent tile is reachable,
  not that any particular interaction is possible. No diagonal, global,
  multi-floor, instance, or automatic door-transition planning.
* `menu OPTION TARGET [--identifier ID]`. Report unique/ambiguous/not-observed
  rows in an already open menu. This is evidence of an offered interaction,
  not an executed one. Menu bounds are logical canvas coordinates.
* `record PATH`. Store raw snapshot locally, never overwrite.
* `compare BEFORE AFTER`. Check same process/session/world and ordered
  timestamps; report world position, inventory counts, configured varbits,
  dialogue, collision and matched object-definition deltas. No inferred quest
  completion or proof of causation.
* `audit-legacy PATH`. Count original Target Lens exports, keeping
  missing sections distinct from empty ones.

## Data and limits

Files: `%USERPROFILE%\.runelite\quest-lens\<pid>.json`. Atomic replacement with
a detached, coalesced writer. Disable to stop and remove the local file.
Configure radius (default 24 tiles, max 40) and interval (default 250 ms).
NPCs and four object slots are preserved regardless of combat names,
available actions, or projection. Coverage is the local, top-level, current
plane scene, not the entire game. Unknown and inactive definitions are retained,
with base metadata separate from active actions. Diagnostic counts indicate
collection errors. Objects do not have stable cross-snapshot runtime identities;
NPC indexes are scoped to the current scene/session, not globally unique.

Collision bits use little-endian unsigned 32-bit words serialized in y-major
order, with a presence mask from the observed scene. Route searches use that
mask and directional wall flags, not the minimap's rendered colors. A search
failure is not proof of global impossibility. Camera/geometry data is evidence
about projection only; no equivalent of rendered occlusion or clickable point.
Ground items have tile projections, not exact item hitboxes.

Inventory includes observed occupied slots and quantities; null means
unavailable. Dialogue includes visible text widgets only in configured groups
(default 231,217,219); verify group IDs/bounds against the local client before
relying on these. An empty widget list is not proof a dialogue has ended.
Optional explicit varbit IDs come from a reviewed local reference; default
empty, no brute-force scanning. Quest Helper itself is not queried or altered.
Do not upload raw snapshots containing character name/dialogue to a model if a
compact query suffices. Do not export or record account credentials.

## Tests

```powershell
uv run --locked pytest -q opencvbot/tests/test_quest_lens_independent.py
uv run --locked python quest_lens_plugin/tests/check_with_stubs.py
uv run --locked ruff check questlens quest_lens_plugin/tests opencvbot/tests/test_quest_lens_independent.py
```

The first test set is synthetic and replay-oriented; the Java checker uses API
doubles, not the real runtime. Actual version compatibility, collection timing,
and behavior in a real scene need separate local validation.
