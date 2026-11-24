"""New corroboration must survive discovery deduplication and revised headlines."""
from copy import deepcopy
from datetime import date

import pytest
from sqlalchemy import func, select

from mcad.ai_monitor import _archive_index, _match_development, _persist
from mcad.db import get_session_factory, make_engine
from mcad.migrations import migrate
from mcad.models import AIRun, Candidate, Incident


ORIGINAL = "https://operator.example.org/incident"
NEWS_A = "https://newsroom.example.net/recovery"
NEWS_B = "https://independent.example.com/investigation"
VICTIM = "Fictional Maritime Lines"


@pytest.fixture
def factory():
    engine = make_engine("sqlite+pysqlite:///:memory:")
    migrate(engine)
    try:
        yield get_session_factory(engine)
    finally:
        engine.dispose()


def seed_incident(factory):
    with factory.begin() as session:
        incident = Incident(title="Original report of a fictional November intrusion",
            victim_identity=VICTIM, year=2026, month="11", date_start=date(2026, 11, 1),
            date_precision="day", summary="The original operator incident statement.",
            source_url=ORIGINAL)
        session.add(incident)
        session.flush()
        return incident.id


def proposal(*, urls=(ORIGINAL, NEWS_A), update=True, target=None):
    title = "Fictional Maritime Lines restores its systems after the intrusion"
    sources = [{"url": url, "publisher": f"Origin {index}", "independenceGroup": f"origin-{index}",
        "evidenceRole": "incident_evidence", "openedByVerifier": True,
        "snippet": "The fictional operator restored the systems affected by the November first intrusion.",
        "publishedAt": "2026-11-24T10:00:00Z", "supports": ["The affected systems were restored."],
        "contradicts": []} for index, url in enumerate(urls)]
    evidence = {"assessment": "supported", "sourceRoleVersion": 1,
        "sources": sources, "eventDate": "2026-11-01", "firstReportedAt": "2026-11-01",
        "checkedAt": "2026-11-24T10:30:00Z", "uncertainties": [], "contradictions": []}
    if update:
        evidence["materialUpdate"] = {"reportedAt": "2026-11-24T10:00:00Z",
            "summary": "The systems affected by the November first intrusion were restored.",
            "supportingUrls": list(urls)}
    if target:
        evidence["proposedRelatedIncidentId"] = target
    return {"title": title, "summary": "The fictional operator has restored its systems.",
        "source_url": urls[0], "origin": "ai", "status": "pending", "verification_status": "supported",
        "matched_keywords": [], "proposed_fields": {"title": title, "year": 2026, "month": "11",
            "victimIdentity": VICTIM, "sourceUrl": urls[0], "referenceUrls": list(urls)},
        "evidence": evidence}


def persist(factory, value):
    with factory.begin() as session:
        run = AIRun()
        session.add(run)
        session.flush()
        run_id = run.id
    return _persist(factory, run_id, [deepcopy(value)])


def test_new_headline_with_exact_victim_event_day_and_selected_archive_id_still_matches(factory):
    incident_id = seed_incident(factory)
    researched = proposal(urls=(NEWS_A, NEWS_B), target=incident_id)
    with factory() as session:
        archived, citations = _archive_index(session)
    match, _reason = _match_development(researched, archived, citations)
    assert match is not None and match.id == incident_id


def test_unique_original_source_and_victim_allow_unknown_month_without_inventing_a_day(factory):
    incident_id = seed_incident(factory)
    with factory.begin() as session:
        incident = session.get(Incident, incident_id)
        incident.date_start, incident.date_precision, incident.month = None, "year", ""
    researched = proposal()
    researched["proposed_fields"]["month"] = None
    researched["evidence"].update(eventDate=None, firstReportedAt=None)
    with factory() as session:
        archived, citations = _archive_index(session)
    match, _reason = _match_development(researched, archived, citations)
    assert match is not None and match.id == incident_id


def test_conflicting_known_months_do_not_match_even_if_precision_flag_is_legacy_unknown(factory):
    incident_id = seed_incident(factory)
    researched = proposal()
    with factory.begin() as session:
        incident = session.get(Incident, incident_id)
        incident.title, incident.date_start, incident.date_precision = researched["title"], None, "unknown"
    researched["proposed_fields"]["month"] = "12"
    researched["evidence"]["eventDate"] = None
    with factory() as session:
        archived, citations = _archive_index(session)
    match, _reason = _match_development(researched, archived, citations)
    assert match is None


