"""Reviewed updates retain their evidence and stay visible to later discovery."""
from copy import deepcopy

import pytest
from sqlalchemy import func, select

from mcad.ai_monitor import _related_archive_context
from mcad.db import get_session_factory, make_engine
from mcad.migrations import migrate
from mcad.models import Candidate, Incident, IncidentRevision, IncidentSource, OutboxEvent
from mcad.service import ReviewConflict, apply_reviewed_incident_update, incident_dict


ORIGINAL = "https://authority.example.org/report?id=42&utm_source=original"
FIRST = "https://authority.example.org/recovery"
SECOND = "https://newsroom.example.net/recovery"
RESTORATION = "The port restored services after isolating compromised systems."


@pytest.fixture
def archive():
    engine = make_engine("sqlite+pysqlite:///:memory:")
    migrate(engine)
    factory = get_session_factory(engine)
    with factory.begin() as session:
        incident = Incident(title="Fictional harbour cyber incident", victim_identity="Fictional Harbour",
            year=2026, status="published", source_url=ORIGINAL, summary="The harbour reported an outage.",
            raw_fields={"importedField": "Retain the workbook original."})
        incident.sources.append(IncidentSource(url=ORIGINAL, short_name="Original operator statement",
            raw_text="Original source excerpt before recovery."))
        session.add(incident)
        session.flush()
        candidate = Candidate(title="Fictional harbour recovery", source_url=FIRST, origin="ai",
            verification_status="supported", relationship_type="possible_update", related_incident_id=incident.id,
            proposed_fields={"title": "Fictional harbour recovery", "countermeasures": RESTORATION},
            evidence={"sourceRoleVersion": 1, "assessment": "supported",
                "materialUpdate": {"reportedAt": "2026-11-23T12:00:00Z", "summary": RESTORATION,
                    "supportingUrls": [FIRST, SECOND]},
                "sources": [{"url": url, "evidenceRole": "incident_evidence", "openedByVerifier": True,
                    "independenceGroup": group, "supports": [RESTORATION], "contradicts": [],
                    "snippet": "The original reporting describes restoration after isolation."}
                    for url, group in [(FIRST, "operator"), (SECOND, "independent reporting")]]})
        session.add(candidate)
        session.flush()
        context = factory, incident.id, candidate.id, incident.updated_at.isoformat()
    try:
        yield context
    finally:
        engine.dispose()


@pytest.mark.parametrize("alias", [
    "https://authority.example.org/report?id=42&utm_source=another",
    "https://authority.example.org/report?utm_campaign=again&id=42&fbclid=tracking",
    "https://www.authority.example.org:443/report?id=42&gclid=tracking",
])
def test_tracking_alias_does_not_become_a_new_supporting_source(archive, alias):
    factory, incident_id, candidate_id, version = archive
    with pytest.raises(ValueError, match="No changed fields or additional sources"):
        with factory.begin() as session:
            apply_reviewed_incident_update(session, candidate_id, incident_id,
                {"sources": [{"url": alias, "rawText": "Do not replace the old evidence."}]},
                "Check whether this reference is new.", expected_updated_at=version)
    with factory() as session:
        incident = session.get(Incident, incident_id)
        assert incident.updated_at.isoformat() == version
        assert [(source.url, source.raw_text) for source in incident.sources] == [
            (ORIGINAL, "Original source excerpt before recovery.")]
        assert session.get(Candidate, candidate_id).status == "pending"
        assert session.scalar(select(func.count()).select_from(IncidentRevision)) == 0


def test_reviewed_countermeasure_update_is_visible_to_later_discovery(archive):
    factory, incident_id, candidate_id, version = archive
    with factory() as session:
        prior_evidence = deepcopy(session.get(Candidate, candidate_id).evidence)
    with factory.begin() as session:
        apply_reviewed_incident_update(session, candidate_id, incident_id,
            {"countermeasures": RESTORATION, "sources": [{"url": FIRST}, {"url": SECOND}]},
            "Independent reporting establishes how the harbour restored services.",
            expected_updated_at=version, independent_sources_confirmed=True)

    with factory() as session:
        incident = session.get(Incident, incident_id)
        assert incident.summary == "The harbour reported an outage."
        assert incident.countermeasures == RESTORATION
        assert incident.raw_fields["importedField"] == "Retain the workbook original."
        assert next(source.raw_text for source in incident.sources if source.url == ORIGINAL) == (
            "Original source excerpt before recovery.")
        updates = incident_dict(incident, details=True).get("updates", [])
        assert len(updates) == 1 and RESTORATION in updates[0]["summary"]
        assert updates[0]["candidateId"] == candidate_id
        assert set(updates[0]["sourceUrls"]) == {FIRST, SECOND}
        revision = session.scalar(select(IncidentRevision))
        assert revision.evidence["sources"] == prior_evidence["sources"]
        assert revision.before_snapshot["countermeasures"] == ""
        assert revision.after_snapshot["countermeasures"] == RESTORATION
        assert session.scalar(select(func.count()).select_from(Incident)) == 1
        assert session.scalar(select(func.count()).select_from(OutboxEvent)) == 0

    context = _related_archive_context(factory, [{"title": "Fictional Harbour followup",
        "summary": "Check whether recovery findings are already known.", "sourceUrls": [FIRST]}])
    assert context[0]["id"] == incident_id
    assert any(RESTORATION in update["summary"] for update in context[0]["knownDevelopments"])


