# Observability contract (Milestone 1)

This milestone adds a reusable, failure-isolated observability layer that an
external supervisor can consume. It does **not** add autonomous supervision,
restart logic, or new gameplay behaviour.

## Implementation

`opencvbot/observability.py` is standard-library-only and has no imports from
the rest of the bot, so the same contract can be reused by other projects.

Under the application user-data directory (`%OPENCVBOT_DATA%`, the frozen
`%LOCALAPPDATA%\OSRS OpenCV Bot\opencvbot_data`, or repository
`opencvbot_data`):

```text
runtime_status.json                 latest atomic status snapshot
logs/app.log[.1..N]                 shared bounded rolling application log
logs/sessions/session-<id>.jsonl    per-run structured event journal (+ .1 backup)
```

### `Telemetry` API

* `new_session(state=..., phase=..., metadata=...)` generates a new UUID
  `run_id` and timestamp-derived `session_id`, opens a new per-session event
  journal, prunes old journals, and writes status immediately.
* `set_state(state, phase=..., details=...)` writes the status atomically and
  emits a journal + app-log event immediately.
* `heartbeat_once()` / background heartbeat thread (default **1.0 Hz**,
  configurable) refreshes `heartbeat_at`/`heartbeat_epoch` and rewrites
  `runtime_status.json`.
* `log()`, `record_event()`, `progress()`, `set_metrics()`, `update_details()`
  update the shared log, session journal and/or in-memory metrics.
* `record_error()` records structured error information:
  `type`, `message`, `context`, ISO/epoch timestamp, optional sanitized
  traceback, increments `error_count`, writes status immediately, and emits an
  `error` journal event.
* `close(final_state=...)` stops the heartbeat thread and writes a final
  status/journal entry.

### Status fields

Every snapshot includes:

* `schema_version` (`1`), `run_id`, `session_id`, `component`
* `pid`, `process_started_at`, `process_started_epoch`
* `state`, `phase`, `started_at`/`started_epoch`
* `heartbeat_at`/`heartbeat_epoch`, `heartbeat_interval_s`,
  `heartbeat_active`, `updated_at`/`updated_epoch`
* `last_progress_at`/`last_progress_epoch`, `last_log`
* `metadata`, `details`, `metrics`
* `last_error` (structured object or `null`), `error_count`

`last_progress_at` advances on state transitions, logs, events and explicit
`progress()` calls. Heartbeats deliberately do **not** advance progress, so a
consumer can distinguish “process alive but idle/stuck” from fresh forward
progress.

### Reading status

Use `read_runtime_status(path, max_heartbeat_age_s=...)` (or `read_status()`):

* returns a `StatusSnapshot(status, fresh, heartbeat_age_s, process_alive,
  error)`;
* retries transient read/replace races and never raises on missing/corrupt
  files;
* checks heartbeat freshness against `max_heartbeat_age_s`;
* reports best-effort `process_alive` from the PID.

On Windows the reader opens status files with
`FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE` and the writer uses
`ReplaceFileW` for replacement, avoiding sharing violations with normal
concurrent readers. `ReplaceFileW` can expose a very brief missing-path window;
the reader retry loop handles this transparently. Unknown fields should be
ignored by consumers.

### Retention

Defaults are configurable through `ObservabilityConfig`:

* shared `app.log`: 1,000,000 bytes, 3 backups
* per-session journal: 2,000,000 bytes, 1 backup
* session journals kept: latest 50 files (including journal backups); older
  journals are pruned on session creation/rotation

### Shared integration

* **GUI (`gui.py`)**: creates `Telemetry(component="opencvbot-gui")` on startup;
  every log line is mirrored to `app.log` and the active session journal.
  Start/stop/worker/login states update immediately. Worker exceptions record
  structured errors with tracebacks; timer metrics (`elapsed_s`, `active_s`,
  `antiban_s`) are refreshed in memory every 250 ms and persisted on the 1 Hz
  heartbeat and state transitions. Normal window close publishes final state
  `closed`.
* **Worker thread**: shares the GUI `Telemetry` instance directly; state moves
  `starting -> running -> stopping -> idle`, with `details.outcome` set to
  `completed`, `stopped`, or `error`.
