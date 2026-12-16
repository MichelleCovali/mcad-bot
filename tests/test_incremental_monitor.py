"""Offline integration checks for continuous discovery, reuse and durable queues."""
from datetime import datetime, timedelta
from copy import deepcopy
import json
from unittest.mock import patch

import pytest
from requests import Timeout
from sqlalchemy import func, select

from mcad import migrations
from mcad.ai_monitor import OpenAIResponsesClient, get_monitor_status, run_monitor_once, update_monitor_settings
from mcad.config import Settings
from mcad.db import get_session_factory, make_engine
from mcad.models import AIConfig, AIRun, Candidate, CandidateNotification, DiscoveryCache, WorkerLease
from mcad.service import iso
from test_ai_monitor import FakeClient, URL_A, URL_B, discovery, response, verification


NOW = datetime(2026, 11, 23, 18)


@pytest.fixture
def monitor():
    engine = make_engine("sqlite+pysqlite:///:memory:")
    migrations.migrate(engine)
    factory = get_session_factory(engine)
    settings = Settings(enable_workers=False, enable_ai_search=True, openai_api_key="fixture-only")
    update_monitor_settings(factory, settings, {"enabled": True, "runsPerDay": 6})
    try:
        yield factory, settings
    finally:
        engine.dispose()


def found_at(instant):
    data = discovery()
    data["candidates"][0]["firstReportedAt"] = iso(instant)
    return data


def verified_at(instant):
    data = verification()
    row = data["candidates"][0]
    row["firstReportedAt"] = iso(instant)
    row["fields"].update(year=instant.year, month=str(instant.month))
    for source in row["sources"]:
        source["publishedAt"] = iso(instant)
    return data


def search(data=None, *, gap=False):
    result = response(data if data is not None else {"candidates": []})
    result["output"][0]["action"]["queries"] = [
        "AIS vessel identity interference" if gap else "port ransomware disclosures"]
    return result


def run_at(monitor, instant, client):
    factory, settings = monitor
    with patch("mcad.ai_monitor.utcnow", return_value=instant):
        return run_monitor_once(factory, settings, client=client)


def seed_checkpoint(factory, instant, *, deferred=()):
    coverage = {"version": 1, "windowStart": iso(instant - timedelta(hours=10)),
        "windowEnd": iso(instant), "discoveryCheckpointEligible": True,
        "deferredLeads": list(deferred), "limitations": [],
        "passes": [
            {"name": "primary", "status": "completed", "queries": ["port ransomware disclosures"], "candidateLimitReached": False},
            {"name": "gap_check", "status": "completed", "queries": ["AIS vessel identity interference"], "candidateLimitReached": False},
        ], "verification": {"status": "not_needed"}}
    with factory.begin() as session:
        session.add(AIRun(status="completed", started_at=instant, finished_at=instant, coverage=coverage))


def test_new_installation_uses_60_actions_within_shared_budget(monitor):
    factory, settings = monitor
    assert get_monitor_status(factory, settings)["maxToolCalls"] == 60
    with pytest.raises(ValueError):
        update_monitor_settings(factory, settings, {"maxToolCalls": 61})
    reported = NOW - timedelta(hours=1)
    client = FakeClient(search(found_at(reported)), search(gap=True), response(verified_at(reported), opened=True))
    result = run_at(monitor, NOW, client)
    assert result["status"] == "completed" and result["candidatesCreated"] == 1
    assert [request["max_tool_calls"] for request in client.requests] == [10, 10, 40]


def test_old_rediscovered_article_cannot_expand_the_incremental_window(monitor):
    factory, _ = monitor
    checkpoint = NOW - timedelta(hours=4)
    seed_checkpoint(factory, checkpoint)
    client = FakeClient(search(found_at(NOW - timedelta(hours=10))), search(gap=True))
    result = run_at(monitor, NOW, client)
    assert result["status"] == "completed" and len(client.requests) == 2
    assert result["candidatesCreated"] == 0 and result["coverage"]["deferredLeads"] == []
    assert result["coverage"]["windowStart"] == iso(checkpoint - timedelta(hours=1))


