from dataclasses import replace

import pytest
from sqlalchemy import select

from mcad.candidate_alerts import create_candidate_notification, deliver_candidate_one
from mcad.config import Settings
from mcad.db import get_session_factory, make_engine
from mcad.migrations import migrate
from mcad.models import Candidate, CandidateDelivery, Incident, Subscriber
from mcad.service import upsert_incident
from mcad.telegram_access import AccessPolicy, LISTED_REVIEWERS, save_access
from mcad.workers import SendResult, deliver_one, process_update


CHAT = -1001234
REVIEWER = 5001
SUBSCRIBER = "9000"
MESSAGE = 42
FIRST = "https://port-authority.example/incident"
SECOND = "https://shipping-journal.example/incident"
SETTINGS = Settings(telegram_bot_token="synthetic-only", telegram_review_chat_id=str(CHAT),
                    telegram_reviewer_ids=(str(REVIEWER),))


class FakeBot:
    def __init__(self):
        self.reviews = []
        self.publications = []

    def send_with_review(self, chat_id, text, markup):
        self.reviews.append((chat_id, text, markup))
        return SendResult(True, message_id=str(MESSAGE))

    def send(self, chat_id, text):
        self.publications.append((chat_id, text))
        return SendResult(True, message_id="99")


@pytest.fixture
def factory(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'telegram-review.sqlite3'}")
    migrate(engine)
    try:
        yield get_session_factory(engine)
    finally:
        engine.dispose()


def prepare(factory, *, references=(FIRST, SECOND), suggested_id=None, review_chat_id=str(CHAT)):
    title = "Fictional incident at the test port"
    summary = "A disruption affected the test port's cargo booking system."
    evidence = {"sources": [{"url": url, "independenceGroup": f"origin-{index}", "openedByVerifier": True,
                              "evidenceRole": "incident_evidence",
                              "supports": ["Temporary outage"], "contradicts": []}
                             for index, url in enumerate(references)]}
    if suggested_id:
        evidence.update(suggestedIncidentId=suggested_id, materialUpdate={"reportedAt": "2026-11-17",
            "summary": "Cargo bookings resumed after the disruption.", "supportingUrls": list(references)})
    with factory.begin() as session:
        session.add(Subscriber(chat_id=SUBSCRIBER))
        draft = Candidate(title=title, summary=summary, origin="ai", verification_status="supported",
            source_url=FIRST, proposed_fields={"summary": summary, "referenceUrls": list(references)}, evidence=evidence)
        session.add(draft)
        create_candidate_notification(session, draft, review_chat_id=review_chat_id)
        return draft.id


def callback(update_id, data, *, chat=CHAT, actor=REVIEWER, message=MESSAGE):
    return {"update_id": update_id, "callback_query": {"id": f"query-{update_id}", "data": data,
        "from": {"id": actor}, "message": {"chat": {"type": "supergroup", "id": chat}, "message_id": message}}}


def reply(update_id, text, *, actor=REVIEWER, message=MESSAGE):
    return {"update_id": update_id, "message": {"from": {"id": actor}, "text": text,
        "chat": {"type": "supergroup", "id": CHAT}, "reply_to_message": {"message_id": message}}}


def send_review(factory):
    bot = FakeBot()
    assert deliver_candidate_one(factory, bot, "https://mcad.example", review_chat_id=str(CHAT))
    assert len(bot.reviews) == 1
    return bot


def buttons(bot):
    return {button["text"]: button["callback_data"] for row in bot.reviews[0][2]["inline_keyboard"]
            for button in row if "callback_data" in button}


@pytest.mark.parametrize("verification_status", ["needs_review", "contradicted"])
def test_unverified_lead_reaches_only_editors_with_locked_accept(factory, verification_status):
    with factory.begin() as session:
        draft = Candidate(title="Unconfirmed lead", summary="Only one source currently supports this lead.",
            source_url=FIRST, origin="ai", verification_status=verification_status)
        session.add(draft)
        assert create_candidate_notification(session, draft) is None
        create_candidate_notification(session, draft, review_chat_id=str(CHAT))
    bot = send_review(factory)
    assert set(buttons(bot)) == {"🔒 Accept", "Reject"}
    blocked = buttons(bot)["🔒 Accept"]
    assert blocked.endswith(":locked")
    assert "independent sources" in process_update(factory, callback(1, blocked), settings=SETTINGS).text
    assert "Further verification required" in bot.reviews[0][1]


