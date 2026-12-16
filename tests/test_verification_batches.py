"""Verify long-running research from discovery through the subscriber gates offline."""
from datetime import timedelta
import json
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from mcad.ai_monitor import AIResponseRetryableError, run_monitor_once, update_monitor_settings
from mcad.config import Settings
from mcad.db import get_session_factory, make_engine
from mcad.migrations import migrate
from mcad.models import AIConfig, AIRun, Candidate, CandidateDelivery, CandidateNotification, Incident
from mcad.workers import seed_subscriber
from test_ai_monitor import FakeClient, response
from test_incremental_monitor import NOW, found_at, search, seed_checkpoint, verified_at


TITLE_NAMES = ["Fictional Porthaven incident", "Fictional Oakpier incident", "Fictional Sprucewharf incident"]
TITLE_REWRITTEN = "IT interruption reported at Sprucewharf"
LEAD_URLS = [f"https://{name}.example.org/notice" for name in ("porthaven", "oakpier", "sprucewharf")]
INDEPENDENT_URL = "https://coastal-news.example.net/sprucewharf"


def discovery_response():
    template = found_at(NOW - timedelta(hours=1))["candidates"][0]
    return response({"candidates": [
        {**template, "title": title, "sourceUrls": [url]} for title, url in zip(TITLE_NAMES, LEAD_URLS)
    ]}, LEAD_URLS)


class FixtureClock:
    def __init__(self):
        self.elapsed = 0

    def monotonic(self):
        return self.elapsed

    def sleep(self, seconds):
        self.elapsed += seconds


class BackgroundProvider:
    def __init__(self, *, independent=False, on_poll=None, before_cancel=None):
        self.independent = independent
        self.on_poll = on_poll
        self.before_cancel = before_cancel
        self.discovery = iter((discovery_response(), search(gap=True)))
        self.discovery_requests = []
        self.verification_requests = []
        self.polls = []
        self.cancelled = []

    def create_response(self, payload):
        self.discovery_requests.append(payload)
        return next(self.discovery)

    def create_background_response(self, payload):
        self.verification_requests.append(payload)
        return {"id": f"resp_fixture_{len(self.verification_requests)}", "status": "queued"}

    def retrieve_response(self, response_id):
        self.polls.append(response_id)
        if self.on_poll:
            self.on_poll()
        if response_id == "resp_fixture_1" or self.on_poll:
            return {"id": response_id, "status": "in_progress"}
        if self.polls.count(response_id) == 1:
            raise AIResponseRetryableError("Synthetic status lookup timeout")
        prompt = json.loads(self.verification_requests[1]["input"][1]["content"])
        lead = prompt["leads"][0]
        assert lead["title"] == TITLE_NAMES[2]
        verified = verified_at(NOW - timedelta(hours=1))
        row = verified["candidates"][0]
        row["fields"].update(title=TITLE_REWRITTEN, victim_identity="Sprucewharf")
        rows = row["sources"]
        rows[0]["url"] = LEAD_URLS[2]
        rows[1]["url"] = INDEPENDENT_URL
        if not self.independent:
            rows.pop()
        if "leadId" in lead:
            row["leadId"] = lead["leadId"]
        return {**response(verified, [item["url"] for item in rows], opened=True), "id": response_id}

    def cancel_response(self, response_id):
        if self.before_cancel:
            self.before_cancel()
        self.cancelled.append(response_id)
        return {"id": response_id, "status": "cancelled"}


