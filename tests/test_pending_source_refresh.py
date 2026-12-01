"""Additional corroboration updates one untouched pending draft without publication."""
from copy import deepcopy
from datetime import datetime, timedelta

import pytest
from sqlalchemy import func, select

from mcad.db import get_session_factory, make_engine
from mcad.migrations import migrate
from mcad.models import AIRun, Candidate, CandidateDelivery, CandidateNotification, OutboxEvent
from mcad.research_updates import merge_retained_sources, pending_snapshots, refresh_pending_sources


NOW = datetime(2026, 11, 24, 12)
FIRST = "https://operator.example.org/incident"
SECOND = "https://independent.example.net/incident"
THIRD = "https://another.example.com/investigation"
TITLE = "Fictional maritime operator incident"


@pytest.fixture
def factory():
    engine = make_engine("sqlite+pysqlite:///:memory:")
    migrate(engine)
    try:
        yield get_session_factory(engine)
    finally:
        engine.dispose()


def source(url=FIRST, *, origin="operator", role="incident_evidence", opened=True, **changes):
    return {"url": url, "title": "Original source title", "publisher": origin,
        "independenceGroup": origin, "evidenceRole": role, "openedByVerifier": opened,
        "publishedAt": "2026-11-24T10:00:00Z", "snippet": "The fictional operator confirmed the incident and interrupted services.",
        "supports": ["The fictional operator experienced a cybersecurity incident."],
        "contradicts": [], **changes}


def seed(factory, *, sources=None, fields=None, evidence=None, **changes):
    sources = sources if sources is not None else [source()]
    urls = [entry["url"] for entry in sources]
    values = {"title": TITLE, "summary": "Original pending facts.", "source_url": urls[0],
        "origin": "ai", "status": "pending", "verification_status": "needs_review",
        "first_seen_at": NOW - timedelta(days=1),
        "proposed_fields": {"title": TITLE, "summary": "Original pending facts.",
            "year": 2026, "month": "11", "victimIdentity": "Fictional Maritime Operator",
            "sourceUrl": urls[0], "referenceUrls": urls,
            "sources": [{"url": entry["url"], "shortName": entry["title"], "rawText": entry["snippet"]} for entry in sources],
            **(fields or {})},
        "evidence": {"assessment": "needs_review", "sourceRoleVersion": 1,
            "eventDate": "2026-11-01", "firstReportedAt": "2026-11-01",
            "checkedAt": "2026-11-23T11:00:00Z", "sources": sources,
            "uncertainties": ["A second independent origin remains missing."], "contradictions": [],
            **(evidence or {})}, **changes}
    with factory.begin() as session:
        candidate = Candidate(**values)
        session.add(candidate)
        session.flush()
        return candidate.id


def proposal(*, sources=None, fields=None, evidence=None, **changes):
    sources = sources if sources is not None else [source(), source(SECOND, origin="independent newsroom")]
    urls = [entry["url"] for entry in sources]
    return {"title": TITLE, "summary": "Provider attempted rewritten facts.", "source_url": urls[0],
        "verification_status": "supported", "proposed_fields": {"title": TITLE,
            "summary": "Provider attempted rewritten facts.", "year": 2026, "month": "11",
            "victimIdentity": "Fictional Maritime Operator", "sourceUrl": urls[0], "referenceUrls": urls,
            "sources": [{"url": entry["url"], "shortName": entry["title"], "rawText": entry["snippet"]} for entry in sources],
            **(fields or {})},
        "evidence": {"assessment": "supported", "sourceRoleVersion": 1, "eventDate": "2026-11-01",
            "firstReportedAt": "2026-11-01", "checkedAt": "2026-11-24T12:00:00Z", "sources": sources,
            "uncertainties": [], "contradictions": [], **(evidence or {})}, **changes}


def refresh(factory, incoming, snapshots=None):
    snapshots = pending_snapshots(factory) if snapshots is None else snapshots
    with factory.begin() as session:
        run = AIRun(status="completed", started_at=NOW, finished_at=NOW)
        session.add(run)
        session.flush()
        return refresh_pending_sources(session, deepcopy(incoming), run.id, NOW, snapshots)


def test_new_corroboration_preserves_id_original_facts_excerpts_and_alert_state(factory):
    identifier = seed(factory)
    result = refresh(factory, proposal())
    assert result == ("updated", identifier)
    with factory() as session:
        candidate = session.get(Candidate, identifier)
        assert candidate.title == TITLE and candidate.summary == "Original pending facts."
        assert candidate.proposed_fields["summary"] == "Original pending facts."
        assert candidate.source_url == candidate.proposed_fields["sourceUrl"] == FIRST
        assert candidate.first_seen_at == NOW - timedelta(days=1)
        assert candidate.verification_status == "supported"
        assert {entry["url"] for entry in candidate.evidence["sources"]} == {FIRST, SECOND}
        assert candidate.evidence["sources"][0]["snippet"] == source()["snippet"]
        assert candidate.evidence["sourceRefreshes"][0]["previousSources"] == [source()]
        assert candidate.evidence["recheckAttemptAt"] == "2026-11-24T12:00:00Z"
        assert session.scalar(select(func.count()).select_from(Candidate)) == 1
        for model in (CandidateNotification, CandidateDelivery, OutboxEvent):
            assert session.scalar(select(func.count()).select_from(model)) == 0


