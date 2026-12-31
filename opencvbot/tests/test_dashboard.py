"""Tests for the read-only single-session dashboard presentation adapter."""

from __future__ import annotations

import json
import time
from pathlib import Path

from opencvbot import dashboard as dash
from opencvbot.dashboard import (
    PREVIEW_SCENARIOS,
    SKILL_ICON_DIR,
    THEME,
    ClientHealth,
    FeedHealth,
    LogStore,
    build_diagnostic_bundle,
    build_session_view,
    diagnostic_rows,
    format_age,
    format_hms,
    get_preview_fixture,
    inspect_feed,
    level_for_xp,
    review_metrics,
    skill_icon_path,
    xp_for_level,
    xp_progress,
)


def _feed_active() -> FeedHealth:
    return FeedHealth(
        status="active",
        label="Active",
        age_s=0.2,
        game_state="LOGGED_IN",
        logged_in=True,
        fresh=True,
    )


def _client() -> ClientHealth:
    return ClientHealth(
        connected=True,
        label="Connected",
        detail="RuneLite - Testchar · PID 100 · 800×600 · background",
        pid=100,
        size=(800, 600),
        state="background",
    )


def _status(
    now: float,
    *,
    state: str = "running",
    phase: str = "combat",
    heartbeat_age: float = 0.5,
    progress_age: float | None = 5.0,
    started_age: float = 100.0,
    skills: dict | None = None,
    details: dict | None = None,
    outcome: str | None = None,
    last_error: str | None = None,
) -> dict:
    details_payload = {"current_operation": "Kill confirmed · Cow"}
    if outcome:
        details_payload["outcome"] = outcome
    if details:
        details_payload.update(details)
    metrics: dict = {}
    if skills is not None:
        metrics["skills"] = skills
    return {
        "schema_version": 1,
        "run_id": "abc123",
        "session_id": "session-1",
        "component": "opencvbot-gui",
        "state": state,
        "phase": phase,
        "started_epoch": now - started_age,
        "heartbeat_epoch": now - heartbeat_age,
        "heartbeat_interval_s": 1.0,
        "heartbeat_active": True,
        "updated_epoch": now - heartbeat_age,
        "last_progress_epoch": (now - progress_age)
        if progress_age is not None
        else None,
        "last_progress_note": "kill" if progress_age is not None else "",
        "progress_seq": 4 if progress_age is not None else 0,
        "completed_work": 4 if progress_age is not None else 0,
        "metadata": {},
        "details": details_payload,
        "metrics": metrics,
        "last_error": (
            {"type": "RuntimeError", "message": last_error} if last_error else None
        ),
        "error_count": 1 if last_error else 0,
    }


def _view(
    now: float,
    status: dict | None,
    *,
    feed: FeedHealth | None = None,
    client: ClientHealth | None = None,
    elapsed: float = 0.0,
    active: float | None = None,
    inactive: float | None = None,
    expected_skill: str | None = "Strength",
    activity_id: str = "combat",
    progress_fields: dict | None = None,
    **kwargs,
):
    return build_session_view(
        status=status,
        now=now,
        elapsed_s=elapsed,
        active_s=active,
        inactive_s=inactive,
        feed=feed or _feed_active(),
        client=client or _client(),
        expected_skill=expected_skill,
        activity_id=activity_id,
        activity_name=activity_id.title(),
        progress_fields=progress_fields or {},
        **kwargs,
    )


def test_osrs_xp_table_and_skill_progress_are_accurate() -> None:
    assert xp_for_level(1) == 0
    assert xp_for_level(2) == 83
    assert xp_for_level(10) == 1154
    assert xp_for_level(12) == 1584
    assert xp_for_level(92) == 6_517_253
    assert xp_for_level(99) == 13_034_431
    assert level_for_xp(0) == 1
    assert level_for_xp(82) == 1
    assert level_for_xp(83) == 2
    assert level_for_xp(13_034_430) == 98
    assert level_for_xp(13_034_431) == 99
    assert level_for_xp(999_999_999) == 99
    level, next_level, pct, remaining = xp_progress(4824)
    assert level == 20
    assert next_level == 21
    assert pct is not None and abs(pct - 64.5985401459854) < 1e-9
    assert remaining == 194
    assert xp_progress(13_034_431) == (99, None, 100.0, 0)
    assert xp_progress(None) == (None, None, None, None)