def test_current_run_page_memory_does_not_supply_opened_verifier_evidence(monitor):
    factory, _ = monitor
    primary = search(found_at(NOW - timedelta(hours=1)))
    primary["output"].insert(1, {"type": "web_search_call", "status": "completed",
        "action": {"type": "open_page", "url": URL_A}})
    client = FakeClient(primary, search(gap=True), response(verified_at(NOW - timedelta(hours=1))))
    result = run_at(monitor, NOW, client)
    assert result["status"] == "completed" and result["candidatesCreated"] == 1
    gap_prompt = json.loads(client.requests[1]["input"][1]["content"])
    verify_prompt = json.loads(client.requests[2]["input"][1]["content"])
    assert gap_prompt["checkedResources"][0]["url"] == URL_A
    assert verify_prompt["checkedResources"][0]["url"] == URL_A
    assert result["coverage"]["resourceReuse"]["openedResources"] == 1
    with factory() as session:
        report = session.scalar(select(Candidate))
        assert report.verification_status == "needs_review"
        assert not any(source["openedByVerifier"] for source in report.evidence["sources"])


def test_ineligible_row_in_mixed_batch_waits_24h_without_losing_its_lead(monitor):
    old_url, other_url = "https://harbour.example.org/old-report", "https://newsroom.example.net/old-report"
    found, checked = found_at(NOW - timedelta(hours=1)), verified_at(NOW - timedelta(hours=1))
    old_lead = {**deepcopy(found["candidates"][0]), "title": "Old maritime report", "sourceUrls": [old_url]}
    found["candidates"].append(old_lead)
    old_result = deepcopy(checked["candidates"][0])
    old_result["fields"]["title"] = old_lead["title"]
    old_result["firstReportedAt"] = "2000-01-01T00:00:00Z"
    for source, url in zip(old_result["sources"], [old_url, other_url]):
        source["url"] = url
    checked["candidates"].append(old_result)
    first = run_at(monitor, NOW, FakeClient(response(found, (URL_A, old_url)), search(gap=True),
        response(checked, (URL_A, URL_B, old_url, other_url), opened=True)))
    assert first["status"] == "completed" and first["candidatesCreated"] == 1
    assert [lead["title"] for lead in first["coverage"]["deferredLeads"]] == [old_lead["title"]]
    with monitor[0]() as session:
        assert session.scalar(select(DiscoveryCache)).expires_at == NOW + timedelta(hours=24)
    second_client = FakeClient(search(), search(gap=True))
    second = run_at(monitor, NOW + timedelta(hours=8), second_client)
    assert second["status"] == "completed" and len(second_client.requests) == 2
    assert second["coverage"]["resourceReuse"]["skippedLeads"] == 1
    assert len(second["coverage"]["deferredLeads"]) == 1


def test_upgrade_preserves_existing_explicit_budget():
    engine = make_engine("sqlite+pysqlite:///:memory:")
    try:
        with patch.object(migrations, "MIGRATIONS", migrations.MIGRATIONS[:11]):
            migrations.migrate(engine)
        factory = get_session_factory(engine)
        with factory.begin() as session:
            session.get(AIConfig, 1).max_tool_calls = 15
        migrations.migrate(engine)
        migrations.migrate(engine)
        settings = Settings(enable_workers=False)
        assert get_monitor_status(factory, settings)["maxToolCalls"] == 15
    finally:
        engine.dispose()


