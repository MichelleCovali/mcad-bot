"""Current incidents must still reach subscribers during a historical recovery."""
from datetime import timedelta, timezone
import json
from unittest.mock import patch

from sqlalchemy import select

from mcad.ai_monitor import (AIResponseError, _prioritize_recent, get_monitor_status,
                             run_monitor_once, update_monitor_settings)
from mcad.models import Candidate, CandidateDelivery, Subscriber
from mcad.research_coverage import recovery_budget, tool_budgets
from mcad.research_journal import journal_context
from mcad.research_windows import plan_window
from mcad.service import iso
from test_ai_monitor import FakeClient, URL_A, URL_B, response
from test_incremental_monitor import (NOW, found_at, monitor, run_at, search,
                                      seed_checkpoint, verified_at)


def current(data=None):
    value = search(data)
    value["output"][0]["action"]["queries"] = ["recent maritime reporting"]
    return value


def prompt(request):
    return json.loads(request["input"][1]["content"])


def old_lead(number):
    lead = found_at(NOW - timedelta(days=8))["candidates"][0]
    return {**lead, "title": f"Earlier incident {number}",
            "sourceUrls": [f"https://earlier.example.net/news/{number}"]}


def test_current_lead_reaches_subscriber_ahead_of_thirty_old_leads(monitor):
    factory, settings = monitor
    checkpoint = NOW - timedelta(days=9)
    seed_checkpoint(factory, checkpoint, deferred=[old_lead(i) for i in range(30)])
    with factory.begin() as session:
        session.add(Subscriber(chat_id="101", subscribed_at=checkpoint, active=True))
    reported = NOW - timedelta(hours=1)
    valid = verified_at(reported)
    for source in valid["candidates"][0]["sources"]:
        source["publishedAt"] = NOW.date().isoformat()
    client = FakeClient(current(found_at(reported)), search(), search(gap=True),
                        response(valid, opened=True), response({"candidates": []}, opened=True),
                        response({"candidates": []}, opened=True))
    result = run_at(monitor, NOW, client)
    audit = result["coverage"]
    assert result["status"] == "completed" and result["candidatesCreated"] == 1
    assert [r["max_tool_calls"] for r in client.requests[:3]] == [8, 8, 8]
    assert sum(r["max_tool_calls"] for r in client.requests) == 60
    live, first, gap, verify = map(prompt, client.requests[:4])
    assert live["reportedSinceUTC"] == iso(NOW - timedelta(hours=5))
    assert live["reportedUntilUTC"] == iso(NOW) and live["deferredLeads"] == []
    assert first["reportedUntilUTC"] == gap["reportedUntilUTC"] == iso(checkpoint + timedelta(days=1))
    assert first["earlierFindings"] == gap["earlierFindings"] == []
    assert verify["leads"][0]["sourceUrls"] == [URL_A]
    assert verify["leads"][1]["title"] == "Earlier incident 0"
    assert audit["recentPass"]["prioritizedLeads"] == 1
    assert len(audit["deferredLeads"]) == 30
    assert {row["title"] for row in audit["deferredLeads"]} == {old_lead(i)["title"] for i in range(30)}
    assert plan_window(factory, NOW, 6)["checkpoint"] == checkpoint + timedelta(days=1)
    assert "recent maritime reporting" in journal_context(factory, NOW)["recentQueries"]
    with factory() as session:
        assert session.scalars(select(Candidate)).one().verification_status == "supported"
        assert session.scalars(select(CandidateDelivery)).one().chat_id == "101"


def test_current_results_do_not_fill_historical_gap_after_failure(monitor):
    factory, _ = monitor
    checkpoint = NOW - timedelta(days=9)
    seed_checkpoint(factory, checkpoint)
    def timeout(index):
        if index in (2, 3):
            raise AIResponseError.provider("timeout")
    reported = NOW - timedelta(hours=1)
    client = FakeClient(current(found_at(reported)), response(verified_at(reported), opened=True), on_call=timeout)
    result = run_at(monitor, NOW, client)
    assert result["candidatesCreated"] == 1
    assert not result["coverage"]["discoveryCheckpointEligible"]
    assert plan_window(factory, NOW, 6)["checkpoint"] == checkpoint
    assert result["estimatedUsd"] is None


def test_saturated_current_pass_does_not_pin_complete_historical_pair(monitor):
    factory, settings = monitor
    checkpoint = NOW - timedelta(days=4)
    seed_checkpoint(factory, checkpoint)
    update_monitor_settings(factory, settings, {"maxCandidates": 1})
    reported = NOW - timedelta(hours=2)
    client = FakeClient(current(found_at(reported)), search(), search(gap=True),
                        response(verified_at(reported), opened=True))
    result = run_at(monitor, NOW, client)
    assert result["coverage"]["recentPass"]["candidateLimitReached"]
    assert plan_window(factory, NOW, 6)["checkpoint"] == checkpoint + timedelta(days=1)


def test_failed_recent_search_is_visible_and_cannot_hide_usage(monitor):
    factory, settings = monitor
    seed_checkpoint(factory, NOW - timedelta(days=4))
    def fail_first(index):
        if index == 1:
            raise AIResponseError.provider("timeout")
    result = run_at(monitor, NOW, FakeClient(search(), search(gap=True), on_call=fail_first))
    assert result["coverage"]["recentPass"]["status"] == "failed"
    assert "request_usage_unavailable" in result["estimateBasis"]
    assert result["coverage"]["discoveryCheckpointEligible"]
    with patch("mcad.ai_monitor.utcnow", return_value=NOW):
        assert get_monitor_status(factory, settings)["coverageToday"]["runsIncomplete"] == 1


