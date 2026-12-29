"""Tests for the reusable observability/telemetry contract."""

from __future__ import annotations

import json
import os
import re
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
    inspect_process,
    list_run_statuses,
    process_start_time_for_pid,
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
        assert status["last_progress_at"] is None
        assert status["last_progress_epoch"] is None
        assert status["progress_seq"] == 0
        assert status["completed_work"] == 0
        assert status["last_activity_epoch"] > 0
        assert status["legacy_status_owner"] is True
        assert status["run_status_file"] == f"runs/{status['session_id']}.json"
        assert telemetry.run_status_path is not None
        assert telemetry.run_status_path.exists()
        assert status["metadata"]["worker"] == "synthetic"
        assert status["metadata"]["nested"]["token"] == "[REDACTED]"
        first_run_id = status["run_id"]
        first_session = status["session_id"]
        first_journal = telemetry.journal_path
        assert first_journal is not None and first_journal.exists()
        assert first_session in first_journal.name

        # State transitions are written immediately, without waiting for a beat,
        # and are activity (not meaningful forward progress).
        telemetry.set_state("running", phase="phase-a", details={"step": 1})
        status2 = read_status(telemetry.status_path)
        assert status2 is not None
        assert status2["state"] == "running"
        assert status2["phase"] == "phase-a"
        assert status2["details"]["step"] == 1
        assert status2["last_activity_epoch"] >= status["last_activity_epoch"]
        assert status2["last_progress_epoch"] is None
        assert status2["progress_seq"] == 0

        # Explicit progress advances the monotonic sequence/completed counter.
        telemetry.progress("unit done", fields={"units": 1}, completed=2)
        status_progress = read_status(telemetry.status_path)
        assert status_progress is not None
        assert status_progress["progress_seq"] == 1
        assert status_progress["completed_work"] == 2
        assert status_progress["last_progress_epoch"] is not None
        assert status_progress["last_progress_note"] == "unit done"
        assert (
            status_progress["last_activity_epoch"]
            == status_progress["last_progress_epoch"]
        )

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
        assert status3["progress_seq"] == 0
        assert status3["completed_work"] == 0
        assert status3["last_progress_epoch"] is None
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
    assert status["last_progress_epoch"] is not None
    assert status["last_activity_epoch"] >= status["last_progress_epoch"]
    assert status["progress_seq"] == 3
    assert status["completed_work"] == 3
    assert status["last_progress_note"] == "item processed"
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
        assert snapshot.process_identity_ok is False
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5.0)


def test_alive_logging_worker_without_progress_tracks_activity_only(
    tmp_path: Path,
) -> None:
    telemetry = Telemetry(
        tmp_path,
        component="no-progress-worker",
        heartbeat_interval_s=0.03,
    )
    try:
        initial = read_status(telemetry.status_path)
        assert initial is not None
        assert initial["last_progress_epoch"] is None
        assert initial["progress_seq"] == 0
        assert initial["completed_work"] == 0
        assert initial["last_activity_epoch"] is not None
        initial_activity = float(initial["last_activity_epoch"])

        time.sleep(0.05)
        for index in range(5):
            telemetry.log(f"alive log line {index}")
            time.sleep(0.01)
        telemetry.heartbeat_once()
        after_logs = read_runtime_status(telemetry.status_path, check_process=False)
        assert after_logs.status is not None
        assert after_logs.fresh is True
        assert after_logs.status["last_log"] == "alive log line 4"
        assert after_logs.status["last_progress_epoch"] is None
        assert after_logs.status["last_progress_at"] is None
        assert after_logs.status["progress_seq"] == 0
        assert after_logs.status["completed_work"] == 0
        assert float(after_logs.status["last_activity_epoch"]) > initial_activity

        # Heartbeats update liveness only, not activity or progress.
        hb = float(after_logs.status["heartbeat_epoch"])
        _wait_until(
            lambda: (
                (read_status(telemetry.status_path) or {}).get("heartbeat_epoch", 0)
                > hb
            )
        )
        heartbeat_only = read_status(telemetry.status_path)
        assert heartbeat_only is not None
        assert float(heartbeat_only["heartbeat_epoch"]) > hb
        assert heartbeat_only["last_progress_epoch"] is None
        assert (
            heartbeat_only["last_activity_epoch"]
            == after_logs.status["last_activity_epoch"]
        )

        # Explicit progress advances a monotonic sequence + completed counter.
        telemetry.progress("killed goblin", fields={"kills": 1}, completed=2)
        progressed = read_status(telemetry.status_path)
        assert progressed is not None
        assert progressed["progress_seq"] == 1
        assert progressed["completed_work"] == 2
        assert progressed["last_progress_note"] == "killed goblin"
        progress_epoch = progressed["last_progress_epoch"]
        assert progress_epoch is not None
        activity_epoch = progressed["last_activity_epoch"]

        telemetry.log("routine diagnostic after progress")
        telemetry.heartbeat_once()
        after_more_logs = read_status(telemetry.status_path)
        assert after_more_logs is not None
        assert after_more_logs["last_progress_epoch"] == progress_epoch
        assert after_more_logs["progress_seq"] == 1
        assert after_more_logs["completed_work"] == 2
        assert float(after_more_logs["last_activity_epoch"]) >= float(activity_epoch)

        telemetry.progress("looted drop", completed=1)
        final = read_status(telemetry.status_path)
        assert final is not None
        assert final["progress_seq"] == 2
        assert final["completed_work"] == 3
        assert final["last_progress_note"] == "looted drop"

        assert telemetry.journal_path is not None
        events = [
            json.loads(line)
            for line in telemetry.journal_path.read_text(encoding="utf-8").splitlines()
        ]
        progress_events = [e for e in events if e["event"] == "progress"]
        assert [e["progress_seq"] for e in progress_events] == [1, 2]
        assert [e["completed_work"] for e in progress_events] == [2, 3]
        assert any(e["event"] == "log" for e in events)
    finally:
        telemetry.close()


