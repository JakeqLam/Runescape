"""Reusable, failure-isolated observability helper.

This module intentionally has no imports from the rest of OpenCVBot so the
same status/heartbeat/log/journal contract can be reused by other projects.

Layout under ``base_dir``::

    runtime_status.json          atomic latest status (one writer, safe readers)
    logs/app.log[.1..N]          bounded shared append-only log
    logs/sessions/session-*.jsonl per-run structured event journals

Every public telemetry operation is best-effort: filesystem, serialization or
clock failures never propagate to the application.  Secrets are scrubbed from
messages and structured payloads before they touch disk.
"""

from __future__ import annotations

import ctypes
import json
import math
import os
import re
import sys
import threading
import time
import traceback
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Self

SCHEMA_VERSION = 1
DEFAULT_HEARTBEAT_INTERVAL_S = 1.0
DEFAULT_MAX_LOG_BYTES = 1_000_000
DEFAULT_LOG_BACKUPS = 3
DEFAULT_JOURNAL_MAX_BYTES = 2_000_000
DEFAULT_JOURNAL_BACKUPS = 1
DEFAULT_JOURNAL_RETENTION = 50
DEFAULT_STATUS_RETRIES = 6
DEFAULT_STATUS_RETRY_DELAY_S = 0.01
DEFAULT_READ_RETRIES = 3
DEFAULT_MAX_FIELD_CHARS = 4000

# Process start is resolved once at import time and cached; it is stable for
# the life of the interpreter/executable.
_PROCESS_IMPORT_EPOCH = time.time()

_SENSITIVE_KEY_RE = re.compile(
    r"(?i)(pass(?:word|wd)?|secret|token|auth(?:orization)?|cookie|"
    r"credential|api[_-]?key|access[_-]?key|private[_-]?key|jwt|bearer|"
    r"session[_-]?secret)"
)
_SECRET_TEXT_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]+"),
        r"\1[REDACTED]",
    ),
    (
        re.compile(
            r"(?i)((?:password|passwd|pwd|token|secret|api[_-]?key|"
            r"access[_-]?key|auth[_-]?token|authorization)\s*[=:]\s*)"
            r"([^\s,;\"']+)"
        ),
        r"\1[REDACTED]",
    ),
    (
        re.compile(r"(?i)(https?://)[^/\s:@]+:[^/\s@]+@"),
        r"\1[REDACTED]@",
    ),
)


def utc_iso(epoch: float) -> str:
    """UTC ISO-8601 timestamp with millisecond precision and trailing Z."""
    return (
        datetime.fromtimestamp(float(epoch), UTC)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def parse_iso_epoch(value: Any) -> float | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        text = value.strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        return float(dt.timestamp())
    except (TypeError, ValueError, OSError):
        return None


def _truncate(text: str, limit: int = DEFAULT_MAX_FIELD_CHARS) -> str:
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 3)] + "..."


def sanitize_text(value: Any, *, limit: int = DEFAULT_MAX_FIELD_CHARS) -> str:
    """Scrub credential-looking patterns and bound a string for persistence."""
    text = str(value)
    for pattern, replacement in _SECRET_TEXT_PATTERNS:
        text = pattern.sub(replacement, text)
    return _truncate(text, limit)


def sanitize_value(
    value: Any,
    *,
    key: str | None = None,
    depth: int = 0,
    limit: int = DEFAULT_MAX_FIELD_CHARS,
) -> Any:
    """Return a JSON-safe, secret-scrubbed copy of an arbitrary value."""
    if key is not None and _SENSITIVE_KEY_RE.search(str(key)):
        return "[REDACTED]"
    if depth > 8:
        return "[TRUNCATED]"
    if value is None or isinstance(value, (bool, int)):
        return value
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return str(value)
        return value
    if isinstance(value, str):
        return sanitize_text(value, limit=limit)
    if isinstance(value, Mapping):
        return {
            sanitize_text(k, limit=200): sanitize_value(
                v, key=str(k), depth=depth + 1, limit=limit
            )
            for k, v in value.items()
        }
    if isinstance(value, (list, tuple, set, frozenset)):
        return [sanitize_value(item, depth=depth + 1, limit=limit) for item in value]
    return sanitize_text(repr(value), limit=limit)