def test_duration_and_age_formatting() -> None:
    assert format_hms(0) == "00:00:00"
    assert format_hms(15) == "00:00:15"
    assert format_hms(3661) == "01:01:01"
    assert format_hms(360_000) == "100:00:00"
    assert format_hms(None) == "—"
    assert format_age(None) == "Unavailable"
    assert format_age(0.44) == "0.4s"
    assert format_age(12.2) == "12s"
    assert format_age(61) == "1m 01s"
    assert format_age(3720) == "1h 02m"


def test_bundled_skill_icons_present_and_pixel_preserving_metadata() -> None:
    assert skill_icon_path("Strength") == SKILL_ICON_DIR / "strength.png"
    assert skill_icon_path("Woodcutting") is not None
    assert skill_icon_path("Fishing") is not None
    assert skill_icon_path("Sailing") == SKILL_ICON_DIR / "sailing.png"
    assert skill_icon_path("Not A Skill") is None
    icons = list(SKILL_ICON_DIR.glob("*.png"))
    assert len(icons) == 24
    observed_skills = (
        "agility",
        "attack",
        "construction",
        "cooking",
        "crafting",
        "defence",
        "farming",
        "firemaking",
        "fishing",
        "fletching",
        "herblore",
        "hitpoints",
        "hunter",
        "magic",
        "mining",
        "prayer",
        "ranged",
        "runecraft",
        "sailing",
        "slayer",
        "smithing",
        "strength",
        "thieving",
        "woodcutting",
    )
    for key in observed_skills:
        assert skill_icon_path(key) == SKILL_ICON_DIR / f"{key}.png"
    attribution = SKILL_ICON_DIR / "ATTRIBUTION.md"
    assert attribution.is_file()
    text = attribution.read_text(encoding="utf-8")
    assert "CC BY-NC-SA 3.0" in text
    assert "Interface license" in text
    assert "sailing.png" in text


def test_feed_health_distinguishes_missing_invalid_stale_active_and_other_client(
    tmp_path: Path,
) -> None:
    now = time.time()
    missing = inspect_feed(tmp_path / "missing.json", now=now)
    assert missing.status == "missing"
    assert missing.label == "Unavailable"
    assert missing.fresh is False

    invalid = tmp_path / "invalid.json"
    invalid.write_text("{not json", encoding="utf-8")
    assert inspect_feed(invalid, now=now).status == "invalid"

    malformed = tmp_path / "malformed.json"
    malformed.write_text(json.dumps({"plugin": "other"}), encoding="utf-8")
    assert inspect_feed(malformed, now=now).status == "invalid"

    def payload(ts_ms: float, name: str = "Alice") -> dict:
        return {
            "plugin": "target-lens",
            "version": 1,
            "ts": ts_ms,
            "game_state": "LOGGED_IN",
            "canvas": {"w": 765, "h": 503},
            "player": {"name": name, "world": [3200, 3200], "plane": 0},
            "npcs": [],
            "objects": [],
            "items": [],
        }

    feed_path = tmp_path / "target-lens.json"
    feed_path.write_text(json.dumps(payload(now * 1000)), encoding="utf-8")
    active = inspect_feed(feed_path, player_name="Alice", max_age=5.0, now=now)
    assert active.status == "active" and active.active
    assert active.age_s is not None and active.age_s < 2
    assert active.game_state == "LOGGED_IN" and active.logged_in is True

    other = inspect_feed(feed_path, player_name="Bob", max_age=5.0, now=now)
    assert other.status == "other_client"
    assert other.fresh is False

    stale_path = tmp_path / "stale.json"
    stale_path.write_text(
        json.dumps(payload((now - 20) * 1000, "Alice")), encoding="utf-8"
    )
    stale = inspect_feed(stale_path, max_age=5.0, now=now)
    assert stale.status == "stale"
    assert stale.label == "Stale"
    assert stale.age_s is not None and stale.age_s >= 19
    # Last known data is retained but explicitly marked stale.
    assert stale.game_state == "LOGGED_IN"
    assert "20s old" in stale.reason or "19s old" in stale.reason