def test_process_identity_detects_pid_reuse_by_start_time(tmp_path: Path) -> None:
    telemetry = Telemetry(
        tmp_path,
        component="identity-test",
        heartbeat_interval_s=0.05,
    )
    try:
        snapshot = read_runtime_status(telemetry.status_path)
        assert snapshot.status is not None
        assert snapshot.process_alive is True
        assert snapshot.process_identity_ok is True
        assert snapshot.process_check_reason is None
        actual_start = process_start_time_for_pid(os.getpid())
        assert actual_start is not None
        assert snapshot.process_start_observed_epoch == pytest.approx(
            actual_start, abs=1.0
        )
        status = snapshot.status
        assert float(status["process_started_epoch"]) == pytest.approx(
            actual_start, abs=2.0
        )

        # Same PID, different start time => PID was reused, not our process.
        reused = dict(status)
        reused["process_started_epoch"] = float(status["process_started_epoch"]) - 3600
        reused_path = tmp_path / "reused_pid_status.json"
        atomic_write_json(reused_path, reused)
        check = read_runtime_status(
            reused_path,
            check_process=True,
            process_start_tolerance_s=2.0,
        )
        assert check.status is not None
        assert check.process_alive is True
        assert check.process_identity_ok is False
        assert check.process_check_reason == "process_start_time_mismatch"
        assert check.process_start_observed_epoch == pytest.approx(
            actual_start, abs=1.0
        )

        # Missing PID is not alive and fails identity.
        missing = inspect_process(2_147_000_000, expected_start_epoch=1.0)
        assert missing.alive is False
        assert missing.identity_ok is False
    finally:
        telemetry.close()


def test_run_status_files_are_bounded_by_retention(tmp_path: Path) -> None:
    config = ObservabilityConfig(
        heartbeat_interval_s=0,
        run_status_retention=2,
    )
    telemetry = Telemetry(tmp_path, component="run-retention", config=config)
    try:
        for index in range(5):
            telemetry.new_session(state="running", metadata={"index": index})
        files = list(telemetry.runs_dir.glob("*.json"))
        assert len(files) <= 2
        assert telemetry.run_status_path is not None
        assert telemetry.run_status_path.exists()
        assert telemetry.run_status_path in files
    finally:
        telemetry.close()