def process_start_epoch() -> float:
    """Best-effort OS process start time (Unix epoch seconds)."""
    if os.name == "nt":
        try:
            from ctypes import wintypes

            class FILETIME(ctypes.Structure):
                _fields_ = [
                    ("dwLowDateTime", wintypes.DWORD),
                    ("dwHighDateTime", wintypes.DWORD),
                ]

            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.GetCurrentProcess.restype = wintypes.HANDLE
            kernel32.GetProcessTimes.argtypes = [
                wintypes.HANDLE,
                ctypes.POINTER(FILETIME),
                ctypes.POINTER(FILETIME),
                ctypes.POINTER(FILETIME),
                ctypes.POINTER(FILETIME),
            ]
            kernel32.GetProcessTimes.restype = wintypes.BOOL
            creation = FILETIME()
            exited = FILETIME()
            kernel = FILETIME()
            user = FILETIME()
            handle = kernel32.GetCurrentProcess()
            if kernel32.GetProcessTimes(
                handle,
                ctypes.byref(creation),
                ctypes.byref(exited),
                ctypes.byref(kernel),
                ctypes.byref(user),
            ):
                ticks = (creation.dwHighDateTime << 32) | creation.dwLowDateTime
                # FILETIME is 100 ns ticks since 1601-01-01 UTC.
                epoch = ticks / 10_000_000.0 - 11_644_473_600.0
                if epoch > 0:
                    return epoch
        except Exception:  # noqa: BLE001, S110 - best effort only
            pass
    elif sys.platform.startswith("linux"):
        try:
            stat = Path("/proc/self/stat").read_text(encoding="utf-8")
            # comm may contain spaces in parentheses; split after last ')'.
            after = stat.rsplit(")", 1)[1].split()
            start_ticks = float(after[19])
            btime = 0.0
            for line in Path("/proc/stat").read_text(encoding="utf-8").splitlines():
                if line.startswith("btime "):
                    btime = float(line.split()[1])
                    break
            hz = float(os.sysconf("SC_CLK_TCK"))
            if btime > 0 and hz > 0:
                return btime + start_ticks / hz
        except Exception:  # noqa: BLE001, S110
            pass
    return _PROCESS_IMPORT_EPOCH


_PROCESS_START_EPOCH = process_start_epoch()