def test_skill_views_multiple_skills_baseline_rates_and_stale_marking() -> None:
    now = 1_700_000_000.0
    status = _status(
        now,
        skills={
            "Strength": {
                "xp": 4824,
                "session_start_xp": 1584,
                "observed_at_epoch": now - 2,
            },
            "Hitpoints": {
                "xp": 1510,
                "session_start_xp": 1380,
                "observed_at_epoch": now - 2,
            },
        },
    )
    view = _view(now, status, elapsed=3600, active=1800, inactive=1800)
    assert view.health == "healthy"
    assert [skill.name for skill in view.skills] == ["Strength", "Hitpoints"]
    assert view.primary_skill is not None
    strength = view.primary_skill
    assert strength.name == "Strength"
    assert strength.available is True
    assert (strength.level, strength.next_level, strength.xp_remaining) == (20, 21, 194)
    assert strength.session_xp == 3240
    assert strength.xp_per_hour == 3240.0
    assert strength.xp_per_hour_active == 6480.0
    assert strength.progress_pct is not None
    assert abs(strength.progress_pct - 64.5985401459854) < 1e-9
    assert strength.stale is False
    assert skill_icon_path(strength.name) is not None

    # Fresh heartbeat with old observation is stale, not silently fresh.
    old_status = _status(
        now,
        skills={
            "Strength": {
                "xp": 4824,
                "session_start_xp": 1584,
                "observed_at_epoch": now - 120,
            }
        },
    )
    old_view = _view(now, old_status, elapsed=3600)
    assert old_view.primary_skill is not None
    assert old_view.primary_skill.stale is True
    assert old_view.primary_skill.status == "stale"
    assert old_view.primary_skill.session_xp == 3240

    # Missing baseline: XP/level are known, session XP/rate stay unavailable.
    no_baseline = _view(
        now, _status(now, skills={"Strength": {"xp": 4824}}), elapsed=3600
    )
    skill = no_baseline.primary_skill
    assert skill is not None and skill.available and skill.level == 20
    assert skill.session_xp is None
    assert skill.xp_per_hour is None
    assert skill.status == "no_baseline"
    assert "baseline" in skill.reason.lower()

    # Invalid baseline is rejected rather than producing negative gain.
    invalid = _view(
        now,
        _status(now, skills={"Strength": {"xp": 4824, "session_start_xp": 9000}}),
        elapsed=3600,
    )
    assert invalid.primary_skill is not None
    assert invalid.primary_skill.session_xp is None
    assert invalid.primary_skill.status == "no_baseline"


def test_missing_xp_is_explicitly_unavailable_not_zero() -> None:
    now = 1_700_000_000.0
    status = _status(now)
    view = _view(
        now,
        status,
        elapsed=100,
        active=90,
        inactive=10,
        expected_skill="Woodcutting",
        activity_id="woodcutting",
    )
    assert view.primary_skill is not None
    skill = view.primary_skill
    assert skill.name == "Woodcutting"
    assert skill.available is False
    assert skill.level is None
    assert skill.session_xp is None
    assert skill.xp_per_hour is None
    assert "unavailable" in skill.reason.lower()
    assert view.count_label == "Chops"
    rows = {row.label: row for row in diagnostic_rows(view)}
    assert rows["Recognition FPS"].value == "Unavailable — not measured"
    assert rows["CPU / RSS"].value == "Unavailable — not measured"

    # Travel has no skill tracking rather than inventing one.
    travel = build_session_view(
        status=_status(
            now,
            phase="travel",
            details={"current_operation": "Replaying route · Lumbridge"},
        ),
        now=now,
        elapsed_s=10,
        active_s=10,
        inactive_s=0,
        feed=_feed_active(),
        client=_client(),
        expected_skill=None,
        activity_id="travel",
        activity_name="Travel",
    )
    assert travel.primary_skill is None
    assert travel.activity_name == "Travel"
    assert travel.count_label == "Routes"


