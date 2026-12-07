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
from test_ai_monitor import response
from test_incremental_monitor import NOW, found_at, search, verified_at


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