* **CLI (`tools/run_bot.py`, `tools/login.py`)**: create their own
  `Telemetry(component="cli.*")`, publish immediate start/result/error states,
  and write logs/journal/status to the same user-data layout.

### Security / secrets

All messages and structured values pass through `sanitize_text()` /
`sanitize_value()` before persistence. Sensitive key names (`password`,
`secret`, `token`, `auth`, `cookie`, `credential`, `api_key`, `access_key`,
`private_key`, `jwt`, `bearer`, etc.) become `[REDACTED]`, common
`Bearer ...`, `key=value` and URL-credential patterns are scrubbed, and field
sizes are bounded. No credentials or authentication stores are read by the
telemetry layer. The application does not pass credentials to metadata.

### Failure isolation

All public `Telemetry` operations catch and contain filesystem, serialization,
clock, and thread errors (`internal_error` exposes the last contained error).
Construction never raises. A broken telemetry path or failed status write
leaves the application running; the last valid status file remains readable.

## Validation

Automated tests (`opencvbot/tests/test_observability.py`, plus GUI/CLI smoke
coverage):

* status contract/session identity: unique `run_id`/`session_id`, PID, process
  start timestamp, schema version, immediate state transitions;
* heartbeat freshness/staleness and normal `close()` stopping the heartbeat;
* atomic writes and concurrent readers (4 tight reader threads while 199
  writes complete; zero corrupt/partial JSON);
* failure isolation (monkeypatched status write failures and unusable data
  directory; app continues);
* secret redaction in status, shared log, and event journal;
* bounded log rotation and session-journal retention;
* synthetic worker lifecycle with progress, metrics, and a controlled timeout
  error;
* abrupt subprocess termination: status remains parseable, heartbeat becomes
  stale, and `process_alive` is false.

Latest validation run: **198 total — 197 passed, 1 environment-dependent
skip** (a previous run passed all 198), Ruff clean. GUI smoke tests also
verify the shared log receives redacted messages and initial status is written.

## Resource overhead

Measured on the development Windows machine against a temporary data directory
(synthetic operations; `ObservabilityConfig` defaults):

| Operation | Observed cost |
|---|---:|
| `runtime_status.json` size | ~0.9 KB |
| `heartbeat_once()` / immediate `set_state()` | ~9–10 ms each (atomic replace + journal/log + optional fsync) |
| `log()` line | ~0.8 ms |
| `record_event()` | ~0.4 ms |
| 1 Hz background heartbeat | ~1 small file replacement/sec; negligible CPU, ~0.9% wall-time during fsync write |

Status rewrites do not grow disk usage. Log/journal growth is bounded by the
rotation/retention settings above; the status file has a fixed small size.

## Limitations

* Milestone 1 is observability only: no supervisor, restart, backoff, remote
  control, or acknowledgement channel.
* `ReplaceFileW` on Windows can briefly remove the target path; external
  readers should use `read_runtime_status()` (which retries) or tolerate
  transient missing/corrupt reads.
* Rolling log/journal rotation is process-local and not cross-process locked;
  concurrent GUI + CLI processes share the layout but could race rotation
  under heavy simultaneous writes.
* Abrupt termination cannot write a final state; the last status remains with
  `heartbeat_active=true` and becomes stale after the freshness threshold.
* Pattern-based redaction is defense-in-depth, not a guarantee for arbitrary
  uncommon secret formats; callers must still avoid passing secrets.
* Live gameplay-specific metrics beyond timer values and generic details must
  be supplied by the consuming application layer.

## Recommended next milestone (Model C supervisor)

Build an external supervisor that consumes this contract:

1. watch `runtime_status.json` with `read_runtime_status()` and enforce
   heartbeat/progress freshness thresholds;
2. detect `process_alive=false` or stale heartbeats and apply bounded restart
   policy with backoff and crash-loop protection;
3. ingest `events.jsonl` into a run history/report (start/stop/error/break
   transitions);
4. add a command/ack channel (e.g. supervisor control file or local IPC) with
   idempotent stop/start/status operations and audit logging;
5. add explicit lifecycle events for long-break/login phases at the bot/session
   boundary so the supervisor can distinguish offline breaks from failures.

Do not add autonomous restart or gameplay control until the supervisor
contract is reviewed and tested against this stable observability schema.