def test_session_health_distinguishes_healthy_stalled_disconnected_stale_and_unavailable() -> (
    None
):
    now = 1_700_000_000.0
    healthy = _view(now, _status(now), elapsed=100, active=80, inactive=20)
    assert healthy.health == "healthy"
    assert healthy.reason == ""
    assert healthy.heartbeat_fresh is True
    assert healthy.progress_fresh is True
    assert (
        healthy.elapsed_s == 100 and healthy.active_s == 80 and healthy.inactive_s == 20
    )

    stalled = _view(
        now,
        _status(now, progress_age=241.0),
        elapsed=300,
        active=250,
        inactive=50,
    )
    assert stalled.health == "stalled"
    assert "No verified progress" in stalled.reason
    assert stalled.heartbeat_fresh is True
    assert stalled.progress_fresh is False
    assert stalled.progress_label == "Stalled"
    assert stalled.progress_age_s == 241.0

    # No progress at all after the stall threshold is also stalled.
    never = _view(
        now,
        _status(now, progress_age=None, started_age=180.0),
        elapsed=180,
        active=180,
        inactive=0,
    )
    assert never.health == "stalled"
    assert never.progress_age_s is None
    assert never.progress_fresh is False

    disconnected = _view(
        now,
        _status(now),
        elapsed=100,
        active=80,
        inactive=20,
        client=dash.disconnected_client("Bound RuneLite window is no longer available"),
    )
    assert disconnected.health == "disconnected"
    assert "no longer available" in disconnected.reason

    stale_hb = _view(
        now,
        _status(now, heartbeat_age=14.0),
        elapsed=100,
        active=80,
        inactive=20,
    )
    assert stale_hb.health == "stale"
    assert "heartbeat" in stale_hb.reason.lower()
    assert stale_hb.heartbeat_fresh is False
    assert stale_hb.progress_fresh is True

    stale_feed = _view(
        now,
        _status(now),
        elapsed=100,
        active=80,
        inactive=20,
        feed=FeedHealth(
            status="stale",
            label="Stale",
            age_s=10.0,
            game_state="LOGGED_IN",
            logged_in=True,
            max_age_s=5.0,
            reason="Last observation is 10s old (limit 5s)",
            fresh=False,
        ),
    )
    assert stale_feed.health == "stale"
    assert "observation" in stale_feed.reason.lower()

    unavailable = _view(
        now,
        None,
        elapsed=0,
        active=0,
        inactive=0,
        feed=dash._unavailable_feed("missing", "Unavailable", "feed missing"),
        client=dash.disconnected_client(),
    )
    assert unavailable.lifecycle == "unavailable"
    assert unavailable.health == "unavailable"
    assert unavailable.heartbeat_label == "Unavailable"
    assert unavailable.progress_label == "Not active"
    assert unavailable.telemetry_available is False

    stopped = _view(
        now,
        _status(now, state="idle", outcome="stopped"),
        elapsed=90,
        active=80,
        inactive=10,
    )
    assert stopped.lifecycle == "stopped"
    assert stopped.health == "stopped"

    errored = _view(
        now,
        _status(now, state="idle", phase="idle", outcome="error", last_error="boom"),
        elapsed=50,
        active=40,
        inactive=10,
    )
    assert errored.lifecycle == "error"
    assert errored.health == "error"
    assert errored.reason == "boom"
    assert errored.last_error == "boom"
    assert errored.error_count == 1

    process_dead = _view(
        now,
        _status(now),
        elapsed=10,
        active=10,
        inactive=0,
        process_alive=False,
    )
    assert process_dead.health == "stale"
    assert "not alive" in process_dead.reason

    # Timers are exhaustive: elapsed = active + inactive when derived.
    derived = _view(now, _status(now), elapsed=None, active=60, inactive=40)
    assert (derived.elapsed_s, derived.active_s, derived.inactive_s) == (
        100.0,
        60.0,
        40.0,
    )


