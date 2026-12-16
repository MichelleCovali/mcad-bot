"""Verify queue and evidence retention at the final save boundary, offline."""
from copy import deepcopy
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from mcad.ai_monitor import run_monitor_once, update_monitor_settings
from mcad.models import AIRun, Candidate, CandidateDelivery, DiscoveryCache, Incident, IncidentSource
from mcad.workers import seed_subscriber
from test_ai_monitor import FakeClient, URL_A, URL_B, response
from test_editorial_matching import DEVELOPMENT, archived_incident, development_run, research
from test_incremental_monitor import NOW, found_at, monitor, run_at, search, verified_at


TITLE = "Fictional port incident"
OTHER_A = "https://terminal.example.org/notice"
OTHER_B = "https://reporter.example.net/notice"
REPORTED = NOW - timedelta(hours=1)


def checked_run(monitor):
    update_monitor_settings(*monitor, {"maxToolCalls": 9})
    client = FakeClient(search(found_at(REPORTED)), search(gap=True), response(verified_at(REPORTED), opened=True))
    result = run_at(monitor, NOW, client)
    assert result["status"] == "completed" and not result["candidatesCreated"]
    assert result["coverage"]["verification"]["leadsSelected"] == 1
    return result["coverage"]


def test_reversed_mixed_batch_only_retries_the_ambiguous_lead(monitor):
    factory, settings = monitor
    update_monitor_settings(factory, settings, {"maxToolCalls": 9})
    with factory.begin() as session:
        seed_subscriber(session, "1001")
        session.add(Incident(title=TITLE, year=None))

    leads = found_at(REPORTED)
    leads["candidates"][0]["eventDate"] = REPORTED.date().isoformat()
    leads["candidates"].append({**leads["candidates"][0], "title": "Another terminal", "sourceUrls": [OTHER_A]})
    checked = verified_at(REPORTED)
    sibling = deepcopy(checked["candidates"][0])
    sibling["fields"].update(title="Another terminal", victim_identity="Another operator")
    for source, url in zip(sibling["sources"], (OTHER_A, OTHER_B)):
        source["url"] = url
    checked["candidates"].insert(0, sibling)
    client = FakeClient(response(leads, (URL_A, OTHER_A)), search(gap=True),
        response(checked, (URL_A, URL_B, OTHER_A, OTHER_B), opened=True))
    result = run_at(monitor, NOW, client)
    assert result["status"] == "completed" and result["candidatesCreated"] == 1
    with factory() as session:
        audit = session.get(AIRun, result["id"]).coverage
        assert audit["deferredLeads"] == leads["candidates"][:1]
        assert audit["verification"]["leadsDeferred"] == 1
        retained, = audit["unappliedEvidenceUpdates"]
        assert retained["title"] == TITLE and retained["reason"]
        assert {source["url"] for source in retained["sources"]} == {URL_A, URL_B}
        assert session.scalars(select(DiscoveryCache)).one().expires_at == NOW + timedelta(hours=24)
        assert session.scalars(select(Candidate)).one().title == "Another terminal"
        assert len(session.scalars(select(CandidateDelivery)).all()) == 1

    retry = FakeClient(search(), search(gap=True))
    held = run_at(monitor, NOW + timedelta(hours=8), retry)
    assert held["status"] == "completed" and len(retry.requests) == 2
    assert held["coverage"]["deferredLeads"] == leads["candidates"][:1]

    # A newly grounded citation bypasses the cooldown. Resolving the year
    # allows an update proposal, which must not trigger a new-event alert.
    with factory.begin() as session:
        session.scalar(select(Incident)).year = NOW.year
    fresh = found_at(NOW + timedelta(hours=8))
    fresh["candidates"][0]["eventDate"] = REPORTED.date().isoformat()
    fresh["candidates"][0]["sourceUrls"].append(URL_B)
    retry = FakeClient(search(fresh), search(gap=True), response(verified_at(REPORTED), opened=True))
    recovered = run_at(monitor, NOW + timedelta(hours=9), retry)
    assert recovered["candidatesCreated"] == 1 and not recovered["coverage"]["deferredLeads"]
    with factory() as session:
        assert session.scalar(select(Candidate).where(Candidate.title == TITLE)).relationship_type == "possible_update"
        assert len(session.scalars(select(CandidateDelivery)).all()) == 1


