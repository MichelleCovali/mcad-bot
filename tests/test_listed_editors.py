"""One private message per editor, one public record, no implicit privileges."""
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import select

from mcad.api import create_app
from mcad.candidate_alerts import create_candidate_notification, deliver_candidate_one
from mcad.config import Settings
from mcad.models import Candidate, CandidateDelivery, Delivery, Incident, Subscriber, TelegramMissedEvent
from mcad.telegram_access import AccessPolicy, LISTED_REVIEWERS, access_status, save_access
from mcad.telegram_menu import LABELS, private_keyboard
from mcad.workers import TelegramClient, deliver_one, process_update
from test_first_corroboration_alert import checked_report, persist, seed, source
from test_telegram_review import FakeBot, SUBSCRIBER, callback, factory, prepare

SETTINGS = Settings(telegram_bot_token="synthetic", telegram_review_listed_users=True)
EDITORS = ("111", "222")


def configure(factory, users=EDITORS):
    with factory.begin() as session:
        for index in ("111", "222", "333"):
            if not session.get(Subscriber, index):
                session.add(Subscriber(chat_id=index, active=index != "333"))
        current = access_status(session)
        save_access(session, AccessPolicy(restricted=False, allowedUserIds=list(users),
                                          revision=current["revision"]))


def cards(factory, bot):
    while deliver_candidate_one(factory, bot, review_chat_id=SETTINGS.telegram_review_destination):
        pass
    return {chat: {b["text"]: b["callback_data"] for row in markup["inline_keyboard"]
                   for b in row if "callback_data" in b} for chat, text, markup in bot.reviews}


def click(factory, number, chat, data):
    item = callback(number, data, chat=int(chat), actor=int(chat))
    item["callback_query"]["message"]["chat"]["type"] = "private"
    return process_update(factory, item, settings=SETTINGS).text


def private(factory, number, text, sender=111):
    return process_update(factory, {"update_id": number, "message": {"message_id": number,
        "chat": {"type": "private", "id": sender}, "from": {"id": sender}, "text": text}}, settings=SETTINGS)


def test_listed_cards_publish_once_and_unlisted_subscriber_gets_publication(factory):
    configure(factory, (*EDITORS, "333"))
    draft_id = prepare(factory, review_chat_id=SETTINGS.telegram_review_destination)
    bot = FakeBot()
    messages = cards(factory, bot)
    assert set(messages) == set(EDITORS) and not bot.publications
    assert "cannot" in click(factory, 1, SUBSCRIBER, messages["111"]["Accept"])
    assert "cannot" in click(factory, 2, "222", messages["111"]["Accept"])
    with factory() as session:
        assert not session.scalar(select(Incident))
    assert "published" in click(factory, 3, "222", messages["222"]["Accept"])
    assert "already" in click(factory, 4, "111", messages["111"]["Accept"])
    with factory() as session:
        one = session.scalars(select(Incident)).one()
        assert one.status == "published" and session.get(Candidate, draft_id).incident_id == one.id
        assert session.scalars(select(Delivery.chat_id)).all() == [SUBSCRIBER]
        public_path = "/api/incidents/" + one.id
    engine = factory.kw["bind"]
    with TestClient(create_app(Settings(enable_workers=False), engine)) as client:
        assert client.get(public_path).status_code == 200
        assert client.get("/api/incidents").json()["meta"]["total"] == 1
    assert deliver_one(factory, bot)
    assert not deliver_one(factory, bot)
    assert [chat for chat, _ in bot.publications] == [SUBSCRIBER]


def test_revoking_editor_preserves_subscription_and_blocks_even_old_card(factory):
    configure(factory)
    prepare(factory, review_chat_id=LISTED_REVIEWERS)
    bot = FakeBot()
    assert deliver_candidate_one(factory, bot, review_chat_id=LISTED_REVIEWERS)
    chat, _, markup = bot.reviews[0]
    configure(factory, ())
    assert not deliver_candidate_one(factory, bot, review_chat_id=LISTED_REVIEWERS)
    assert "cannot" in click(factory, 1, chat, markup["inline_keyboard"][0][0]["callback_data"])
    with factory() as session:
        assert set(access_status(session)["subscribedChatIds"]) == {*EDITORS, SUBSCRIBER}
        assert not session.scalar(select(Incident))
        assert set(session.scalars(select(CandidateDelivery.status))) == {"sent", "cancelled"}