def test_shared_original_article_alias_still_anchors_a_rewritten_update(factory):
    incident_id = seed_incident(factory)
    researched = proposal(urls=("http://www.operator.example.org/incident?utm_source=mail", NEWS_B))
    with factory() as session:
        archived, citations = _archive_index(session)
    match, _reason = _match_development(researched, archived, citations)
    assert match is not None and match.id == incident_id


@pytest.mark.parametrize("field,value", [("eventDate", "2026-11-02"), ("victimIdentity", "Another Maritime Operator")])
def test_model_selected_id_cannot_override_a_different_event_or_victim(factory, field, value):
    incident_id = seed_incident(factory)
    researched = proposal(urls=(NEWS_A, NEWS_B), target=incident_id)
    if field == "eventDate":
        researched["evidence"][field] = value
    else:
        researched["proposed_fields"][field] = value
    with factory() as session:
        archived, citations = _archive_index(session)
    assert _match_development(researched, archived, citations)[0] is None


def test_same_victim_and_date_ambiguity_is_not_resolved_by_an_untrusted_model_id(factory):
    incident_id = seed_incident(factory)
    with factory.begin() as session:
        session.add(Incident(title="Separate incident affecting another system on the same day",
            victim_identity=VICTIM, year=2026, month="11", date_start=date(2026, 11, 1),
            date_precision="day", source_url="https://operator.example.org/separate-event"))
    researched = proposal(urls=(NEWS_A, NEWS_B), target=incident_id)
    with factory() as session:
        archived, citations = _archive_index(session)
    assert _match_development(researched, archived, citations)[0] is None


def test_unchanged_pending_development_keeps_new_independent_source(factory):
    seed_incident(factory)
    first = persist(factory, proposal())
    assert first["candidatesCreated"] == 1
    with factory() as session:
        original_id = session.scalar(select(Candidate.id))
    again = persist(factory, proposal(urls=(ORIGINAL, NEWS_A, NEWS_B)))
    assert again["candidatesCreated"] == 0
    with factory() as session:
        candidate = session.get(Candidate, original_id)
        assert session.scalar(select(func.count()).select_from(Candidate)) == 1
        assert NEWS_B in candidate.proposed_fields["referenceUrls"]
        assert NEWS_B in {source["url"] for source in candidate.evidence["sources"]}
        assert candidate.source_url == ORIGINAL


def test_pending_new_incident_keeps_new_source_even_without_material_development(factory):
    persist(factory, proposal(update=False))
    with factory() as session:
        original_id = session.scalar(select(Candidate.id))
    persist(factory, proposal(update=False, urls=(ORIGINAL, NEWS_A, NEWS_B)))
    with factory() as session:
        candidate = session.get(Candidate, original_id)
        assert session.scalar(select(func.count()).select_from(Candidate)) == 1
        assert NEWS_B in candidate.proposed_fields["referenceUrls"]
        assert NEWS_B in {source["url"] for source in candidate.evidence["sources"]}


def test_two_source_additions_in_one_run_do_not_treat_our_first_write_as_a_human_edit(factory):
    from mcad.research_updates import pending_snapshots
    persist(factory, proposal(update=False))
    before = pending_snapshots(factory)
    third = "https://third-origin.example.edu/investigation"
    with factory.begin() as session:
        run = AIRun()
        session.add(run)
        session.flush()
        run_id = run.id
    result = _persist(factory, run_id, [proposal(update=False, urls=(ORIGINAL, NEWS_A, NEWS_B)),
        proposal(update=False, urls=(ORIGINAL, NEWS_A, third))], pending_snapshots=before)
    assert result["candidatesCreated"] == 0
    with factory() as session:
        row = session.scalar(select(Candidate))
        assert {ORIGINAL, NEWS_A, NEWS_B, third}.issubset(row.proposed_fields["referenceUrls"])
        assert session.scalar(select(func.count()).select_from(Candidate)) == 1