def test_approval_is_bound_to_the_exact_review_chat_delivery_and_reviewer(factory):
    candidate_id = prepare(factory)
    bot = send_review(factory)
    destination, text, _ = bot.reviews[0]
    assert destination == str(CHAT)
    assert all(value in text for value in ["Fictional incident", "cargo booking system", FIRST, SECOND])
    assert not bot.publications
    assert set(buttons(bot)) == {"Accept", "Reject"}
    accept = buttons(bot)["Accept"]
    assert len(accept.encode()) <= 64

    for number, change in enumerate([{"actor": 999}, {"chat": -101}, {"message": MESSAGE + 1}], start=1):
        assert "cannot review" in process_update(factory, callback(number, accept, **change), settings=SETTINGS).text
    disabled = replace(SETTINGS, telegram_reviewer_ids=())
    assert "cannot review" in process_update(factory, callback(4, accept), settings=disabled).text
    with factory() as session:
        assert session.get(Candidate, candidate_id).status == "pending"
        assert session.get(Subscriber, str(CHAT)).active is False
        assert session.scalar(select(Incident)) is None

    approved = callback(5, accept)
    answer = process_update(factory, approved, settings=SETTINGS)
    assert answer.text == "Incident published."
    assert answer.markup == {"inline_keyboard": []}
    assert (answer.chat_id, answer.message_id) == (str(CHAT), str(MESSAGE))
    assert process_update(factory, approved, settings=SETTINGS) is None
    assert "already been reviewed" in process_update(factory, callback(6, accept), settings=SETTINGS).text
    with factory() as session:
        [incident] = session.scalars(select(Incident)).all()
        assert session.get(Candidate, candidate_id).incident_id == incident.id
        assert {source.url for source in incident.sources} == {FIRST, SECOND}
    assert deliver_one(factory, bot)
    assert bot.publications == [(SUBSCRIBER, FIRST)]


def test_telegram_rejection_requires_a_reason_from_an_authorized_reviewer(factory):
    candidate_id = prepare(factory)
    reject = buttons(send_review(factory))["Reject"]
    assert "/reject" in process_update(factory, callback(1, reject), settings=SETTINGS).text
    reason = "/reject The article describes a drill. It does not report a real outage."
    assert process_update(factory, reply(2, reason, actor=9001), settings=SETTINGS) is None
    assert process_update(factory, reply(3, reason, message=88), settings=SETTINGS) is None
    assert "explain" in process_update(factory, reply(4, "/reject"), settings=SETTINGS)[1]
    with factory() as session:
        assert session.get(Candidate, candidate_id).status == "pending"
    assert "explanation was saved" in process_update(factory, reply(5, reason), settings=SETTINGS)[1]
    with factory() as session:
        draft = session.get(Candidate, candidate_id)
        assert draft.status == "rejected"
        assert draft.rejection_notes == reason.removeprefix("/reject ")
        assert session.scalar(select(Incident)) is None


def test_telegram_cannot_publish_single_source_even_with_a_forged_accept_button(factory):
    candidate_id = prepare(factory, references=(FIRST,))
    available = buttons(send_review(factory))
    assert set(available) == {"🔒 Accept", "Reject"}
    accept = available["Reject"].removesuffix(":reject") + ":accept"
    assert "Confirm the sources" in process_update(factory, callback(1, accept), settings=SETTINGS).text
    with factory() as session:
        assert session.get(Candidate, candidate_id).status == "pending"
        assert session.scalar(select(Incident)) is None


def test_telegram_shows_two_independent_links_within_message_limits(factory):
    same_publisher = "https://press.port-authority.example/second-entry"
    first = FIRST + "?id=" + "a" * 720
    second = SECOND + "?id=" + "b" * 720
    candidate_id = prepare(factory, references=(first, same_publisher, second))
    with factory.begin() as session:
        draft = session.get(Candidate, candidate_id)
        draft.proposed_fields = {**draft.proposed_fields, "summary": "⚓️🛳️" * 1000}
    bot = send_review(factory)
    text = bot.reviews[0][1]
    assert first in text and second in text
    assert same_publisher not in text
    assert len(text.encode("utf-16-le")) // 2 <= 4096
    assert "Accept" in buttons(bot)


