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
import subprocess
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
DEFAULT_RUN_STATUS_RETENTION = 100
DEFAULT_PROCESS_START_TOLERANCE_S = 2.0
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


@dataclass(frozen=True)
class ProcessCheck:
    """Result of process liveness + start-time identity verification."""

    pid: int
    alive: bool | None
    observed_start_epoch: float | None
    expected_start_epoch: float | None
    identity_ok: bool | None
    reason: str | None = None


def _windows_process_info(pid: int) -> tuple[bool | None, float | None, str | None]:
    """Return ``(alive, start_epoch, reason)`` for a Windows PID."""
    try:
        from ctypes import wintypes

        class FILETIME(ctypes.Structure):
            _fields_ = [
                ("dwLowDateTime", wintypes.DWORD),
                ("dwHighDateTime", wintypes.DWORD),
            ]

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259
        ERROR_INVALID_PARAMETER = 87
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
        kernel32.GetProcessTimes.argtypes = [
            wintypes.HANDLE,
            ctypes.POINTER(FILETIME),
            ctypes.POINTER(FILETIME),
            ctypes.POINTER(FILETIME),
            ctypes.POINTER(FILETIME),
        ]
        kernel32.GetProcessTimes.restype = wintypes.BOOL
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            err = ctypes.get_last_error()
            if err == ERROR_INVALID_PARAMETER:
                return False, None, "process_not_found"
            return None, None, f"open_process_failed:{err}"
        try:
            code = wintypes.DWORD()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                err = ctypes.get_last_error()
                return None, None, f"get_exit_code_failed:{err}"
            if int(code.value) != STILL_ACTIVE:
                return False, None, "process_exited"
            creation = FILETIME()
            exited = FILETIME()
            kernel = FILETIME()
            user = FILETIME()
            observed: float | None = None
            if kernel32.GetProcessTimes(
                handle,
                ctypes.byref(creation),
                ctypes.byref(exited),
                ctypes.byref(kernel),
                ctypes.byref(user),
            ):
                ticks = (creation.dwHighDateTime << 32) | creation.dwLowDateTime
                epoch = ticks / 10_000_000.0 - 11_644_473_600.0
                if epoch > 0:
                    observed = epoch
            return (
                True,
                observed,
                None if observed is not None else "start_time_unavailable",
            )
        finally:
            kernel32.CloseHandle(handle)
    except Exception as exc:  # noqa: BLE001 - best effort only
        return None, None, f"inspect_failed:{type(exc).__name__}"


def _linux_process_start_epoch(pid: int) -> float | None:
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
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
    return None


def _ps_process_start_epoch(pid: int) -> float | None:
    try:
        completed = subprocess.run(
            ["ps", "-o", "lstart=", "-p", str(pid)],
            capture_output=True,
            text=True,
            timeout=2.0,
            check=False,
        )
        raw = " ".join(completed.stdout.split())
        if not raw:
            return None
        dt = datetime.strptime(raw, "%a %b %d %H:%M:%S %Y")
        return float(dt.timestamp())
    except Exception:  # noqa: BLE001
        return None


