"""First corroboration alerts use the same transaction and audience as discovery."""
from datetime import timedelta

import pytest
from sqlalchemy import select

from mcad.ai_monitor import _persist
from mcad.candidate_alerts import create_candidate_notification, deliver_candidate_one
from mcad.db import get_session_factory, make_engine
from mcad.editorial import approve_candidate
from mcad.migrations import migrate
from mcad.models import AIRun, Candidate, CandidateDelivery, CandidateNotification, Delivery, Incident, Subscriber, utcnow
from mcad.research_updates import pending_snapshots
from mcad.telegram_access import AccessPolicy, save_access
from mcad.workers import SendResult
from test_candidate_alerts import FakeClient
from test_pending_source_refresh import FIRST, SECOND, THIRD, TITLE, proposal, seed, source


PROFILE = "https://operator.example.org/about"
EDITOR = "-10012345"


@pytest.fixture
def factory():
    engine = make_engine("sqlite+pysqlite:///:memory:")
    try:
        migrate(engine)
        factory = get_session_factory(engine)
        with factory.begin() as session:
            session.add_all([Subscriber(chat_id="101"), Subscriber(chat_id="102"),
                             Subscriber(chat_id="103", active=False)])
            save_access(session, AccessPolicy(restricted=True, allowedUserIds=["101", "103"], revision=0))
        yield factory
    finally:
        engine.dispose()


def persist(factory, report, *, followup=None, review_chat_id="", **options):
    with factory.begin() as session:
        run = AIRun()
        session.add(run)
        session.flush()
        run_id = run.id
    snapshots = pending_snapshots(factory)
    if followup:
        report.update(_followupCandidateId=followup, _followupSnapshot=snapshots[followup])
    return _persist(factory, run_id, [report], pending_snapshots=snapshots,
                    review_chat_id=review_chat_id, **options)


def checked_report():
    return proposal(sources=[source(PROFILE, role="background"), source(), source(SECOND, origin="press")],
                    origin="ai", status="pending")


@pytest.mark.parametrize("route", ["new", "followup", "source_refresh"])
def test_sends_first_checked_incident_link_once_to_eligible_opt_ins(factory, route):
    draft = None if route == "new" else seed(factory, sources=[source(PROFILE, role="background"), source()])
    result = persist(factory, checked_report(), followup=draft if route == "followup" else None)
    assert result["candidatesCreated"] == int(route == "new")
    with factory() as session:
        candidate = session.scalars(select(Candidate)).one()
        assert candidate.verification_status == "supported" and candidate.status == "pending"
        assert draft is None or candidate.id == draft
        assert candidate.source_url == PROFILE
        assert session.scalar(select(Incident)) is None
        assert session.scalars(select(CandidateNotification)).one().payload["sourceUrl"] == FIRST
        assert session.scalars(select(CandidateDelivery)).one().chat_id == "101"
        draft = candidate.id
    client = FakeClient()
    assert deliver_candidate_one(factory, client)
    assert client.calls == [("101", FIRST)]
    # Later evidence on the same supported report and publication must stay silent.
    persist(factory, proposal(sources=[source(), source(SECOND, origin="press"), source(THIRD, origin="third")]))
    assert not deliver_candidate_one(factory, client)
    with factory.begin() as session:
        approve_candidate(session, draft, {"title": TITLE, "sourceUrl": FIRST,
            "referenceUrls": [FIRST, SECOND], "independentSourcesConfirmed": True})
        assert session.scalar(select(Delivery)) is None


@pytest.mark.parametrize("route", ["followup", "source_refresh"])
def test_no_public_alert_when_private_review_owns_the_draft(factory, route):
    draft = seed(factory)
    with factory.begin() as session:
        create_candidate_notification(session, session.get(Candidate, draft), review_chat_id=EDITOR)
    persist(factory, checked_report(), followup=draft if route == "followup" else None, review_chat_id=EDITOR)
    with factory() as session:
        assert session.get(Candidate, draft).verification_status == "supported"
        assert session.scalars(select(CandidateDelivery)).one().chat_id == EDITOR


@pytest.mark.parametrize("changes", [
    {"relationship_type": "possible_update"}, {"relationship_type": "possible_duplicate"},
    {"verification_status": "supported"}, {"baseline": True},
    {"evidence": {"contradictions": ["The operator disputes the incident."]}},
])
def test_no_retroactive_or_related_or_disputed_alerts(factory, changes):
    seed(factory, **changes)
    persist(factory, checked_report())
    with factory() as session:
        assert session.scalar(select(CandidateNotification)) is None


def test_supported_label_cannot_replace_checked_sources_on_recheck(factory):
    draft = seed(factory)
    report = proposal(sources=[source(), source(SECOND, origin="operator")])
    report["evidence"].pop("sourceRoleVersion")  # Simulate an older verifier reporting support.
    persist(factory, report, followup=draft)
    with factory() as session:
        assert session.scalar(select(CandidateDelivery)) is None


def test_legacy_observation_with_only_one_origin_does_not_send(factory):
    report = proposal(sources=[source()], origin="ai", status="pending")
    report["evidence"].pop("sourceRoleVersion")
    persist(factory, report)
    with factory() as session:
        assert session.scalar(select(CandidateDelivery)) is None


def test_bare_supported_label_cannot_queue_or_deliver_an_existing_legacy_alert(factory):
    with factory.begin() as session:
        draft = Candidate(title=TITLE, source_url=FIRST, origin="ai", verification_status="supported")
        session.add(draft)
        assert create_candidate_notification(session, draft) is None
        # A legacy queue entry may predate the current corroboration checks.
        event = CandidateNotification(candidate_id=draft.id, payload={"candidateId": draft.id, "sourceUrl": FIRST})
        session.add(event)
        session.flush()
        session.add(CandidateDelivery(event_id=event.id, chat_id="101"))
    client = FakeClient()
    assert deliver_candidate_one(factory, client)
    assert client.calls == []
    with factory() as session:
        assert session.scalars(select(CandidateDelivery.status)).one() == "cancelled"


def test_retry_rechecks_evidence_even_if_label_is_unchanged(factory):
    seed(factory)
    persist(factory, checked_report())
    client = FakeClient([SendResult(False, error_code=429, retry_after=1)])
    now = utcnow()
    assert deliver_candidate_one(factory, client, now=now)
    with factory.begin() as session:
        draft = session.scalars(select(Candidate)).one()
        draft.evidence = {**draft.evidence, "sources": [source()]}
    assert deliver_candidate_one(factory, client, now=now + timedelta(seconds=2))
    assert client.calls == [("101", FIRST)]
    with factory() as session:
        assert session.scalars(select(CandidateDelivery)).one().status == "cancelled"


def test_refresh_and_alert_roll_back_together_on_batch_failure(factory):
    draft = seed(factory)

    def fail(_):
        raise RuntimeError("synthetic queue failure")

    with pytest.raises(RuntimeError, match="synthetic queue failure"):
        persist(factory, checked_report(), followup=draft, finalize_batch=fail)
    with factory() as session:
        assert session.get(Candidate, draft).verification_status == "needs_review"
        assert session.scalar(select(CandidateNotification)) is None
        assert session.scalar(select(CandidateDelivery)) is None