@pytest.fixture
def monitor_setup(monkeypatch):
    clock = FixtureClock()
    monkeypatch.setattr("mcad.ai_monitor.time", SimpleNamespace(monotonic=clock.monotonic))
    monkeypatch.setattr("mcad.ai_monitor.utcnow", lambda: NOW)
    monkeypatch.setattr("mcad.verification_batches.time", clock)
    monkeypatch.setattr("mcad.verification_batches.BACKGROUND_WAIT_SECONDS", 8)
    monkeypatch.setattr("mcad.verification_batches.POLL_INTERVAL_SECONDS", 2)
    engine = make_engine("sqlite+pysqlite:///:memory:")
    migrate(engine)
    factory = get_session_factory(engine)
    settings = Settings(enable_workers=False, enable_ai_search=True, openai_api_key="fixture-only")
    update_monitor_settings(factory, settings, {"enabled": True, "maxToolCalls": 18, "costRates": {
        "discoveryInput": 1, "discoveryOutput": 2, "verificationInput": 3,
        "verificationOutput": 4, "webCalls": 10,
    }})
    with factory.begin() as session:
        seed_subscriber(session, "1001")
        seed_subscriber(session, "1002")
    try:
        yield factory, settings
    finally:
        engine.dispose()


@pytest.mark.parametrize("independent", [False, True])
def test_stalled_verification_group_leaves_other_draft_and_cost_intact(monitor_setup, independent):
    factory, settings = monitor_setup

    def assert_draft_is_already_saved():
        with factory() as session:
            assert session.scalars(select(AIRun)).one().status == "running"
            assert session.scalars(select(Candidate)).one().title == TITLE_REWRITTEN

    provider = BackgroundProvider(independent=independent, before_cancel=assert_draft_is_already_saved)

    result = run_monitor_once(factory, settings, client=provider)

    assert result["status"] == "completed", (result["error"], result["coverage"]["verification"])
    assert result["candidatesCreated"] == 1
    coverage = result["coverage"]
    assert coverage["verification"]["status"] == "partial"
    assert coverage["verification"]["usageMissing"]
    assert {lead["title"] for lead in coverage["deferredLeads"]} == set(TITLE_NAMES[:2])
    assert result["estimatedUsd"] is None
    assert result["knownEstimatedUsd"] is not None
    assert len(provider.discovery_requests) == 2 and len(provider.verification_requests) == 2
    requests = [*provider.discovery_requests, *provider.verification_requests]
    assert sum(request["max_tool_calls"] for request in requests) == 18
    assert [len(json.loads(request["input"][1]["content"])["leads"])
            for request in provider.verification_requests] == [2, 1]
    assert provider.polls.count("resp_fixture_2") == 2
    assert provider.cancelled == ["resp_fixture_1"]
    with factory() as session:
        assert session.get(AIRun, result["id"]).coverage["deferredLeads"] == coverage["deferredLeads"]
        candidate = session.scalars(select(Candidate)).one()
        assert candidate.status == "pending" and candidate.title == TITLE_REWRITTEN
        assert candidate.verification_status == ("supported" if independent else "needs_review")
        assert len(session.scalars(select(CandidateNotification)).all()) == int(independent)
        assert len(session.scalars(select(CandidateDelivery)).all()) == (2 if independent else 0)
        assert session.scalar(select(Incident)) is None


def test_pause_after_gap_search_retains_selected_leads_before_verification(monitor_setup):
    factory, settings = monitor_setup

    def pause_after_gap(call):
        if call == 2:
            update_monitor_settings(factory, settings, {"enabled": False})

    client = FakeClient(discovery_response(), search(gap=True), on_call=pause_after_gap)
    result = run_monitor_once(factory, settings, client=client)
    assert result["status"] == "failed" and "paused" in result["error"].lower()
    assert len(client.requests) == 2
    with factory() as session:
        audit = session.get(AIRun, result["id"]).coverage
        assert audit["verification"]["leadsSelected"] == len(TITLE_NAMES)
        assert audit["verification"]["leadsDeferred"] == len(TITLE_NAMES)
        assert [lead["title"] for lead in audit["deferredLeads"]] == TITLE_NAMES
        assert session.scalar(select(Candidate)) is None
        assert session.scalar(select(CandidateDelivery)) is None

    update_monitor_settings(factory, settings, {"enabled": True})
    retry = BackgroundProvider()
    retry.discovery = iter((search(), search(gap=True)))
    resumed = run_monitor_once(factory, settings, client=retry)
    assert resumed["candidatesCreated"] == 1
    assert [lead["title"] for lead in resumed["coverage"]["deferredLeads"]] == TITLE_NAMES[:2]