def test_disjoint_intervals_and_unvisited_urls_are_not_rescued_by_other_passes(monitor):
    factory, _ = monitor
    seed_checkpoint(factory, NOW - timedelta(days=5))
    recent = found_at(NOW - timedelta(hours=1))
    outside = found_at(NOW - timedelta(days=2))
    live = response({"candidates": [*recent["candidates"], *outside["candidates"]]}, (URL_B,))
    result = run_at(monitor, NOW, FakeClient(live, search(recent), search(gap=True)))
    assert result["coverage"]["verification"]["status"] == "not_needed"
    assert result["coverage"]["deferredLeads"] == []


def test_exact_benchmark_never_uses_recent_recovery_pass(monitor):
    factory, settings = monitor
    seed_checkpoint(factory, NOW - timedelta(days=4))
    client = FakeClient(search(), search(gap=True))
    end = NOW.replace(tzinfo=timezone.utc) - timedelta(days=2)
    with patch("mcad.ai_monitor.utcnow", return_value=NOW):
        result = run_monitor_once(factory, settings, client=client, reporting_window=(end - timedelta(hours=8), end))
    assert "recentPass" not in result["coverage"]
    assert len(client.requests) == 2 and all(prompt(r)["exactReportingWindow"] for r in client.requests)


def test_budget_and_recovery_boundaries():
    for total in range(2, 61):
        for lag in (1, 8, 48):
            window = dict(mode="catchup", window_end=NOW - timedelta(hours=lag),
                          scheduled_interval_hours=8, overlap_hours=2)
            recent, budgets = recovery_budget(window, NOW, tool_budgets(total))
            assert bool(recent) == (lag >= 8 and total >= 30)
            assert sum(budgets) + (recent[1] if recent else 0) == total
            if recent:
                assert min(budgets) >= 5 and budgets[2] >= 15


def test_priorities_keep_fingerprints_and_leave_space_for_backlog():
    live = found_at(NOW - timedelta(hours=2))["candidates"][0]
    multi = {**live, "title": "Multiple leads", "sourceUrls": [URL_A, URL_B]}
    leads = [old_lead(1), old_lead(2), live, multi]
    keys = [lead["title"] for lead in leads]
    assert _prioritize_recent(leads, keys, NOW - timedelta(hours=8), NOW, 4) == 2
    assert keys == [lead["title"] for lead in leads]
    assert keys[0] == "Multiple leads" and keys[2:] == ["Earlier incident 1", "Earlier incident 2"]


def test_recent_lead_survives_provider_block_without_another_request(monitor):
    factory, _ = monitor
    checkpoint = NOW - timedelta(days=4)
    seed_checkpoint(factory, checkpoint, deferred=[old_lead(1)])

    def blocked(index):
        if index == 2:
            raise AIResponseError.provider("insufficient_quota")

    client = FakeClient(current(found_at(NOW - timedelta(hours=1))), on_call=blocked)
    result = run_at(monitor, NOW, client)
    assert result["status"] == "failed" and len(client.requests) == 2
    assert {lead["title"] for lead in result["coverage"]["deferredLeads"]} == {
        "Fictional port incident", "Earlier incident 1"}
    assert plan_window(factory, NOW, 6)["checkpoint"] == checkpoint


def test_future_source_cannot_corroborate_a_current_report(monitor):
    factory, _ = monitor
    seed_checkpoint(factory, NOW - timedelta(days=9))
    reported = NOW - timedelta(hours=1)
    verified = verified_at(reported)
    verified["candidates"][0]["sources"][1]["publishedAt"] = iso(NOW + timedelta(days=1))
    client = FakeClient(current(found_at(reported)), search(), search(gap=True),
                        response(verified, opened=True))
    result = run_at(monitor, NOW, client)
    assert result["status"] == "completed" and result["candidatesCreated"] == 1
    with factory() as session:
        assert session.scalars(select(Candidate)).one().verification_status == "needs_review"
        assert not session.scalar(select(CandidateDelivery))


def test_rechecks_recent_drafts_during_historical_recovery(monitor):
    factory, _ = monitor
    seed_checkpoint(factory, NOW - timedelta(days=9))
    reported = NOW - timedelta(days=1)
    with factory.begin() as session:
        for i in range(2):
            url = f"https://recheck.example.net/report/{i}"
            session.add(Candidate(title=f"Port {i} report", source_url=url, origin="ai", baseline=False,
                first_seen_at=reported, verification_status="needs_review",
                evidence={"firstReportedAt": iso(reported), "sources": [{"url": url}]}))
    client = FakeClient(current(found_at(NOW - timedelta(hours=1))), search(), search(gap=True),
                        response({"candidates": []}, opened=True), response({"candidates": []}, opened=True))
    result = run_at(monitor, NOW, client)
    assert result["coverage"]["verification"]["recheckedReports"] == 2
    assert sum(len(prompt(req)["leads"]) for req in client.requests[3:]) == 3