@pytest.mark.parametrize("collision", ["different_victim", "different_records"])
def test_unresolved_identity_keeps_the_original_lead_and_verified_sources(monitor, collision):
    with monitor[0].begin() as session:
        if collision == "different_victim":
            session.add(Candidate(title=TITLE, status="pending", origin="ai", source_url=OTHER_A,
                verification_status="supported", proposed_fields={"year": NOW.year, "victimIdentity": "Other operator"}))
        else:
            session.add_all([Incident(title="Prior event", source_url=URL_A),
                Incident(title="Separate event", source_url=URL_B)])
    audit = checked_run(monitor)
    assert audit["deferredLeads"] == found_at(REPORTED)["candidates"]
    assert audit["unappliedEvidenceUpdates"][0]["title"] == TITLE
    assert audit["verification"]["updatedReports"] == 0


@pytest.mark.parametrize("decision", ["duplicate", "rejected", "manual"])
def test_existing_evidence_or_editor_decision_is_terminal(monitor, decision):
    with monitor[0].begin() as session:
        if decision == "duplicate":
            session.add(Incident(title="Original headline", source_url=URL_A, sources=[IncidentSource(url=URL_B)]))
        else:
            session.add(Candidate(title=TITLE, source_url=OTHER_A, origin="ai",
                status="rejected" if decision == "rejected" else "pending",
                evidence={"manuallyReviewed": decision == "manual"}, proposed_fields={"year": NOW.year}))
    audit = checked_run(monitor)
    assert audit["deferredLeads"] == []
    with monitor[0]() as session:
        assert session.scalar(select(DiscoveryCache)) is None
        assert session.scalar(select(CandidateDelivery)) is None


@pytest.mark.parametrize("status", ["pending", "rejected"])
def test_unlinked_development_with_new_sources_respects_previous_decision(research, status):
    factory, settings = research
    event_date = date(2024, 5, 9)
    with factory.begin() as session:
        session.add(Candidate(title=TITLE, source_url=OTHER_A, status=status, origin="ai",
            proposed_fields={"year": event_date.year}, verification_status="supported",
            evidence={"materialUpdate": {"summary": DEVELOPMENT}}))
    result = run_monitor_once(factory, settings, client=development_run(None, event_date))
    assert result["status"] == "completed" and not result["candidatesCreated"]
    assert bool(result["coverage"]["deferredLeads"]) == (status == "pending")
    assert bool(result["coverage"].get("unappliedEvidenceUpdates")) == (status == "pending")


def test_new_development_with_occupied_links_retains_evidence_without_rewriting_history(research):
    factory, settings = research
    incident_id, event_date = archived_incident(factory)
    with factory.begin() as session:
        session.add_all([Candidate(status="approved", title=TITLE, source_url=url,
                                   proposed_fields={"year": event_date.year})
                         for url in (URL_A, URL_B)])
    result = run_monitor_once(factory, settings, client=development_run(incident_id, event_date))
    assert result["status"] == "completed" and not result["candidatesCreated"]
    audit = result["coverage"]
    retained, = audit["unappliedEvidenceUpdates"]
    assert retained["materialUpdate"]["summary"] == audit["deferredLeads"][0]["development"]["summary"]
    with factory() as session:
        assert session.get(Incident, incident_id).summary != retained["materialUpdate"]["summary"]
        assert session.scalar(select(DiscoveryCache)) is not None
        assert session.scalar(select(CandidateDelivery)) is None