def pid_is_alive(pid: int) -> bool:
    """Best-effort check whether ``pid`` is currently running."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    if os.name == "nt":
        try:
            from ctypes import wintypes

            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            STILL_ACTIVE = 259
            kernel32.OpenProcess.argtypes = [
                wintypes.DWORD,
                wintypes.BOOL,
                wintypes.DWORD,
            ]
            kernel32.OpenProcess.restype = wintypes.HANDLE
            kernel32.GetExitCodeProcess.argtypes = [
                wintypes.HANDLE,
                ctypes.POINTER(wintypes.DWORD),
            ]
            kernel32.GetExitCodeProcess.restype = wintypes.BOOL
            kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
            kernel32.CloseHandle.restype = wintypes.BOOL
            handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            if not handle:
                return False
            try:
                code = wintypes.DWORD()
                if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                    return False
                return int(code.value) == STILL_ACTIVE
            finally:
                kernel32.CloseHandle(handle)
        except Exception:  # noqa: BLE001
            return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def _atomic_replace(tmp: Path, target: Path) -> None:
    """Atomically move ``tmp`` over ``target`` (Windows share-delete aware)."""
    if os.name == "nt" and target.exists():
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.ReplaceFileW.argtypes = [
            wintypes.LPCWSTR,
            wintypes.LPCWSTR,
            wintypes.LPCWSTR,
            wintypes.DWORD,
            ctypes.c_void_p,
            ctypes.c_void_p,
        ]
        kernel32.ReplaceFileW.restype = wintypes.BOOL
        if kernel32.ReplaceFileW(str(target), str(tmp), None, 0, None, None):
            return
        err = ctypes.get_last_error()
        if err == 2:  # target disappeared in the race; fall back to rename
            os.replace(tmp, target)
            return
        raise OSError(err, f"ReplaceFileW failed: {ctypes.FormatError(err)}")
    os.replace(tmp, target)


def atomic_write_json(
    path: Path | str,
    payload: Any,
    *,
    retries: int = DEFAULT_STATUS_RETRIES,
    retry_delay_s: float = DEFAULT_STATUS_RETRY_DELAY_S,
) -> None:
    """Write JSON to ``path`` via same-directory temp file + atomic replace."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    tmp = target.with_name(
        f".{target.name}.{os.getpid()}.{threading.get_ident()}.{uuid.uuid4().hex}.tmp"
    )
    try:
        with tmp.open("w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            try:
                os.fsync(handle.fileno())
            except OSError:
                pass
        last_error: BaseException | None = None
        for attempt in range(max(1, int(retries))):
            try:
                _atomic_replace(tmp, target)
                return
            except OSError as exc:
                last_error = exc
                if attempt + 1 < max(1, int(retries)):
                    time.sleep(max(0.0, float(retry_delay_s)) * (attempt + 1))
        if last_error is not None:
            raise last_error
    finally:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass


def _rotate_append(
    path: Path,
    text: str,
    *,
    max_bytes: int,
    backup_count: int,
) -> bool:
    """Append text, rotating to ``.1``..``.N`` when the current file is full.

    Returns True when a rotation happened.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    incoming = len(text.encode("utf-8"))
    try:
        current_size = path.stat().st_size if path.exists() else 0
    except OSError:
        current_size = 0
    rotated = False
    if max_bytes > 0 and current_size > 0 and current_size + incoming > max_bytes:
        rotated = True
        if backup_count <= 0:
            try:
                path.unlink()
            except OSError:
                pass
        else:
            oldest = path.with_name(f"{path.name}.{backup_count}")
            if oldest.exists():
                try:
                    oldest.unlink()
                except OSError:
                    pass
            for index in range(backup_count - 1, 0, -1):
                src = path.with_name(f"{path.name}.{index}")
                dst = path.with_name(f"{path.name}.{index + 1}")
                if src.exists():
                    try:
                        src.replace(dst)
                    except OSError:
                        pass
            try:
                path.replace(path.with_name(f"{path.name}.1"))
            except OSError:
                pass
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
        handle.flush()
    return rotated


def _prune_journals(directory: Path, keep: int) -> None:
    keep = max(1, int(keep))
    try:
        files = [p for p in directory.iterdir() if p.is_file()]
    except OSError:
        return
    files.sort(key=lambda p: p.stat().st_mtime if p.exists() else 0.0, reverse=True)
    for old in files[keep:]:
        try:
            old.unlink()
        except OSError:
            pass


@dataclass(frozen=True)
class ObservabilityConfig:
    heartbeat_interval_s: float = DEFAULT_HEARTBEAT_INTERVAL_S
    max_log_bytes: int = DEFAULT_MAX_LOG_BYTES
    log_backup_count: int = DEFAULT_LOG_BACKUPS
    max_journal_bytes: int = DEFAULT_JOURNAL_MAX_BYTES
    journal_backup_count: int = DEFAULT_JOURNAL_BACKUPS
    journal_retention: int = DEFAULT_JOURNAL_RETENTION
    status_retries: int = DEFAULT_STATUS_RETRIES
    status_retry_delay_s: float = DEFAULT_STATUS_RETRY_DELAY_S


@dataclass(frozen=True)
class StatusSnapshot:
    status: dict[str, Any] | None
    fresh: bool
    heartbeat_age_s: float | None
    process_alive: bool | None
    error: str | None = None


def _read_text_shared(path: Path) -> str:
    """Read text allowing concurrent replace/delete of the file on Windows.

    Python's normal ``open`` on Windows does not consistently include
    ``FILE_SHARE_DELETE``; a status reader using plain ``read_text`` can make
    the writer's atomic rename fail with Access Denied.  Our reader opens with
    ``FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE`` so a writer can
    perform ``os.replace`` concurrently.
    """
    if os.name != "nt":
        return path.read_text(encoding="utf-8")
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    GENERIC_READ = 0x80000000
    FILE_SHARE_READ = 0x1
    FILE_SHARE_WRITE = 0x2
    FILE_SHARE_DELETE = 0x4
    OPEN_EXISTING = 3
    FILE_ATTRIBUTE_NORMAL = 0x80
    INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

    kernel32.CreateFileW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    ]
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.ReadFile.argtypes = [
        wintypes.HANDLE,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
        ctypes.c_void_p,
    ]
    kernel32.ReadFile.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    handle = kernel32.CreateFileW(
        str(path),
        GENERIC_READ,
        FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
        None,
        OPEN_EXISTING,
        FILE_ATTRIBUTE_NORMAL,
        None,
    )
    if handle == INVALID_HANDLE_VALUE or not handle:
        err = ctypes.get_last_error()
        raise OSError(err, f"CreateFileW failed: {ctypes.FormatError(err)}")
    try:
        chunks: list[bytes] = []
        buffer = ctypes.create_string_buffer(65536)
        while True:
            read = wintypes.DWORD()
            if not kernel32.ReadFile(
                handle, buffer, len(buffer), ctypes.byref(read), None
            ):
                err = ctypes.get_last_error()
                raise OSError(err, f"ReadFile failed: {ctypes.FormatError(err)}")
            if read.value == 0:
                break
            chunks.append(buffer.raw[: read.value])
        return b"".join(chunks).decode("utf-8")
    finally:
        kernel32.CloseHandle(handle)


def read_runtime_status(
    path: Path | str,
    *,
    max_heartbeat_age_s: float = 5.0,
    now: float | None = None,
    retries: int = DEFAULT_READ_RETRIES,
    retry_delay_s: float = 0.01,
    check_process: bool = True,
) -> StatusSnapshot:
    """Read a status snapshot, retrying transient replace/read races gracefully."""
    target = Path(path)
    data: Any = None
    last_error: str | None = None
    for attempt in range(max(1, int(retries))):
        try:
            raw = _read_text_shared(target)
            data = json.loads(raw)
            if not isinstance(data, dict):
                last_error = "status root is not an object"
                data = None
            else:
                last_error = None
                break
        except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            data = None
        if attempt + 1 < max(1, int(retries)):
            time.sleep(max(0.0, float(retry_delay_s)))
    if data is None:
        return StatusSnapshot(
            status=None,
            fresh=False,
            heartbeat_age_s=None,
            process_alive=None,
            error=last_error or "unavailable",
        )
    hb_epoch = data.get("heartbeat_epoch")
    if not isinstance(hb_epoch, (int, float)):
        hb_epoch = parse_iso_epoch(data.get("heartbeat_at"))
    current = time.time() if now is None else float(now)
    age: float | None = None
    fresh = False
    if isinstance(hb_epoch, (int, float)):
        age = current - float(hb_epoch)
        fresh = age <= float(max_heartbeat_age_s)
    pid_value = data.get("pid")
    alive = pid_is_alive(pid_value) if check_process and pid_value is not None else None
    return StatusSnapshot(
        status=data,
        fresh=fresh,
        heartbeat_age_s=age,
        process_alive=alive,
        error=None,
    )


def read_status(path: Path | str, **kwargs: Any) -> dict[str, Any] | None:
    """Convenience helper returning only the parsed status dictionary."""
    return read_runtime_status(path, **kwargs).status


class Telemetry:
    """Thread-safe per-process status, heartbeat, log and session journal."""

    def __init__(
        self,
        base_dir: Path | str,
        *,
        component: str = "app",
        config: ObservabilityConfig | None = None,
        heartbeat_interval_s: float | None = None,
        initial_state: str = "idle",
        metadata: Mapping[str, Any] | None = None,
        process_started_at: float | None = None,
        wall_clock: Callable[[], float] | None = None,
    ) -> None:
        if config is None:
            interval = (
                DEFAULT_HEARTBEAT_INTERVAL_S
                if heartbeat_interval_s is None
                else float(heartbeat_interval_s)
            )
            config = ObservabilityConfig(heartbeat_interval_s=interval)
        elif heartbeat_interval_s is not None:
            config = replace(config, heartbeat_interval_s=float(heartbeat_interval_s))
        self.config = config
        self.base_dir = Path(base_dir)
        self.component = sanitize_text(component, limit=120) or "app"
        self._wall_clock = wall_clock or time.time
        self._pid = os.getpid()
        self._process_started_epoch = (
            float(process_started_at)
            if process_started_at is not None
            else _PROCESS_START_EPOCH
        )
        self._lock = threading.RLock()
        self._heartbeat_stop = threading.Event()
        self._heartbeat_thread: threading.Thread | None = None
        self._closed = False
        self._heartbeat_active = False
        self._run_id = ""
        self._session_id = ""
        self._state = initial_state
        self._phase: str | None = None
        self._started_at = 0.0
        self._heartbeat_at = 0.0
        self._last_progress_at = 0.0
        self._last_log = ""
        self._metadata: dict[str, Any] = {}
        self._details: dict[str, Any] = {}
        self._metrics: dict[str, Any] = {}
        self._last_error: dict[str, Any] | None = None
        self._error_count = 0
        self._journal_path: Path | None = None
        self._internal_error: str | None = None

        self.status_path = self.base_dir / "runtime_status.json"
        self.logs_dir = self.base_dir / "logs"
        self.app_log_path = self.logs_dir / "app.log"
        self.sessions_dir = self.logs_dir / "sessions"

        try:
            self.logs_dir.mkdir(parents=True, exist_ok=True)
            self.sessions_dir.mkdir(parents=True, exist_ok=True)
        except Exception as exc:  # noqa: BLE001
            self._note_internal_error(exc)

        try:
            self._closed = False
            self._heartbeat_active = float(self.config.heartbeat_interval_s) > 0
            self.new_session(
                state=initial_state,
                metadata=dict(metadata or {}),
            )
        except Exception as exc:  # noqa: BLE001
            self._note_internal_error(exc)

        interval = float(self.config.heartbeat_interval_s)
        if interval > 0:
            self._heartbeat_active = True
            thread = threading.Thread(
                target=self._heartbeat_loop,
                name=f"telemetry-heartbeat-{self._pid}",
                daemon=True,
            )
            self._heartbeat_thread = thread
            try:
                thread.start()
            except Exception as exc:  # noqa: BLE001
                self._heartbeat_active = False
                self._note_internal_error(exc)

    # ---------------------------------------------------------------- helpers
    def _note_internal_error(self, exc: BaseException | str) -> None:
        try:
            if isinstance(exc, BaseException):
                text = f"{type(exc).__name__}: {exc}"
            else:
                text = str(exc)
            self._internal_error = sanitize_text(text, limit=500)
        except Exception:  # noqa: BLE001
            self._internal_error = "telemetry internal error"

    @property
    def internal_error(self) -> str | None:
        return self._internal_error

    @property
    def run_id(self) -> str:
        return self._run_id

    @property
    def session_id(self) -> str:
        return self._session_id

    @property
    def journal_path(self) -> Path | None:
        return self._journal_path

    def _new_journal_path(self, now: float) -> Path:
        stamp = datetime.fromtimestamp(now, UTC).strftime("%Y%m%dT%H%M%S%fZ")
        return self.sessions_dir / f"session-{stamp}-{self._run_id}.jsonl"

    def _append_journal_locked(self, payload: Mapping[str, Any]) -> None:
        path = self._journal_path
        if path is None:
            return
        try:
            text = (
                json.dumps(
                    payload,
                    ensure_ascii=False,
                    sort_keys=True,
                    separators=(",", ":"),
                )
                + "\n"
            )
            rotated = _rotate_append(
                path,
                text,
                max_bytes=int(self.config.max_journal_bytes),
                backup_count=int(self.config.journal_backup_count),
            )
            if rotated:
                _prune_journals(
                    self.sessions_dir,
                    int(self.config.journal_retention),
                )
        except Exception as exc:  # noqa: BLE001
            self._note_internal_error(exc)

    def _append_app_log_locked(self, line: str) -> None:
        try:
            _rotate_append(
                self.app_log_path,
                line if line.endswith("\n") else line + "\n",
                max_bytes=int(self.config.max_log_bytes),
                backup_count=int(self.config.log_backup_count),
            )
        except Exception as exc:  # noqa: BLE001
            self._note_internal_error(exc)

    def _status_locked(self, now: float) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "run_id": self._run_id,
            "session_id": self._session_id,
            "component": self.component,
            "pid": self._pid,
            "process_started_at": utc_iso(self._process_started_epoch),
            "process_started_epoch": self._process_started_epoch,
            "state": self._state,
            "phase": self._phase,
            "started_at": utc_iso(self._started_at) if self._started_at else None,
            "started_epoch": self._started_at or None,
            "heartbeat_at": utc_iso(self._heartbeat_at) if self._heartbeat_at else None,
            "heartbeat_epoch": self._heartbeat_at or None,
            "heartbeat_interval_s": float(self.config.heartbeat_interval_s),
            "heartbeat_active": bool(self._heartbeat_active) and not self._closed,
            "last_progress_at": utc_iso(self._last_progress_at)
            if self._last_progress_at
            else None,
            "last_progress_epoch": self._last_progress_at or None,
            "updated_at": utc_iso(now),
            "updated_epoch": now,
            "last_log": self._last_log,
            "metadata": self._metadata,
            "details": self._details,
            "metrics": self._metrics,
            "last_error": self._last_error,
            "error_count": self._error_count,
        }

    def _persist_status_locked(self, now: float) -> None:
        try:
            atomic_write_json(
                self.status_path,
                self._status_locked(now),
                retries=int(self.config.status_retries),
                retry_delay_s=float(self.config.status_retry_delay_s),
            )
        except Exception as exc:  # noqa: BLE001
            self._note_internal_error(exc)

    def _journal_session_fields(self, now: float) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "timestamp": utc_iso(now),
            "timestamp_epoch": now,
            "run_id": self._run_id,
            "session_id": self._session_id,
            "component": self.component,
            "pid": self._pid,
        }

    # --------------------------------------------------------------- lifecycle
    def new_session(
        self,
        *,
        state: str = "starting",
        phase: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        """Start a new uniquely identified run/session and write status now."""
        try:
            now = float(self._wall_clock())
            with self._lock:
                if self._closed:
                    return None
                self._run_id = uuid.uuid4().hex
                stamp = datetime.fromtimestamp(now, UTC).strftime("%Y%m%dT%H%M%S%fZ")
                self._session_id = f"{stamp}-{self._run_id}"
                self._state = sanitize_text(state, limit=80) or "starting"
                self._phase = (
                    sanitize_text(phase, limit=120) if phase is not None else None
                )
                self._started_at = now
                self._heartbeat_at = now
                self._last_progress_at = now
                self._last_log = ""
                self._metadata = sanitize_value(dict(metadata or {}))
                self._details = {}
                self._metrics = {}
                self._last_error = None
                self._error_count = 0
                self._journal_path = self._new_journal_path(now)
                self._journal_path.parent.mkdir(parents=True, exist_ok=True)
                payload = self._journal_session_fields(now)
                payload.update(
                    {
                        "event": "session_start",
                        "state": self._state,
                        "phase": self._phase,
                        "metadata": self._metadata,
                    }
                )
                self._append_journal_locked(payload)
                _prune_journals(
                    self.sessions_dir,
                    int(self.config.journal_retention),
                )
                self._append_app_log_locked(
                    f"{utc_iso(now)} INFO  {self.component}: "
                    f"session start state={self._state} "
                    f"run_id={self._run_id}\n"
                )
                self._persist_status_locked(now)
                return self._status_locked(now)
        except Exception as exc:  # noqa: BLE001
            self._note_internal_error(exc)
            return None

    def set_state(
        self,
        state: str,
        *,
        phase: str | None = None,
        details: Mapping[str, Any] | None = None,
        progress: bool = True,
    ) -> None:
        """Change runtime state, journal it and atomically update status now."""
        try:
            now = float(self._wall_clock())
            with self._lock:
                if self._closed:
                    return
                previous = self._state
                self._state = sanitize_text(state, limit=80) or self._state
                if phase is not None:
                    self._phase = sanitize_text(phase, limit=120)
                if details is not None:
                    self._details.update(sanitize_value(dict(details)))
                if progress:
                    self._last_progress_at = now
                line = f"state {previous}->{self._state}" + (
                    f" phase={self._phase}" if self._phase else ""
                )
                self._last_log = sanitize_text(line, limit=1000)
                self._append_app_log_locked(
                    f"{utc_iso(now)} INFO  {self.component}: {line}\n"
                )
                payload = self._journal_session_fields(now)
                payload.update(
                    {
                        "event": "state_change",
                        "previous_state": previous,
                        "state": self._state,
                        "phase": self._phase,
                        "details": self._details,
                    }
                )
                self._append_journal_locked(payload)
                self._persist_status_locked(now)
        except Exception as exc:  # noqa: BLE001
            self._note_internal_error(exc)

    def update_details(self, **fields: Any) -> None:
        try:
            if not fields:
                return
            with self._lock:
                if self._closed:
                    return
                self._details.update(sanitize_value(dict(fields)))
        except Exception as exc:  # noqa: BLE001
            self._note_internal_error(exc)

    def set_metrics(self, metrics: Mapping[str, Any]) -> None:
        """Update in-memory metrics for the next status write/heartbeat."""
        try:
            clean = sanitize_value(dict(metrics))
            with self._lock:
                if self._closed:
                    return
                self._metrics = clean
        except Exception as exc:  # noqa: BLE001
            self._note_internal_error(exc)

    def progress(
        self,
        note: str | None = None,
        *,
        fields: Mapping[str, Any] | None = None,
    ) -> None:
        """Mark meaningful forward progress separately from heartbeat ticks."""
        try:
            now = float(self._wall_clock())
            with self._lock:
                if self._closed:
                    return
                self._last_progress_at = now
                payload = self._journal_session_fields(now)
                payload.update(
                    {
                        "event": "progress",
                        "note": sanitize_text(note, limit=1000) if note else None,
                        "fields": sanitize_value(dict(fields or {})),
                    }
                )
                self._append_journal_locked(payload)
        except Exception as exc:  # noqa: BLE001
            self._note_internal_error(exc)

    def log(
        self,
        message: str,
        *,
        level: str = "INFO",
        event: str = "log",
        progress: bool = True,
        fields: Mapping[str, Any] | None = None,
    ) -> None:
        """Persist one shared log line and structured journal event."""
        try:
            now = float(self._wall_clock())
            clean_message = sanitize_text(message)
            clean_level = sanitize_text(level, limit=20).upper() or "INFO"
            with self._lock:
                if self._closed:
                    return
                self._append_app_log_locked(
                    f"{utc_iso(now)} {clean_level:<5} {self.component}: "
                    f"{clean_message}\n"
                )
                payload = self._journal_session_fields(now)
                payload.update(
                    {
                        "event": sanitize_text(event, limit=80) or "log",
                        "level": clean_level,
                        "message": clean_message,
                    }
                )
                if fields:
                    payload["fields"] = sanitize_value(dict(fields))
                self._append_journal_locked(payload)
                self._last_log = clean_message[:1000]
                if progress:
                    self._last_progress_at = now
        except Exception as exc:  # noqa: BLE001
            self._note_internal_error(exc)

    def record_event(
        self,
        event: str,
        *,
        fields: Mapping[str, Any] | None = None,
        level: str = "INFO",
        progress: bool = True,
    ) -> None:
        """Append a structured event to the current session journal."""
        try:
            now = float(self._wall_clock())
            with self._lock:
                if self._closed:
                    return
                if progress:
                    self._last_progress_at = now
                payload = self._journal_session_fields(now)
                payload.update(
                    {
                        "event": sanitize_text(event, limit=80) or "event",
                        "level": sanitize_text(level, limit=20).upper() or "INFO",
                        "fields": sanitize_value(dict(fields or {})),
                    }
                )
                self._append_journal_locked(payload)
        except Exception as exc:  # noqa: BLE001
            self._note_internal_error(exc)

    def record_error(
        self,
        error: BaseException | str,
        *,
        context: Mapping[str, Any] | None = None,
        message: str | None = None,
        include_traceback: bool = True,
    ) -> dict[str, Any] | None:
        """Record structured error info in status/journal/log atomically."""
        try:
            now = float(self._wall_clock())
            if isinstance(error, BaseException):
                error_type = type(error).__name__
                error_message = str(error)
                tb_text = None
                if include_traceback:
                    try:
                        tb_text = "".join(
                            traceback.format_exception(
                                type(error), error, error.__traceback__
                            )
                        )
                    except Exception:  # noqa: BLE001
                        tb_text = None
            else:
                error_type = "Error"
                error_message = str(error)
                tb_text = None
            structured: dict[str, Any] = {
                "type": sanitize_text(error_type, limit=160),
                "message": sanitize_text(
                    message if message is not None else error_message
                ),
                "context": sanitize_value(dict(context or {})),
                "timestamp": utc_iso(now),
                "timestamp_epoch": now,
            }
            if tb_text:
                structured["traceback"] = sanitize_text(
                    tb_text, limit=DEFAULT_MAX_FIELD_CHARS
                )
            with self._lock:
                if self._closed:
                    return structured
                self._last_error = structured
                self._error_count += 1
                self._last_progress_at = now
                self._last_log = structured["message"][:1000]
                self._append_app_log_locked(
                    f"{utc_iso(now)} ERROR {self.component}: "
                    f"{structured['type']}: {structured['message']}\n"
                )
                payload = self._journal_session_fields(now)
                payload.update(
                    {
                        "event": "error",
                        "level": "ERROR",
                        "error": structured,
                    }
                )
                self._append_journal_locked(payload)
                self._persist_status_locked(now)
            return structured
        except Exception as exc:  # noqa: BLE001
            self._note_internal_error(exc)
            return None

    def heartbeat_once(self) -> None:
        """Write one heartbeat/status snapshot; failures are contained."""
        try:
            now = float(self._wall_clock())
            with self._lock:
                if self._closed:
                    return
                self._heartbeat_at = now
                self._persist_status_locked(now)
        except Exception as exc:  # noqa: BLE001
            self._note_internal_error(exc)

    def _heartbeat_loop(self) -> None:
        interval = max(0.01, float(self.config.heartbeat_interval_s))
        while not self._heartbeat_stop.wait(interval):
            try:
                self.heartbeat_once()
            except Exception as exc:  # noqa: BLE001
                self._note_internal_error(exc)

    def close(self, *, final_state: str = "stopped") -> None:
        """Stop the heartbeat and publish a final status snapshot."""
        try:
            self._heartbeat_stop.set()
            thread = self._heartbeat_thread
            if (
                thread is not None
                and thread is not threading.current_thread()
                and thread.is_alive()
            ):
                try:
                    thread.join(timeout=max(0.5, self.config.heartbeat_interval_s * 2))
                except Exception:  # noqa: BLE001, S110
                    pass
            now = float(self._wall_clock())
            with self._lock:
                if self._closed:
                    return
                self._closed = True
                self._heartbeat_active = False
                self._state = sanitize_text(final_state, limit=80) or "stopped"
                self._last_progress_at = now
                payload = self._journal_session_fields(now)
                payload.update(
                    {
                        "event": "session_end",
                        "state": self._state,
                        "phase": self._phase,
                    }
                )
                self._append_journal_locked(payload)
                self._append_app_log_locked(
                    f"{utc_iso(now)} INFO  {self.component}: "
                    f"session end state={self._state}\n"
                )
                self._persist_status_locked(now)
        except Exception as exc:  # noqa: BLE001
            self._note_internal_error(exc)

    def current_status(self) -> dict[str, Any] | None:
        try:
            now = float(self._wall_clock())
            with self._lock:
                return self._status_locked(now)
        except Exception as exc:  # noqa: BLE001
            self._note_internal_error(exc)
            return None

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()


__all__ = [
    "DEFAULT_HEARTBEAT_INTERVAL_S",
    "DEFAULT_JOURNAL_RETENTION",
    "DEFAULT_LOG_BACKUPS",
    "DEFAULT_MAX_LOG_BYTES",
    "SCHEMA_VERSION",
    "ObservabilityConfig",
    "StatusSnapshot",
    "Telemetry",
    "atomic_write_json",
    "parse_iso_epoch",
    "pid_is_alive",
    "process_start_epoch",
    "read_runtime_status",
    "read_status",
    "sanitize_text",
    "sanitize_value",
    "utc_iso",
]