def process_start_time_for_pid(pid: int) -> float | None:
    """Best-effort OS start timestamp for ``pid``; None when unavailable."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return None
    if pid <= 0:
        return None
    if os.name == "nt":
        alive, start, _reason = _windows_process_info(pid)
        return start if alive is True else None
    if sys.platform.startswith("linux"):
        return _linux_process_start_epoch(pid)
    return _ps_process_start_epoch(pid)


def process_start_epoch() -> float:
    """Best-effort OS start time of the current process (Unix epoch seconds)."""
    start = process_start_time_for_pid(os.getpid())
    if start is not None:
        return start
    return _PROCESS_IMPORT_EPOCH


_PROCESS_START_EPOCH = process_start_epoch()


def inspect_process(
    pid: int,
    expected_start_epoch: float | None = None,
    *,
    tolerance_s: float = DEFAULT_PROCESS_START_TOLERANCE_S,
) -> ProcessCheck:
    """Inspect liveness and verify process start time to detect PID reuse."""
    try:
        pid_int = int(pid)
    except (TypeError, ValueError):
        return ProcessCheck(-1, False, None, expected_start_epoch, False, "invalid_pid")
    if pid_int <= 0:
        return ProcessCheck(
            pid_int, False, None, expected_start_epoch, False, "invalid_pid"
        )
    alive: bool | None
    observed: float | None = None
    reason: str | None = None
    if os.name == "nt":
        alive, observed, reason = _windows_process_info(pid_int)
    elif sys.platform.startswith("linux"):
        observed = _linux_process_start_epoch(pid_int)
        proc_dir = Path(f"/proc/{pid_int}")
        if observed is not None:
            alive = True
        elif proc_dir.exists():
            alive = None
            reason = "start_time_unreadable"
        else:
            alive = False
            reason = "process_not_found"
    else:
        try:
            os.kill(pid_int, 0)
            alive = True
        except ProcessLookupError:
            alive = False
            reason = "process_not_found"
        except PermissionError:
            alive = None
            reason = "access_denied"
        except OSError:
            alive = False
            reason = "process_not_found"
        if alive is True:
            observed = _ps_process_start_epoch(pid_int)
            if observed is None:
                reason = "start_time_unavailable"
    expected = float(expected_start_epoch) if expected_start_epoch is not None else None
    identity_ok: bool | None
    if alive is False:
        identity_ok = False
    elif expected is None or observed is None:
        identity_ok = None
    else:
        identity_ok = abs(observed - expected) <= max(0.0, float(tolerance_s))
        if not identity_ok:
            reason = "process_start_time_mismatch"
    return ProcessCheck(
        pid=pid_int,
        alive=alive,
        observed_start_epoch=observed,
        expected_start_epoch=expected,
        identity_ok=identity_ok,
        reason=reason,
    )


def pid_is_alive(pid: int) -> bool:
    """Best-effort check whether ``pid`` is currently running."""
    return inspect_process(pid).alive is True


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
    files.sort(
        key=lambda p: (
            (p.stat().st_mtime if p.exists() else 0.0),
            p.name,
        ),
        reverse=True,
    )
    for old in files[keep:]:
        try:
            old.unlink()
        except OSError:
            pass


class _FileLock:
    """Small cross-process advisory byte lock (msvcrt on Windows, flock POSIX).

    The lock file is never deleted (deleting can race with another process
    acquiring the same path); OS locks are released automatically when a
    process exits or is killed.
    """

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._fh: Any = None
        self._locked = False

    def acquire(self, *, timeout_s: float = 0.0) -> bool:
        if self._locked:
            return True
        fh = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fh = self.path.open("a+b")
            fh.seek(0, 2)
            if fh.tell() < 1:
                fh.write(b"\0")
                fh.flush()
            deadline = time.monotonic() + max(0.0, float(timeout_s))
            while True:
                try:
                    fh.seek(0)
                    if os.name == "nt":
                        import msvcrt

                        msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                    else:
                        import fcntl

                        fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    self._fh = fh
                    self._locked = True
                    return True
                except OSError:
                    if time.monotonic() >= deadline:
                        return False
                    time.sleep(0.01)
        except Exception:  # noqa: BLE001 - failure isolated by caller
            return False
        finally:
            if not self._locked and fh is not None:
                try:
                    fh.close()
                except OSError:
                    pass

    def release(self) -> None:
        fh = self._fh
        self._fh = None
        if fh is None:
            self._locked = False
            return
        try:
            fh.seek(0)
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        except Exception:  # noqa: BLE001, S110 - closing releases OS lock anyway
            pass
        finally:
            self._locked = False
            try:
                fh.close()
            except OSError:
                pass


def _prune_json_files(directory: Path, keep: int) -> None:
    keep = max(1, int(keep))
    try:
        files = [p for p in directory.iterdir() if p.is_file() and p.suffix == ".json"]
    except OSError:
        return
    files.sort(
        key=lambda p: (
            (p.stat().st_mtime if p.exists() else 0.0),
            p.name,
        ),
        reverse=True,
    )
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
    run_status_retention: int = DEFAULT_RUN_STATUS_RETENTION


@dataclass(frozen=True)
class StatusSnapshot:
    status: dict[str, Any] | None
    fresh: bool
    heartbeat_age_s: float | None
    process_alive: bool | None
    error: str | None = None
    process_identity_ok: bool | None = None
    process_start_observed_epoch: float | None = None
    process_check_reason: str | None = None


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
    process_start_tolerance_s: float = DEFAULT_PROCESS_START_TOLERANCE_S,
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
    alive: bool | None = None
    identity_ok: bool | None = None
    observed_start: float | None = None
    process_reason: str | None = None
    if check_process and pid_value is not None:
        expected_start = data.get("process_started_epoch")
        if not isinstance(expected_start, (int, float)):
            expected_start = parse_iso_epoch(data.get("process_started_at"))
        check = inspect_process(
            int(pid_value),
            float(expected_start) if isinstance(expected_start, (int, float)) else None,
            tolerance_s=float(process_start_tolerance_s),
        )
        alive = check.alive
        identity_ok = check.identity_ok
        observed_start = check.observed_start_epoch
        process_reason = check.reason
    return StatusSnapshot(
        status=data,
        fresh=fresh,
        heartbeat_age_s=age,
        process_alive=alive,
        error=None,
        process_identity_ok=identity_ok,
        process_start_observed_epoch=observed_start,
        process_check_reason=process_reason,
    )


def read_status(path: Path | str, **kwargs: Any) -> dict[str, Any] | None:
    """Convenience helper returning only the parsed status dictionary."""
    return read_runtime_status(path, **kwargs).status


def list_run_statuses(
    base_dir: Path | str,
    *,
    max_heartbeat_age_s: float = 5.0,
    now: float | None = None,
    check_process: bool = True,
    process_start_tolerance_s: float = DEFAULT_PROCESS_START_TOLERANCE_S,
) -> list[StatusSnapshot]:
    """Read all per-run status snapshots under ``base_dir/runs``.

    Missing or corrupt files are returned as error snapshots rather than
    raising.  Results are sorted newest-updated first.
    """
    runs_dir = Path(base_dir) / "runs"
    try:
        files = sorted(runs_dir.glob("*.json"))
    except OSError:
        return []
    snapshots = [
        read_runtime_status(
            path,
            max_heartbeat_age_s=max_heartbeat_age_s,
            now=now,
            check_process=check_process,
            process_start_tolerance_s=process_start_tolerance_s,
        )
        for path in files
    ]
    snapshots.sort(
        key=lambda snap: float(
            (snap.status or {}).get("updated_epoch")
            or (snap.status or {}).get("heartbeat_epoch")
            or 0.0
        ),
        reverse=True,
    )
    return snapshots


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
        self._last_activity_at = 0.0
        self._last_progress_at = 0.0
        self._progress_seq = 0
        self._completed_work = 0
        self._last_progress_note = ""
        self._last_log = ""
        self._metadata: dict[str, Any] = {}
        self._details: dict[str, Any] = {}
        self._metrics: dict[str, Any] = {}
        self._last_error: dict[str, Any] | None = None
        self._error_count = 0
        self._journal_path: Path | None = None
        self._internal_error: str | None = None
        self._owns_legacy_status = False

        self.status_path = self.base_dir / "runtime_status.json"
        self.runs_dir = self.base_dir / "runs"
        self.run_status_path: Path | None = None
        self.logs_dir = self.base_dir / "logs"
        self.app_log_path = self.logs_dir / "app.log"
        self.sessions_dir = self.logs_dir / "sessions"
        self._owner_lock_path = self.base_dir / ".runtime_status.lock"
        self._owner_lock = _FileLock(self._owner_lock_path)
        self._app_log_lock = _FileLock(self.logs_dir / ".app.log.lock")

        try:
            self.logs_dir.mkdir(parents=True, exist_ok=True)
            self.sessions_dir.mkdir(parents=True, exist_ok=True)
            self.runs_dir.mkdir(parents=True, exist_ok=True)
        except Exception as exc:  # noqa: BLE001
            self._note_internal_error(exc)

        try:
            self._owns_legacy_status = self._owner_lock.acquire()
        except Exception as exc:  # noqa: BLE001
            self._owns_legacy_status = False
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

    @property
    def legacy_status_owner(self) -> bool:
        """True while this process owns the shared legacy runtime_status.json."""
        return self._owns_legacy_status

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
            if not self._app_log_lock.acquire(timeout_s=5.0):
                self._note_internal_error("app log lock busy")
                return
            try:
                _rotate_append(
                    self.app_log_path,
                    line if line.endswith("\n") else line + "\n",
                    max_bytes=int(self.config.max_log_bytes),
                    backup_count=int(self.config.log_backup_count),
                )
            finally:
                self._app_log_lock.release()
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
            "run_status_file": (
                f"runs/{self._session_id}.json" if self._session_id else None
            ),
            "legacy_status_owner": bool(self._owns_legacy_status),
            "state": self._state,
            "phase": self._phase,
            "started_at": utc_iso(self._started_at) if self._started_at else None,
            "started_epoch": self._started_at or None,
            "heartbeat_at": utc_iso(self._heartbeat_at) if self._heartbeat_at else None,
            "heartbeat_epoch": self._heartbeat_at or None,
            "heartbeat_interval_s": float(self.config.heartbeat_interval_s),
            "heartbeat_active": bool(self._heartbeat_active) and not self._closed,
            "last_activity_at": utc_iso(self._last_activity_at)
            if self._last_activity_at
            else None,
            "last_activity_epoch": self._last_activity_at or None,
            "last_progress_at": utc_iso(self._last_progress_at)
            if self._last_progress_at
            else None,
            "last_progress_epoch": self._last_progress_at or None,
            "last_progress_note": self._last_progress_note,
            "progress_seq": self._progress_seq,
            "completed_work": self._completed_work,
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
        if not self._owns_legacy_status and not self._closed:
            try:
                if self._owner_lock.acquire():
                    self._owns_legacy_status = True
            except Exception as exc:  # noqa: BLE001
                self._note_internal_error(exc)
        status = self._status_locked(now)
        retries = int(self.config.status_retries)
        delay = float(self.config.status_retry_delay_s)
        if self.run_status_path is not None:
            try:
                atomic_write_json(
                    self.run_status_path,
                    status,
                    retries=retries,
                    retry_delay_s=delay,
                )
            except Exception as exc:  # noqa: BLE001
                self._note_internal_error(exc)
        if self._owns_legacy_status:
            try:
                atomic_write_json(
                    self.status_path,
                    status,
                    retries=retries,
                    retry_delay_s=delay,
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
                self._last_activity_at = now
                self._last_progress_at = 0.0
                self._progress_seq = 0
                self._completed_work = 0
                self._last_progress_note = ""
                self._last_log = ""
                self._metadata = sanitize_value(dict(metadata or {}))
                self._details = {}
                self._metrics = {}
                self._last_error = None
                self._error_count = 0
                self._journal_path = self._new_journal_path(now)
                self._journal_path.parent.mkdir(parents=True, exist_ok=True)
                self.run_status_path = self.runs_dir / f"{self._session_id}.json"
                self.runs_dir.mkdir(parents=True, exist_ok=True)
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
                _prune_json_files(
                    self.runs_dir,
                    int(self.config.run_status_retention),
                )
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
                self._last_activity_at = now
                _ = progress  # retained for API compatibility; not forward progress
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
            now = float(self._wall_clock())
            with self._lock:
                if self._closed:
                    return
                self._details.update(sanitize_value(dict(fields)))
                self._last_activity_at = now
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
        completed: int = 1,
    ) -> None:
        """Record explicit meaningful forward progress.

        Routine logs/events only advance ``last_activity_at``.  Each call
        advances the monotonic ``progress_seq``, adds ``completed`` to
        ``completed_work``, updates ``last_progress_at`` and persists status.
        """
        try:
            now = float(self._wall_clock())
            try:
                completed_delta = max(0, int(completed))
            except (TypeError, ValueError):
                completed_delta = 1
            clean_note = sanitize_text(note, limit=1000) if note else ""
            with self._lock:
                if self._closed:
                    return
                self._progress_seq += 1
                self._completed_work += completed_delta
                self._last_progress_at = now
                self._last_activity_at = now
                self._last_progress_note = clean_note
                payload = self._journal_session_fields(now)
                payload.update(
                    {
                        "event": "progress",
                        "progress_seq": self._progress_seq,
                        "completed_work": self._completed_work,
                        "completed_delta": completed_delta,
                        "note": clean_note or None,
                        "fields": sanitize_value(dict(fields or {})),
                    }
                )
                self._append_journal_locked(payload)
                self._persist_status_locked(now)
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
                self._last_activity_at = now
                _ = progress  # retained for API compatibility; logs are activity only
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
                self._last_activity_at = now
                _ = progress  # compatibility: events are activity, not progress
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
                self._last_activity_at = now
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
                self._last_activity_at = now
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
                self._owner_lock.release()
                self._owns_legacy_status = False
        except Exception as exc:  # noqa: BLE001
            self._note_internal_error(exc)
            try:
                self._owner_lock.release()
            except Exception:  # noqa: BLE001, S110
                pass
            self._owns_legacy_status = False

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
    "DEFAULT_PROCESS_START_TOLERANCE_S",
    "DEFAULT_RUN_STATUS_RETENTION",
    "SCHEMA_VERSION",
    "ObservabilityConfig",
    "ProcessCheck",
    "StatusSnapshot",
    "Telemetry",
    "atomic_write_json",
    "inspect_process",
    "list_run_statuses",
    "parse_iso_epoch",
    "pid_is_alive",
    "process_start_epoch",
    "process_start_time_for_pid",
    "read_runtime_status",
    "read_status",
    "sanitize_text",
    "sanitize_value",
    "utc_iso",
]