def test_oversize_corroborating_link_requires_web_review(factory):
    long_url = SECOND + "?id=" + "s" * 1000
    candidate_id = prepare(factory, references=(FIRST, long_url))
    bot = send_review(factory)
    available = buttons(bot)
    assert set(available) == {"🔒 Accept", "Reject"}
    assert "full link in MCAD" in bot.reviews[0][1]
    accept = available["Reject"].removesuffix(":reject") + ":accept"
    assert "web review queue" in process_update(factory, callback(1, accept), settings=SETTINGS).text
    with factory() as session:
        assert session.get(Candidate, candidate_id).status == "pending"


def test_telegram_updates_the_existing_incident_instead_of_publishing_a_duplicate(factory):
    with factory.begin() as session:
        incident, _ = upsert_incident(session, {"title": "Existing test port incident", "summary": "Original outage.",
            "sourceUrl": "https://archives.example/initial"})
        incident_id = incident.id
    candidate_id = prepare(factory, suggested_id=incident_id)
    bot = send_review(factory)
    assert "Existing test port incident" in bot.reviews[0][1]
    assert "Cargo bookings resumed" in bot.reviews[0][1]
    assert set(buttons(bot)) == {"Apply update", "Reject"}
    assert process_update(factory, callback(1, buttons(bot)["Apply update"]), settings=SETTINGS).text == "Existing incident updated."
    with factory() as session:
        [incident] = session.scalars(select(Incident)).all()
        assert incident.id == incident_id
        assert incident.summary == "Original outage."
        assert incident.raw_fields["_incidentUpdates"][0]["summary"] == "Cargo bookings resumed after the disruption."
        from mcad.models import IncidentRevision
        revision = session.scalar(select(IncidentRevision).where(IncidentRevision.candidate_id == candidate_id))
        assert revision.incident_id == incident_id
        assert revision.before_snapshot.get("updates", []) == []
        assert revision.after_snapshot["updates"][0]["summary"] == "Cargo bookings resumed after the disruption."
    assert not deliver_one(factory, bot)


def test_changing_review_destination_cancels_old_unsent_drafts(factory):
    prepare(factory)
    bot = FakeBot()
    assert deliver_candidate_one(factory, bot, review_chat_id="-1008976")
    assert bot.reviews == bot.publications == []
    with factory() as session:
        delivery = session.scalar(select(CandidateDelivery))
        assert delivery.status == "cancelled"
        assert delivery.last_error == "review_chat_changed"


def test_ambiguous_relationship_locks_accept_even_when_sources_are_independent(factory):
    candidate_id = prepare(factory)
    with factory.begin() as session:
        session.get(Candidate, candidate_id).relationship_type = "possible_duplicate"
    bot = send_review(factory)
    row = bot.reviews[0][2]["inline_keyboard"][0]
    assert [button["text"] for button in row] == ["🔒 Accept", "Reject"]
    data = buttons(bot)["🔒 Accept"]
    for number, action in enumerate((data, data.replace(":locked", ":accept")), 1):
        assert "match" in process_update(factory, callback(number, action), settings=SETTINGS).text
    with factory() as session:
        assert session.get(Candidate, candidate_id).status == "pending"
        assert session.scalar(select(Incident)) is None


@pytest.mark.parametrize("initially_locked", [True, False])
def test_changed_card_cannot_publish_or_reject_new_content(factory, initially_locked):
    identifier = prepare(factory)
    if initially_locked:
        with factory.begin() as session:
            session.get(Candidate, identifier).verification_status = "needs_review"
    original = buttons(send_review(factory))
    with factory.begin() as session:
        candidate = session.get(Candidate, identifier)
        candidate.verification_status = "supported"
        candidate.proposed_fields = {**candidate.proposed_fields, "summary": "Changed account of the incident"}
    first = original["🔒 Accept" if initially_locked else "Accept"]
    for number, data in enumerate((first, first.replace(":locked", ":accept")), 1):
        assert "changed" in process_update(factory, callback(number, data), settings=SETTINGS).text
    assert "changed" in process_update(factory, reply(3, "/reject Wrong event"), settings=SETTINGS)[1]
    with factory() as session:
        assert session.get(Candidate, identifier).status == "pending"
        assert session.scalar(select(Incident)) is None


