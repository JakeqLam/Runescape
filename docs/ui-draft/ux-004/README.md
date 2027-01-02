# UX-004 — Modern V2 design prototypes

> **Implementation follow-up (UX-005):** Rune slate was promoted into the real
> Tkinter dashboard; see
> [`../ux-005-rune-slate.md`](../ux-005-rune-slate.md). This folder remains the
> review-only prototype record.

These are review-only HTML prototypes. They contain synthetic, explicitly
labelled telemetry and local demo interactions; they do not connect to RuneLite,
send input, or change bot behavior. Nothing in this folder is production UI.
Legacy V1 remains feature-frozen and unchanged.

## Required design inputs

All three project-scoped skills were installed from skills.sh and loaded by
OpenCode:

| Skill | Source | Applied guidance |
|---|---|---|
| UI/UX Pro Max | `nextlevelbuilder/ui-ux-pro-max-skill` | The generated internal-tool system recommended a scan-first app shell, compact data hierarchy, sans + mono pairing, visible keyboard focus, high contrast, and restrained motion. Its dark-green palette was not adopted because it would replace established product semantics. |
| Impeccable | `pbakaus/impeccable` | Operate-mode critique, cognitive-load chunking, clear primary action, useful empty states, specific product content, native constraints, and a final simplification pass on each concept. |
| Frontend Design | `anthropics/skills` | Distinct compositions rooted in OSRS rather than generic admin chrome; original bundled skill sprites; one memorable focal point per concept; plain action language; synthetic data identified honestly. |

Install verification: `npx skills list --json` reports each skill at
`.agents/skills/<name>` with project scope and OpenCode as a linked agent.
OpenCode announced all three skills as discoverable, and each was loaded in
this session. UI/UX Pro Max's installer audit reported **Safe / 0 alerts / Low**.
The other two installers returned no audit metadata (`security: null`), so their
files were inspected but are recorded as unaudited by that service. Impeccable's
context launcher was attempted once but did not run due to a malformed relative
path; its instructions prohibit retrying. Its references were read and applied
directly. No downloaded executable helper was run.

## Impeccable critique of the existing Modern V2

Reviewed against the current screenshots (`docs/ui-draft/after-live-idle.png`,
`after-preview-combat.png`, `after-preview-diagnostics.png`) and the Tk
implementation, not a stale description alone.

**What is already working**

- Configure → Monitor → Review gives a stable lifecycle and avoids inventing a
  Pause action.
- Lifecycle, runtime health, feed freshness, and verified progress are separate
  concepts; stale/unavailable data is not quietly converted to zero.
- Semantic state color is paired with words/glyphs. The original bundled OSRS
  skill sprites are retained, and Legacy V1 intentionally has no skill card.
- Configuration collapses during a run, diagnostics are reachable, and the
  footer keeps Start/Stop in a predictable place.

**What the prototypes improve**

- In the idle screenshot, the activity log owns a large empty region while
  session state and the actual next action are visually secondary. Each concept
  gives the primary task or observed session state a clearer first read.
- Tiny uppercase labels and dense help copy weaken scan speed. Prototypes use
  sentence case, larger minimum text, and show explanations only on request.
- Several panels have similar visual weight. Each composition now uses one
  obvious anchor and fewer, purpose-specific groupings rather than nested
  repeated cards.
- Configuration and runtime evidence compete in the same viewport. The
  alternatives co-locate related information differently, while keeping
  Start/Stop and the current phase visible.

Scores (Impeccable native-style single-context review; 0–4): status 3, language
3, control/freedom 3, consistency 3, error prevention 3, recognition 3,
flexibility 3, minimalism 2, recovery 3, help 3. Main remaining cost in the
current UI is visual competition and quiet empty space, not telemetry integrity.
Browser detector assessment is not applicable to the native Tkinter target.

## Shared design standards

- **Product palette:** retain the established semantic tokens: window
  `#15171a`, panel `#202328`, raised `#272a30`, text `#e2e4e7`, muted
  `#a1a6af`, accent/warning `#eda54d`, success `#83ca91`, error `#e58282`,
  info `#7da9dc`, and objective `#b5a0df`. Color is never the only status cue.
- **Typography:** keep the native-compatible `Segoe UI` + `Consolas` pairing
  from the product. HTML review text is 13–15 px, labels are at least 12 px,
  numeric telemetry uses tabular monospace figures. This deliberately adapts
  web defaults to the app's DPI-aware Tkinter/Windows context; no web font is
  added to production.
- **Spacing/layout:** 4/8/12/16/24 px rhythm; 1 px semantic borders; no
  decorative gradients. Keep the desktop density but preserve a single-column
  reading path below 900 px.
- **Accessibility:** visible 2 px keyboard focus, labelled native HTML buttons,
  `aria-pressed`/`aria-expanded`, text + color status, reduced-motion support,
  and click targets sized for mouse and touch review.
- **Telemetry truth:** every page says “Review prototype · synthetic data.”
  Session XP is described as observed during the app session, not caused by it;
  no GP/value is shown. Antiban is not confused with normal activity waits.
  Stale, unavailable, and unverified remain distinct from zero.
- **Tkinter boundary:** these HTML pages help compare information architecture
  and visual hierarchy only. CSS grid, custom HTML controls, and web motion are
  not production implementation instructions. Any later Tkinter adaptation must
  use the existing widgets, tokens, persistence, keyboard behavior, and
  Legacy V1 boundary.

## Three concepts

Each concept receives all three skills: Pro Max consistency/accessibility
standards, Impeccable's critique and simplification, and Frontend Design's
OSRS-specific art direction. The concepts vary structure, not product truth.

