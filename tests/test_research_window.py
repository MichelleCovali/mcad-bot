"""Exact local benchmark windows do not change live scheduling or paid gates."""
from datetime import datetime, timedelta, timezone
import json
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import func, select

from mcad.ai_monitor import run_monitor_once, update_monitor_settings
from mcad.config import Settings
from mcad.db import get_session_factory, make_engine
from mcad.migrations import migrate
from mcad.models import AIRun, Candidate, WorkerLease
from test_ai_monitor import FakeClient, discovery, response, verification


WALL_NOW = datetime(2026, 11, 23, 18)
START = datetime(2026, 11, 23, tzinfo=ZoneInfo("Europe/Amsterdam"))
END = datetime(2026, 11, 23, 16, tzinfo=timezone.utc)
REPORTED = "2026-11-23T15:00:00Z"


@pytest.fixture
def monitor():
    engine = make_engine("sqlite+pysqlite:///:memory:")
    migrate(engine)
    factory = get_session_factory(engine)
    settings = Settings(enable_workers=False, enable_ai_search=True, openai_api_key="fixture-only")
    update_monitor_settings(factory, settings, {"enabled": True, "lookbackHours": 1})
    try:
        yield factory, settings
    finally:
        engine.dispose()


def provider(*, reported=REPORTED, source_times=None, development=None, lead_reported=REPORTED):
    found, verified = discovery(), verification()
    found["candidates"][0]["firstReportedAt"] = lead_reported
    item = verified["candidates"][0]
    item["firstReportedAt"] = reported
    item["fields"].update(year=2026, month="11")
    for source, published in zip(item["sources"], source_times or (REPORTED, REPORTED)):
        source["publishedAt"] = published
    if development:
        found["candidates"][0].update(eventDate="2026-11-01", firstReportedAt="2026-11-02", development={
            "reportedAt": development, "summary": "A new material recovery finding."})
        item.update(eventDate="2026-11-01", firstReportedAt="2026-11-02", development={
            "reportedAt": development, "summary": "A new material recovery finding.",
            "supportingUrls": [source["url"] for source in item["sources"]], "relatedIncidentId": None})
    gap = response({"candidates": []})
    gap["output"][0]["action"]["queries"] = ["other maritime cyber findings"]
    return FakeClient(response(found), gap, response(verified, opened=True))


def run(monitor, client, reporting_window=(START, END)):
    factory, settings = monitor
    with patch("mcad.ai_monitor.utcnow", return_value=WALL_NOW):
        return run_monitor_once(factory, settings, client=client, reporting_window=reporting_window)


@pytest.mark.parametrize("window", [
    (), (START,), (START, END, END),
    (START.replace(tzinfo=None), END), (START, END.replace(tzinfo=None)),
    ("2026-11-23", END), (END, START), (END, END),
    (START, datetime(2026, 11, 23, 18, 0, 1, tzinfo=timezone.utc)),
    (END - timedelta(hours=168, seconds=1), END),
])
def test_invalid_window_does_not_claim_a_run_or_call_provider(monitor, window):
    factory, _ = monitor
    client = provider()
    with pytest.raises(ValueError):
        run(monitor, client, window)
    assert client.requests == []
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(AIRun)) == 0
        assert session.scalar(select(func.count()).select_from(WorkerLease)) == 0


def test_exact_amsterdam_day_reaches_both_searches_and_verification(monitor):
    client = provider()
    result = run(monitor, client)
    assert result["status"] == "completed" and result["candidatesCreated"] == 1
    audit = result["coverage"]
    assert audit["windowStart"] == "2026-11-22T23:00:00Z"
    assert audit["windowEnd"] == "2026-11-23T16:00:00Z"
    assert audit["exactReportingWindow"] is True
    for request in client.requests:
        task = json.loads(request["input"][1]["content"])
        assert task["reportedSinceUTC"] == audit["windowStart"]
        assert task["reportedUntilUTC"] == task["nowUTC"] == audit["windowEnd"]
        assert task["exactReportingWindow"] is True


def test_accounting_and_lease_use_wall_clock_instead_of_benchmark_cutoff(monitor):
    factory, _ = monitor
    client = provider()
    lease_expirations = []
    def inspect_lease(_call):
        with factory() as session:
            lease_expirations.append(session.get(WorkerLease, "ai_monitor_run").expires_at)
    client.on_call = inspect_lease
    result = run(monitor, client)
    with factory() as session:
        saved = session.get(AIRun, result["id"])
        assert saved.started_at == saved.finished_at == WALL_NOW
        assert saved.started_at != END.replace(tzinfo=None)
        assert session.scalar(select(Candidate)).evidence["checkedAt"] == "2026-11-23T18:00:00Z"
        assert session.get(WorkerLease, "ai_monitor_run") is None
    assert lease_expirations and all(value == WALL_NOW + timedelta(minutes=30) for value in lease_expirations)


def test_precise_post_cutoff_discovery_is_not_sent_to_verification(monitor):
    client = provider(lead_reported="2026-11-23T16:05:00Z")
    result = run(monitor, client)
    assert result["status"] == "completed" and result["candidatesCreated"] == 0
    assert len(client.requests) == 2


def test_precise_post_cutoff_verification_is_excluded_inside_clock_skew_tolerance(monitor):
    result = run(monitor, provider(reported="2026-11-23T16:05:00Z"))
    assert result["status"] == "completed" and result["candidatesCreated"] == 0


def test_post_cutoff_source_does_not_supply_second_corroboration(monitor):
    factory, _ = monitor
    result = run(monitor, provider(source_times=(REPORTED, "2026-11-23T16:05:00Z")))
    assert result["status"] == "completed" and result["candidatesCreated"] == 1
    with factory() as session:
        draft = session.scalar(select(Candidate))
        assert draft.verification_status == "needs_review"
        assert len(draft.evidence["sources"]) == 1


def test_date_only_cutoff_day_report_is_retained_with_timing_uncertainty(monitor):
    factory, _ = monitor
    result = run(monitor, provider(reported="2026-11-23", lead_reported="2026-11-23"))
    assert result["status"] == "completed" and result["candidatesCreated"] == 1
    with factory() as session:
        draft = session.scalar(select(Candidate))
        assert draft.verification_status == "needs_review"
        assert any("exact reporting window" in item for item in draft.evidence["uncertainties"])


def test_date_only_material_development_is_retained_for_timing_review(monitor):
    factory, _ = monitor
    result = run(monitor, provider(development="2026-11-23"))
    assert result["status"] == "completed" and result["candidatesCreated"] == 1
    with factory() as session:
        draft = session.scalar(select(Candidate))
        assert draft.verification_status == "needs_review"
        assert draft.evidence["materialUpdate"]["reportedAt"] == "2026-11-23"


def test_default_window_and_existing_future_clock_tolerance_remain_unchanged(monitor):
    client = provider(reported="2026-11-23T18:05:00Z", lead_reported="2026-11-23T18:05:00Z",
        source_times=("2026-11-23T18:05:00Z", "2026-11-23T18:05:00Z"))
    result = run(monitor, client, None)
    assert result["status"] == "completed" and result["candidatesCreated"] == 1
    assert result["coverage"]["windowStart"] == "2026-11-23T00:00:00Z"
    assert "exactReportingWindow" not in result["coverage"]
    for request in client.requests:
        task = json.loads(request["input"][1]["content"])
        assert "reportedUntilUTC" not in task and "exactReportingWindow" not in task
