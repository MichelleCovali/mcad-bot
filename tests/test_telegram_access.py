"""Subscriber policy through the admin API, bot commands and both delivery queues."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from unittest.mock import Mock, patch

import pytest
import requests
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from alert_fixtures import paired_sources
from mcad.api import create_app
from mcad.candidate_alerts import create_candidate_notification, deliver_candidate_one
from mcad.config import Settings
from mcad.db import make_engine
from mcad.migrations import migrate
from mcad.models import Candidate, CandidateDelivery, CandidateNotification, Delivery, OutboxEvent, utcnow
from mcad.service import upsert_incident
from mcad.workers import SendResult, deliver_one, process_update, seed_subscriber


URL = "/api/admin/telegram"
ADMIN = {"Authorization": "Bearer synthetic-admin"}
TOKEN = "fixture-token-never-used"
CONFIGURED = "4001"
PERSON = "4002"
EDITORIAL = "-1004400"
MAX_ID = str(2**52 - 1)


@pytest.fixture
def client(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'access.sqlite3'}")
    migrate(engine)
    settings = Settings(admin_api_token="synthetic-admin", telegram_bot_token=TOKEN,
                        telegram_chat_id=CONFIGURED, enable_workers=False)
    origin = "https://admin.example.test"
    try:
        with TestClient(create_app(settings, engine), base_url=origin,
                        headers={"Origin": origin, "X-MCAD-Request": "1"}) as api:
            yield api
    finally:
        engine.dispose()


@pytest.fixture
def factory(client):
    return client.app.state.session_factory


@pytest.fixture
def bot():
    fake = Mock(spec=["send", "send_with_review"])
    fake.send.return_value = SendResult(True, message_id="11")
    fake.send_with_review.return_value = SendResult(True, message_id="12")
    return fake


def status(client):
    response = client.get(URL, headers=ADMIN)
    assert response.status_code == 200
    assert TOKEN not in response.text
    return response.json()


def save(client, allowed, *, restricted=True):
    revision = status(client)["access"]["revision"]
    response = client.put(f"{URL}/access", headers=ADMIN, json={
        "allowedUserIds": allowed, "restricted": restricted, "revision": revision,
    })
    assert response.status_code == 200, response.text
    access = response.json()
    assert access == status(client)["access"]
    assert access["revision"] > revision
    return access


def command(factory, update_id, text, chat_id=PERSON, chat_type="private"):
    return process_update(factory, {"update_id": update_id, "message": {
        "text": text, "chat": {"type": chat_type, "id": int(chat_id)},
        "from": {"id": int(PERSON), "is_bot": False},
    }})


def queue_alerts(factory):
    with factory.begin() as session:
        upsert_incident(session, {"title": "Fictional port incident",
                                  "sourceUrl": "https://example.test/incident"}, notify=True)
        draft = Candidate(title="Fictional shipping report", **paired_sources("https://example.test/draft"),
                          origin="ai", verification_status="supported")
        session.add(draft)
        assert create_candidate_notification(session, draft)


def test_only_administrators_can_view_change_or_check_telegram(client):
    payload = {"restricted": True, "allowedUserIds": [PERSON], "revision": status(client)["access"]["revision"]}

    def denied(code):
        assert client.get(URL).status_code == code
        assert client.put(f"{URL}/access", json=payload).status_code == code
        assert client.post(f"{URL}/check").status_code == code

    denied(401)
    invite = client.post("/api/admin/team/invites", headers=ADMIN,
                         json={"email": "reviewer@example.test", "role": "reviewer"})
    assert invite.status_code == 201
    accepted = client.post("/api/auth/accept-invite",
                           json={"token": invite.json()["token"], "password": "fixture-password-for-reviewer"})
    assert accepted.json()["user"]["role"] == "reviewer"
    denied(403)
    assert status(client)["access"]["restricted"] is False


def test_branch_inbox_removed_without_disabling_existing_bot_submission(client, factory):
    from mcad.models import TelegramMissedEvent

    reply = command(factory, 99, "/missed https://example.test/unverified-report")
    assert "Saved for review" in reply[1]
    with factory() as session:
        row = session.scalar(select(TelegramMissedEvent).where(TelegramMissedEvent.update_id == 99))
        assert row.source_url == "https://example.test/unverified-report"
    assert client.get(f"{URL}/missed-events", headers=ADMIN).status_code == 404
    assert status(client)["configured"] is True


def test_open_by_default_preserves_configured_subscriber_and_no_implicit_opt_in(client):
    initial = status(client)
    assert initial["configured"] is True and initial["testChatConfigured"] is True
    assert initial["pollingEnabled"] is False and initial["reviewConfigured"] is False
    assert initial["deliveryEnabled"] is False and initial["messageFormat"] == "link"
    assert initial["activeSubscribers"] == 1 and initial["pendingDeliveries"] == 0
    revision = initial["access"]["revision"]
    assert type(revision) is int
    assert initial["access"] == {
        "restricted": False, "allowedUserIds": [], "subscribedChatIds": [CONFIGURED],
        "eligibleSubscribers": 1, "revision": revision,
    }
    prepared = save(client, ["1", MAX_ID], restricted=False)
    assert set(prepared["allowedUserIds"]) == {"1", MAX_ID}
    assert prepared["eligibleSubscribers"] == 1
    closed = save(client, ["1", MAX_ID])
    assert closed["eligibleSubscribers"] == 0
    assert closed["subscribedChatIds"] == [CONFIGURED]
    assert status(client)["activeSubscribers"] == 1
    with TestClient(create_app(client.app.state.settings, client.app.state.engine)) as restarted:
        assert status(restarted)["access"] == closed


def test_save_validates_each_personal_id_and_list_size_without_partial_changes(client):
    before = status(client)["access"]
    valid = [str(n) for n in range(1, 501)]
    invalid = [[PERSON, PERSON], valid + ["501"], ["0"], ["-100123"], ["@example"], ["0001"],
               ["+1"], [" 1"], ["1 "], ["1\n"], ["١"], [str(2**52)], [123], [True], [None]]
    for ids in invalid:
        response = client.put(f"{URL}/access", headers=ADMIN, json={
            "restricted": True, "allowedUserIds": ids, "revision": before["revision"],
        })
        assert response.status_code == 422, ids
    assert status(client)["access"] == before
    assert set(save(client, valid)["allowedUserIds"]) == set(valid)


def test_missing_or_malformed_policy_cannot_accidentally_open_access(client):
    closed = save(client, [])
    payload = {"restricted": False, "allowedUserIds": [], "revision": closed["revision"]}
    invalid = [{key: value for key, value in payload.items() if key != omitted} for omitted in payload]
    invalid.extend([dict(payload, restricted="false"), dict(payload, revision=True),
                    dict(payload, revision=-1), dict(payload, subscribedChatIds=[PERSON])])
    for data in invalid:
        assert client.put(f"{URL}/access", headers=ADMIN, json=data).status_code == 422
    assert status(client)["access"] == closed


def test_competing_edits_require_the_losing_administrator_to_reload(client):
    revision = status(client)["access"]["revision"]

    def submit(chat_id):
        return client.put(f"{URL}/access", headers=ADMIN, json={
            "restricted": True, "allowedUserIds": [chat_id], "revision": revision,
        })

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(submit, [CONFIGURED, PERSON]))
    assert sorted(response.status_code for response in responses) == [200, 409]
    winner = next(response.json() for response in responses if response.status_code == 200)
    assert status(client)["access"] == winner
    assert submit(MAX_ID).status_code == 409
    assert status(client)["access"] == winner


@pytest.mark.parametrize("webhook", ["", "https://example.test/private-hook"])
def test_identity_check_is_explicit_read_only_and_returns_only_public_status(client, webhook):
    def telegram(url, **kwargs):
        results = {
            "getMe": {"username": "fixture_bot", "is_bot": True, "id": 7331},
            "getWebhookInfo": {"url": webhook, "pending_update_count": 7},
        }
        response = Mock(status_code=200)
        response.json.return_value = {"ok": True, "result": results[url.rsplit("/", 1)[-1]]}
        return response

    with patch("requests.post", side_effect=telegram) as post:
        access = save(client, [])
        post.assert_not_called()
        response = client.post(f"{URL}/check", headers=ADMIN)
        assert response.status_code == 200
        assert response.json() == {"username": "fixture_bot", "webhookConfigured": bool(webhook), "pendingUpdates": 7}
        assert sorted(call.args[0] for call in post.call_args_list) == [
            f"https://api.telegram.org/bot{TOKEN}/getMe", f"https://api.telegram.org/bot{TOKEN}/getWebhookInfo",
        ]
    assert status(client)["access"] == access


def test_failed_identity_check_does_not_expose_bot_token(client):
    with patch("requests.post", side_effect=requests.Timeout(f"failed request to /bot{TOKEN}/getMe")):
        response = client.post(f"{URL}/check", headers=ADMIN)
    assert response.status_code == 502
    assert TOKEN not in response.text


def test_private_id_opt_in_and_opt_out_are_independent_of_approval(client, factory):
    save(client, [])
    recipient, reply = command(factory, 1, "/id")
    assert recipient == PERSON and PERSON in reply
    assert command(factory, 2, "/id", EDITORIAL, "supergroup") is None
    command(factory, 3, "/subscribe")
    assert status(client)["access"]["subscribedChatIds"] == [CONFIGURED]
    assert save(client, [PERSON])["eligibleSubscribers"] == 0
    command(factory, 4, "/subscribe")
    assert status(client)["access"]["eligibleSubscribers"] == 1
    assert save(client, [])["eligibleSubscribers"] == 0
    assert status(client)["activeSubscribers"] == 2
    command(factory, 5, "/unsubscribe")
    assert status(client)["access"]["subscribedChatIds"] == [CONFIGURED]
    assert save(client, [PERSON])["eligibleSubscribers"] == 0


def test_both_queues_limit_existing_opt_ins_including_configured_chats(client, factory, bot):
    command(factory, 1, "/subscribe")
    with factory.begin() as session:
        seed_subscriber(session, "-10012345")
        seed_subscriber(session, "@sample_channel")
    assert status(client)["activeSubscribers"] == 4
    assert save(client, [PERSON])["eligibleSubscribers"] == 1
    queue_alerts(factory)
    with factory() as session:
        for model in (Delivery, CandidateDelivery):
            assert session.scalars(select(model.chat_id)).all() == [PERSON]
    assert deliver_one(factory, bot)
    assert deliver_candidate_one(factory, bot)
    assert [call.args[0] for call in bot.send.call_args_list] == [PERSON, PERSON]
    assert save(client, [], restricted=False)["eligibleSubscribers"] == 4


def test_approval_delivers_only_to_eligible_people_who_missed_the_draft(client, factory, bot):
    command(factory, 1, "/subscribe")
    save(client, [PERSON])
    with factory.begin() as session:
        draft = Candidate(title="Fictional port outage", **paired_sources("https://example.test/report"),
                          origin="ai", verification_status="supported")
        session.add(draft)
        create_candidate_notification(session, draft)
        draft_id = draft.id
    assert deliver_candidate_one(factory, bot)
    assert bot.send.call_args.args[0] == PERSON
    save(client, [])
    save(client, [PERSON, CONFIGURED])
    approved = client.post(f"/api/admin/candidates/{draft_id}/approve", headers=ADMIN, json={
        "title": "Verified fictional port outage", "referenceUrls": ["https://independent.example/report"],
        "independentSourcesConfirmed": True,
    })
    assert approved.status_code == 200, approved.text
    with factory() as session:
        assert session.scalar(select(CandidateDelivery.status)) == "sent"
        assert session.scalars(select(Delivery.chat_id)).all() == [CONFIGURED]
    assert deliver_one(factory, bot)
    assert [call.args[0] for call in bot.send.call_args_list] == [PERSON, CONFIGURED]


def test_delivery_rechecks_policy_even_for_late_queue_writes(client, factory, bot):
    save(client, [])
    queue_alerts(factory)
    assert status(client)["pendingDeliveries"] == 0
    # Simulate jobs written after a policy change by a worker using a stale recipient list.
    with factory.begin() as session:
        session.add(Delivery(event_id=session.scalar(select(OutboxEvent.id)), chat_id=CONFIGURED))
        session.add(CandidateDelivery(event_id=session.scalar(select(CandidateNotification.id)), chat_id=CONFIGURED))
    deliver_one(factory, bot)
    deliver_candidate_one(factory, bot)
    bot.send.assert_not_called()
    with factory() as session:
        for model in (Delivery, CandidateDelivery):
            assert session.scalar(select(model.status)) == "cancelled"


@pytest.mark.parametrize("state", ["pending", "retry", "sending"])
def test_revoking_and_readding_does_not_replay_unsent_alerts(client, factory, bot, state):
    save(client, [CONFIGURED])
    queue_alerts(factory)
    later = utcnow() + timedelta(minutes=5)
    with factory.begin() as session:
        for model in (Delivery, CandidateDelivery):
            session.execute(update(model).values(status=state, next_attempt_at=later,
                lease_until=later if state == "sending" else None))
    assert status(client)["pendingDeliveries"] == 2
    save(client, [])
    assert status(client)["pendingDeliveries"] == 0
    assert save(client, [CONFIGURED])["eligibleSubscribers"] == 1
    assert not deliver_one(factory, bot, now=later + timedelta(seconds=1))
    assert not deliver_candidate_one(factory, bot, now=later + timedelta(seconds=1))
    bot.send.assert_not_called()


def test_restrictions_preserve_editorial_review_and_explicit_test_destination(client, factory, bot):
    with factory.begin() as session:
        draft = Candidate(title="Fictional editorial report", source_url="https://example.test/review",
                          origin="ai", verification_status="supported")
        session.add(draft)
        create_candidate_notification(session, draft, review_chat_id=EDITORIAL)
    assert save(client, [])["eligibleSubscribers"] == 0
    assert deliver_candidate_one(factory, bot, review_chat_id=EDITORIAL)
    bot.send_with_review.assert_called_once()
    assert bot.send_with_review.call_args.args[0] == EDITORIAL
    bot.send.assert_not_called()
    with patch("mcad.workers.TelegramClient.send", return_value=SendResult(True)) as explicit:
        assert client.post(f"{URL}/test", headers=ADMIN).status_code == 200
        assert explicit.call_args.args[0] == CONFIGURED
    assert status(client)["access"]["subscribedChatIds"] == [CONFIGURED]


def test_delivery_history_distinguishes_empty_queues_retries_failures_and_sends(client, factory, bot):
    assert status(client)["deliveryHistory"] == {"sent": 0, "retry": 0, "failed": 0, "lastSentAt": None}
    command(factory, 1, "/subscribe")
    queue_alerts(factory)
    assert status(client)["pendingDeliveries"] == 4
    bot.send.side_effect = [SendResult(True), SendResult(False, error_code=429, retry_after=60),
                            SendResult(False, error_code=400)]
    now = utcnow() + timedelta(seconds=2)
    assert deliver_one(factory, bot, now=now)
    assert deliver_one(factory, bot, now=now)
    assert deliver_candidate_one(factory, bot, now=now)
    history = status(client)["deliveryHistory"]
    assert history["lastSentAt"] and history["sent"] == history["retry"] == history["failed"] == 1
    assert status(client)["pendingDeliveries"] == 2
    save(client, [])
    assert status(client)["pendingDeliveries"] == 0
    assert status(client)["deliveryHistory"] == {**history, "retry": 0}


def test_status_describes_rich_delivery_configuration_without_sending(client):
    from dataclasses import replace
    settings = replace(client.app.state.settings, telegram_message_format="rich")
    with TestClient(create_app(settings, client.app.state.engine)) as alternate:
        result = status(alternate)
        assert result["messageFormat"] == "rich"
        assert result["deliveryEnabled"] is False
        assert result["deliveryHistory"]["sent"] == 0
