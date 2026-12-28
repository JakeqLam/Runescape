"""Tests for the reusable observability/telemetry contract."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from opencvbot import observability
from opencvbot.observability import (
    SCHEMA_VERSION,
    ObservabilityConfig,
    Telemetry,
    atomic_write_json,
    read_runtime_status,
    read_status,
    sanitize_text,
    sanitize_value,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def _wait_until(predicate, *, timeout: float = 5.0, interval: float = 0.02) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(interval)
    raise AssertionError("condition was not met before timeout")


def test_status_contract_unique_sessions_pid_and_process_metadata(
    tmp_path: Path,
) -> None:
    telemetry = Telemetry(
        tmp_path,
        component="synthetic",
        heartbeat_interval_s=0.05,
        initial_state="idle",
        metadata={"worker": "synthetic", "nested": {"token": "SECRET_TOKEN"}},
    )
    try:
        snapshot = read_runtime_status(telemetry.status_path)
        assert snapshot.status is not None and snapshot.error is None
        status = snapshot.status
        assert status["schema_version"] == SCHEMA_VERSION
        assert status["component"] == "synthetic"
        assert status["pid"] == os.getpid()
        assert status["process_started_at"]
        assert status["process_started_epoch"] > 0
        assert status["run_id"] and len(status["run_id"]) == 32
        assert status["session_id"].endswith(status["run_id"])
        assert status["state"] == "idle"
        assert status["heartbeat_active"] is True
        assert status["heartbeat_interval_s"] == 0.05
        assert status["last_progress_epoch"] > 0
        assert status["metadata"]["worker"] == "synthetic"
        assert status["metadata"]["nested"]["token"] == "[REDACTED]"
        first_run_id = status["run_id"]
        first_session = status["session_id"]
        first_journal = telemetry.journal_path
        assert first_journal is not None and first_journal.exists()
        assert first_session in first_journal.name

        # State transitions are written immediately, without waiting for a beat.
        telemetry.set_state("running", phase="phase-a", details={"step": 1})
        status2 = read_status(telemetry.status_path)
        assert status2 is not None
        assert status2["state"] == "running"
        assert status2["phase"] == "phase-a"
        assert status2["details"]["step"] == 1
        assert status2["last_progress_epoch"] >= status["last_progress_epoch"]

        # A new run/session gets unique identifiers and its own journal.
        telemetry.new_session(
            state="starting",
            phase="phase-b",
            metadata={"operation": "second"},
        )
        status3 = read_status(telemetry.status_path)
        assert status3 is not None
        assert status3["run_id"] != first_run_id
        assert status3["session_id"] != first_session
        assert status3["session_id"].endswith(status3["run_id"])
        second_journal = telemetry.journal_path
        assert second_journal is not None and second_journal != first_journal
        assert second_journal.exists()
        assert status3["state"] == "starting"
        assert status3["phase"] == "phase-b"
        assert status3["metadata"] == {"operation": "second"}
    finally:
        telemetry.close()
    final = read_status(telemetry.status_path)
    assert final is not None
    assert final["state"] == "stopped"
    assert final["heartbeat_active"] is False


def test_heartbeat_freshness_stale_detection_and_close_stops_thread(
    tmp_path: Path,
) -> None:
    # Default is configurable and defaults to 1 Hz.
    default_config = ObservabilityConfig()
    assert default_config.heartbeat_interval_s == 1.0

    telemetry = Telemetry(
        tmp_path,
        component="heartbeat-test",
        heartbeat_interval_s=0.05,
    )
    try:
        first = read_runtime_status(telemetry.status_path)
        assert first.status is not None
        first_hb = float(first.status["heartbeat_epoch"])
        _wait_until(
            lambda: (
                (read_status(telemetry.status_path) or {}).get("heartbeat_epoch", 0)
                > first_hb
            )
        )
        status = read_status(telemetry.status_path)
        assert status is not None
        hb = float(status["heartbeat_epoch"])
        now = hb + 0.1
        fresh = read_runtime_status(
            telemetry.status_path, max_heartbeat_age_s=1.0, now=now
        )
        assert fresh.fresh is True
        assert fresh.heartbeat_age_s == pytest.approx(0.1, abs=0.01)
        stale = read_runtime_status(
            telemetry.status_path, max_heartbeat_age_s=1.0, now=hb + 3.0
        )
        assert stale.fresh is False
        assert stale.heartbeat_age_s == pytest.approx(3.0, abs=0.01)
        assert stale.status is not None
    finally:
        telemetry.close()
    after_close = read_status(telemetry.status_path)
    assert after_close is not None
    stopped_hb = after_close["heartbeat_epoch"]
    time.sleep(0.15)
    later = read_status(telemetry.status_path)
    assert later is not None
    assert later["heartbeat_epoch"] == stopped_hb
    assert later["heartbeat_active"] is False
    assert later["state"] == "stopped"

    # Missing/corrupt status reads gracefully instead of raising.
    missing = read_runtime_status(tmp_path / "missing.json")
    assert missing.status is None and missing.fresh is False
    assert missing.error
    corrupt = tmp_path / "corrupt.json"
    corrupt.write_text("{not json", encoding="utf-8")
    bad = read_runtime_status(corrupt, retries=1)
    assert bad.status is None and bad.fresh is False
    assert bad.error


def test_atomic_write_and_concurrent_readers(tmp_path: Path) -> None:
    path = tmp_path / "runtime_status.json"
    atomic_write_json(path, {"schema_version": 1, "value": 0})
    assert json.loads(path.read_text(encoding="utf-8"))["value"] == 0
    assert list(tmp_path.glob(".*.tmp")) == []

    stopped = threading.Event()
    errors: list[str] = []
    reads = {"count": 0}
    read_lock = threading.Lock()

    def reader() -> None:
        while not stopped.is_set():
            try:
                snapshot = read_runtime_status(
                    path,
                    max_heartbeat_age_s=10.0,
                    check_process=False,
                    retries=5,
                    retry_delay_s=0.002,
                )
                if snapshot.status is None or "value" not in snapshot.status:
                    raise ValueError(f"unreadable snapshot: {snapshot.error}")
                with read_lock:
                    reads["count"] += 1
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{type(exc).__name__}: {exc}")

    threads = [threading.Thread(target=reader, daemon=True) for _ in range(4)]
    for thread in threads:
        thread.start()
    try:
        for value in range(1, 200):
            atomic_write_json(path, {"schema_version": 1, "value": value})
    finally:
        stopped.set()
        for thread in threads:
            thread.join(timeout=2.0)

    assert errors == []
    assert reads["count"] > 50
    assert json.loads(path.read_text(encoding="utf-8"))["value"] == 199
    assert list(tmp_path.glob(".*.tmp")) == []


def test_failure_isolation_and_structured_error_information(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    telemetry = Telemetry(
        tmp_path,
        component="failure-test",
        heartbeat_interval_s=0.05,
    )
    try:
        structured = telemetry.record_error(
            ValueError("bad request token=SUPER_SECRET_ERROR_TOKEN"),
            message="operation failed",
            context={"password": "SUPER_SECRET_CONTEXT_PW", "attempt": 2},
            include_traceback=True,
        )
        assert structured is not None
        assert structured["type"] == "ValueError"
        assert structured["message"] == "operation failed"
        assert structured["context"]["password"] == "[REDACTED]"
        assert structured["context"]["attempt"] == 2
        assert "timestamp" in structured and "timestamp_epoch" in structured
        status = read_status(telemetry.status_path)
        assert status is not None
        assert status["error_count"] == 1
        assert status["last_error"]["type"] == "ValueError"
        assert status["last_error"]["context"]["password"] == "[REDACTED]"

        # Any telemetry I/O failure is swallowed and leaves the app running.
        original_persist = observability.atomic_write_json
        calls = {"n": 0}

        def failing_write(*_args, **_kwargs):
            calls["n"] += 1
            raise OSError("disk unavailable")

        monkeypatch.setattr(observability, "atomic_write_json", failing_write)
        telemetry.set_state("running", phase="failing")
        telemetry.heartbeat_once()
        telemetry.record_error(RuntimeError("second"), include_traceback=False)
        assert calls["n"] >= 2
        assert (
            telemetry.internal_error and "disk unavailable" in telemetry.internal_error
        )
        assert telemetry.log("still alive") is None

        monkeypatch.setattr(observability, "atomic_write_json", original_persist)
        telemetry.set_state("running", phase="recovered")
        recovered = read_status(telemetry.status_path)
        assert recovered is not None
        assert recovered["phase"] == "recovered"
    finally:
        telemetry.close()

    # Totally unusable telemetry directory must never prevent construction.
    bad_dir = tmp_path / "not-a-directory"
    bad_dir.write_text("file", encoding="utf-8")
    broken = Telemetry(bad_dir / "child", component="broken", heartbeat_interval_s=0)
    broken.set_state("running")
    broken.log("ignored")
    broken.record_error("ignored error")
    broken.heartbeat_once()
    broken.close()
    assert broken.internal_error


def test_secrets_are_scrubbed_from_status_logs_and_journal(tmp_path: Path) -> None:
    telemetry = Telemetry(
        tmp_path,
        component="redaction-test",
        heartbeat_interval_s=0.05,
        metadata={
            "password": "SUPER_SECRET_PASSWORD",
            "token": "SUPER_SECRET_TOKEN",
            "nested": {"api_key": "SUPER_SECRET_API_KEY", "safe": "visible"},
        },
    )
    try:
        telemetry.log(
            "token=SUPER_SECRET_LOG_TOKEN Bearer SUPER_SECRET_BEARER "
            "https://user:SUPER_SECRET_URL_PW@example.invalid/x"
        )
        telemetry.set_metrics({"api_key": "SUPER_SECRET_METRIC_KEY", "elapsed_s": 1})
        telemetry.record_error(
            RuntimeError("password=SUPER_SECRET_ERROR_PW"),
            context={"authorization": "Bearer SUPER_SECRET_CONTEXT"},
            include_traceback=False,
        )
        telemetry.set_state(
            "running",
            details={"cookie": "SUPER_SECRET_COOKIE", "ok": True},
        )
    finally:
        telemetry.close()

    assert sanitize_text("Bearer abc.def_ghi") == "Bearer [REDACTED]"
    assert sanitize_value({"secret": "x", "safe": "y"}) == {
        "secret": "[REDACTED]",
        "safe": "y",
    }
    secrets = [
        "SUPER_SECRET_PASSWORD",
        "SUPER_SECRET_TOKEN",
        "SUPER_SECRET_API_KEY",
        "SUPER_SECRET_LOG_TOKEN",
        "SUPER_SECRET_BEARER",
        "SUPER_SECRET_URL_PW",
        "SUPER_SECRET_METRIC_KEY",
        "SUPER_SECRET_ERROR_PW",
        "SUPER_SECRET_CONTEXT",
        "SUPER_SECRET_COOKIE",
    ]
    texts = [
        telemetry.status_path.read_text(encoding="utf-8"),
        telemetry.app_log_path.read_text(encoding="utf-8"),
        telemetry.journal_path.read_text(encoding="utf-8")
        if telemetry.journal_path
        else "",
    ]
    for text in texts:
        for secret in secrets:
            assert secret not in text
        assert "[REDACTED]" in text
    status = read_status(telemetry.status_path)
    assert status is not None
    assert status["metadata"]["password"] == "[REDACTED]"
    assert status["metadata"]["nested"]["api_key"] == "[REDACTED]"
    assert status["metadata"]["nested"]["safe"] == "visible"
    assert status["metrics"]["api_key"] == "[REDACTED]"


def test_bounded_log_rotation_and_session_journal_retention(tmp_path: Path) -> None:
    config = ObservabilityConfig(
        heartbeat_interval_s=0,
        max_log_bytes=320,
        log_backup_count=2,
        max_journal_bytes=700,
        journal_backup_count=1,
        journal_retention=2,
    )
    telemetry = Telemetry(tmp_path, component="retention", config=config)
    try:
        for index in range(5):
            telemetry.new_session(
                state="running", metadata={"index": index, "pad": "x" * 120}
            )
            telemetry.log(f"line {index} " + "y" * 90)
            telemetry.log(f"second {index} " + "z" * 90)
        journals = list(telemetry.sessions_dir.glob("session-*.jsonl*"))
        assert len(journals) <= 2
        assert telemetry.journal_path is not None
        assert telemetry.journal_path.exists()
        logs = list(telemetry.logs_dir.glob("app.log*"))
        assert 1 <= len(logs) <= 3
        for log_file in logs:
            assert log_file.stat().st_size <= 420
        for journal in journals:
            assert journal.stat().st_size <= 1000
    finally:
        telemetry.close()
    # Closing must not resurrect pruned old journals.
    logs_after = list(telemetry.logs_dir.glob("app.log*"))
    assert len(logs_after) <= 3


def test_synthetic_worker_lifecycle_heartbeat_progress_and_error_events(
    tmp_path: Path,
) -> None:
    telemetry = Telemetry(
        tmp_path,
        component="synthetic-worker",
        heartbeat_interval_s=0.04,
        metadata={"worker_id": "synthetic-1"},
    )
    done = threading.Event()

    def synthetic_worker() -> None:
        try:
            telemetry.set_state("running", phase="work", details={"work_items": 3})
            telemetry.log("synthetic worker started")
            for item in range(1, 4):
                telemetry.progress("item processed", fields={"item": item})
                telemetry.set_metrics({"items_done": item})
                if item == 2:
                    telemetry.record_error(
                        TimeoutError("simulated timeout"),
                        context={"item": item, "phase": "work"},
                        include_traceback=False,
                    )
            telemetry.log("synthetic worker finished")
            telemetry.set_state("idle", phase="idle", details={"outcome": "completed"})
        finally:
            done.set()

    worker = threading.Thread(target=synthetic_worker, daemon=True)
    worker.start()
    assert done.wait(timeout=5.0)
    worker.join(timeout=2.0)
    _wait_until(
        lambda: (
            (read_status(telemetry.status_path) or {})
            .get("metrics", {})
            .get("items_done")
            == 3
        )
    )
    status = read_status(telemetry.status_path)
    assert status is not None
    assert status["state"] == "idle"
    assert status["details"]["outcome"] == "completed"
    assert status["metrics"]["items_done"] == 3
    assert status["error_count"] == 1
    assert status["last_error"]["type"] == "TimeoutError"
    assert status["last_error"]["context"] == {"item": 2, "phase": "work"}
    assert status["last_progress_epoch"] >= status["heartbeat_epoch"]
    assert telemetry.journal_path is not None
    events = [
        json.loads(line)
        for line in telemetry.journal_path.read_text(encoding="utf-8").splitlines()
    ]
    kinds = [event["event"] for event in events]
    assert "session_start" in kinds
    assert "state_change" in kinds
    assert kinds.count("progress") == 3
    assert "error" in kinds
    assert kinds.count("log") >= 2
    assert all(event["schema_version"] == SCHEMA_VERSION for event in events)
    assert all(event["run_id"] == status["run_id"] for event in events)
    telemetry.close()
    end_events = [
        json.loads(line)
        for line in telemetry.journal_path.read_text(encoding="utf-8").splitlines()
    ]
    assert end_events[-1]["event"] == "session_end"


def test_abrupt_process_termination_leaves_parseable_stale_status(
    tmp_path: Path,
) -> None:
    script = (
        "import sys, time\n"
        "from opencvbot.observability import Telemetry\n"
        f"t = Telemetry(r'{tmp_path}', component='synthetic-process', "
        "heartbeat_interval_s=0.05, initial_state='running', "
        "metadata={'kind': 'termination-test'})\n"
        "sys.stdout.write('READY\\n')\n"
        "sys.stdout.flush()\n"
        "while True:\n"
        "    time.sleep(0.1)\n"
    )
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO_ROOT) + os.pathsep + env.get("PYTHONPATH", "")
    python = getattr(sys, "_base_executable", None) or sys.executable
    process = subprocess.Popen(
        [python, "-c", script],
        cwd=str(REPO_ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        assert process.stdout is not None
        line = process.stdout.readline().strip()
        assert line == "READY", process.stderr.read() if process.stderr else ""
        status_path = tmp_path / "runtime_status.json"
        _wait_until(lambda: (read_status(status_path) or {}).get("pid") == process.pid)
        status = read_status(status_path)
        assert status is not None
        assert status["pid"] == process.pid
        assert status["heartbeat_active"] is True
        assert status["state"] == "running"
        last_hb = float(status["heartbeat_epoch"])

        process.terminate()
        process.wait(timeout=5.0)
        _wait_until(lambda: not observability.pid_is_alive(process.pid), timeout=5.0)

        # The status file stays valid JSON after abrupt termination.
        after = read_status(status_path)
        assert after is not None
        assert after["pid"] == process.pid
        assert after["run_id"] == status["run_id"]
        snapshot = read_runtime_status(
            status_path,
            max_heartbeat_age_s=0.2,
            now=last_hb + 2.0,
        )
        assert snapshot.status is not None
        assert snapshot.fresh is False
        assert snapshot.heartbeat_age_s is not None
        assert snapshot.heartbeat_age_s >= 2.0
        assert snapshot.process_alive is False
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5.0)