def test_planning_failure_preserves_work_across_an_older_audit_without_a_queue(monitor_setup, monkeypatch):
    factory, settings = monitor_setup
    reported = NOW - timedelta(hours=9)
    leads = found_at(reported)["candidates"]
    seed_checkpoint(factory, NOW - timedelta(hours=8), deferred=leads)
    with factory.begin() as session:
        session.add(AIRun(started_at=NOW - timedelta(hours=1), status="failed", coverage={"version": 1}))

    def fail_planning(*args, **kwargs):
        raise RuntimeError("Synthetic planning failure")

    client = FakeClient()
    with monkeypatch.context() as scoped:
        scoped.setattr("mcad.ai_monitor.plan_window", fail_planning)
        failed = run_monitor_once(factory, settings, client=client)
    assert failed["status"] == "failed" and not client.requests
    assert failed["coverage"]["deferredLeads"] == leads
    assert failed["coverage"]["verification"]["leadsDeferred"] == len(leads)

    monkeypatch.setattr("mcad.ai_monitor.utcnow", lambda: NOW + timedelta(hours=8))
    retry = FakeClient(search(), search(gap=True), response(verified_at(reported), opened=True))
    resumed = run_monitor_once(factory, settings, client=retry, trigger="scheduled")
    assert resumed["status"] == "completed" and resumed["candidatesCreated"] == 1
    assert resumed["coverage"]["deferredLeads"] == []


def test_explicit_empty_queue_prevents_rechecking_drained_leads(monitor_setup):
    factory, settings = monitor_setup
    leads = found_at(NOW - timedelta(hours=9))["candidates"]
    seed_checkpoint(factory, NOW - timedelta(hours=8), deferred=leads)
    seed_checkpoint(factory, NOW - timedelta(hours=1), deferred=[])
    client = FakeClient(search(), search(gap=True))
    result = run_monitor_once(factory, settings, client=client)
    assert result["status"] == "completed" and len(client.requests) == 2
    assert result["coverage"]["deferredLeads"] == []


def test_disabling_monitor_cancels_pending_batches_and_retains_all_leads(monitor_setup):
    factory, settings = monitor_setup

    def pause():
        with factory.begin() as session:
            session.get(AIConfig, 1).enabled = False

    provider = BackgroundProvider(on_poll=pause)

    result = run_monitor_once(factory, settings, client=provider)

    assert result["status"] == "failed"
    assert "paused" in result["error"].lower()
    assert result["coverage"]["verification"]["usageMissing"]
    assert {lead["title"] for lead in result["coverage"]["deferredLeads"]} == set(TITLE_NAMES)
    assert set(provider.cancelled) == {"resp_fixture_1", "resp_fixture_2"}
    assert len(provider.verification_requests) == 2
    with factory() as session:
        assert session.scalar(select(Candidate)) is None
        assert session.scalar(select(CandidateDelivery)) is None


def test_full_queue_survives_failed_verification_and_restart_without_expanding_prompts(monitor_setup, monkeypatch):
    factory, settings = monitor_setup
    template = found_at(NOW - timedelta(hours=1))["candidates"][0]
    saved = [{**template, "title": f"Report on terminal {i}",
              "sourceUrls": [f"https://port.example.org/reports/{i}"]} for i in range(60)]
    seed_checkpoint(factory, NOW - timedelta(hours=6), deferred=saved)
    blocked = {"status": "failed", "error": {"code": "credit_balance_exhausted"}}
    client = FakeClient(discovery_response(), search(gap=True), blocked, blocked, blocked)
    failed = run_monitor_once(factory, settings, client=client)
    assert failed["status"] == "failed"
    expected = {lead["sourceUrls"][0] for lead in saved} | set(LEAD_URLS)
    assert failed["coverage"]["verification"]["leadsDeferred"] == len(expected)
    assert {lead["sourceUrls"][0] for lead in failed["coverage"]["deferredLeads"]} == expected

    monkeypatch.setattr("mcad.ai_monitor.utcnow", lambda: NOW + timedelta(hours=8))
    empty = response({"candidates": []})
    retry = FakeClient(search(), search(gap=True), empty, empty, empty)
    run = run_monitor_once(factory, settings, client=retry)
    assert run["status"] == "completed"
    for payload in retry.requests[:2]:
        assert len(json.loads(payload["input"][1]["content"])["deferredLeads"]) == 60
    with factory() as session:
        audit = session.get(AIRun, run["id"]).coverage
        assert {lead["sourceUrls"][0] for lead in audit["deferredLeads"]} == expected
        assert audit["discoveryCheckpointEligible"]
        assert session.scalar(select(CandidateDelivery)) is None


