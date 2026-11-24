"""A new citation uses its publication date without resetting the old event."""
from copy import deepcopy
import json

from sqlalchemy import select

from mcad.ai_monitor import run_monitor_once
from mcad.models import Candidate, Incident
from test_ai_monitor import FakeClient, URL_A, URL_B, discovery, response, verification
from test_editorial_matching import archived_incident, development_run, research


def test_old_event_with_new_independent_citation_survives_incremental_freshness(research):
    factory, settings = research
    incident_id, event_date = archived_incident(factory)
    client = development_run(incident_id, event_date, original_link_is_current=False,
        text="A new independent report confirms the already recorded port incident.")
    for recorded in client.responses:
        for item in recorded["output"]:
            if item.get("type") != "message":
                continue
            for content in item["content"]:
                if content.get("type") != "output_text":
                    continue
                parsed = json.loads(content["text"])
                for row in parsed["candidates"]:
                    if row.get("development"):
                        row["development"]["kind"] = "source_update"
                content["text"] = json.dumps(parsed)
    result = run_monitor_once(factory, settings, client=client)
    assert result["status"] == "completed" and result["candidatesCreated"] == 1
    with factory() as session:
        candidate = session.scalar(select(Candidate))
        assert candidate.related_incident_id == incident_id
        assert candidate.evidence["sourceOnlyUpdate"] is True
        assert candidate.evidence["firstReportedAt"] == event_date.isoformat()
        assert candidate.evidence["eventDate"] == event_date.isoformat()
        assert candidate.evidence["materialUpdate"]["kind"] == "source_update"
        assert URL_B in candidate.proposed_fields["referenceUrls"]
        assert candidate.verification_status == "needs_review"
        assert session.get(Incident, incident_id).date_start == event_date


def test_fresh_new_source_refreshes_pending_report_before_followup_cooldown(research):
    factory, settings = research
    first = FakeClient(response(discovery()), response({"candidates": []}), response(verification(), opened=True))
    assert run_monitor_once(factory, settings, client=first)["candidatesCreated"] == 1
    with factory() as session:
        identifier = session.scalar(select(Candidate.id))
    new_url = "https://another-origin.example.com/report"
    lead, checked = discovery(), verification()
    lead["candidates"][0]["sourceUrls"] = [URL_A, new_url]
    checked["candidates"][0]["sources"][1]["url"] = new_url
    second = FakeClient(response(lead, (URL_A, new_url)), response({"candidates": []}),
        response(checked, (URL_A, new_url), opened=True))
    result = run_monitor_once(factory, settings, client=second)
    assert result["status"] == "completed" and result["candidatesCreated"] == 0
    assert result["coverage"]["verification"]["updatedReports"] == 1
    with factory() as session:
        row = session.scalar(select(Candidate))
        assert row.id == identifier
        assert {URL_A, URL_B, new_url}.issubset(row.proposed_fields["referenceUrls"])
        assert row.source_url == URL_A


def test_intervening_edit_during_paid_research_retains_new_evidence_without_overwrite(research):
    factory, settings = research
    run_monitor_once(factory, settings, client=FakeClient(response(discovery()),
        response({"candidates": []}), response(verification(), opened=True)))
    with factory() as session:
        identifier = session.scalar(select(Candidate.id))
    new_url = "https://another-origin.example.com/updated-report"
    lead, checked = discovery(), verification()
    lead["candidates"][0]["sourceUrls"] = [URL_A, new_url]
    checked["candidates"][0]["sources"][1]["url"] = new_url
    def editor_changes_draft(number):
        if number == 3:
            with factory.begin() as session:
                session.get(Candidate, identifier).summary = "The editor's correction must survive."
    client = FakeClient(response(lead, (URL_A, new_url)), response({"candidates": []}),
        response(checked, (URL_A, new_url), opened=True), on_call=editor_changes_draft)
    result = run_monitor_once(factory, settings, client=client)
    assert result["status"] == "completed" and result["candidatesCreated"] == 0
    with factory() as session:
        row = session.get(Candidate, identifier)
        assert row.summary == "The editor's correction must survive."
        assert new_url not in row.proposed_fields["referenceUrls"]
    retained = result["coverage"]["unappliedEvidenceUpdates"]
    assert retained[0]["candidateId"] == identifier
    assert new_url in {source["url"] for source in retained[0]["sources"]}