@pytest.mark.parametrize("second", [
    source(SECOND, origin="operator"),
    source(SECOND, origin="newsroom", role="attacker_claim"),
    source(SECOND, origin="newsroom", role="background"),
    source(SECOND, origin="newsroom", opened=False),
])
def test_relays_background_or_unopened_pages_do_not_supply_second_confirmation(factory, second):
    identifier = seed(factory)
    assert refresh(factory, proposal(sources=[source(), second])) == ("updated", identifier)
    with factory() as session:
        assert session.get(Candidate, identifier).verification_status == "needs_review"


def test_previous_contradictions_survive_new_sources(factory):
    disputed = source(contradicts=["The operator explicitly denies data theft."])
    identifier = seed(factory, sources=[disputed], evidence={"contradictions": ["Data-loss claims are disputed."]})
    assert refresh(factory, proposal()) == ("updated", identifier)
    with factory() as session:
        row = session.get(Candidate, identifier)
        assert row.verification_status == "contradicted"
        assert row.evidence["contradictions"] == ["Data-loss claims are disputed."]
        assert row.evidence["sources"][0]["contradicts"] == disputed["contradicts"]


@pytest.mark.parametrize("marker", ["manualReview", "classificationReviews", "independentSourcesConfirmed"])
def test_manual_markers_protect_pending_report(factory, marker):
    identifier = seed(factory, evidence={marker: True})
    with factory() as session:
        before = deepcopy(session.get(Candidate, identifier).evidence)
    assert refresh(factory, proposal()) == ("protected", identifier)
    with factory() as session:
        assert session.get(Candidate, identifier).evidence == before


def test_snapshot_blocks_intervening_unmarked_human_edit(factory):
    identifier = seed(factory)
    snapshots = pending_snapshots(factory)
    with factory.begin() as session:
        row = session.get(Candidate, identifier)
        row.summary = "A reviewer corrected this description while research was running."
    assert refresh(factory, proposal(), snapshots) == ("protected", identifier)
    with factory() as session:
        row = session.get(Candidate, identifier)
        assert row.summary.startswith("A reviewer corrected")
        assert SECOND not in row.proposed_fields["referenceUrls"]


def test_existing_written_reviewer_rejection_notes_prevent_automatic_refresh(factory):
    identifier = seed(factory, rejection_notes="The reviewer disputed this claim; clarify before changing it.")
    assert refresh(factory, proposal()) == ("protected", identifier)
    with factory() as session:
        assert SECOND not in session.get(Candidate, identifier).proposed_fields["referenceUrls"]


def test_tracking_alias_and_repeated_same_evidence_do_not_grow_history(factory):
    identifier = seed(factory)
    alias = source("http://www.operator.example.org/incident?utm_source=mail")
    assert refresh(factory, proposal(sources=[alias])) == ("unchanged", identifier)
    assert refresh(factory, proposal()) == ("updated", identifier)
    assert refresh(factory, proposal()) == ("unchanged", identifier)
    with factory() as session:
        row = session.get(Candidate, identifier)
        assert len(row.evidence["sourceRefreshes"]) == 1
        assert row.proposed_fields["referenceUrls"] == [FIRST, SECOND]


def test_real_article_query_identifier_is_retained_as_new_evidence(factory):
    first, other = "https://operator.example.org/report?id=41", "https://operator.example.org/report?id=42&utm_source=mail"
    identifier = seed(factory, sources=[source(first)])
    assert refresh(factory, proposal(sources=[source(first), source(other)])) == ("updated", identifier)
    with factory() as session:
        row = session.get(Candidate, identifier)
        assert row.proposed_fields["referenceUrls"] == [first, other]
        assert len(row.evidence["sources"]) == 2
        assert row.verification_status == "needs_review"


@pytest.mark.parametrize("field,value", [("eventDate", "2026-11-02"), ("victimIdentity", "Different Maritime Organisation")])
def test_another_event_or_victim_does_not_refresh_existing_draft(factory, field, value):
    seed(factory)
    incoming = proposal()
    if field == "eventDate":
        incoming["evidence"][field] = value
    else:
        incoming["proposed_fields"][field] = value
    assert refresh(factory, incoming) == ("not_match", None)


def test_multiple_matching_drafts_are_protected_instead_of_guessed(factory):
    seed(factory)
    seed(factory, source_url=THIRD)
    assert refresh(factory, proposal()) == ("protected", None)
    with factory() as session:
        for row in session.scalars(select(Candidate)):
            assert SECOND not in row.proposed_fields["referenceUrls"]