def test_multiple_worker_processes_single_legacy_owner_and_safe_log_rotation(
    tmp_path: Path,
) -> None:
    script = r"""
import os, sys, time
from opencvbot.observability import ObservabilityConfig, Telemetry
base = sys.argv[1]
label = sys.argv[2]
config = ObservabilityConfig(
    heartbeat_interval_s=0.05,
    max_log_bytes=350,
    log_backup_count=2,
    max_journal_bytes=700,
    journal_backup_count=1,
    journal_retention=10,
    run_status_retention=10,
)
telemetry = Telemetry(
    base,
    component=f"worker-{label}",
    config=config,
    initial_state="running",
    metadata={"worker": label},
)
sys.stdout.write("READY\n")
sys.stdout.flush()
index = 0
while True:
    message = f"log-marker-{os.getpid()}-{index}"
    if index == 0:
        message += " token=LEAKVALUE"
    telemetry.log(message)
    index += 1
    time.sleep(0.03)
"""
    python = getattr(sys, "_base_executable", None) or sys.executable
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO_ROOT) + os.pathsep + env.get("PYTHONPATH", "")
    processes: list[subprocess.Popen[str]] = []
    try:
        for label in ("A", "B", "C"):
            proc = subprocess.Popen(
                [python, "-c", script, str(tmp_path), label],
                cwd=str(REPO_ROOT),
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            processes.append(proc)
            assert proc.stdout is not None
            assert proc.stdout.readline().strip() == "READY"
        child_pids = {proc.pid for proc in processes}

        _wait_until(
            lambda: (
                len(
                    [
                        s
                        for s in list_run_statuses(tmp_path, check_process=False)
                        if s.status is not None
                    ]
                )
                >= 3
            )
        )

        def log_bytes() -> int:
            total = 0
            for path in (tmp_path / "logs").glob("app.log*"):
                try:
                    total += path.stat().st_size
                except FileNotFoundError:
                    # Workers continuously rotate the logs; a shard can move
                    # between glob() and stat().
                    continue
            return total

        _wait_until(lambda: log_bytes() >= 500)
        snapshots = [
            s
            for s in list_run_statuses(tmp_path, check_process=False)
            if s.status is not None
        ]
        assert {int(s.status["pid"]) for s in snapshots} == child_pids
        assert len({s.status["run_id"] for s in snapshots}) == 3
        assert len({s.status["session_id"] for s in snapshots}) == 3
        owners = [s for s in snapshots if s.status["legacy_status_owner"] is True]
        assert len(owners) == 1
        owner = owners[0]
        legacy = read_status(tmp_path / "runtime_status.json")
        assert legacy is not None
        assert legacy["run_id"] == owner.status["run_id"]
        assert legacy["pid"] == owner.status["pid"]
        for snap in snapshots:
            run_file = tmp_path / snap.status["run_status_file"]
            assert run_file.exists()
            assert read_status(run_file) is not None

        line_re = re.compile(
            r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z "
            r"(?:INFO  |WARNING |ERROR )worker-[A-Z]: .+$"
        )
        # Workers are still writing and rotating app.log while we inspect it;
        # retry if a shard rotates away or briefly exceeds the rotation limit
        # because our read blocked its rename on Windows.
        deadline = time.monotonic() + 5.0
        last_problem = "no log data"
        while True:
            log_files = sorted((tmp_path / "logs").glob("app.log*"))
            all_text = ""
            marker_lines = 0
            retry = False
            try:
                for path in log_files:
                    data = path.read_bytes()
                    if len(data) > 350:
                        raise ValueError(f"transient shard size {len(data)}")
                    text = data.decode("utf-8")
                    all_text += text
                    for line in text.splitlines():
                        if not line_re.match(line):
                            raise ValueError(f"transient partial line {line!r}")
                        if "log-marker-" in line:
                            marker_lines += 1
            except (FileNotFoundError, ValueError) as exc:
                last_problem = repr(exc)
                retry = True
            if not retry:
                assert 1 <= len(log_files) <= 3
                break
            if time.monotonic() >= deadline:
                raise AssertionError(
                    f"log shards kept rotating during read: {last_problem}"
                )
            time.sleep(0.02)
        assert marker_lines >= 3
        assert "LEAKVALUE" not in all_text
        assert "[REDACTED]" in all_text

        # Kill the legacy owner; another independent worker takes over the
        # single-writer legacy snapshot while keeping its own per-run file.
        old_owner_pid = int(owner.status["pid"])
        old_owner_run = owner.status["run_id"]
        owner_proc = next(p for p in processes if p.pid == old_owner_pid)
        owner_proc.kill()
        owner_proc.wait(timeout=5.0)
        _wait_until(lambda: not observability.pid_is_alive(old_owner_pid), timeout=5.0)

        def new_owner_ready() -> bool:
            status = read_status(tmp_path / "runtime_status.json")
            if not status:
                return False
            return status.get("run_id") != old_owner_run and status.get(
                "legacy_status_owner"
            )

        _wait_until(new_owner_ready, timeout=5.0)
        new_legacy = read_status(tmp_path / "runtime_status.json")
        assert new_legacy is not None
        assert int(new_legacy["pid"]) in child_pids - {old_owner_pid}
        alive_snapshots = [
            s
            for s in list_run_statuses(tmp_path, check_process=False)
            if s.status is not None
            and s.status.get("pid") != old_owner_pid
            and s.status.get("legacy_status_owner") is True
        ]
        assert len(alive_snapshots) == 1
        assert alive_snapshots[0].status["run_id"] == new_legacy["run_id"]
    finally:
        for proc in processes:
            if proc.poll() is None:
                proc.kill()
        for proc in processes:
            try:
                proc.wait(timeout=5.0)
            except Exception:  # noqa: BLE001, S110
                pass
            for stream in (proc.stdout, proc.stderr):
                if stream is not None:
                    stream.close()
