# Observability contract (Milestones 1 + 1.1)

Milestone 1 established the persistent telemetry baseline (standard-library
only). Milestone 1.1 hardens three architectural concerns while
preserving the baseline behavior and keeping gameplay code free of telemetry
dependencies.

Validated Milestone 1 baseline commit: `e6e3229`
(`feat: OpenCVBot login, breaks, timer, and observability baseline`).

## Implementation

`opencvbot/observability.py` remains standard-library-only and has no imports
from the rest of the bot, so the contract can be reused by other projects.

Under the user-data directory (`%OPENCVBOT_DATA%`, frozen
`%LOCALAPPDATA%\OSRS OpenCV Bot\opencvbot_data`, or source
`opencvbot_data/`):

```text
runtime_status.json                 legacy single-writer status mirror
runs/<session_id>.json              authoritative per-run status snapshot
logs/app.log[.1..N]                 shared bounded rolling application log
logs/sessions/session-<id>.jsonl    per-run structured event journal (+ .1)
.runtime_status.lock                legacy-status ownership lock (hidden)
logs/.app.log.lock                  cross-process app-log/rotation lock
```

### Progress semantics (Milestone 1.1)

Liveness, activity and meaningful forward progress are now separate:

| Signal | Updated by | Meaning |
|---|---|---|
| `heartbeat_at` / `heartbeat_epoch` | heartbeat thread (default 1 Hz) and initial session write | Process is alive only |
| `last_activity_at` / `last_activity_epoch` | logs, state transitions, events, errors, details, progress | App is doing *something* (possibly routine/diagnostic) |
| `last_progress_at` / `last_progress_epoch` | explicit `progress()` only | Meaningful forward work completed |
| `progress_seq` | each `progress()` call | Monotonic progress sequence number |
| `completed_work` | `progress(..., completed=N)` | Monotonic completed-work counter |
| `last_progress_note` | `progress(note=...)` | Last explicit progress description |

`progress(note=None, *, fields=None, completed=1)` increments `progress_seq`
and `completed_work`, updates activity + progress timestamps, appends a
`progress` journal event (including sequence/completed delta/fields), and
immediately persists the status snapshot.

Routine `log()`, `record_event()`, `set_state()`, `update_details()` and
`record_error()` only update `last_activity_at`; heartbeats update liveness
only. The legacy `progress=` keyword arguments on `log()`/`record_event()` /
`set_state()` remain accepted for API compatibility but no longer mean
forward progress.

Application integrations record explicit progress at confirmed work
boundaries (without adding gameplay behavior):

* combat: confirmed kills (`kill`, with kills/attacks counters)
* woodcutting: completed verified chop click (`chop`)
* travel: completed route replay (`route`)
* login: successful login operation (`login`)

### Process ownership and single writer (Milestone 1.1)

Every `Telemetry` instance owns its own per-run snapshot
`runs/<session_id>.json` (exposed as `telemetry.run_status_path`); only the
owning process/session writes it. `status_path` still points at the legacy
`runtime_status.json` for compatibility.

`runtime_status.json` now has a **single live writer**:

* The first live process acquires `.runtime_status.lock` (OS byte lock:
  `msvcrt.locking` on Windows, `fcntl.flock` elsewhere) and mirrors its
  per-run snapshot to `runtime_status.json`.
* Other concurrent processes (e.g. CLI while GUI is running) write only their
  own per-run snapshot and do not touch the legacy file.
* Non-owners retry non-blocking ownership on each persist/heartbeat. When the
  owner closes or dies (OS releases the lock), a live contender takes over
  the legacy mirror on its next heartbeat.
* Status contains `legacy_status_owner` and `run_status_file` so consumers can
  identify ownership and the authoritative per-run file.
* `list_run_statuses(base_dir)` discovers and reads all per-run snapshots;
  `read_runtime_status()` works on either individual run files or the legacy
  path.
* Run status files are bounded by `ObservabilityConfig.run_status_retention`
  (default 100, oldest pruned on `new_session`).

Shared `app.log` rotation is serialized with `logs/.app.log.lock` around each
append/rotation, preventing concurrent processes from corrupting rotated log
files. Per-session journals are unique to each `session_id` and need no
cross-process lock.

Backward compatibility: a single process still produces
`runtime_status.json` exactly as before, alongside the new `runs/` mirror.

### Process identity / PID reuse (Milestone 1.1)

Status includes `pid`, `process_started_at` and `process_started_epoch`.
`inspect_process(pid, expected_start_epoch, tolerance_s=2.0)` verifies process
start time rather than only checking whether the PID exists:

* `read_runtime_status()` returns `process_alive`, `process_identity_ok`,
  `process_start_observed_epoch` and `process_check_reason`.
* A live PID whose OS start time differs from the snapshot's start time is
  reported as `process_alive=True, process_identity_ok=False,
  process_check_reason="process_start_time_mismatch"` — i.e. PID reuse or a
  forged/stale snapshot, not the original process.
* A dead/missing PID returns `process_alive=False` and
  `process_identity_ok=False`.
* Default start-time tolerance is `2.0 s` (configurable in
  `read_runtime_status(..., process_start_tolerance_s=...)`).

Platform support and limitations:

* **Windows:** `OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION)` +
  `GetProcessTimes`/`GetExitCodeProcess`. Access denied for protected
  processes yields `process_alive=None` / identity `None` with a reason.
* **Linux:** `/proc/<pid>/stat` + `/proc/stat` boot time. Missing `/proc/<pid>`
  is reported dead; unreadable start time yields unknown liveness/identity.
* **macOS/other POSIX:** liveness via `os.kill(pid, 0)`; start time via
  `ps -o lstart=`. Locale/timezone formatting and process permissions can make
  start-time verification unavailable (`identity_ok=None`).
* Verification is inherently racy around a PID being reused between
  inspection calls and snapshot read; consumers should use both
  `heartbeat` freshness and `process_identity_ok`/`process_alive`.

### Status fields

Every snapshot includes:

* `schema_version` (`1`), `run_id`, `session_id`, `component`
* `pid`, `process_started_at`, `process_started_epoch`
* `run_status_file`, `legacy_status_owner`
* `state`, `phase`, `started_at`/`started_epoch`
* `heartbeat_at`/`heartbeat_epoch`, `heartbeat_interval_s`,
  `heartbeat_active`, `updated_at`/`updated_epoch`
* `last_activity_at`/`last_activity_epoch`
* `last_progress_at`/`last_progress_epoch`, `last_progress_note`,
  `progress_seq`, `completed_work`
* `last_log`, `metadata`, `details`, `metrics`
* `last_error` (structured object or `null`), `error_count`

`read_runtime_status(path, max_heartbeat_age_s=...)` returns
`StatusSnapshot(status, fresh, heartbeat_age_s, process_alive, error,
process_identity_ok, process_start_observed_epoch, process_check_reason)` and
never raises on missing/corrupt files; it retries transient replace races.

### Retention and logging

Defaults (all configurable in `ObservabilityConfig`):

* `logs/app.log`: 1,000,000 bytes, 3 backups
* per-session journal: 2,000,000 bytes, 1 backup
* session journals: latest 50 files
* per-run status snapshots: latest 100 files
* heartbeat interval: 1.0 s

GUI, worker thread, `tools/run_bot.py`, and `tools/login.py` share the same
infrastructure. GUI state transitions (`starting`, `running`, `stopping`,
`idle`, `logging_in`), worker exceptions, login outcomes and CLI lifecycle
events are persisted.

### Security / failure isolation

Messages and structured values pass through `sanitize_text()` /
`sanitize_value()` before persistence. Sensitive key names (`password`,
`secret`, `token`, `auth`, `cookie`, `credential`, `api_key`, etc.) become
`[REDACTED]`; `Bearer ...`, `key=value` and URL-credential patterns are
scrubbed; field sizes are bounded. The telemetry layer never reads
credentials or authentication stores.

All public operations contain filesystem, serialization, lock, clock and
thread failures (`internal_error` exposes the last contained error).
Construction never raises; failed writes/locks/log rotation never crash the
application.

## Before / after architectural assessment

| Concern | Milestone 1 gap | Milestone 1.1 resolution |
|---|---|---|
| Progress semantics | `last_progress_at` moved on routine logs/state/heartbeats | Split `heartbeat` (liveness), `last_activity` (logs/events/state/errors), and explicit `last_progress` + `progress_seq` + `completed_work`; synthetic alive/logging/no-progress worker test |
| Process ownership | One shared `runtime_status.json` written by every process; shared log rotation unlocked | Per-run `runs/<session_id>.json` authoritative; legacy file single-writer via OS lock with takeover, owner flag; cross-process app-log rotation lock; multiprocess test |
| Process identity | PID-only liveness check could accept reused PIDs | `inspect_process()` start-time verification with tolerance; snapshot exposes `process_identity_ok`, observed start and reason; PID-reuse test |

## Validation

`opencvbot/tests/test_observability.py` (plus existing GUI/CLI smoke tests):