def test_log_store_filters_bounds_and_redacts_exports() -> None:
    store = LogStore(limit=3)
    for index in range(5):
        store.append(
            f"message {index} token=SECRET_{index}",
            level="WARN" if index % 2 else "INFO",
            source="Runtime" if index < 3 else "XP",
            timestamp_epoch=1_700_000_000 + index,
        )
    assert len(store) == 3
    assert [record.message.split()[1] for record in store.records] == ["2", "3", "4"]
    assert "SECRET" not in store.records[0].message
    assert "[REDACTED]" in store.records[0].message
    assert store.sources() == ["Runtime", "XP"]
    assert len(store.filtered(search="message 4")) == 1
    assert len(store.filtered(level="INFO")) == 2
    assert len(store.filtered(level="WARN")) == 1
    assert len(store.filtered(source="Runtime")) == 1
    exported = store.export_records()
    assert len(exported) == 3
    assert all(record["severity"] in {"INFO", "WARN"} for record in exported)
    assert any("[REDACTED]" in record["message"] for record in exported)
    text = store.format_lines()
    assert "message 4" in text and "WARN" in text

    snapshot = list(store.records)
    store.clear_view()
    assert len(store) == 0
    assert len(snapshot) == 3  # in-memory snapshot unaffected
    assert len(store.sources()) == 0


def test_diagnostic_bundle_redacts_credentials_and_account_details() -> None:
    now = 1_700_000_000.0
    status = _status(now)
    status["metadata"] = {
        "application": "OSRS Agent",
        "client_title": "RuneLite - Alice",
        "api_token": "TOP_SECRET",
    }
    view = build_session_view(
        status=status,
        now=now,
        elapsed_s=100,
        active_s=80,
        inactive_s=20,
        feed=_feed_active(),
        client=ClientHealth(
            connected=True,
            label="Connected",
            detail="RuneLite - Alice · PID 100 · 800×600 · background",
            pid=100,
            size=(800, 600),
            state="background",
        ),
        expected_skill="Strength",
        activity_id="combat",
        activity_name="Combat",
    )
    store = LogStore()
    store.append("Bound to RuneLite - Alice password=hunter2", source="Client")
    rows = diagnostic_rows(view, buffered_events=len(store))
    bundle = build_diagnostic_bundle(
        view,
        status=status,
        logs=store.records,
        diagnostics=rows,
        account_names=[],
        extra={"app_log_path": r"C:\\Users\\jlam2\\private\\app.log"},
        exported_at=now,
    )
    serialized = json.dumps(bundle)
    assert "Alice" not in serialized
    assert "hunter2" not in serialized
    assert "TOP_SECRET" not in serialized
    assert "[REDACTED_ACCOUNT]" in serialized
    assert "[REDACTED]" in serialized
    assert bundle["runtime_status"]["metadata"]["client_title"] == "[REDACTED_ACCOUNT]"
    assert bundle["runtime_status"]["metadata"]["api_token"] == "[REDACTED]"
    assert bundle["extra"]["app_log_path"] == "app.log"
    assert "jlam2" not in serialized
    assert bundle["schema"] == "osrs-agent-diagnostics-v1"
    assert bundle["view"]["health"] == "healthy"