def test_changed_role_or_origin_cannot_reclassify_existing_page_into_corroboration(factory):
    identifier = seed(factory, sources=[source(role="attacker_claim")])
    assert refresh(factory, proposal()) == ("updated", identifier)
    with factory() as session:
        row = session.get(Candidate, identifier)
        first = row.evidence["sources"][0]
        assert first["evidenceRole"] == "attacker_claim"
        assert first["openedByVerifier"] is False
        assert first["evidenceConflict"]
        assert row.verification_status == "contradicted"


def test_known_month_difference_with_unknown_days_is_a_different_event(factory):
    seed(factory, evidence={"eventDate": None}, fields={"month": "10"})
    incoming = proposal(evidence={"eventDate": None}, fields={"month": "11"})
    assert refresh(factory, incoming) == ("not_match", None)


def test_legacy_aliases_cannot_erase_earlier_contradictory_evidence(factory):
    bad = source(contradicts=["The operator denies this alleged impact."])
    clean_alias = source("http://www.operator.example.org/incident?utm_source=archive")
    identifier = seed(factory, sources=[bad, clean_alias])
    assert refresh(factory, proposal()) == ("updated", identifier)
    with factory() as session:
        row = session.get(Candidate, identifier)
        assert row.verification_status == "contradicted"
        assert any(entry.get("contradicts") for entry in row.evidence["sources"])


def test_source_update_keeps_existing_material_facts_and_adds_its_citation(factory):
    old_material = {"reportedAt": "2026-11-23T09:00:00Z", "summary": "Original recovery findings.",
        "supportingUrls": [FIRST]}
    identifier = seed(factory, evidence={"materialUpdate": old_material})
    incoming = proposal(evidence={"materialUpdate": {"kind": "source_update",
        "reportedAt": "2026-11-24T10:00:00Z", "summary": "A new independent publication confirms the existing finding.",
        "supportingUrls": [SECOND]}})
    assert refresh(factory, incoming) == ("updated", identifier)
    with factory() as session:
        material = session.get(Candidate, identifier).evidence["materialUpdate"]
        assert material["summary"] == old_material["summary"]
        assert material["reportedAt"] == old_material["reportedAt"]
        assert material["supportingUrls"] == [FIRST, SECOND]


def test_different_material_facts_are_not_merged_as_a_source_refresh(factory):
    seed(factory, evidence={"materialUpdate": {"reportedAt": "2026-11-23", "summary": "Original recovery finding."}})
    incoming = proposal(evidence={"materialUpdate": {"kind": "material_update", "reportedAt": "2026-11-24",
        "summary": "A new claim of stolen navigation data."}})
    assert refresh(factory, incoming) == ("not_match", None)


def test_missing_legacy_roles_cannot_be_promoted_by_new_labels_alone(factory):
    legacy = {"url": FIRST, "title": "Original untyped source", "openedByVerifier": True,
        "supports": ["A reported incident"], "snippet": "Original untyped observation."}
    identifier = seed(factory, sources=[legacy])
    incoming = proposal()
    incoming["evidence"]["sources"][0]["openedByVerifier"] = False
    assert refresh(factory, incoming) == ("updated", identifier)
    with factory() as session:
        row = session.get(Candidate, identifier)
        assert row.verification_status != "supported"
        assert row.evidence["sources"][0]["openedByVerifier"] is False


def test_reopened_same_page_preserves_previous_excerpt_in_refresh_audit(factory):
    old = source(checkedAt="2026-11-23T11:00:00Z")
    identifier = seed(factory, sources=[old])
    changed = source(snippet="The same article now includes a clarified account of the operator's recovery.")
    assert refresh(factory, proposal(sources=[changed])) == ("updated", identifier)
    with factory() as session:
        row = session.get(Candidate, identifier)
        assert row.evidence["sources"][0]["snippet"] == changed["snippet"]
        assert row.evidence["sources"][0]["checkedAt"] == "2026-11-24T12:00:00Z"
        assert row.evidence["sourceRefreshes"][0]["previousSources"][0] == old


def test_shared_source_merger_keeps_omitted_observations_old_dates_and_original_urls():
    old = source(checkedAt="2026-11-22T08:00:00Z", researchRunId="original-run")
    result = merge_retained_sources([old], [source(SECOND, origin="independent newsroom")],
        "2026-11-24T12:00:00Z", run_id="new-run")
    assert result[0] == old
    assert result[1]["checkedAt"] == "2026-11-24T12:00:00Z"
    assert result[1]["researchRunId"] == "new-run"


def test_shared_merger_requires_an_actual_reopen_before_upgrading_open_status():
    old = source(opened=False, checkedAt="2026-11-22T08:00:00Z")
    unvisited = merge_retained_sources([old], [source(opened=False)], "2026-11-24T12:00:00Z")
    assert unvisited[0]["openedByVerifier"] is False
    assert unvisited[0]["checkedAt"] == "2026-11-22T08:00:00Z"
    reopened = merge_retained_sources([old], [source(opened=True)], "2026-11-24T12:00:00Z")
    assert reopened[0]["openedByVerifier"] is True
    assert reopened[0]["checkedAt"] == "2026-11-24T12:00:00Z"