def test_empty_verification_cache_survives_new_window_then_queue_drains_after_expiry(monitor):
    factory, _ = monitor
    first_time = NOW.replace(hour=10)
    reported = first_time - timedelta(hours=1)
    first = run_at(monitor, first_time, FakeClient(search(found_at(reported)), search(gap=True),
        response({"candidates": []}, opened=True)))
    assert first["status"] == "completed" and first["candidatesCreated"] == 0
    assert len(first["coverage"]["deferredLeads"]) == 1
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(DiscoveryCache)) == 1

    # No rediscovered lead is needed: the inherited queue remains cached even
    # though the incremental window and its duration have changed.
    second_client = FakeClient(search(), search(gap=True))
    second = run_at(monitor, first_time + timedelta(hours=3), second_client)
    assert second["status"] == "completed" and len(second_client.requests) == 2
    assert second["coverage"]["windowMode"] == "incremental"
    assert len(second["coverage"]["deferredLeads"]) == 1
    assert second["coverage"]["resourceReuse"]["skippedLeads"] == 1

    third_time = first_time + timedelta(hours=25)
    third_client = FakeClient(search(), search(gap=True), response(verified_at(reported), opened=True))
    third = run_at(monitor, third_time, third_client)
    assert third["status"] == "completed" and third["candidatesCreated"] == 1
    assert len(third_client.requests) == 3
    assert third["coverage"]["deferredLeads"] == []
    assert third["coverage"]["verification"]["windowStart"] == iso(reported)
    assert third["coverage"]["verification"]["windowStart"] < third["coverage"]["windowStart"]
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(Candidate)) == 1


@pytest.mark.parametrize("checkpoint_age", [timedelta(hours=8), timedelta(days=4)])
def test_old_deferred_lead_is_verified_outside_incremental_or_catchup_discovery_slice(monitor, checkpoint_age):
    factory, _ = monitor
    checkpoint = NOW - checkpoint_age
    reported = checkpoint - timedelta(days=1)
    seed_checkpoint(factory, checkpoint, deferred=found_at(reported)["candidates"])
    client = FakeClient(*([search()] if checkpoint_age.days else []), search(), search(gap=True), response(verified_at(reported), opened=True))
    result = run_at(monitor, NOW, client)
    assert result["status"] == "completed" and result["candidatesCreated"] == 1
    audit = result["coverage"]
    assert audit["windowMode"] == ("catchup" if checkpoint_age.days else "incremental")
    assert audit["deferredLeads"] == []
    assert audit["verification"]["windowStart"] == iso(reported) < audit["windowStart"]
    assert audit["verification"]["windowEnd"] == iso(NOW)
    prompt = json.loads(client.requests[-1]["input"][1]["content"])
    assert prompt["reportedSinceUTC"] == iso(reported)
    with factory() as session:
        assert session.scalar(select(Candidate)).evidence["checkedAt"] == iso(NOW)


def test_deferred_later_report_is_not_lost_while_catching_up_an_older_day(monitor):
    factory, _ = monitor
    checkpoint, reported = NOW - timedelta(days=4), NOW - timedelta(days=1)
    seed_checkpoint(factory, checkpoint, deferred=found_at(reported)["candidates"])
    result = run_at(monitor, NOW, FakeClient(search(), search(), search(gap=True), response(verified_at(reported), opened=True)))
    assert result["status"] == "completed" and result["candidatesCreated"] == 1
    assert result["coverage"]["windowEnd"] < iso(reported)
    assert result["coverage"]["verification"]["windowEnd"] == iso(NOW)
    assert result["coverage"]["deferredLeads"] == []


def test_negative_cache_expires_by_wall_clock_while_discovery_is_still_catching_up(monitor):
    factory, _ = monitor
    checkpoint, reported = NOW - timedelta(days=5), NOW - timedelta(days=6)
    seed_checkpoint(factory, checkpoint, deferred=found_at(reported)["candidates"])
    first = run_at(monitor, NOW, FakeClient(search(), search(), search(gap=True),
        response({"candidates": []}, opened=True)))
    assert first["status"] == "completed" and len(first["coverage"]["deferredLeads"]) == 1
    assert first["coverage"]["windowMode"] == "catchup"
    with factory() as session:
        assert session.scalar(select(DiscoveryCache)).expires_at == NOW + timedelta(hours=24)
    client = FakeClient(search(), search(), search(gap=True), response(verified_at(reported), opened=True))
    second = run_at(monitor, NOW + timedelta(hours=25), client)
    assert second["coverage"]["windowMode"] == "catchup"
    assert second["status"] == "completed" and second["candidatesCreated"] == 1
    assert len(client.requests) == 4
    assert second["coverage"]["deferredLeads"] == []


