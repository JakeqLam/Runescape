# Cross-Codebase Integration, Environmental Validation, and Continuous Learning

**Date:** 2026-12-25 (UTC)
**Branch:** `feature/opencvbot-login-handler` at base commit `1f2b590`
**Scope:** Recover and isolate prior login-handler work, compare the Vision Studio
RuneLite auth handler with the adapted OpenCVBot handler, validate against live
RuneLite observations, persist reproducible fixtures/knowledge/experiments, and
assess cross-codebase learning.

**Boundaries honored:** No credentials, tokens, session secrets, or authentication
stores were read. No authentication or live gameplay input was performed by the
agent during this validation run. Target Lens remains read-only; no merge, push,
stash drop, or destructive Git operation was performed. Runtime dependencies were
not expanded.

This file contains deliverables 1–13 from the assignment; see the mapping table.

| Deliverable | Section |
|---|---|
| 1. Repository recovery and integrity report | [1](#1-repository-recovery-and-integrity-report) |
| 2. Cross-codebase architecture comparison | [2](#2-cross-codebase-architecture-comparison) |
| 3. Environment capability map | [3](#3-environment-capability-map) |
| 4. Original versus adapted implementation assessment | [4](#4-original-versus-adapted-implementation-assessment) |
| 5. Environmental baseline results | [5](#5-environmental-baseline-results) |
| 6. Integration validation report | [6](#6-integration-validation-report) |
| 7. Diagnostic evidence and reproducible fixtures | [7](#7-diagnostic-evidence-and-reproducible-fixtures) |
| 8. Experiment ledger updates | [8](#8-experiment-ledger-updates) |
| 9. Knowledge registry updates | [9](#9-knowledge-registry-updates) |
| 10. Regression test results | [10](#10-regression-test-results) |
| 11. Final contribution diff | [11](#11-final-contribution-diff) |
| 12. Cross-codebase learning assessment | [12](#12-cross-codebase-learning-assessment) |
| 13. Recommended next steps | [13](#13-recommended-next-steps) |

---

## 1. Repository recovery and integrity report

### Verified repository state

- Repository root: `C:\Users\jlam2\code\Runescape`.
- Active branch: `feature/opencvbot-login-handler`, HEAD `1f2b590`
  (`ci: auto-merge branches into main and sync all branches`).
- `main`, `blam`, and `origin/main` were all at `1f2b590`; the feature branch was
  cut from that commit. `git merge-base --is-ancestor 1f2b590 HEAD` succeeded.
- Remote: `origin` -> `https://github.com/JakeqLam/Runescape.git`.
- Worktrees before recovery: the main worktree and
  `C:/Users/jlam2/code/Runescape-poc-recovery` on branch
  `recovery/other-agent-poc-2026-12-25` (also based on `1f2b590`).

### Preserved recovery checkpoints

| Ref | Exact commit hash | Contents (verified via `git stash show --name-status`) |
|---|---|---|
| `stash@{0}` | `340d85a1c364d0caeabcfdc70d4180a3cd74ae13` | `AGENTS.md`, POC phase-3 report/harness/experiments/knowledge changes, and the OpenCVBot login handler files |
| `stash@{1}` | `3ef12f12e0dd79c5c9e2cab982b1b7b232729280` | Earlier illumination-robustness POC result/analysis modifications |

Both stashes were left intact. The stashed mixed changes were restored with
`git stash apply 340d85a1c364d0caeabcfdc70d4180a3cd74ae13` into the dedicated
recovery worktree; the login-handler contribution files were removed from that
worktree so it contains only the other agent's POC modifications and untracked
POC READMEs.

### Ownership verification

- **Our intended contribution:** the OpenCVBot login/logout handler, CLI, GUI
  integration, tests, live fixtures/metadata, and this cross-codebase research
  record (report, experiment result records, knowledge entries, ledger entries).
- **Other agent's work:** preserved in
  `C:\Users\jlam2\code\Runescape-poc-recovery` on
  `recovery/other-agent-poc-2026-12-25` (POC backend test, phase-3 research
  report, experiments README/fixtures README, knowledge README/REPORT/registry,
  and three untracked experiment READMEs). `opencvbot/login.py` and
  `opencvbot/tools/login.py` are absent there.
- **Feature branch scope:** before this phase, staged files were exactly
  `AGENTS.md`, `opencvbot/README.md`, `opencvbot/gui.py`, `opencvbot/login.py`,
  `opencvbot/tests/test_gui.py`, `opencvbot/tests/test_login.py`, and
  `opencvbot/tools/login.py`. The newer login classifier/geometry edits,
  fixtures, and cross-codebase deliverables are added on top of those only.
- No file was intentionally overwritten, duplicated, or removed outside the
  recovery worktree's login-file cleanup. No merge, push, or stash drop was
  performed. The recovery worktree's newer 86-entry POC knowledge registry was
  not merged or overwritten; this branch updates the 67-entry baseline with
  cross-codebase entries.

---

## 2. Cross-codebase architecture comparison

### Implementations compared

- **Original Vision Studio implementation:** `POC/backend/app/runelite_auth.py`
  (with `POC/backend/app/input.py`, `POC/backend/app/services.py`,
  `POC/backend/app/interaction.py`, `POC/backend/app/windows.py`).
- **Adapted OpenCVBot implementation:** `opencvbot/login.py` (with
  `opencvbot/tools/login.py`, `opencvbot/gui.py`, `opencvbot/win32.py`,
  `opencvbot/antiban.py`, `opencvbot/background.py`,
  `opencvbot/plugin_feed.py`).

### Dimension-by-dimension comparison

| Dimension | Original Vision Studio | Adapted OpenCVBot | Evidence / disposition |
|---|---|---|---|
| Architecture & module ownership | Stateless functions operating on injected `AppServices` and window id/PID; POC owns capture, windows, input, interaction. | `LoginHandler` class owns optional capture/feed/mouse; standalone module consumed by CLI and Tk GUI; reuses OpenCVBot primitives. | Adapted to destination architecture. |
| Application entry points | FastAPI/backend route or service caller invokes `login(services, window_id, pid)` / `logout(...)`. | `LoginHandler.login/logout`, `login_window/logout_window`, `python -m opencvbot.tools.login`, GUI **Log in to game** button. | New entry points added in OpenCVBot. |
| Observation providers | `services.grab_client_area(services.windows(), window_id, pid)`; visual only. | `win32.WindowCapture(hwnd)`; optional `TargetFeed` snapshot hints; `win32.find_game_canvas`/`get_client_rect` geometry. | Adapted + new feed/geometry observation. |
| State detection | Normalized HSV colour-region fractions over canvas width; original 7 states. | Same region design and thresholds plus live play_now threshold and explicit `login_choice`; feed hints only fill unknown/connecting states. | Shared algorithm; adapted after live baseline evidence. |
| State-transition logic | Same Play Now -> lobby -> Click Here To Play; disconnect OK -> Play Now; minimap X -> logout panel -> logout; idempotent checks. | Same sequence and `steps` labels; rejects legacy login choice; typed result. | Mostly reused directly; one explicit state added. |
| Coordinate-system contract | `CLICK_RATIOS` fractions of detected canvas width × frame height; desktop = client bounds origin + local click; records client/desktop/image points. | Same ratios; geometry now resolved as `(origin_x, origin_y, canvas_w, canvas_h)` from fresh feed or AWT canvas child, then heuristic fallback; records client(canvas-local)/desktop points. | Adapted; fixed baseline live geometry error. |
| Input abstraction boundary | Requires armed, non-dry-run `services.input`; moves physical desktop pointer then clicks via `InputManager.perform`, `bring_window_to_front`, retries foreground loss. | `HumanMouse` (foreground-gated) or `BackgroundMouse` (posted window messages), custom guard/focus callback, two attempts per click, stop-aware. No dry-run/armed flag in this module. | Adapted to OpenCVBot input layer; original explicit armed safety is destination-specific. |
| Timeout & error handling | `RuneLiteAuthError`; deadline polling; `InputError` for arming/foreground. | `LoginError`; deadline polling reports last state; click failure/abort error; optional feed read errors swallowed. | Equivalent intent, adapted error type. |
| Cancellation | No stop event; only timeout. | Optional `stop_event` checked before observation/click/wait; CLI F12 guard; GUI sets stop on close. | New capability in adapter. |
| Idempotency | Returns `already_done=True` when in game / already logged out / logout panel. | Same behavior; closes logout panel for login, returns already_done at Play Now for logout. | Reused. |
| Resource cleanup | No persistent resources in auth module; capture owned by `AppServices`. | `close()` closes injected/owned capture; context manager (`__enter__/__exit__`); wrappers use `with`. | New lifecycle ownership in adapter. |
| Logging & diagnostics | Returns dict with `window_id`, `pid`, `final_state`, clicks (client/desktop/image), steps, elapsed_ms; relies on service logs. | Returns `LoginResult` dataclass (action, final_state, already_done, clicks, steps, elapsed_ms, ok) with summary; no module logger. | Adapted typed result; slightly less window/image detail. |
| Testability | POC tests use `FakeServices`, `FakeInput`, `FakeWindows`; require armed input. | Tests use injected capture/mouse/feed/clock/sleep/guard/focus and hashed real fixtures; 12 login tests plus full suite. | Directly adapted to DI-friendly handler. |
| Dependency requirements | `cv2`, `numpy`, POC `input`/`services`/`windows` stack. | `cv2`, `numpy`, stdlib, existing OpenCVBot modules only; no new runtime dependency. | Adapted; dependency set not expanded. |

### Reuse / adaptation / reimplementation / omission / new discovery

- **Directly reused:** `CLICK_RATIOS` values (`disconnect_ok`, `play_now`,
  `lobby_play`, `minimap_x`, `logout`), `REGIONS` fractions,
  colour-fraction feature approach, state priority order, login/logout flow
  steps, idempotency semantics, timeout/polling defaults (20 s / 0.25 s), and
  the 5000 ms logout settle default.
- **Adapted to destination architecture:** capture and window geometry,
  humanised mouse input, foreground/stop guards, the result object/dataclass,
  exception type, cleanup lifecycle, feed-hint integration, and CLI/GUI
  integration.
- **Reimplemented:** no parallel auth state machine or duplicate input/capture
  layer; the adapted module imports existing OpenCVBot primitives. The live
  fixture extractor/metadata helper was ad-hoc analysis, not runtime code.
- **Omitted:** POC's FastAPI/service ownership, `InputManager` armed/dry-run
  contract, `bounds`/`image` duplicate click fields, and POC's foreground-error
  string-specific retry path (OpenCVBot uses its own guard/retry model).
- **Newly discovered / added:** live Play Now sparse-yellow threshold,
  explicit legacy `login_choice` state and manual-auth error, preference for
  runtime AWT canvas geometry over frame-width sidebar heuristic, and optional
  Target Lens feed hints that never override a direct visual state.

### Cross-codebase knowledge transfer

Existing POC findings were reused before adding code: the manual Jagex
authentication boundary and developer-mode/jagexauth launch findings
(`docs/RUNELITE_AUTH_DEV_MODE.md`), the read-only loopback bridge contract and
login-screen snapshot validation (`docs/RUNELITE_BRIDGE_POC.md`), and the
OpenCVBot invariants in `AGENTS.md`. This prevented credential handling,
avoided rebuilding the bridge, and identified the already-loaded read-only
bridge at `127.0.0.1:8765` as the structured observation interface.

---

## 3. Environment capability map

| Interface | Purpose | Location / entry point | Data contract | Dependencies | Availability (verified) | Known limitations | Validation evidence |
|---|---|---|---|---|---|---|---|
| Normal RuneLite client | Primary real client on launcher/Jagex auth | PID `42976`, `RuneLite.exe`, title `RuneLite - AzDestroy0r` | Window/client rect + screen frames | RuneLite launcher 2.7.5, client 1.13.10 | **Operational** at Jagex-authenticated **Play Now** screen; client `2,4,940x609`, canvas `6,31,901x578` | Not developer mode; no Vision Studio bridge response; not equivalent to dev window | `win32` enumeration, capture, `login_observations.json`, screenshot metadata |
| Developer-mode RuneLite client | Primary integration environment with sideloaded plugins | PID `33620`, `javaw.exe`, title `RuneLite`; launched via `runelite_plugin/run_dev.ps1` | Window/client rect + frames + plugin outputs | Bundled JRE, cached RuneLite jars, sideloaded `target-lens.jar` + `vision-studio-bridge.jar` | **Operational** at legacy **New User / Existing User** login screen; client `54,139,804x534`, canvas `58,166,765x503` | Currently not authenticated to Jagex account; legacy login choice cannot be entered by handler; Target Lens feed absent | Process/window check, frame capture, bridge `/state`, client log |
| Target Lens plugin (structured JSON feed) | Read-only enemy/object/player/game-state snapshots (≤20 Hz) | `runelite_plugin/src/main/java/targetlens/TargetLensPlugin.java`; output `%USERPROFILE%\.runelite\target-lens.json` | JSON schema parsed by `opencvbot/plugin_feed.py` (`FeedSnapshot`) | Sideloaded jar loaded by dev client; profile config `target-lens-*` | **Plugin started** (`Target Lens starting`, 14:07:22 CST), configured output path correct, **feed file absent** at login screen; **not operational for login observation** | Source samples/marks dirty on `ClientTick`; login-screen non-delivery hypothesis unverified; no plugin error logged | `client.log` lines 11432/11448, profile properties grep, filesystem search, `TargetLensPlugin` source |
| Vision Studio read-only bridge | Loopback structured state/events | `http://127.0.0.1:8765/health`, `/state`, `/events`; `POC/runelite-plugin/.../VisionStudioBridgePlugin.java` | JSON schema 1: sequence, game_state, logged_in, timestamp_ms, canvas (width/height/screen), player/NPC/events | Dev mode + sideloaded bridge jar | **Operational and fresh**: `ok=true`, sequence `1817`, age ~65 ms; `/state` `LOGIN_SCREEN`, `logged_in=false`, canvas `765x503` at `58,166` | Only on dev-mode client; payload limited/minimap etc. omitted; not bound to a specific window in current parser | `/health` and `/state` JSON queries on 2026-12-25; prior POC in-game validation records |
| Win32 capture & geometry | Frame capture, client/canvas rectangles | `opencvbot/win32.py`: `WindowCapture`, `find_game_canvas`, `get_client_rect`, `_enumerate_windows` | `(hwnd, x, y, w, h)` tuples; BGR frame array | Windows + existing OpenCV/NumPy | **Operational** on both clients; exact canvas child found for both | Canvas child discovery relies on AWT child hierarchy; minimized/other apps may differ | Live capture shapes and geometry printed in experiment record |
| Application/plugin logs | Startup/error diagnosis | `%USERPROFILE%\.runelite\logs\client.log` | Timestamped text lines | RuneLite client logging | **Operational** (read-only tail/grep) | Shared log across client runs; historical entries from other sessions exist | Log lines for plugin startup; no Target Lens errors |
| RuneLite profile config | Persisted plugin settings | `%USERPROFILE%\.runelite\profiles2\*.properties`, `profiles.json` | Java properties key/value | RuneLite profiles | **Operational** (read-only selected `target-lens` keys) | Secrets/session stores explicitly not inspected | Matched `target-lens.outputPath`, `writeIntervalMs=50` |
| OpenCVBot login CLI/GUI | Human/operator entry points for handler | `python -m opencvbot.tools.login`; GUI **Log in to game** button (`opencvbot/gui.py`) | Arguments/result `LoginResult` summary; Tk status label | Existing runtime only | **Code/test verified**, no live click sent during this run | Requires foreground/human operation and game already running; never launches RuneLite or handles Jagex credentials | Unit/GUI tests and code inspection |
| Offline test harnesses & fixtures | Reproducible baseline/regression | `opencvbot/tests/test_login.py`, `POC/backend/tests/test_runelite_auth.py`, `opencvbot/tests/fixtures/`, `POC/experiments/harness/` | Pytest tests, hashed PNG fixtures + metadata JSON, knowledge/experiment schemas | Existing dev dependencies | **Operational**: OpenCVBot 156 passed; POC auth 15 passed; POC harness 25 passed / 1 pre-existing failure | POC harness assertion is stale for committed phase-3 experiments | Pytest/Ruff/validator commands in sections 7/10 |
| POC read-only bridge client | Python bridge snapshot consumer | `POC/backend/app/runelite_bridge.py` | StateProvider-style fetchers | POC venv + HTTP loopback | **Available** (used only by inspection; not imported into offline auth validation) | POC-root ownership; not required for frame classifier work | Source/docs inspection; bridge JSON verified directly |

**Equivalence caveat:** the normal launcher window and developer-mode window
are **not equivalent environments**. The normal client is Jagex-authenticated
and at Play Now but lacks dev plugins/bridge; the developer-mode client has the
read-only plugins but sits at the legacy login-choice screen and lacks the
Target Lens JSON feed. Both comparison implementations were therefore evaluated
on the same two real captured frame fixtures and each process's own geometry,
not on two identical client configurations.

---

## 4. Original versus adapted implementation assessment

| Aspect | Original (`POC/backend/app/runelite_auth.py`) | Adapted (`opencvbot/login.py`) | Assessment |
|---|---|---|---|
| Core state machine | Play Now / disconnect / lobby / in-game / logout panel; ratios & regions | Same flow/ratios; adds `login_choice`; rejects unsupported state clearly | Adapted implementation retains proven flow and handles a real observed screen without unsafe clicking. |
| Live screen accuracy | **0/2** expected classifications on real fixtures (Play Now -> `disconnected`; legacy choice -> `connecting`) | **2/2** expected classifications after fix | Adapted fix accepted with reproduced live evidence. Original code was not modified (owned by other agent/POC). |
| Canvas geometry | Frame-width dark-sidebar heuristic returned 940 vs 901 and 804 vs 765 (+39 px) | Prefers fresh feed geometry, then real AWT canvas child; heuristic fallback; exact on both live windows | Adapted geometry contract is materially more reliable on live RuneLite windows. |
| Coordinate contract | Ratios × detected canvas width/frame height; client/desktop/image click points | Ratios × actual canvas width/height plus actual canvas screen origin; client(canvas)/desktop points | Both consistent internally; adapted points map to exact AWT canvas origin/ratios. Baseline heuristic click errors observed. |
| Input safety boundary | Explicit armed/non-dry-run input gate; bring-to-front and foreground retry; no stop event | Guard/focus + stop_event; HumanMouse foreground default or BackgroundMouse; cleanup context manager; no armed flag | Different safety models; adapted fits OpenCVBot, original fits Vision Studio. Neither is universally superior. |
| Observation composition | Visual frames only | Visual primary + fresh feed hint for unknown/connecting; direct visual state wins | Adapted avoids transient feed overriding rendered state; structured-vs-visual parity remains unvalidated because feed absent at login. |
| Cancellation & cleanup | Timeout only; resources owned by services | `stop_event`, F12/close guard; capture `close()` via context manager | New adapter capability tested offline. |
| Diagnostics | Dict includes window_id, pid, image + client/desktop click points, steps | Typed `LoginResult` with summary; clicks omit image/bounds duplicate; steps include settle/initial/reached | Adapted diagnostics are cleaner typed Python API; original retains more raw target metadata. |
| Tests | 15 POC auth tests passed, synthetic only | 12 login tests including 2 real fixtures + geometry test; full 156 passed | Both pass offline suites; real fixtures closed a blind spot in shared synthetic test assumptions. |
| Dependencies | POC service/input stack | Existing OpenCVBot modules only; no new dependency | Adapted without expanding runtime dependency surface. |

**Conclusion:** Neither implementation is dismissed. The original defines the
reusable auth screen contract and POC safety semantics; the adapted version is
the correct OpenCVBot integration and needed two evidence-driven corrections
(live state classification and runtime canvas geometry). Full end-to-end live
transition superiority remains unproven (see limitations).

---

## 5. Environmental baseline results

### Live observations (captured 2026-12-25)

| Item | Normal client | Developer-mode client |
|---|---|---|
| Process | PID `42976` (`RuneLite.exe`) | PID `33620` (`javaw.exe`) |
| Window title | `RuneLite - AzDestroy0r` | `RuneLite` |
| Visible screen | Jagex-authenticated **Play Now / Welcome to RuneScape / character name** | Legacy **New User / Existing User** login choice |
| Client rect | `2,4,940x609` | `54,139,804x534` |
| Real AWT canvas rect | `6,31,901x578` | `58,166,765x503` |
| Captured frame shape | `609x940x3` | `534x804x3` |
| Plugins | None verified; bridge not available | `target-lens.jar` + `vision-studio-bridge.jar`; bridge healthy/fresh |
| Target Lens feed | Not applicable/present | `.runelite/target-lens.json` **absent** despite startup log |

Sanitized fixtures and SHA-256 hashes are recorded in
`opencvbot/tests/fixtures/login_observations.json`; the normal Play Now frame
had the character name in the title bar and under Play Now removed before
commit. Raw captures remain in the temporary directory only.

### Baseline vs fixed implementation on the same live fixtures

| Fixture | Expected | Original baseline result | Adapted fixed result | Original canvas width (error) | Fixed geometry | Original play click (desktop/client origin) | Fixed play click (desktop/canvas origin) |
|---|---|---|---|---|---|---|---|
| `login_play_now_live.png` | `play_now` | `disconnected` | `play_now` | `940` (+39 px) | `6,31,901x578` (0 px error) | `(472,323)` | `(456,333)` |
| `login_choice_live.png` | `login_choice` | `connecting` | `login_choice` | `804` (+39 px) | `58,166,765x503` (0 px error) | `(456,418)` | `(440,429)` |

Key measured colour features (baseline canvas width -> actual canvas width):

- Play Now fixture: `welcome.yellow` was `0.0006` at the heuristic width
  (threshold `0.01`), `0.0007` at the real width; `play.white=0.0325/0.0339`.
  The live Play Now title text is much sparser in yellow than the synthetic
  fixture, explaining the false `disconnected` result.
- Legacy choice fixture: `play.yellow=0.0307/0.0323`, `play.white=0.0026/0.0032`,
  `lobby.white=0.1041/0.1092`, brightness ~120; this is a bright yellow-choice
  screen with no white Play Now button, not an in-progress connection.
- Bridge observation at the same dev session: `/health` `ok=true`, sequence
  `1817`, snapshot age ~65 ms; `/state` `LOGIN_SCREEN`, `logged_in=false`,
  canvas `765x503`, screen `(58,166)`.

### Observations vs interpretations

- **Observed:** the two frame/state/geometry mismatches above; bridge freshness;
  Target Lens startup log and file absence; process/window rectangles; feature
  fractions; test counts.
- **Interpreted:** the frame-width heuristic fails because live sidebar/chrome
  is ~39 px rather than the synthetic 273 px; the legacy screen should be an
  explicit unsupported state; the Target Lens absence may be due to
  `ClientTick` sampling not running on the unauthenticated login screen (recorded
  as an unconfirmed hypothesis, not fact).

---

## 6. Integration validation report

### Scenario coverage matrix

| Scenario | Coverage | Evidence / disposition |
|---|---|---|
| Initial login screen (legacy New User/Existing User) | **Live observed** | Real fixture/PID 33620; adapted returns `login_choice` and refuses manual-auth-needed screen; original baseline returns `connecting`. |
| Jagex-authenticated character selection / Play Now | **Live observed** | Real fixture/PID 42976; adapted returns `play_now` with exact geometry; original baseline returns `disconnected`. |
| Connecting | Synthetic/offline only | Unit fixture classifier test passes; no live connecting frame captured. |
| Lobby | Synthetic/offline only | Unit flow test validates transition/click point; no live lobby frame. |
| Logged-in / in-game | Synthetic/offline only for auth module | Auth classifier/step tests pass; prior POC bridge in-game logs exist for unrelated bridge validation, not this handler live run. |
| Disconnected dialog | Synthetic/offline only | Recovery step/click test passes (OK -> Play Now). |
| Logout panel | Synthetic/offline only | Close/add/remove panel flow tests pass. |
| Return to login screen | Synthetic/offline only | Logout test reaches `play_now`; no live click sequence. |
| Unknown/unexpected state | Offline tested | `unknown` raises `Cannot start login`; legacy choice raises explicit manual-auth error. |
| Missing observations | Offline/live tested | Missing Target Lens feed tolerated (`_read_feed` returns None; baseline live ran with feed absent). |
| Stale observations | Offline tested | `TargetFeed(max_age=5.0)` + visual priority; fake feed tests cover feed hints; no live stale-feed capture. |
| Contradictory visual/structured observations | Offline tested | Visual direct states win over feed; feed only fills unknown/connecting; logout panel visual still wins when feed says logged in. |
| Application cancellation | Offline tested | Stop-event before/during wait/click raises abort error; GUI/CLI guard integration tested. |
| Resource cleanup | Offline tested | Context manager closes capture; wrapper functions use context; test verifies close path. |

### Evaluation against assignment criteria

- **State-classification accuracy:** baseline original 0/2 live fixtures;
  adapted fixed 2/2 live fixtures; synthetic all-state coverage remains green.
- **Observation freshness:** bridge fresh (~65 ms) on dev client; Target Lens
  feed unavailable/absent at login; missing-feed fallback works.
- **Visual vs structured consistency:** not fully testable live because Target
  Lens file absent; bridge `/state` agrees with visual legacy login state
  (`LOGIN_SCREEN`/not logged in) and geometry canvas `765x503` at `58,166`
  matches `win32.find_game_canvas`. Feed-hint precedence/contradiction covered
  offline.
- **State-transition recognition:** offline flows cover all transitions;
  human-operated live transitions were not performed (blocked/not requested
  during this autonomous run).
- **Coordinate consistency:** real windows map to exact AWT canvas child rects;
  baseline heuristic had +39 px width error; fixed play-click points derive
  from actual canvas origin/size.
- **Diagnostic completeness:** typed result has action/final state/already_done/
  clicks/steps/elapsed/ok; original dict includes window/pid/image. Neither
  module has structured logging; step/click records suffice for diagnostics.
- **Error reporting:** both report timeout last state, unknown state, click
  failure; adapted adds explicit legacy-auth message and stop-abort error.
- **Resource lifecycle:** adapted close/context manager tested; original
  stateless services own capture lifecycle.

### Deficiency dispositions

| Deficiency | Disposition | Evidence |
|---|---|---|
| Live Play Now / legacy-choice misclassification | **Accepted fix** | `crosscode-login-handler-v1`: 0/2 -> 2/2 real fixtures; full suite green |
| Frame-width sidebar heuristic geometry error (+39 px) | **Accepted fix** | Runtime canvas geometry preferred; exact geometry and click coordinate test/live re-check |
| Target Lens JSON missing at login screen | **Blocked/deferred** | `crosscode-environment-observations-v1`; plugin source/log/file evidence; hypothesis `XC-HYP-001`, follow-up `XC-Q-001` |
| Full live transition sequence / human-operated parity | **Blocked on human participation** | `XC-LIM-001` / `XC-Q-002`; no input/auth sent by agent |
| POC experiment-harness assertion mismatch | **Pre-existing, not this regression** | See section 10 |

**Note:** no live hover/click input was sent during this validation run;
play-click coordinate changes are measured from live geometry and validated by
offline tests, not by clicking the client.

---

## 7. Diagnostic evidence and reproducible fixtures

### Fixtures

| File | Dimensions | SHA-256 | Observed/expected state | Sanitization |
|---|---|---|---|---|
| `opencvbot/tests/fixtures/login_play_now_live.png` | `940x609` | `1f59aae5b52fd0bb8f58b3a08721abc983f126345acec4f169468633c1766ffa` | `play_now` | Title-bar character name and yellow character name under Play Now filled/removed |
| `opencvbot/tests/fixtures/login_choice_live.png` | `804x534` | `b41f26ee3343aa01bdbd57850c1dc5f25231b16567114f59b0f65950e44218b9` | `login_choice` | None (no private text observed) |

Metadata (`opencvbot/tests/fixtures/login_observations.json`) records source,
PID/window title, client/canvas rects, expected state, sanitization notes,
dimensions and hashes. A test verifies hashes/dimensions/classification so
fixture drift fails regression.

### Reproduction commands

```powershell
# OpenCVBot login unit + live-fixture tests
uv run --locked ruff format opencvbot
uv run --locked ruff check opencvbot --no-cache --output-format concise
uv run --locked pytest -q opencvbot/tests/test_login.py
uv run --locked pytest -q opencvbot/tests

# Original POC auth tests (POC venv)
cd POC
.\.venv\Scripts\python.exe -m pytest -q backend/tests/test_runelite_auth.py

# Knowledge registry validation and report generation
.\.venv\Scripts\python.exe -m experiments.harness knowledge validate --registry experiments/knowledge/knowledge.json
.\.venv\Scripts\python.exe -m experiments.harness knowledge report --registry experiments/knowledge/knowledge.json --output experiments/knowledge/REPORT.md
```

### Persisted diagnostic experiment records

- `POC/experiments/crosscode_login_validation_v1/results/latest.json` +
  `README.md` (`experiment.id = crosscode-login-handler-v1`): baseline/fixed
  fixture classifications, geometry, click points, test results, acceptance
  criteria.
- `POC/experiments/crosscode_environment_observations_v1/results/latest.json` +
  `README.md` (`experiment.id = crosscode-environment-observations-v1`): live
  window/process/canvas geometry, bridge health/state, plugin/log/profile
  evidence, Target Lens absence, non-equivalence caveat.
- Raw captures in `C:\Users\jlam2\AppData\Local\Temp\opencode\crosscode_*.png`
  are non-committed session evidence; sanitized hashed fixtures are committed
  for replay.

---

## 8. Experiment ledger updates

Five append-only records were added to `POC/logs/experiments.jsonl`
(git-ignored, existing schema v1), taking the ledger from 17 to 22 records:

| Experiment ID | Status | Summary |
|---|---|---|
| `OBSERVE-crosscode-repo-recovery-integrity` | accepted | Verified branch/stash/worktree isolation and feature scope. |
| `OBSERVE-crosscode-environment-interfaces` | accepted | Verified live normal/dev windows, geometry, bridge freshness, Target Lens absence, logs/config. |
| `OBSERVE-crosscode-login-live-baseline` | accepted | Captured real frames/fixtures; measured 0/2 baseline classifications and +39 px geometry error. |
| `FIX-crosscode-login-classification-and-canvas-geometry` | accepted | Fixed thresholds/login_choice/geometry; 2/2 live fixtures, 156 OpenCVBot tests, Ruff clean, 15 POC auth tests. |
| `DIAGNOSE-target-lens-login-feed-absent` | inconclusive | Feed absent despite startup log; ClientTick hypothesis not confirmed; plugin not modified. |

The ledger retains negative/inconclusive evidence; no earlier records were
rewritten or deleted.

---

## 9. Knowledge registry updates

Updated the existing `POC/experiments/knowledge/knowledge.json` (67 -> **77
entries**) using the existing schema/validator, added 10 scoped `XC-*` entries,
regenerated `POC/experiments/knowledge/REPORT.md`, and updated
`POC/experiments/knowledge/README.md`.

| Entry | Type | Purpose |
|---|---|---|
| `XC-RF-001` | research_finding | Architecture reuse/adaptation map between original and adapted handlers. |
| `XC-RF-002` | research_finding | Prior bridge/auth/environment knowledge reused; destination primitives reused. |
| `XC-VAL-001` | validated_finding | Live fixtures exposed baseline failures; adapted fix classifies both with exact geometry (links both new experiments). |
| `XC-VAL-002` | validated_finding | Target Lens feed absent at login while bridge fresh; visual path required. |
| `XC-FAIL-001` | failed_approach | Synthetic auth frames/frame-width heuristic failed live transfer. |
| `XC-ADR-001` | architectural_decision | Runtime canvas geometry preference + explicit legacy login choice. |
| `XC-LIM-001` | known_limitation | Live coverage only two login states; no human transition sequence; environments non-equivalent. |
| `XC-HYP-001` | hypothesis | Target Lens may not sample/flush on login screen due to ClientTick-only subscription (unconfirmed). |
| `XC-Q-001` | open_question | Should Target Lens publish login-screen snapshot from startup/BeforeRender read-only? |
| `XC-Q-002` | open_question | Do accepted click coords/flows succeed under human-operated transition sequence? |

Validation result:

```json
{
  "valid": true,
  "entry_count": 77,
  "type_counts": {
    "research_finding": 16,
    "algorithm_description": 8,
    "hypothesis": 6,
    "validated_finding": 8,
    "failed_approach": 4,
    "known_limitation": 11,
    "architectural_decision": 10,
    "open_question": 14
  },
  "experiment_ids": [
    "color-distance-v1",
    "color-generalization-v1",
    "crosscode-environment-observations-v1",
    "crosscode-login-handler-v1",
    "illumination-robustness-v1"
  ]
}
```

Concurrent work note: the other agent's uncommitted recovery registry contains
86 entries (`HYP-006/007`, `VAL-007..013`, `FAIL-004/005`, `LIM-011..013`,
`ADR-010`, `Q-013..016`). It was preserved in the recovery worktree, not
overwritten or merged; our `XC-*` IDs deliberately avoid those numeric ranges.

---

## 10. Regression test results

| Command | Result | Classification |
|---|---|---|
| `uv run --locked ruff check opencvbot --no-cache --output-format concise` | **All checks passed** | Clean |
| `uv run --locked pytest -q opencvbot/tests/test_login.py` | **12 passed** | Clean (includes 2 real fixtures, metadata hash test, geometry preference/click test) |
| `uv run --locked pytest -q opencvbot/tests` | **156 passed**, 0 failed, 0 skipped | Clean |
| `POC\.venv\Scripts\python.exe -m pytest -q backend/tests/test_runelite_auth.py` | **15 passed** | Original implementation unchanged/green |
| `POC\.venv\Scripts\python.exe -m pytest -q backend/tests/test_experiment_harness.py backend/tests/test_runelite_auth.py` | **25 passed, 1 failed** | Failure is **pre-existing**: at HEAD `discover_experiment_ids()` already returned `['color-distance-v1', 'color-generalization-v1', 'illumination-robustness-v1']` while the test asserts `== ['color-distance-v1']`; committed phase-3 experiment results caused the stale assertion before our additions. Our two new experiment JSONs add IDs but do not introduce the mismatch. Unrelated test was not modified. |
| Knowledge validator | **valid=true, 77 entries, 5 experiment IDs** | Clean |
| `opencvbot\build_exe.ps1` | **Built `dist\OSRS OpenCV Bot.exe` (67.8 MB, rc=0)** | Clean; Target Lens Java rebuild skipped because `javac` was not available, so existing bundled plugin jars were reused with unchanged SHA-256 hashes |

No new failures/regressions introduced; zero skipped in the OpenCVBot suite.
The POC pre-existing mismatch is documented rather than hidden.

---

## 11. Final contribution diff

Intended contribution files staged on `feature/opencvbot-login-handler` (no
commit/merge/push):

- Login handler/UI/CLI/docs: `AGENTS.md`, `opencvbot/README.md`,
  `opencvbot/gui.py`, `opencvbot/login.py`, `opencvbot/tests/test_gui.py`,
  `opencvbot/tests/test_login.py`, `opencvbot/tools/login.py`.
- Real live fixtures/metadata: `opencvbot/tests/fixtures/login_play_now_live.png`,
  `opencvbot/tests/fixtures/login_choice_live.png`,
  `opencvbot/tests/fixtures/login_observations.json`.
- Cross-codebase deliverables: this report,
  `POC/experiments/crosscode_login_validation_v1/{README.md,results/latest.json}`,
  `POC/experiments/crosscode_environment_observations_v1/{README.md,results/latest.json}`,
  updated `POC/experiments/knowledge/{knowledge.json,REPORT.md,README.md}`.
- Ledger update: `POC/logs/experiments.jsonl` (git-ignored, 5 appended records).

`opencvbot/login.py` and `opencvbot/tests/test_login.py` contain the live
classification/geometry follow-up on top of the previously staged handler.
No other-agent POC changes were imported into this branch. Exact cached diff
stat is available via `git diff --cached --stat`; nothing was committed or
pushed.

---

## 12. Cross-codebase learning assessment

### Reuse and transfer outcomes

- **Successfully reused:** POC auth state machine/ratios/regions, POC bridge
  and developer-mode auth findings (`RF-013`, `RF-014`, `ADR-009`), OpenCVBot
  `win32` capture/canvas geometry, humanised/background mouse backends,
  `TargetFeed`, and existing fixtures/knowledge/ledger infrastructure.
- **Assumptions that failed:** that synthetic auth frame geometry and
  colour thresholds transfer to real RuneLite windows; that `detect_canvas_width`
  reliably excludes the live sidebar/chrome; that a logged plugin-start means
  its JSON feed is operationally present; that the two running windows are
  equivalent test environments.
- **Capabilities requiring adaptation:** observation provider integration,
  input guard/stop lifecycle, geometry origin/contract, typed result, capture
  cleanup, explicit legacy-auth state, and offline testability via injection.
- **Destination capabilities preventing unnecessary development:** existing
  OpenCVBot capture/window/input/feed modules removed any need to port POC's
  service/input stack; existing read-only bridge and docs avoided new
  instrumentation/auth automation; existing knowledge/harness structures
  avoided creating competing systems.
- **Mistakes avoided through retained knowledge:** treating plugin logs as feed
  proof was checked before claiming structured parity; credentials/session
  stores remained untouched; synthetic-only green tests were not accepted as
  environmental proof; other-agent POC work was isolated rather than overwritten.

### New transferable engineering principles

1. **Real-observation fixtures are regression tests, not just evidence.** Two
   sanitized live frames caught failures that all synthetic tests missed.
2. **Runtime geometry is authoritative for coordinate contracts.** Prefer
   observed AWT/feed geometry over image-width heuristics; keep heuristics as
   explicit offline fallback.
3. **Unsupported authentication screens should fail explicitly, not map to an
   in-progress state.** `login_choice` prevents misdirected clicks.
4. **Presence of code/plugin artifacts does not equal operational capability.**
   Validate freshness, output existence, logs, and configuration per interface.
5. **Separate implementation success from environmental validation.** Passing
   suites establish regression safety; only live observations establish live
   screen correctness, and only a human-operated transition validates the
   end-to-end flow.
6. **Declare environmental non-equivalence.** Comparing two clients requires
   recording plugin/auth/resolution differences rather than claiming parity.

### Methodology metrics (qualitative + measured where available)

- **Knowledge reuse:** existing POC docs/registry findings and destination
  modules reused; no duplicate auth/bridge/knowledge system created.
- **Adaptation effort:** two runtime/test files revised after baseline
  (`opencvbot/login.py`, `opencvbot/tests/test_login.py`) plus 3 fixture/metadata
  files and documentation/knowledge records.
- **Experiments:** 5 appended ledger records (4 accepted observations/fix, 1
  inconclusive diagnosis); 2 persisted experiment result JSON documents; 1
  retained failed approach (`XC-FAIL-001`). No rejected experiment requiring
  rollback; no speculative continuation beyond evidence-supported fixes.
- **Human interventions:** 0 new interventions during this run (two live client
  windows were already prepared); live account authentication/transitions were
  intentionally not automated. Remaining live questions require human
  participation.
- **Regression results:** 156 OpenCVBot passed/0 skipped; 12 login tests passed;
  15 POC auth tests passed; 1 pre-existing POC harness assertion failure
  documented, not introduced.
- **Unnecessary code churn:** localized changes only; no new dependency, no
  unrelated refactor, no plugin/config changes, no merge/push/stash drop.
- **Environmental validation coverage:** 2/2 available real login-screen
  fixtures across both implementations; 2 live windows geometry-validated;
  0/6 multi-step live transitions human-operated during this run; structured
  feed path unavailable live at login.
- **Reproducibility:** hashed PNG fixtures + metadata, persisted JSON results,
  CLI reproduce commands, knowledge validator links.
- **Remaining technical debt:** Target Lens login-screen snapshot gap; lack of
  human-operated live transition evidence; multi-client feed-geometry binding
  not guarded; POC harness stale assertion needs owner coordination; Java
  plugin compilation/JDK is unavailable in this environment (existing jar
  reused) and the rebuilt exe still needs a human-supervised smoke test.

---

## 13. Recommended next steps

1. **Human-operated end-to-end capture (highest value):** with manual Jagex
   authentication and a dev-mode client, human-operate Play Now -> lobby ->
   in-game -> minimap X -> logout panel -> Play Now while capturing timestamped
   frames, bridge `/state`, and logs; compare original vs adapted
   classification/coordinates/cleanup on equivalent captures. Keep credentials
   untouched by tooling.
2. **Fix Target Lens login-screen feed in an isolated change:** test an initial
   read-only snapshot in `startUp` or a `BeforeRender` fallback publication
   while retaining ≤20 Hz client-thread constraints; rebuild/install jar in a
   separate change set, restart dev client, verify fresh `target-lens.json` at
   login screen, then re-run structured-vs-visual parity checks.
3. **Expand real-state fixtures:** collect sanitized frames for connecting,
   lobby, in-game, disconnected, logout panel and return-to-login; add them to
   `login_observations.json`/tests so all states have real regression anchors.
4. **Guard multi-client feed/geometry binding:** once Target Lens feed works at
   login, verify snapshot canvas/geometry belongs to the handler's `hwnd`
   (e.g., containment in client rect) before trusting it when multiple clients
   run.
5. **Coordinate POC knowledge/test ownership:** merge `XC-*` entries with the
   recovery worktree's newer 86-entry registry without overwriting, and have
   the POC owner update the stale `test_experiment_harness.py` expected
   experiment-ID assertion (or make it assert inclusion rather than exact
   single ID).
6. **Shipping validation:** the local frozen exe was rebuilt in this run with
   `opencvbot\build_exe.ps1`; perform a human-supervised smoke test of its
   **Log in to game** flow. If Java changes are added later, provide a JDK 11+
   (`TARGET_LENS_JDK`) so the plugin build/install step also runs.
7. **Original POC handler follow-up (only if authorized):** optionally backport
   the live Play Now threshold/geometry insight to `POC/backend/app/runelite_auth.py`,
   with explicit ownership coordination and real-frame tests; do not modify the
   other agent's implementation unilaterally.

---

## Addendum (2026-12-26): Live login/logout validation follow-up

After the initial report, live human-authenticated developer-client testing was
run with Target Lens loaded (PID `20888`, developer mode, stretched fixed
layout: physical AWT canvas `1051x713` vs Target Lens logical canvas `765x518`).

### Observations and root causes discovered live

1. **Feed geometry vs physical canvas:** once `target-lens.json` went live, the
   handler preferred the feed's logical `765x518` canvas over the actual AWT
   canvas child `1051x713`, causing lobby/logout misclassification and wrong
   click coordinates. **Fix accepted:** prefer the real AWT canvas child on
   Windows, use the fresh feed only as fallback, retain the frame heuristic last.
2. **Fixed-layout logout button:** the bottom-right **door tab** in the OSRS tab
   row opens the logout panel (`logout_door` ratio calibrated at `0.842, 0.962`);
   the old top-right `minimap_x` target is retained only as a fallback.
3. **Logout panel red button:** the live stretched layout puts **Click here to
   logout** in a different region than the synthetic/old fixed view; calibrated
   `logout_button` detection region `(0.74, 0.80, 0.96, 0.93)` and `logout`
   click ratio `(0.841, 0.863)`.

### Live validation results (adapted handler)

| Flow | Result | Steps / clicks | Time |
|---|---|---|---:|
| Disconnected dialog -> Play Now -> lobby -> in_game | **passed** | dismiss disconnect, Play Now, Click Here To Play (3 clicks) | 11.39s |
| Lobby -> in_game | **passed** | Click Here To Play (1 click) | 1.17s |
| Play Now -> lobby -> in_game | **passed** | Play Now, Click Here To Play (2 clicks) | 8.07s |
| Logout from already-open logout panel -> Play Now | **passed** | Click here to logout (1 click) | 1.60s |
| Full logout from in_game (`settle_ms=1000`) -> Play Now | **passed** | logout door desktop `(1030,918)` -> Click here to logout `(1029,847)` (2 clicks) | 3.14s |

Post-logout validation: visual classifier `play_now`; bridge `/state`
`LOGIN_SCREEN`, `logged_in=false`, `player=null`; Target Lens feed becomes
stale/missing after its max-age window. Post-login validation: bridge
`LOGGED_IN`, `player=AzDestroy0r`, live feed populated with goblins.

### Additional regression/knowledge updates

- `opencvbot/tests/test_login.py`: now **13 passed** (added runtime-canvas
  precedence assertion over feed logical geometry and updated logout
  door/panel/ratio assertions).
- Full OpenCVBot suite after changes: **155 passed, 1 skipped** (environment-
  dependent live-window test skipped); Ruff clean.
- Ledger appended: `VALIDATE-crosscode-login-logout-live` (accepted); ledger
  now 23 records.
- Knowledge registry: added **`XC-VAL-003`** (live adapted login/logout flow
  validated after fixes), linked to `crosscode-login-handler-v1` and
  `crosscode-environment-observations-v1`; registry now **78 entries**, valid.
- Remaining limits: original POC handler was not modified; validation is on one
  developer-client stretched fixed layout; additional display scales/resizable
  modes and other UI state variants remain to be fixture-tested.

---

## Addendum 2 (2026-12-26): Resolution-independent Target Lens targeting

Live debugging of the combat bot on the developer client (PID `20888`, fixed/
stretched display layout) identified three independent scaling faults:

1. **Logical vs physical canvas coordinates.** Target Lens exports `canvas.w/h`
   as logical `765x518` and `hit`/`screen_hit` in that space, while the AWT
   canvas on screen is `1051x713` at origin `(145,232)`. OpenCVBot used the raw
   values, putting cursor points ~50 px off. Added `FeedCanvasMapping` /
   `feed_canvas_mapping` and applied it to feed NPCs, player, items, lens-box
   matching, retry clicks, loot and woodcutting objects.
2. **Window-capture border shift.** `PrintWindow` rendered the full window
   (including custom border) into a client-sized bitmap, shifting frames +8 px
   and clipping the opposite edge. Fixed `WindowCapture` to capture the full
   window rectangle and crop the client rect (`_client_crop_bounds`).
3. **Hover tooltip scaling.** Hover glyph templates were scaled only
   horizontally, while the fixed/stretched client renders tooltip text ~1.37?
   larger in both axes. `HoverVerifier` now searches uniform UI scales
   `0.70?2.15?` plus small horizontal font-advance variants, with two-pass
   search and full-mask discrimination preserved.

### Live validation

- Mapped feed point vs bridge mouse canvas: within ~1 px (was ~50 px off).
- Mapped feed points vs captured Target Lens overlay box centres: ~1?2 px.
- Cursor mode: verified goblin hover score `0.79`, attack engaged/targeting
  confirmed, goblin died (`health_ratio 0`).
- Background mode: verified goblin hover score `0.80`, attack engaged/targeting
  confirmed, goblin died (`health_ratio 0`).
- Regression tests: full OpenCVBot suite **162 tests** (161 passed + 1
  environment-dependent skip on the final repeat; previous run 162 passed),
  Ruff clean; added scaling/capture/multi-resolution hover fixtures and tests.
- Ledger: appended `FIX-opencvbot-target-lens-resolution-independent-targeting`;
  experiment record `opencvbot_target_lens_targeting_v1`; knowledge entry
  `XC-VAL-004` added (registry now **79 entries**, valid).

---

## Addendum 3 (2026-12-26): Classic fixed 765x503 validation (Stretched Mode off)

The developer client was switched to canonical classic fixed mode for the
repeat validation:

- RuneLite `Stretched Mode` disabled (`runelite.stretchedmodeplugin=false`),
  game size `765x503`, and the OSRS **Display Settings -> Game client layout**
  changed from `Resizable - Classic layout` to `Fixed - Classic layout`.
- The RuneLite window was resized to its compact classic footprint: client
  `1046x534`, AWT game canvas `765x503` at desktop `(145,232)`, Target Lens
  feed canvas `765x503` at `(145,232)`; canvas origin within the captured
  client frame is `(4,27)`.
- With logical and physical canvases identical, `feed_canvas_mapping` has scale
  `(1.0, 1.0)`: raw feed `screen_hit` and mapped screen points matched with
  `0.0 px` error, and the five visible Target Lens box centres matched mapped
  NPC frame points with median error `2.0 px` (range `1.0-5.1 px`, moving
  monsters).

### Classic layout defect found and fixed

The first background-mode attack in classic fixed mode aborted with
`target moved before click - re-acquiring`. The bot had applied layout
exclusions against the whole `1046x534` client frame, so `auto` picked the
resizable HUD layout and its bottom-left chatbox zone wrongly covered a
playfield point above the real fixed-mode chatbox.

- Added `frame_canvas_rect` and `frame_exclusions` in `opencvbot/layout.py` to
  resolve the live AWT game canvas inside a captured client frame and translate
  HUD zones into frame coordinates; regions outside the canvas (title bar,
  black margins, RuneLite sidebar) are excluded too.
- `GoblinBot` now derives layout exclusions, canvas bounds and minimap/chat
  crops from the live canvas geometry; woodcutting uses the same exclusion
  helper.
- Added layout regression tests for classic fixed mode (including the exact
  playfield point that was previously mis-excluded).

### Live validation results

- **Logout** (`in_game -> logout_panel -> play_now`): 2 clicks, `3.78 s`;
  desktop door tab `(789,716)` then Click here to logout `(788,666)`.
- **Login** (`play_now -> lobby -> in_game`): 2 clicks, `9.05 s`; desktop
  Play Now `(527,495)` then Click here to play `(527,578)`.
- **Cursor-mode combat**: Target Lens lens-box target verified with hover score
  `0.86`; targeted goblin engaged (`targeting_index` confirmed), health tracked
  to `0` (`dead=true`) after the bot re-clicked a walking monster; kill
  confirmed (`attacks=3` incl. 2 retries, `kills=1`).
- **Background-mode combat**: Target Lens lens-box target verified with hover
  score `0.88`; targeted goblin engaged (`targeting_index` confirmed), health
  tracked `24 -> 18 -> 12 -> 6 -> 0` (`dead=true`); kill confirmed
  (`attacks=1`, `kills=1`).
- **Post-login state**: bridge `/state` `LOGGED_IN`, `logged_in=true`,
  `player=AzDestroy0r`; Target Lens feed `LOGGED_IN` with canvas `765x503`.
- **Regression suite**: `163 passed, 1 skipped` (environment-dependent
  live-window test skipped), Ruff clean.
- **Ledger**: appended `VALIDATE-classic-fixed-mode-live`; experiment record
  `opencvbot_target_lens_targeting_v1` extended with `classic_fixed_mode`
  evidence; knowledge entry `XC-VAL-005` added (registry now **80 entries**,
  valid).