def test_preview_fixtures_cover_scenarios_without_fabricating_unavailable_fields() -> (
    None
):
    now = time.time()
    expected = {
        "combat-running": ("healthy", "Strength", 1),
        "woodcutting-running": ("healthy", "Woodcutting", 1),
        "fishing-running": ("healthy", "Fishing", 1),
        "stalled-progress": ("stalled", "Strength", 1),
        "disconnected": ("disconnected", "Strength", 1),
        "stale-telemetry": ("stale", "Strength", 1),
        "missing-xp": ("healthy", "Woodcutting", 1),
        "multiple-skills": ("healthy", "Strength", 3),
        "idle": ("idle", "Combat skills", 1),
        "stopped": ("stopped", "Strength", 1),
    }
    assert set(PREVIEW_SCENARIOS) == set(expected)
    for scenario in PREVIEW_SCENARIOS:
        fixture = get_preview_fixture(scenario, now=now)
        view = build_session_view(
            status=fixture["status"],
            now=now,
            elapsed_s=fixture["elapsed_s"],
            active_s=fixture["active_s"],
            inactive_s=fixture["inactive_s"],
            state_entered_epoch=fixture["state_entered_epoch"],
            feed=fixture["feed"],
            client=fixture["client"],
            expected_skill=fixture["expected_skill"],
            activity_id=fixture["activity_id"],
            activity_name=fixture["activity_name"],
            progress_fields=fixture["progress_fields"],
            preview=True,
            preview_label=fixture["preview_label"],
        )
        health, skill_name, skill_count = expected[scenario]
        assert view.preview is True
        assert "PREVIEW FIXTURE" in view.preview_label
        assert view.health == health, scenario
        assert view.primary_skill is not None
        assert view.primary_skill.name == skill_name
        assert len(view.skills) == skill_count
        rows = {row.label: row for row in diagnostic_rows(view)}
        assert "PREVIEW FIXTURE" in rows["Telemetry source"].value
        assert "simulated" in rows["Telemetry source"].value
        assert rows["Recognition FPS"].value == "Unavailable — not measured"
        assert rows["CPU / RSS"].value == "Unavailable — not measured"
        if scenario == "missing-xp":
            assert view.primary_skill.available is False
            assert view.primary_skill.session_xp is None
            assert "unavailable" in view.primary_skill.reason.lower()
        if scenario == "stalled-progress":
            assert view.heartbeat_fresh is True
            assert view.progress_fresh is False
            assert "No verified progress" in view.reason
        if scenario == "stale-telemetry":
            assert view.heartbeat_fresh is False
            assert view.primary_skill.stale is True
        if scenario == "multiple-skills":
            assert {skill.name for skill in view.skills} == {
                "Strength",
                "Hitpoints",
                "Attack",
            }
    try:
        get_preview_fixture("does-not-exist", now=now)
    except ValueError:
        pass
    else:  # pragma: no cover
        raise AssertionError("unknown preview scenario must be rejected")


def test_semantic_design_tokens_flow_stage_and_health_glyphs() -> None:
    assert THEME["success"] == "#83ca91"
    assert THEME["accent"] == "#eda54d"
    assert THEME["warning"] == "#eda54d"
    assert THEME["error"] == "#e58282"
    assert THEME["info"] == "#7da9dc"
    assert THEME["objective"] == "#b5a0df"
    assert THEME["muted"] == "#a1a6af"
    now = 1_700_000_000.0
    idle = _view(
        now, _status(now, state="idle", phase="idle"), expected_skill="Strength"
    )
    running = _view(now, _status(now), expected_skill="Strength")
    stopped = _view(
        now,
        _status(now, state="idle", phase="idle", outcome="stopped"),
        expected_skill="Strength",
    )
    assert (idle.flow_stage, idle.flow_label) == ("configure", "Configure")
    assert (running.flow_stage, running.flow_label) == ("monitor", "Monitor")
    assert (stopped.flow_stage, stopped.flow_label) == ("review", "Review")
    stalled = _view(now, _status(now, progress_age=241.0), expected_skill="Strength")
    assert stalled.health == "stalled"
    assert stalled.health_tone == "error"
    assert stalled.health_glyph == "\u25b2"
    assert running.health_glyph == "\u25cf"
    assert _feed_active().tone == "info"
    assert stalled.health_glyph != running.health_glyph


