"""Continuous collection preserves failed windows, cached overlap and downtime."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone

import pytest

from mcad.db import get_session_factory, make_engine
from mcad.migrations import migrate
from mcad.models import AIRun
from mcad.research_windows import plan_window
from mcad.service import iso


NOW = datetime(2026, 11, 23, 18)


@pytest.fixture
def factory():
    engine = make_engine("sqlite+pysqlite:///:memory:")
    migrate(engine)
    try:
        yield get_session_factory(engine)
    finally:
        engine.dispose()


def completed_audit(start, end):
    return {"version": 1, "windowStart": iso(start), "windowEnd": iso(end),
        "passes": [
            {"name": "primary", "status": "completed", "queries": ["port ransomware today"], "candidateLimitReached": False},
            {"name": "gap_check", "status": "completed", "queries": ["AIS spoofed vessel today"], "candidateLimitReached": False},
        ], "limitations": [], "deferredLeads": []}


def add_run(factory, end, *, status="completed", audit=None, started=None):
    with factory.begin() as session:
        run = AIRun(status=status, started_at=started or end, finished_at=started or end,
            coverage=audit if audit is not None else completed_audit(end - timedelta(hours=10), end))
        session.add(run)
        session.flush()
        return run.id


@pytest.mark.parametrize("runs,interval,overlap", [(3, 8, 2), (4, 6, 1.5), (6, 4, 1)])
def test_bootstrap_covers_current_day_and_one_interval(factory, runs, interval, overlap):
    result = plan_window(factory, NOW, runs)
    assert result == {"window_start": NOW.replace(hour=0), "window_end": NOW,
        "checkpoint": None, "mode": "bootstrap", "overlap_hours": overlap,
        "scheduled_interval_hours": interval}
    early = NOW.replace(hour=1)
    assert plan_window(factory, early, runs)["window_start"] == early - timedelta(hours=interval + overlap)


def test_latest_continuous_discovery_drives_window_not_configured_lookback(factory):
    previous = NOW - timedelta(hours=8)
    add_run(factory, previous)
    result = plan_window(factory, NOW, 3)
    assert result["checkpoint"] == previous
    assert result["window_start"] == previous - timedelta(hours=2)
    assert result["window_end"] == NOW and result["mode"] == "incremental"


@pytest.mark.parametrize("mutation", ["failure", "truncated", "budget", "queries", "same_queries", "legacy", "exact", "replay", "ineligible", "running", "future", "bad_date"])
def test_partial_failed_benchmark_and_replayed_runs_cannot_skip_time(factory, mutation):
    previous, later = NOW - timedelta(hours=8), NOW - timedelta(hours=1)
    add_run(factory, previous)
    audit = completed_audit(previous - timedelta(hours=2), later)
    status = "completed"
    if mutation == "failure":
        audit["passes"][1]["status"] = "failed"
    elif mutation == "truncated":
        audit["passes"][0]["candidateLimitReached"] = True
    elif mutation == "budget":
        audit["passes"][1]["status"] = "skipped_budget"
    elif mutation == "queries":
        audit["passes"][1]["queries"] = []
    elif mutation == "same_queries":
        audit["passes"][1]["queries"] = ["PORT   RANSOMWARE TODAY"]
    elif mutation == "legacy":
        audit = {}
    elif mutation == "exact":
        audit["exactReportingWindow"] = True
    elif mutation == "replay":
        audit["limitations"] = ["Reused saved discovery; this is a verification retry."]
    elif mutation == "ineligible":
        audit["discoveryCheckpointEligible"] = False
    elif mutation == "running":
        status = "running"
    elif mutation == "future":
        audit["windowEnd"] = iso(NOW + timedelta(minutes=1))
    elif mutation == "bad_date":
        audit["windowStart"] = "not a date"
    add_run(factory, later, audit=audit, status=status)
    assert plan_window(factory, NOW, 3)["checkpoint"] == previous


def test_explicit_legacy_candidate_limit_note_blocks_checkpoint(factory):
    previous = NOW - timedelta(hours=8)
    add_run(factory, previous)
    audit = completed_audit(previous, NOW)
    audit["limitations"] = ["primary: candidate limit reached; additional leads may remain."]
    add_run(factory, NOW, audit=audit)
    assert plan_window(factory, NOW, 3)["checkpoint"] == previous


def test_failed_verification_retains_discovery_checkpoint_only_with_recoverable_queue(factory):
    previous, latest = NOW - timedelta(hours=8), NOW - timedelta(hours=1)
    add_run(factory, previous)
    audit = completed_audit(previous - timedelta(hours=2), latest)
    audit.update(discoveryCheckpointEligible=True, verification={"status": "failed"},
        deferredLeads=[{"title": "Synthetic unresolved lead", "sourceUrls": ["https://example.com/report"]}])
    run_id = add_run(factory, latest, audit=audit, status="failed")
    assert plan_window(factory, NOW, 3)["checkpoint"] == latest
    with factory.begin() as session:
        invalid = deepcopy(session.get(AIRun, run_id).coverage)
        invalid["deferredLeads"] = []
        session.get(AIRun, run_id).coverage = invalid
    assert plan_window(factory, NOW, 3)["checkpoint"] == previous


def test_failed_legacy_verification_does_not_imply_queue_recoverability(factory):
    audit = completed_audit(NOW - timedelta(hours=8), NOW)
    audit["deferredLeads"] = [{"title": "Not explicitly durable"}]
    add_run(factory, NOW, audit=audit, status="failed")
    assert plan_window(factory, NOW, 3)["checkpoint"] is None


def test_multi_day_downtime_is_caught_up_without_rolling_lower_bound_forward(factory):
    previous = NOW - timedelta(days=5)
    add_run(factory, previous)
    first = plan_window(factory, NOW, 3)
    assert first["mode"] == "catchup"
    assert first["window_start"] == previous - timedelta(hours=2)
    assert first["window_end"] == previous + timedelta(days=1)
    add_run(factory, NOW - timedelta(seconds=1), audit=completed_audit(first["window_start"], first["window_end"]))
    second = plan_window(factory, NOW, 3)
    assert second["window_start"] == first["window_end"] - timedelta(hours=2)
    assert second["window_end"] == previous + timedelta(days=2)


def saturated_audit(start, end, checkpoint=None):
    audit = completed_audit(start, end)
    audit.update(windowMode="catchup", checkpointAt=iso(checkpoint), discoveryCheckpointEligible=False)
    audit["passes"][1]["candidateLimitReached"] = True
    return audit


def test_saturated_catchup_shrinks_without_skipping_and_resets_after_success(factory):
    checkpoint = NOW - timedelta(days=5)
    add_run(factory, checkpoint)
    for step, hours in enumerate([24, 12, 6, 3, 1.5, 1, 1]):
        clock = NOW + timedelta(hours=8 * step)
        window = plan_window(factory, clock, 3)
        assert window["checkpoint"] == checkpoint and window["mode"] == "catchup"
        assert window["window_end"] == checkpoint + timedelta(hours=hours)
        assert window["overlap_hours"] == min(hours, 2)
        assert window["window_start"] == checkpoint - timedelta(hours=window["overlap_hours"])
        audit = saturated_audit(window["window_start"], window["window_end"], checkpoint)
        add_run(factory, clock, audit=audit)

    success = completed_audit(window["window_start"], window["window_end"])
    add_run(factory, clock + timedelta(seconds=1), audit=success)
    next_window = plan_window(factory, clock + timedelta(hours=8), 3)
    assert next_window["checkpoint"] == window["window_end"]
    assert next_window["window_start"] == window["window_end"] - timedelta(hours=2)
    assert next_window["window_end"] == window["window_end"] + timedelta(days=1)


def test_saturated_bootstrap_retries_earliest_half_even_after_an_outage(factory):
    start = NOW.replace(hour=0)
    capped = saturated_audit(start, NOW)
    capped["windowMode"] = "bootstrap"
    add_run(factory, NOW, audit=capped)
    retry = plan_window(factory, NOW + timedelta(hours=8), 3)
    assert retry["checkpoint"] is None and retry["mode"] == "catchup"
    assert retry["window_start"] == start
    assert retry["window_end"] == start + timedelta(hours=9)
    failure = completed_audit(start, retry["window_end"])
    failure["passes"][1]["status"] = "failed"
    failure["windowMode"] = "catchup"
    add_run(factory, NOW + timedelta(hours=8), audit=failure, status="failed")
    assert plan_window(factory, NOW + timedelta(hours=16), 3) == retry


@pytest.mark.parametrize("reason", [
    "exact", "exact_mode", "replay", "disjoint", "prior_checkpoint", "outage", "running", "other_limit",
])
def test_unrelated_or_incomplete_runs_do_not_shorten_catchup(factory, reason):
    checkpoint = NOW - timedelta(days=3)
    add_run(factory, checkpoint)
    expected = plan_window(factory, NOW, 3)
    audit = saturated_audit(expected["window_start"], expected["window_end"], checkpoint)
    if reason == "exact":
        audit["exactReportingWindow"] = True
    elif reason == "exact_mode":
        audit["windowMode"] = "exact"
    elif reason == "replay":
        audit["replayed"] = True
    elif reason == "disjoint":
        audit["windowStart"] = iso(checkpoint + timedelta(hours=1))
    elif reason == "prior_checkpoint":
        audit["checkpointAt"] = iso(checkpoint - timedelta(hours=1))
    elif reason == "outage":
        audit["passes"][0]["status"] = "failed"
    elif reason == "other_limit":
        audit["passes"][1]["candidateLimitReached"] = False
        audit["limitations"] = ["Deferred queue capacity reached."]
    add_run(factory, NOW, audit=audit, status="running" if reason == "running" else "failed")
    assert plan_window(factory, NOW, 3) == expected


def test_disjoint_later_audit_does_not_hide_a_missing_interval(factory):
    previous = NOW - timedelta(days=3)
    add_run(factory, previous)
    add_run(factory, NOW, audit=completed_audit(NOW - timedelta(hours=8), NOW))
    assert plan_window(factory, NOW, 3)["checkpoint"] == previous


@pytest.mark.parametrize("marker", [{"windowMode": "bootstrap"}, {"discoveryCheckpointEligible": False}])
def test_first_failed_window_survives_midnight_and_is_retried_in_bounded_chunks(factory, marker):
    old_start, old_end = NOW - timedelta(days=3, hours=18), NOW - timedelta(days=3)
    failed = completed_audit(old_start, old_end)
    failed["passes"][0]["status"] = "failed"
    failed.update(marker)
    add_run(factory, old_end, audit=failed, status="failed")
    retry = plan_window(factory, NOW, 3)
    assert retry["checkpoint"] is None and retry["mode"] == "catchup"
    assert retry["window_start"] == old_start
    assert retry["window_end"] == old_start + timedelta(hours=24)
    add_run(factory, NOW - timedelta(seconds=1), audit=completed_audit(retry["window_start"], retry["window_end"]))
    continued = plan_window(factory, NOW, 3)
    assert continued["checkpoint"] == retry["window_end"]
    assert continued["window_start"] == retry["window_end"] - timedelta(hours=2)


def test_initial_disjoint_success_does_not_erase_failed_bootstrap_window(factory):
    old_start, old_end = NOW - timedelta(days=3, hours=18), NOW - timedelta(days=3)
    failed = completed_audit(old_start, old_end)
    failed["passes"][0]["status"] = "failed"
    failed["windowMode"] = "bootstrap"
    add_run(factory, old_end, audit=failed, status="failed")
    add_run(factory, NOW, audit=completed_audit(NOW - timedelta(hours=8), NOW))
    retry = plan_window(factory, NOW, 3)
    assert retry["checkpoint"] is None
    assert retry["window_start"] == old_start


def test_failed_legacy_fixed_lookback_does_not_force_historical_catchup_on_transition(factory):
    failed = completed_audit(NOW - timedelta(days=7), NOW - timedelta(hours=1))
    failed["passes"][0]["status"] = "failed"
    failed["deferredLeads"] = [{"title": "Retained separately by the monitor"}]
    add_run(factory, NOW - timedelta(hours=1), audit=failed, status="failed")
    transition = plan_window(factory, NOW, 3)
    assert transition["checkpoint"] is None and transition["mode"] == "bootstrap"
    assert transition["window_start"] == NOW.replace(hour=0)
    assert transition["window_end"] == NOW


def test_current_run_can_be_explicitly_excluded(factory):
    current = add_run(factory, NOW)
    assert plan_window(factory, NOW, 3)["checkpoint"] == NOW
    assert plan_window(factory, NOW, 3, current)["checkpoint"] is None


def test_aware_clock_is_converted_to_portable_utc(factory):
    aware = NOW.replace(tzinfo=timezone(timedelta(hours=2)))
    assert plan_window(factory, aware, 3)["window_end"] == NOW - timedelta(hours=2)


@pytest.mark.parametrize("malformed", [None, "candidate limit reached", 10, {}, [None, 7, {}]])
def test_malformed_legacy_limitations_cannot_break_status_planning(factory, malformed):
    audit = completed_audit(NOW - timedelta(hours=8), NOW)
    audit["limitations"] = malformed
    add_run(factory, NOW, audit=audit)
    assert plan_window(factory, NOW, 3)["checkpoint"] is None


@pytest.mark.parametrize("schedule", [0, -1, True, "3", 3.5])
def test_invalid_schedule_fails_before_research(factory, schedule):
    with pytest.raises(ValueError):
        plan_window(factory, NOW, schedule)