* status contract, unique `run_id`/`session_id`, process metadata, immediate
  state transitions, `progress_seq`/`completed_work`;
* heartbeat freshness/staleness, normal close stopping the heartbeat;
* alive logging worker with zero forward progress: heartbeat fresh, activity
  moves, progress stays null/0; then explicit progress advances sequence and
  counters; logs after progress do not move `last_progress_at`;
* process identity: current PID matches start time; modified snapshot with
  current PID and old start time yields `process_identity_ok=False`
  (`process_start_time_mismatch`); missing/dead PID fails identity;
* atomic writes and concurrent readers (4 tight reader threads while 199
  writes complete, zero corrupt/partial JSON);
* failure isolation (monkeypatched status writes and unusable directory);
* secret redaction in status, shared log and event journal;
* bounded app-log rotation, session-journal retention and run-status retention;
* synthetic worker lifecycle with metrics/progress/controlled timeout error;
* abrupt subprocess termination: parseable status, stale heartbeat, false
  `process_alive`/`process_identity_ok`;
* three independent synthetic worker processes: unique per-run snapshots,
  exactly one legacy owner, cross-process log rotation with bounded files and
  intact line formatting, and owner takeover after killing the owner.

Latest validation: **203 passed**, Ruff clean.

## Resource overhead (measured, Windows, defaults except where noted)

Synthetic benchmark on the development machine after Milestone 1.1:

| Metric / operation | Observed |
|---|---:|
| Legacy `runtime_status.json` size | ~1.26 KB |
| Per-run `runs/<session>.json` size | ~1.26 KB |
| `heartbeat_once()` (run + legacy owner writes) | ~13.5 ms |
| `set_state()` immediate status transition | ~14.7 ms |
| `log()` line (cross-process lock + append) | ~1.1 ms |
| `record_event()` | ~0.4 ms |
| `progress()` (journal + immediate status writes) | ~14.5 ms |
| 1 Hz background heartbeat CPU over 3.3 s | ~31 ms CPU (~0.95%) |
| 100 app log lines / 401 journal events | ~20.9 KB / ~139 KB |

Status rewrites replace fixed-size files (no growth); logs/journals are
bounded by rotation/retention. The owner process performs two atomic status
writes per beat instead of one; non-owners perform one per-run write.

## Remaining limitations

* Milestone 1.1 is still observability only: no supervisor, restart policy,
  command channel, or autonomous gameplay recovery.
* Windows `ReplaceFileW` can expose a tiny missing-path window; readers should
  use `read_runtime_status()` retries (documented contract).
* `runtime_status.json` can represent only one owning process; other concurrent
  runs must be discovered from `runs/*.json` (`list_run_statuses`).
* OS file locks can behave differently on network filesystems; lock files are
  intentionally left on disk. Stale ownership requires process exit/death to
  release the OS lock.
* Cross-process `app.log` locking adds a small per-line I/O cost; per-session
  journals are not cross-process merged.
* Start-time verification is best-effort and platform-specific (Windows/Linux
  strong; macOS via `ps`; access denied/protected processes may yield unknown).
* PID reuse verification is subject to normal OS race conditions.
* Pattern-based redaction is defense-in-depth, not a guarantee for arbitrary
  secret formats; callers must still avoid passing secrets.
* Process-level status reflects telemetry/state boundaries; fine-grained
  gameplay semantics come only from explicit progress/event calls.

## Recommended next milestone (coordinate with AGENT-001)

Before building an external Model C supervisor, reconcile this contract with
**AGENT-001** and the native OpenCode capabilities so we do not duplicate
existing session/agent control:

1. **Integration boundary first:** map AGENT-001's native lifecycle/session
   capabilities against `read_runtime_status()`, `process_identity_ok`,
   `process_alive`, heartbeat freshness, `last_activity_at` and explicit
   progress (`progress_seq` / `completed_work`).
2. **Supervisor consumer/service:** implement only the missing layer — external
   watchdog/restart policy with backoff and crash-loop guard, stale heartbeat /
   stale progress thresholds, per-run discovery via `list_run_statuses()` and
   event-journal ingestion. Reuse native OpenCode mechanisms wherever they
   already provide process/session control.
3. **Break/login awareness:** emit explicit lifecycle events for offline
   long-break phases (logout/break/login) through the existing session
   boundary so a supervisor can distinguish intentional offline breaks from
   failures without inferring from free-form logs.
4. **Control/ack channel:** add an idempotent, auditable stop/start/status
   command path only after the consumer contract is reviewed, with no
   gameplay automation or recovery logic added to OpenCVBot itself.