def test_log_search_requires_all_tokens_and_diagnostics_are_grouped() -> None:
    store = LogStore()
    store.append("Alpha beta token=SECRET", level="INFO", source="Runtime")
    store.append("Alpha gamma", level="WARN", source="XP")
    assert len(store.filtered(search="alpha")) == 2
    assert len(store.filtered(search="alpha beta")) == 1
    assert len(store.filtered(search="alpha beta token")) == 1
    now = 1_700_000_000.0
    view = _view(now, _status(now), elapsed=100, active=80, inactive=20)
    rows = diagnostic_rows(view, buffered_events=2)
    grouped = {row.label: row.group for row in rows}
    assert grouped["Verified outcomes"] == "Activity progress"
    assert grouped["Runtime heartbeat"] == "Runtime health"
    assert grouped["Target Lens feed"] == "Connectivity & observations"
    assert grouped["Recognition FPS"] == "Performance"
    verified = next(row for row in rows if row.label == "Verified outcomes")
    assert verified.value == "4 completed \u00b7 4 verified events"
    assert verified.tone == "success"


def test_review_metrics_reuse_final_session_telemetry() -> None:
    now = 1_700_000_000.0
    fixture = get_preview_fixture("stopped", now=now)
    view = build_session_view(
        status=fixture["status"],
        now=now,
        elapsed_s=fixture["elapsed_s"],
        active_s=fixture["active_s"],
        inactive_s=fixture["inactive_s"],
        state_entered_epoch=fixture["state_entered_epoch"],
        feed=fixture["feed"],
        client=fixture["client"],
        expected_skill=fixture["expected_skill"],
        activity_id=fixture["activity_id"],
        activity_name=fixture["activity_name"],
        progress_fields=fixture["progress_fields"],
        preview=True,
        preview_label=fixture["preview_label"],
    )
    metrics = {metric.label: metric for metric in review_metrics(view)}
    assert metrics["Final elapsed"].value == "00:41:49"
    assert metrics["Active"].value == "00:05:24"
    assert metrics["Inactive"].value == "00:36:25"
    assert metrics["Kills"].value == "235"
    assert "verified events" in metrics["Verified outcomes"].value
    assert metrics["Errors"].value == "0"
    assert view.flow_stage == "review"
    assert view.health == "stopped"
    assert view.primary_skill is not None
    assert view.primary_skill.name == "Strength"
    assert view.primary_skill.session_xp == 3240


def test_combat_without_skill_observations_does_not_attribute_strength() -> None:
    now = 1_700_000_000.0
    view = _view(
        now,
        _status(now),
        elapsed=100,
        active=90,
        inactive=10,
        expected_skill=dash.ACTIVITY_SKILLS["combat"],
        activity_id="combat",
    )
    assert view.primary_skill is not None
    assert view.primary_skill.name == "Combat skills"
    assert view.primary_skill.available is False
    assert view.primary_skill.icon_path is None
    assert "unavailable" in view.primary_skill.reason.lower()
    assert view.progress_description == "Kill confirmed"