def test_listed_cards_require_own_private_delivery_and_current_membership(factory):
    settings = replace(SETTINGS, telegram_review_listed_users=True, enable_telegram_classification_actions=True)
    with factory.begin() as session:
        save_access(session, AccessPolicy(restricted=False, allowedUserIds=[str(REVIEWER)], revision=0))
        session.add(Subscriber(chat_id=str(REVIEWER)))
    identifier = prepare(factory, review_chat_id=LISTED_REVIEWERS)
    bot = FakeBot()
    assert deliver_candidate_one(factory, bot, review_chat_id=LISTED_REVIEWERS, classification_enabled=True)
    actions = buttons(bot)
    assert [b["text"] for b in bot.reviews[0][2]["inline_keyboard"][0]] == ["Accept", "Reject"]

    def private(number, label, *, bot=False, actor=REVIEWER, kind="private"):
        update = callback(number, actions[label], chat=REVIEWER, actor=actor)
        update["callback_query"]["message"]["chat"]["type"] = kind
        update["callback_query"]["from"]["is_bot"] = bot
        return update

    legacy = replace(SETTINGS, telegram_review_chat_id=str(REVIEWER))
    assert "cannot review" in process_update(factory, private(1, "Accept"), settings=legacy).text
    for number, change in enumerate(({"actor": 99}, {"bot": True}, {"kind": "group"}), 2):
        assert "cannot review" in process_update(factory, private(number, "Accept", **change), settings=settings).text
    assert "Choose a field" in process_update(factory, private(5, "Correct classification"), settings=settings).text
    assert "/reject" in process_update(factory, private(6, "Reject"), settings=settings).text
    with factory.begin() as session:
        save_access(session, AccessPolicy(restricted=False, allowedUserIds=[], revision=1))
    for number, label in enumerate(actions, 7):
        assert "cannot review" in process_update(factory, private(number, label), settings=settings).text
    rejected = reply(20, "/reject Unrelated exercise")
    rejected["message"]["chat"] = {"id": REVIEWER, "type": "private"}
    assert process_update(factory, rejected, settings=settings) is None
    with factory() as session:
        assert session.get(Candidate, identifier).status == "pending"
        assert session.scalar(select(Incident)) is None


def test_classification_confirmation_refreshes_only_the_editors_own_card(factory):
    settings = replace(SETTINGS, telegram_review_listed_users=True, enable_telegram_classification_actions=True)
    editors = ("5001", "5002")
    with factory.begin() as session:
        save_access(session, AccessPolicy(restricted=False, allowedUserIds=list(editors), revision=0))
        session.add_all(Subscriber(chat_id=editor) for editor in editors)
    identifier = prepare(factory, review_chat_id=LISTED_REVIEWERS)
    cards = {}
    for _ in editors:
        bot = FakeBot()
        assert deliver_candidate_one(factory, bot, review_chat_id=LISTED_REVIEWERS, classification_enabled=True)
        cards[bot.reviews[0][0]] = buttons(bot)
    first, other = editors

    def choose(number, action, actor=first):
        data = callback(number, action, actor=int(actor), chat=int(actor))
        data["callback_query"]["message"]["chat"]["type"] = "private"
        return process_update(factory, data, settings=settings)

    def button(reply, text):
        return next(item["callback_data"] for row in reply.markup["inline_keyboard"]
                    for item in row if item["text"] == text)

    assert "cannot review" in choose(1, cards[first]["Accept"], other).text
    fields = choose(2, cards[first]["Correct classification"])
    menu = choose(3, button(fields, "Maritime category"))
    confirmation = choose(4, button(menu, "Port"))
    saved = choose(5, button(confirmation, "Save correction (no publication)"))
    assert "changed" in choose(6, cards[other]["Accept"], other).text
    with factory() as session:
        assert session.get(Candidate, identifier).status == "pending"
    assert choose(7, button(saved, "Accept")).text == "Incident published."
    with factory() as session:
        assert session.scalars(select(Incident)).one().victim_type == "Port"