def test_planning_failure_records_failed_attempt_and_releases_claimed_lease(monitor):
    factory, _ = monitor
    client = FakeClient()
    with patch("mcad.ai_monitor.plan_window", side_effect=RuntimeError("Synthetic planning failure")):
        result = run_at(monitor, NOW, client)
    assert result["status"] == "failed" and client.requests == []
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(AIRun)) == 1
        assert session.get(AIRun, result["id"]).status == "failed"
        assert session.scalar(select(func.count()).select_from(WorkerLease)) == 0


def test_verification_timeout_reports_all_retained_leads(monitor):
    reported = NOW - timedelta(hours=1)
    found = found_at(reported)
    first = found["candidates"][0]
    found["candidates"].append({**first, "title": "Another fictional port incident", "sourceUrls": [URL_B]})

    def time_out_on_verification(call_count):
        if call_count == 3:
            OpenAIResponsesClient("fixture-only").create_response({})

    client = FakeClient(search(found), search(gap=True), on_call=time_out_on_verification)
    with patch("requests.post", side_effect=Timeout):
        failed = run_at(monitor, NOW, client)
    coverage = failed["coverage"]
    assert failed["status"] == "failed" and failed["error"] == "The OpenAI request timed out."
    assert coverage["verification"]["leadsSelected"] == 2
    assert coverage["verification"]["leadsDeferred"] == len(coverage["deferredLeads"]) == 2


def test_persistence_failure_keeps_selected_lead_for_retry_instead_of_consuming_queue(monitor):
    factory, _ = monitor
    reported = NOW - timedelta(hours=1)
    client = FakeClient(search(found_at(reported)), search(gap=True), response(verified_at(reported), opened=True))
    with patch("mcad.ai_monitor._persist", side_effect=RuntimeError("Synthetic persistence failure")):
        failed = run_at(monitor, NOW, client)
    assert failed["status"] == "failed" and len(failed["coverage"]["deferredLeads"]) == 1
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(Candidate)) == 0
        assert session.scalar(select(func.count()).select_from(WorkerLease)) == 0
    recovered = run_at(monitor, NOW + timedelta(hours=1), FakeClient(search(), search(gap=True),
        response(verified_at(reported), opened=True)))
    assert recovered["status"] == "completed" and recovered["candidatesCreated"] == 1
    assert recovered["coverage"]["deferredLeads"] == []


def test_three_day_old_unresolved_draft_can_gain_corroboration_outside_new_discovery_window(monitor):
    factory, _ = monitor
    seed_checkpoint(factory, NOW - timedelta(hours=8))
    reported = NOW - timedelta(days=3)
    with factory.begin() as session:
        draft = Candidate(title="Fictional port incident", source_url=URL_A, origin="ai", baseline=False,
            first_seen_at=reported, verification_status="needs_review",
            proposed_fields={"title": "Fictional port incident", "year": reported.year, "referenceUrls": [URL_A]},
            evidence={"firstReportedAt": iso(reported), "eventDate": None,
                "checkedAt": iso(NOW - timedelta(hours=8)), "sources": [{"url": URL_A}]})
        session.add(draft)
        session.flush()
        draft_id = draft.id
    client = FakeClient(search(), search(gap=True), response(verified_at(reported), opened=True))
    result = run_at(monitor, NOW, client)
    assert result["status"] == "completed" and result["candidatesCreated"] == 0
    audit = result["coverage"]
    assert audit["verification"]["updatedReports"] == audit["verification"]["recheckedReports"] == 1
    assert audit["verification"]["windowStart"] == iso(reported) < audit["windowStart"]
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(Candidate)) == 1
        assert session.get(Candidate, draft_id).verification_status == "supported"
        assert session.scalar(select(func.count()).select_from(CandidateNotification)) == 0