### A — Watchtower

**THESIS:** One glance should answer “is this run safe and moving?” It refuses
to make a wall of configuration the dashboard's main event.

**OWN-WORLD:** Existing graphite surfaces and semantic status colors; original
woodcutting and combat sprites act as the activity signature, not generic icon
tiles.

**STORY:** Identify the bound client and feed, inspect the current lifecycle and
verified work, then configure or start. Stale observations remain visible with
their age.

**FIRST VIEWPORT:** Header and connection strip, a wide session/status workspace
at left, a compact session-evidence rail below it, and a right configuration
column with one expanded group. Start/Stop stays in the footer.

**FORM:** `seed: none (unavailable)` — the Impeccable launcher did not load;
these are three human-review alternatives requested by UX-004.

**FINISH:** "unreviewed and undocumented is unfinished; this build ends with the
finish review, the verdict, DESIGN.md, and every shipping raster carrying its
provenance"

### B — Expedition ledger

**THESIS:** A run is a sequence of evidence, not a collection of counters. It
refuses to make empty charts look like progress.

**OWN-WORLD:** The same semantic product palette and real OSRS sprites, with a
ledger-like timeline as the defining structure rather than a new fantasy skin.

**STORY:** Read what was observed, when it changed, and whether it is verified;
configuration is a contextual inspector, not a competing dashboard.

**FIRST VIEWPORT:** A slim identity/status line, a horizontal elapsed/active/
antiban summary, a broad chronological activity record, and a narrow inspector
for current activity plus configuration. A blank log explains what can appear.

**FORM:** `seed: none (unavailable)` — the Impeccable launcher did not load;
these are three human-review alternatives requested by UX-004.

**FINISH:** "unreviewed and undocumented is unfinished; this build ends with the
finish review, the verdict, DESIGN.md, and every shipping raster carrying its
provenance"

### C — Rune slate

**THESIS:** Make the selected activity feel tangible without pretending the
application is the game. It refuses to use a fake RuneScape viewport or
unverified gameplay animation.

**OWN-WORLD:** The original pixel-scale skill sprites are the one expressive
material; all controls and state use the existing restrained product tokens.

**STORY:** Recognize the activity, see its actual session evidence, choose
configuration, and start or stop the local demo. The game client remains an
external, explicitly bound window.

**FIRST VIEWPORT:** A narrow activity rail, one large activity/work surface,
three compact time measures, a visible status strip, and an expandable
configuration drawer. The sprite—not a fabricated game scene—is the visual
anchor.

**FORM:** `seed: none (unavailable)` — the Impeccable launcher did not load;
these are three human-review alternatives requested by UX-004.

**FINISH:** "unreviewed and undocumented is unfinished; this build ends with the
finish review, the verdict, DESIGN.md, and every shipping raster carrying its
provenance"

## Per-prototype critique and polish

| Concept | Impeccable pass: critique → adjustment | UI/UX Pro Max validation |
|---|---|---|
| Watchtower | The first sketch gave connection health and session work equal emphasis. The finished composition makes the activity and current phase the anchor, retains health as a separate signal, and limits the configuration column to one visibly expanded group. | Keyboard path follows header → phase → configuration → footer; status has text and color; responsive layout stacks instead of squeezing. |
| Expedition ledger | The first sketch risked reading like an ornamental chronicle. The finished timeline uses concrete time/source/verified labels, reduces repeated boxes, and uses an explicit empty-state explanation instead of a placeholder chart. The mobile action strip was moved below the reading flow so it does not cover entries. | Timeline is a semantic ordered list, labels are not color-only, all actions are buttons, and the narrow view becomes a single column. |
| Rune slate | The first sketch risked implying live gameplay through a fake game scene and oversized pixel-art decoration. The finished version uses only supplied OSRS skill sprites and real product evidence fields; all mock telemetry is labelled synthetic. The mobile footer follows the page content instead of obscuring the evidence list. | Configuration is disclosure-based, focus remains visible, numeric columns remain legible, reduced-motion disables transitions, and Start/Stop feedback is explicit. |

## Final consistency and usability check

The three alternatives share labels, semantic state meanings, timer definitions,
button behavior, focus treatment, break/health distinctions, and the “observed
during this session” attribution caveat. They intentionally differ in
composition and emphasis; they do not propose three competing token systems.
Only the mockups were changed. No runtime, plugin, production Tkinter code,
assets, settings, or Legacy V1 behavior was edited.

Validation performed: JavaScript syntax check (`node --check`), local-link and
sprite-path existence checks, rendered Edge screenshots at 1440×960 and
390×844, and visual inspection of all six captures. Measured primary/secondary
text and semantic state-color pairs are 5.42:1 or higher; the dark foreground
on the amber Start control is 8.63:1. `prefers-reduced-motion` disables smooth
scroll/transition motion. The Impeccable automated detector was not run: its
required context launcher failed on the first attempt and its instructions
forbid retrying; final prototype review therefore used the rendered screenshots
and manual source review. No production test suite was needed because no
production code changed.

Open `index.html` in a browser to compare all three. Every action is a local
presentation demo, not a live control.

Rendered review captures (Microsoft Edge, desktop 1440×960 and narrow 390×844):

- [Watchtower desktop](captures/watchtower-desktop.png) ·
  [narrow](captures/watchtower-mobile.png)
- [Expedition ledger desktop](captures/ledger-desktop.png) ·
  [narrow](captures/ledger-mobile.png)
- [Rune slate desktop](captures/rune-slate-desktop.png) ·
  [narrow](captures/rune-slate-mobile.png)