def test_output_limits_are_local_to_each_group_and_failures_preserve_leads(monitor_setup):
    factory, settings = monitor_setup
    update_monitor_settings(factory, settings, {"maxToolCalls": 60})
    leads = [found_at(NOW - timedelta(hours=1))["candidates"][0] for _ in range(5)]
    for index, lead in enumerate(leads):
        lead.update(title=f"Fictional checkpoint outage {index}", sourceUrls=[f"https://port.example.net/article/{index}"])
    seed_checkpoint(factory, NOW - timedelta(hours=2), deferred=leads)
    truncated = response({"candidates": []}, opened=True)
    truncated.update(status="incomplete", incomplete_details={"reason": "max_output_tokens"})
    truncated["usage"].update(output_tokens=6000)
    missing = verified_at(NOW - timedelta(hours=1))
    missing["candidates"][0]["sources"][0]["url"] = "https://unobserved.example/private-report"
    client = FakeClient(search(), search(gap=True), truncated, response(missing, opened=True),
                        response({"candidates": []}, opened=True))
    result = run_monitor_once(factory, settings, client=client)
    audit = result["coverage"]
    groups = audit["verification"]["batches"]
    assert [r["max_output_tokens"] for r in client.requests[2:]] == [10000, 10000, 9000]
    assert [group["maxOutputTokens"] for group in groups] == [10000, 10000, 9000]
    assert sum(r["max_tool_calls"] for r in client.requests) == 60
    assert "output token limit" in groups[0]["error"]
    assert "not present in the verification research trail" in groups[1]["error"]
    assert "unobserved.example" not in json.dumps(result)
    assert groups[2]["status"] == "completed" and audit["verification"]["status"] == "partial"
    assert result["outputTokens"] >= 6000
    assert {row["title"] for row in audit["deferredLeads"]} == {row["title"] for row in leads}
    with factory() as session:
        assert session.scalar(select(Candidate)) is None
        assert session.scalar(select(CandidateDelivery)) is None


def test_slow_group_completes_after_eight_minutes_without_resubmission(monkeypatch):
    from mcad import verification_batches as batches
    from mcad.ai_monitor import LEASE_SECONDS

    clock = FixtureClock()
    monkeypatch.setattr(batches, "time", clock)
    submissions = []
    cancelled = []

    def start(payload):
        submissions.append(payload)
        return {"id": "resp_slow", "status": "in_progress"}

    def read(identifier):
        assert identifier == "resp_slow"
        return {"id": identifier, "status": "completed" if clock.elapsed >= 12 * 60 else "in_progress"}

    client = SimpleNamespace(create_background_response=start, retrieve_response=read, cancel_response=cancelled.append)
    results = list(batches.verification_results(client, [{"max_tool_calls": 7}],
        deadline=LEASE_SECONDS - 105, ensure_enabled=lambda: None, record_started=lambda *args: None))

    assert results == [(0, {"id": "resp_slow", "status": "completed"}, None)]
    assert submissions == [{"max_tool_calls": 7}] and not cancelled
    assert 12 * 60 <= clock.elapsed < LEASE_SECONDS - 105
