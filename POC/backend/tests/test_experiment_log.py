"""Tests for the append-only structured experiment/evaluation ledger."""
from __future__ import annotations

import json
from datetime import datetime

import pytest

from backend.app.experiment_log import (
    ExperimentLogError,
    load_experiments,
    record_experiment,
    summarize_experiments,
)


def test_record_and_load_roundtrip(tmp_path):
    ledger = tmp_path / "experiments.jsonl"
    record = record_experiment(
        "exp-001",
        observation="baseline measured",
        problem="no ledger",
        hypothesis="jsonl works",
        alternatives=["sqlite", "markdown"],
        decision="use jsonl",
        experiment="append one record",
        validation={"tests": 1, "passed": True},
        metrics_before={"tests": 81},
        metrics_after={"tests": 83},
        status="accepted",
        tags=["observability"],
        baseline_commit="abc1234",
        path=ledger,
    )
    assert record["schema_version"] == 1
    assert record["experiment_id"] == "exp-001"
    assert record["baseline_commit"] == "abc1234"
    assert record["status"] == "accepted"
    datetime.fromisoformat(record["timestamp"])
    loaded = load_experiments(ledger)
    assert loaded == [record]


def test_append_preserves_order_and_independent_records(tmp_path):
    ledger = tmp_path / "experiments.jsonl"
    for index in range(3):
        record_experiment(f"exp-{index}", observation=f"obs {index}", path=ledger,
                          baseline_commit="abc1234")
    records = load_experiments(ledger)
    assert [r["experiment_id"] for r in records] == ["exp-0", "exp-1", "exp-2"]
    lines = ledger.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 3 and all(json.loads(line)["schema_version"] == 1 for line in lines)


def test_validation_rejects_bad_inputs(tmp_path):
    ledger = tmp_path / "experiments.jsonl"
    with pytest.raises(ExperimentLogError):
        record_experiment("", observation="x", path=ledger)
    with pytest.raises(ExperimentLogError):
        record_experiment("id", observation="  ", path=ledger)
    with pytest.raises(ExperimentLogError):
        record_experiment("id", observation="x", status="maybe", path=ledger)
    with pytest.raises(ExperimentLogError):
        record_experiment("id", observation="x", metrics_before=[1], path=ledger)
    with pytest.raises(ExperimentLogError):
        record_experiment("id", observation="x", extra={"status": "override"}, path=ledger)
    assert not ledger.exists()


def test_load_tolerates_malformed_lines_when_not_strict(tmp_path):
    ledger = tmp_path / "experiments.jsonl"
    record_experiment("valid", observation="ok", path=ledger, baseline_commit="abc")
    with ledger.open("a", encoding="utf-8") as handle:
        handle.write("not-json\n")
        handle.write("[1, 2, 3]\n")
    with pytest.raises(ExperimentLogError):
        load_experiments(ledger)
    records = load_experiments(ledger, strict=False)
    assert [r["experiment_id"] for r in records] == ["valid"]
    assert load_experiments(tmp_path / "missing.jsonl") == []


def test_summarize_counts_statuses_and_latest(tmp_path):
    ledger = tmp_path / "experiments.jsonl"
    record_experiment("a", observation="a", status="accepted", path=ledger, baseline_commit="x")
    record_experiment("b", observation="b", status="rejected", path=ledger, baseline_commit="x")
    record_experiment("c", observation="c", status="accepted", path=ledger, baseline_commit="x")
    summary = summarize_experiments(load_experiments(ledger))
    assert summary["count"] == 3
    assert summary["by_status"]["accepted"] == 2
    assert summary["by_status"]["rejected"] == 1
    assert summary["by_status"]["inconclusive"] == 0
    assert summary["experiment_ids"] == ["a", "b", "c"]
    assert summary["latest_timestamp"]