def test_unselected_ai_claims_are_not_recorded_as_reviewed_facts(archive):
    factory, incident_id, candidate_id, version = archive
    with factory.begin() as session:
        candidate = session.get(Candidate, candidate_id)
        evidence = deepcopy(candidate.evidence)
        evidence["materialUpdate"]["summary"] = RESTORATION + " Alleged data theft was independently confirmed."
        candidate.evidence = evidence
    with factory.begin() as session:
        apply_reviewed_incident_update(session, candidate_id, incident_id,
            {"countermeasures": RESTORATION, "sources": [{"url": FIRST}, {"url": SECOND}]},
            "Approve the restoration detail only.", expected_updated_at=version,
            independent_sources_confirmed=True)
    with factory() as session:
        updates = incident_dict(session.get(Incident, incident_id), details=True).get("updates", [])
        assert len(updates) == 1 and RESTORATION in updates[0]["summary"]
        assert "data theft" not in updates[0]["summary"]


def test_new_evidence_alone_does_not_publish_unselected_development_claims(archive):
    factory, incident_id, candidate_id, version = archive
    with factory.begin() as session:
        apply_reviewed_incident_update(session, candidate_id, incident_id,
            {"sources": [{"url": FIRST, "rawText": "A useful additional citation."}]},
            "Record the extra reference without approving the proposed restoration detail.",
            expected_updated_at=version)
    with factory() as session:
        incident = session.get(Incident, incident_id)
        assert incident.countermeasures == ""
        assert incident.summary == "The harbour reported an outage."
        assert "_incidentUpdates" not in incident.raw_fields
        assert {source.url for source in incident.sources} == {ORIGINAL, FIRST}
        revision = session.scalar(select(IncidentRevision))
        assert revision.evidence["reviewedUpdateSources"] == [FIRST]
        assert revision.before_snapshot["summary"] == revision.after_snapshot["summary"]


@pytest.mark.parametrize("new_url", [
    "https://authority.example.org/report?id=43&utm_source=another",
    "https://authority.example.org:8443/report?id=42",
])
def test_article_identifiers_and_nondefault_ports_remain_distinct_sources(archive, new_url):
    factory, incident_id, candidate_id, version = archive
    with factory.begin() as session:
        apply_reviewed_incident_update(session, candidate_id, incident_id,
            {"sources": [{"url": new_url, "rawText": "A separate retained reference."}]},
            "Record a genuinely different resource.", expected_updated_at=version)
    with factory() as session:
        assert {source.url for source in session.get(Incident, incident_id).sources} == {ORIGINAL, new_url}
        assert session.scalar(select(func.count()).select_from(IncidentRevision)) == 1


def test_existing_development_history_survives_and_repeat_acceptance_is_blocked(archive):
    factory, incident_id, candidate_id, _ = archive
    previous = {"candidateId": "earlier-report", "reportedAt": "2026-11-20",
        "summary": "An earlier reviewed development.", "sourceUrls": [ORIGINAL]}
    with factory.begin() as session:
        incident = session.get(Incident, incident_id)
        incident.raw_fields = {**incident.raw_fields, "_incidentUpdates": [previous]}
        session.flush()
        version = incident.updated_at.isoformat()
    with factory.begin() as session:
        apply_reviewed_incident_update(session, candidate_id, incident_id,
            {"countermeasures": RESTORATION, "sources": [{"url": FIRST}, {"url": SECOND}]},
            "Approve the later restoration detail.", expected_updated_at=version,
            independent_sources_confirmed=True)
    with factory() as session:
        incident = session.get(Incident, incident_id)
        current_version = incident.updated_at.isoformat()
        assert len(incident.raw_fields["_incidentUpdates"]) == 2
        assert incident.raw_fields["_incidentUpdates"][0] == previous
    with pytest.raises(ReviewConflict) as repeated:
        with factory.begin() as session:
            apply_reviewed_incident_update(session, candidate_id, incident_id,
                {"countermeasures": RESTORATION, "sources": [{"url": FIRST}, {"url": SECOND}]},
                "Do not apply this a second time.", expected_updated_at=current_version,
                independent_sources_confirmed=True)
    assert repeated.value.code == "report_resolved"
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(IncidentRevision)) == 1
        assert len(session.get(Incident, incident_id).raw_fields["_incidentUpdates"]) == 2


def test_refreshing_same_page_keeps_old_excerpt_and_new_checked_evidence(archive):
    factory, incident_id, candidate_id, version = archive
    new_excerpt = "The same operator page now describes the independently corroborated recovery."
    with factory.begin() as session:
        candidate = session.get(Candidate, candidate_id)
        evidence = deepcopy(candidate.evidence)
        evidence["materialUpdate"]["supportingUrls"] = [ORIGINAL, SECOND]
        evidence["sources"][0].update(url=ORIGINAL, snippet=new_excerpt)
        candidate.evidence = evidence
    with factory.begin() as session:
        apply_reviewed_incident_update(session, candidate_id, incident_id,
            {"countermeasures": RESTORATION, "sources": [
                {"url": ORIGINAL, "rawText": new_excerpt}, {"url": SECOND}]},
            "Approve the operator's updated page against independent reporting.",
            expected_updated_at=version, independent_sources_confirmed=True)
    with factory() as session:
        incident = session.get(Incident, incident_id)
        assert next(source.raw_text for source in incident.sources if source.url == ORIGINAL) == (
            "Original source excerpt before recovery.")
        stored = incident.raw_fields["_incidentUpdates"][0]["sourceEvidence"]
        assert next(source["snippet"] for source in stored if source["url"] == ORIGINAL) == new_excerpt
        assert all(source["evidenceRole"] == "incident_evidence" for source in stored)
        revision = session.scalar(select(IncidentRevision))
        assert revision.evidence["sources"][0]["snippet"] == new_excerpt