def test_empty_editor_list_does_not_send_private_drafts_to_open_subscribers(factory):
    configure(factory, ())
    prepare(factory, review_chat_id=LISTED_REVIEWERS)
    assert not deliver_candidate_one(factory, FakeBot(), review_chat_id=LISTED_REVIEWERS)


def test_blocked_card_is_replaced_once_on_first_corroboration(factory):
    configure(factory, ("111",))
    draft = seed(factory, sources=[source()])
    with factory.begin() as session:
        create_candidate_notification(session, session.get(Candidate, draft), review_chat_id=LISTED_REVIEWERS)
    old = cards(factory, FakeBot())["111"]
    assert "🔒 Accept" in old
    assert "independent" in click(factory, 1, "111", old["🔒 Accept"])
    persist(factory, checked_report(), followup=draft, review_chat_id=LISTED_REVIEWERS)
    assert "cannot" in click(factory, 2, "111", old["🔒 Accept"])
    new = cards(factory, FakeBot())["111"]
    assert "Accept" in new and "🔒 Accept" not in new
    assert not deliver_candidate_one(factory, FakeBot(), review_chat_id=LISTED_REVIEWERS)
    assert "published" in click(factory, 3, "111", new["Accept"])


def test_missed_keyboard_creates_only_a_link(factory):
    assert "MCAD" in private(factory, 1, "/menu")[1]
    with factory() as session:
        main = private_keyboard(session, "111")
    assert main["resize_keyboard"] and main["is_persistent"]
    assert LABELS["/missed"] in {button["text"] for row in main["keyboard"] for button in row}
    with patch("mcad.workers.requests.post") as post:
        TelegramClient("fixture").send_menu("111", "Choose", main)
        assert post.call_args.kwargs["json"]["reply_markup"] == main
    assert private(factory, 2, LABELS["/missed"])
    with factory() as session:
        assert private_keyboard(session, 111)["keyboard"] == [[{"text": LABELS["/cancel"]}]]
    assert "cancelled" in private(factory, 3, LABELS["/cancel"])[1]
    url = "https://marine-news.example.org/event"
    assert private(factory, 4, url) is None
    private(factory, 5, "/missed")
    assert "Saved" in private(factory, 6, url)[1]
    assert private(factory, 6, url) is None
    assert private(factory, 7, LABELS["/id"]) == ("111", "Your Telegram user ID is 111.")
    with factory() as session:
        assert session.scalars(select(TelegramMissedEvent.source_url)).all() == [url]
        assert session.scalar(select(Incident)) is None and session.scalar(select(Candidate)) is None
        assert session.scalar(select(Delivery)) is None and session.scalar(select(Subscriber)) is None


def test_older_admin_client_cannot_accidentally_grant_publication_rights(factory):
    settings = Settings(enable_workers=False, telegram_review_listed_users=True, admin_api_token="synthetic")
    headers = {"Authorization": "Bearer synthetic"}
    path = "/api/admin/telegram/access"
    with TestClient(create_app(settings, factory.kw["bind"])) as client:
        status = client.get("/api/admin/telegram", headers=headers).json()
        assert status["reviewListedUsers"]
        payload = {"restricted": False, "allowedUserIds": ["111"], "revision": status["access"]["revision"]}
        assert client.put(path, headers=headers, json=payload).status_code == 422
        result = client.put(path + "?confirmEditors=true", headers=headers, json=payload)
        assert result.status_code == 200 and result.json()["allowedUserIds"] == ["111"]
        assert result.json()["subscribedChatIds"] == []


def test_worker_returns_a_private_keyboard_in_the_actual_poll_path(factory):
    from unittest.mock import Mock
    from mcad.workers import WorkerController

    worker = WorkerController(factory, SETTINGS)
    worker.client = Mock()
    worker.client.get_updates.return_value = {"ok": True, "result": [{"update_id": 9,
        "message": {"chat": {"type": "private", "id": 111}, "from": {"id": 111}, "text": "/menu"}}]}
    worker.client.send_menu.side_effect = lambda *args: worker.stop()
    worker._poll_loop()
    chat, text, menu = worker.client.send_menu.call_args.args
    assert chat == "111" and "MCAD" in text
    assert menu["keyboard"][1][0]["text"] == LABELS["/missed"]
    worker.client.send.assert_not_called()