def test_all_skill_observations_selection_rates_and_actual_zero() -> None:
    now = 1_700_000_000.0
    attack_xp = xp_for_level(15)
    strength_xp = xp_for_level(20) + 194
    woodcutting_xp = xp_for_level(35) + 10
    observations = {
        "attack": {
            "xp": attack_xp,
            "session_start_xp": attack_xp,
            "level": 15,
            "boosted": 16,
            "observed_at_epoch": now - 1,
        },
        "strength": {
            "xp": strength_xp,
            "session_start_xp": xp_for_level(20),
            "level": 20,
            "boosted": 20,
            "observed_at_epoch": now - 1,
        },
        "woodcutting": {
            "xp": woodcutting_xp,
            "session_start_xp": xp_for_level(35),
            "level": 35,
            "boosted": 36,
            "observed_at_epoch": now - 1,
        },
    }
    view = _view(
        now,
        _status(now),
        elapsed=100,
        active=80,
        inactive=20,
        expected_skill=dash.ACTIVITY_SKILLS["combat"],
        activity_id="combat",
        skill_observations=observations,
    )
    assert len(view.skills) == 3
    assert view.primary_skill is not None
    assert view.primary_skill.name == "Strength"
    assert view.primary_skill.xp == strength_xp
    assert view.primary_skill.session_xp == 194
    assert view.primary_skill.xp_per_hour == 194 * 3600 / 100
    assert view.primary_skill.reported_level == 20
    assert view.primary_skill.boosted_level == 20
    assert view.primary_skill.progress_pct is not None
    rows = {row.label: row for row in diagnostic_rows(view)}
    assert rows["Skill telemetry"].value == ("3 observed \u00b7 2 changed this session")
    assert rows["Skill telemetry"].tone == "info"

    # Actual zero is represented as 0 (not unavailable) when baseline is valid.
    zero_observations = {
        "attack": {"xp": attack_xp, "session_start_xp": attack_xp},
        "strength": {"xp": strength_xp, "session_start_xp": strength_xp},
    }
    zero_view = _view(
        now,
        _status(now),
        elapsed=100,
        active=80,
        inactive=20,
        expected_skill=dash.ACTIVITY_SKILLS["combat"],
        activity_id="combat",
        skill_observations=zero_observations,
    )
    assert zero_view.primary_skill is not None
    assert zero_view.primary_skill.name == "Attack"
    assert zero_view.primary_skill.session_xp == 0
    assert zero_view.primary_skill.xp_per_hour == 0.0
    zero_rows = {row.label: row for row in diagnostic_rows(zero_view)}
    assert zero_rows["Skill telemetry"].value == (
        "2 observed \u00b7 0 changed this session"
    )

    # Woodcutting/fishing map directly to their skill.
    wc = _view(
        now,
        _status(now, phase="woodcutting"),
        elapsed=100,
        active=90,
        inactive=10,
        expected_skill="Woodcutting",
        activity_id="woodcutting",
        skill_observations=observations,
    )
    assert wc.primary_skill is not None and wc.primary_skill.name == "Woodcutting"
    assert wc.primary_skill.session_xp == 10

    # Travel remains unsupported/no skill card even if the feed has skills.
    travel = _view(
        now,
        _status(now, phase="travel"),
        elapsed=100,
        active=90,
        inactive=10,
        expected_skill=None,
        activity_id="travel",
        skill_observations=observations,
    )
    assert travel.primary_skill is None
    assert len(travel.skills) == 3

    # Pre-session observations expose real XP/levels but no fabricated session XP.
    pre = _view(
        now,
        _status(now, state="idle", phase="idle", progress_age=None),
        elapsed=0,
        active=0,
        inactive=0,
        expected_skill="Woodcutting",
        activity_id="woodcutting",
        skill_observations={
            "woodcutting": {
                "xp": woodcutting_xp,
                "observed_at_epoch": now - 1,
            }
        },
    )
    assert pre.primary_skill is not None
    assert pre.primary_skill.available is True
    assert pre.primary_skill.level == 35
    assert pre.primary_skill.session_xp is None
    assert pre.primary_skill.xp_per_hour is None
    assert pre.primary_skill.status == "no_baseline"

    # Stale feed marks last-known skill data stale (no false healthy status).
    stale_feed = FeedHealth(
        status="stale",
        label="Stale",
        age_s=15.0,
        game_state="LOGGED_IN",
        logged_in=True,
        max_age_s=5.0,
        reason="Last observation is 15s old (limit 5s)",
        fresh=False,
    )
    stale_view = _view(
        now,
        _status(now),
        feed=stale_feed,
        elapsed=100,
        active=90,
        inactive=10,
        expected_skill="Woodcutting",
        activity_id="woodcutting",
        skill_observations=observations,
    )
    assert stale_view.health == "stale"
    assert stale_view.primary_skill is not None
    assert stale_view.primary_skill.stale is True
    assert "feed is stale" in stale_view.primary_skill.reason
