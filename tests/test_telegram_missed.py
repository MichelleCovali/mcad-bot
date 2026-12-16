"""Unverified Telegram links are stored separately and never opened."""
from datetime import timedelta
from unittest.mock import patch

import pytest
from sqlalchemy import inspect, select

from mcad import migrations, telegram_missed
from mcad.db import get_session_factory, make_engine
from mcad.models import (AIRun, Candidate, CandidateDelivery, CandidateNotification, Delivery, Incident,
                         OutboxEvent, SchemaVersion, Subscriber, TelegramMissedEvent, WorkerState, utcnow)
from mcad.telegram_access import AccessPolicy, save_access
from mcad.telegram_missed import awaiting_link, handle_missed


ARTICLE = "https://news.example.org/report?id=7"


@pytest.fixture
def factory():
    engine = make_engine("sqlite+pysqlite:///:memory:")
    try:
        migrations.migrate(engine)
        yield get_session_factory(engine)
    finally:
        engine.dispose()


def message(text, user=123):
    return {"text": text, "message_id": 42, "from": {"id": user, "is_bot": False},
            "chat": {"type": "private", "id": user}}


def submit(factory, text, command, update_id, user=123):
    with factory.begin() as session:
        return handle_missed(session, message(text, user), command, update_id)


def test_private_submission_after_prompt_is_isolated_and_not_fetched(factory):
    with patch("socket.getaddrinfo", side_effect=AssertionError("No DNS lookups")):
        assert "public" in submit(factory, "Send missed events", "/missed", 1)
        assert submit(factory, ARTICLE, "", 2, user=456) is None
        with factory() as session:
            assert awaiting_link(session, "123")
            assert not awaiting_link(session, "456")
        assert "Saved for review" in submit(factory, ARTICLE, "", 3)
        assert submit(factory, ARTICLE, "", 3) is None
    with factory() as session:
        assert not awaiting_link(session, 123)
        report = session.scalars(select(TelegramMissedEvent)).one()
        assert report.source_url == ARTICLE and report.created_at
        assert (report.sender_id, report.message_id, report.update_id) == ("123", 42, 3)
        for model in (Subscriber, Candidate, CandidateDelivery, CandidateNotification, Delivery, Incident, OutboxEvent, AIRun):
            assert session.scalar(select(model)) is None


def test_inline_replay_and_aliases_preserve_first_submission_and_each_sender(factory):
    assert "Saved" in submit(factory, "/missed@ExampleBot " + ARTICLE, "/missed", 1)
    assert submit(factory, "/missed " + ARTICLE, "/missed", 1) is None
    alias = ARTICLE.replace("org/", "org:443/") + "&utm_campaign=example#top"
    assert "already" in submit(factory, "/missed " + alias, "/missed", 2)
    assert "Saved" in submit(factory, "/missed " + ARTICLE, "/missed", 3, user=456)
    assert "Saved" in submit(factory, "/missed " + ARTICLE.replace("7", "8"), "/missed", 4)
    with factory() as session:
        rows = list(session.scalars(select(TelegramMissedEvent).order_by(TelegramMissedEvent.update_id)))
        assert [(row.update_id, row.sender_id) for row in rows] == [(1, "123"), (3, "456"), (4, "123")]
        assert rows[0].source_url == ARTICLE


@pytest.mark.parametrize("value", [
    "ftp://example.org/article", "http://localhost", "https://a.internal.", "https://a.local",
    "http://127.0.0.1/", "http://8.8.8.8/", "https://[::1]/", "https://127.1", "http://0x7f.0x1/",
    "https://user@example.org", "https://user:secret@example.org", "https://@example.org",
    "https://example.org:99999/", "https://example.org:/", "https://example.org/a b",
    "https://example.org/\n", "https://example.org/%0a", "https://example.org/x\u200b",
    "https://example.org/test%xx", "http://home.arpa/",
    "https://example.org\\" + ARTICLE, ARTICLE + " " + ARTICLE, ARTICLE + "a" * 4096,
])
def test_invalid_link_is_not_stored_and_a_retry_is_possible(factory, value):
    assert "Invalid link" in submit(factory, "/missed " + value, "/missed", 1)
    with factory() as session:
        assert awaiting_link(session, 123)
        assert session.scalar(select(TelegramMissedEvent)) is None
    assert "Saved" in submit(factory, ARTICLE, "", 2)


@pytest.mark.parametrize("change", [
    {"from": {"id": 123, "is_bot": True}}, {"from": {"id": 456}}, {"from": None},
    {"chat": {"type": "group", "id": 123}}, {"chat": {"type": "private", "id": -123}},
])
def test_private_matching_human_only(factory, change):
    with factory.begin() as session:
        assert handle_missed(session, {**message("/missed " + ARTICLE), **change}, "/missed", 1) is None
        assert session.scalar(select(TelegramMissedEvent)) is None


def test_cancellation_other_commands_and_expiry_disarm_link_collection(factory):
    submit(factory, "/missed", "/missed", 1)
    assert "cancelled" in submit(factory, "/cancel", "/cancel", 2)
    assert submit(factory, ARTICLE, "", 3) is None
    submit(factory, "/missed", "/missed", 4)
    assert submit(factory, "/map", "/map", 5) is None
    assert submit(factory, ARTICLE, "", 6) is None
    submit(factory, "/missed", "/missed", 7)
    with patch.object(telegram_missed, "utcnow", return_value=utcnow() + timedelta(minutes=16)):
        assert submit(factory, ARTICLE, "", 8) is None
    with factory() as session:
        assert not awaiting_link(session, "123")
        assert session.scalar(select(TelegramMissedEvent)) is None


def test_keyboard_state_tracks_submission_within_the_same_transaction(factory):
    with factory.begin() as session:
        handle_missed(session, message("/missed"), "/missed", 1)
        assert awaiting_link(session, "123")
        handle_missed(session, message(ARTICLE), "", 2)
        assert not awaiting_link(session, "123")


def test_access_is_checked_again_after_prompt_but_opt_in_is_independent(factory):
    submit(factory, "/missed", "/missed", 1)
    with factory.begin() as session:
        save_access(session, AccessPolicy(restricted=True, allowedUserIds=["456"], revision=0))
    assert "restricted" in submit(factory, ARTICLE, "", 2)
    assert "restricted" in submit(factory, "/missed", "/missed", 3)
    assert "Saved" in submit(factory, "/missed " + ARTICLE, "/missed", 4, user=456)
    with factory() as session:
        assert not awaiting_link(session, "123")
        assert session.scalars(select(TelegramMissedEvent.sender_id)).one() == "456"
        assert session.scalar(select(Subscriber)) is None


def test_v13_upgrade_and_repeat_migration_preserve_old_state_and_new_submission():
    engine = make_engine("sqlite+pysqlite:///:memory:")
    try:
        with patch.object(migrations, "MIGRATIONS", migrations.MIGRATIONS[:13]):
            migrations.migrate(engine)
        assert not inspect(engine).has_table("telegram_missed_events")
        factory = get_session_factory(engine)
        with factory.begin() as session:
            session.add(WorkerState(name="telegram_offset", value={"offset": 1}))
        migrations.migrate(engine)
        assert "Saved" in submit(factory, "/missed " + ARTICLE, "/missed", 1)
        migrations.migrate(engine)
        with factory() as session:
            assert session.get(SchemaVersion, 14)
            assert session.get(WorkerState, "telegram_offset").value == {"offset": 1}
            assert session.get(TelegramMissedEvent, 1).source_url == ARTICLE
    finally:
        engine.dispose()
