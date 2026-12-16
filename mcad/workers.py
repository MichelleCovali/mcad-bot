"""Database-backed feed review queue, subscriptions, polling and notification outbox.

No network work runs on module import. Each worker has its own DB sessions and
holds a renewable lease, including across overlapping hosted deployments.
"""
import logging
import re
import threading
from dataclasses import dataclass
from datetime import timedelta
from uuid import uuid4
from urllib.parse import quote

import requests
from sqlalchemy import and_, delete, or_, select, update
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from .models import Candidate, Delivery, Incident, OutboxEvent, ProcessedUpdate, Subscriber, WorkerLease, WorkerState, utcnow
from .service import safe_url
from .telegram_access import subscriber_allowed
from .telegram_menu import BUTTON_COMMANDS, private_keyboard
from .telegram_missed import handle_missed
from .candidate_alerts import deliver_candidate_one
from .telegram_feedback import CallbackAnswer, record_callback, record_comment, send_notification
from .telegram_review import REVIEW_CALLBACK_PREFIX, record_rejection, record_review_callback


logger = logging.getLogger("mcad.workers")


def insert_ignore(session, model, values, key_fields):
    insert = postgres_insert if session.bind.dialect.name == "postgresql" else sqlite_insert
    return session.execute(insert(model).values(**values).on_conflict_do_nothing(index_elements=key_fields))


def claim_lease(factory, name, owner, seconds=90, now=None):
    now = now or utcnow()
    with factory.begin() as session:
        insert_ignore(session, WorkerLease, {"name": name, "owner": owner, "expires_at": now}, ["name"])
        result = session.execute(update(WorkerLease).where(WorkerLease.name == name, or_(WorkerLease.owner == owner, WorkerLease.expires_at <= now)).values(owner=owner, expires_at=now + timedelta(seconds=seconds)))
        return result.rowcount == 1


def release_lease(factory, name, owner):
    with factory.begin() as session:
        session.execute(delete(WorkerLease).where(WorkerLease.name == name, WorkerLease.owner == owner))


def seed_subscriber(session, chat_id):
    chat_id = str(chat_id).strip()
    if not re.fullmatch(r"-?\d{1,20}|@[A-Za-z0-9_]{5,32}", chat_id):
        raise ValueError("TELEGRAM_CHAT_ID must be a Telegram chat identifier")
    # Preserve an explicit unsubscribe across deploys; do not reactivate on startup.
    insert_ignore(session, Subscriber, {"chat_id": chat_id, "active": True, "source": "configured", "subscribed_at": utcnow(), "updated_at": utcnow()}, ["chat_id"])


def set_subscription(session, chat_id, active):
    chat_id = str(chat_id)
    subscriber = session.get(Subscriber, chat_id)
    if subscriber is None:
        subscriber = Subscriber(chat_id=chat_id, active=active)
        session.add(subscriber)
    elif active and not subscriber.active:
        subscriber.active, subscriber.subscribed_at = True, utcnow()
    else:
        subscriber.active = active
    return subscriber


def clean_text(value):
    return "".join(char for char in str(value or "") if char in "\n\t" or ord(char) >= 32)


def notification_text(payload, base_url=""):
    lines = ["New verified MCAD incident", "", clean_text(payload.get("title"))[:1200]]
    context = [str(payload["year"]) if payload.get("year") else "", clean_text(payload.get("incidentCountry"))[:300]]
    if any(context):
        lines.extend(["", " · ".join(x for x in context if x)])
    if base_url:
        url = safe_url(base_url)
        lines.extend(["", f"{url.rstrip('/')}/?incident={quote(str(payload['id']), safe='')}"])
    elif payload.get("sourceUrl"):
        lines.extend(["", safe_url(payload["sourceUrl"]) or ""])
    return "\n".join(lines)[:4096]


@dataclass
class SendResult:
    ok: bool
    error_code: int | None = None
    retry_after: int | None = None
    message_id: str | None = None


class TelegramClient:
    def __init__(self, token, *, feedback_enabled=True):
        self.token = token
        self.feedback_enabled = feedback_enabled

    def send(self, chat_id, text):
        return self._send(chat_id, text)

    def send_with_feedback(self, chat_id, text, markup):
        if self.feedback_enabled:
            return self._send(chat_id, text, reply_markup=markup)
        return self.send(chat_id, text)

    def send_menu(self, chat_id, text, markup):
        return self._send(chat_id, text, reply_markup=markup)

    def send_with_review(self, chat_id, text, markup):
        return self._send(chat_id, text, reply_markup=markup)

    def _send(self, chat_id, text, **options):
        try:
            response = requests.post(
                f"https://api.telegram.org/bot{self.token}/sendMessage",
                json={"chat_id": chat_id, "text": clean_text(text)[:4096],
                      "link_preview_options": {"is_disabled": True}, **options},
                timeout=20,
            )
            data = response.json()
            if not isinstance(data, dict):
                return SendResult(False)
            if data.get("ok"):
                return SendResult(True, message_id=str(data.get("result", {}).get("message_id", "")))
            retry_after = data.get("parameters", {}).get("retry_after")
            return SendResult(False, error_code=data.get("error_code", response.status_code), retry_after=retry_after if isinstance(retry_after, int) else None)
        except (requests.RequestException, ValueError):
            # Never log the request URL: it contains the bot token.
            return SendResult(False)

    def answer_callback(self, query_id, text):
        try:
            requests.post(f"https://api.telegram.org/bot{self.token}/answerCallbackQuery",
                json={"callback_query_id": query_id, "text": text[:200], "show_alert": True}, timeout=10)
        except requests.RequestException:
            pass

    def edit_review_markup(self, chat_id, message_id, markup):
        """Change only the controls on the delivered review message, not its content."""
        try:
            requests.post(f"https://api.telegram.org/bot{self.token}/editMessageReplyMarkup",
                json={"chat_id": chat_id, "message_id": int(message_id),
                      "reply_markup": markup}, timeout=10)
        except (requests.RequestException, ValueError):
            pass

    def check_connection(self):
        """Read bot identity and polling compatibility without consuming updates."""
        def read(method):
            try:
                response = requests.post(f"https://api.telegram.org/bot{self.token}/{method}",
                                         json={}, timeout=(3, 5), allow_redirects=False)
                data = response.json()
                if (response.status_code == 200 and isinstance(data, dict) and data.get("ok") is True
                        and isinstance(data.get("result"), dict)):
                    return data["result"]
            except (requests.RequestException, ValueError):
                pass  # The request URL contains the bot token.
            return {}

        bot = read("getMe")
        username = bot.get("username")
        if bot.get("is_bot") is not True or not isinstance(username, str) or not re.fullmatch(r"[a-zA-Z0-9_]{1,64}", username):
            return None
        webhook = read("getWebhookInfo")
        pending = webhook.get("pending_update_count")
        if not isinstance(webhook.get("url"), str) or type(pending) is not int or pending < 0:
            return None
        return {"username": username, "webhookConfigured": bool(webhook["url"]), "pendingUpdates": pending}

    def get_updates(self, offset):
        try:
            response = requests.get(f"https://api.telegram.org/bot{self.token}/getUpdates", params={"offset": offset, "timeout": 25, "allowed_updates": '["message","callback_query"]'}, timeout=35)
            data = response.json()
            return data if isinstance(data, dict) else {"ok": False}
        except (requests.RequestException, ValueError):
            return {"ok": False}


def claim_delivery(factory, owner, now=None):
    now = now or utcnow()
    eligible = and_(Delivery.status.in_(["pending", "retry", "sending"]), Delivery.next_attempt_at <= now, or_(Delivery.lease_until.is_(None), Delivery.lease_until <= now))
    with factory.begin() as session:
        query = select(Delivery.id).where(eligible).order_by(Delivery.next_attempt_at, Delivery.id).limit(1)
        if session.bind.dialect.name == "postgresql":
            query = query.with_for_update(skip_locked=True)
        delivery_id = session.scalar(query)
        if delivery_id is None:
            return None
        result = session.execute(update(Delivery).where(Delivery.id == delivery_id, eligible).values(status="sending", lease_owner=owner, lease_until=now + timedelta(seconds=90), attempts=Delivery.attempts + 1))
        return delivery_id if result.rowcount == 1 else None


def deliver_one(factory, client, base_url="", owner=None, now=None, message_format="link"):
    if message_format not in {"link", "rich"}:
        raise ValueError("TELEGRAM_MESSAGE_FORMAT must be link or rich.")
    owner, now = owner or str(uuid4()), now or utcnow()
    delivery_id = claim_delivery(factory, owner, now)
    if not delivery_id:
        return False
    with factory() as session:
        delivery = session.get(Delivery, delivery_id)
        if delivery.lease_owner != owner or delivery.status != "sending":
            return True
        subscriber = session.get(Subscriber, delivery.chat_id)
        event = session.get(OutboxEvent, delivery.event_id)
        active = bool(subscriber and subscriber.active and subscriber.subscribed_at <= event.created_at
                      and subscriber_allowed(session, delivery.chat_id))
        chat_id, payload = delivery.chat_id, event.payload
    result = None
    if active:
        # The original bot sends only the article URL. Keep that observable
        # format while the database and review workflow are upgraded.
        if message_format == "rich":
            text = notification_text(payload, base_url)
        elif payload.get("sourceUrl"):
            text = safe_url(payload["sourceUrl"])
        elif base_url:
            text = f"{safe_url(base_url).rstrip('/')}/?incident={quote(str(payload['id']), safe='')}"
        else:
            text = notification_text(payload)
        result = send_notification(client, chat_id, text, "p", delivery_id)
    with factory.begin() as session:
        delivery = session.scalar(select(Delivery).where(Delivery.id == delivery_id, Delivery.lease_owner == owner).with_for_update())
        if delivery is None:
            return True
        delivery.lease_until, delivery.lease_owner = None, None
        if not active:
            delivery.status = "cancelled"
        elif result.ok:
            delivery.status, delivery.sent_at = "sent", now
            delivery.telegram_message_id, delivery.last_error = result.message_id, None
        elif result.error_code in {400, 403}:
            delivery.status, delivery.last_error = "failed", f"telegram_{result.error_code}"
            if result.error_code == 403:
                session.get(Subscriber, chat_id).active = False
        else:
            delivery.status = "retry"
            delay = max(1, min(result.retry_after, 86400)) if result.error_code == 429 and result.retry_after else min(3600, 2 ** min(delivery.attempts, 10) * 5)
            delivery.next_attempt_at = now + timedelta(seconds=delay)
            delivery.last_error = f"telegram_{result.error_code}" if isinstance(result.error_code, int) else "network_or_invalid_response"
    return True


HELP = "MCAD incident alerts\n\n/menu — open the keyboard\n/missed — send a link to a missed event\n/id — show your Telegram user ID\n/subscribe — receive MCAD alerts\n/unsubscribe — stop alerts\n/latest — latest verified database incident\n/map — open the incident map\n/help — show commands\n\nHistorical imports do not send alerts."


def process_update(factory, update_data, base_url="", *, settings=None):
    """Persist command effects and offset before replying; replayed updates are silent."""
    update_id = update_data.get("update_id")
    if not isinstance(update_id, int) or isinstance(update_id, bool):
        return None
    with factory.begin() as session:
        # Overlapping pollers must not replay a decision or regress the offset.
        insert = postgres_insert if session.bind.dialect.name == "postgresql" else sqlite_insert
        claimed = session.scalar(insert(ProcessedUpdate).values(update_id=update_id)
            .on_conflict_do_nothing(index_elements=["update_id"]).returning(ProcessedUpdate.update_id))
        if claimed is None:
            return None
        insert_ignore(session, WorkerState, {"name": "telegram_offset", "value": {"offset": 0}}, ["name"])
        state = session.get(WorkerState, "telegram_offset", with_for_update=True)
        state.value = {"offset": max(update_id + 1, state.value.get("offset", 0))}
        callback = update_data.get("callback_query")
        if isinstance(callback, dict):
            data = callback.get("data")
            if isinstance(data, str) and data.startswith(REVIEW_CALLBACK_PREFIX):
                return record_review_callback(session, callback, settings)
            return record_callback(session, callback)
        message = update_data.get("message") or {}
        chat = message.get("chat") or {}
        text = message.get("text") or ""
        command = text.split()[0].lower().split("@")[0] if isinstance(text, str) and text.strip() else ""
        if chat.get("type") == "private" and isinstance(text, str):
            command = BUTTON_COMMANDS.get(text.strip(), command)
            missed = handle_missed(session, message, command, update_id)
            if missed:
                return str(chat["id"]), missed
        if command == "/feedback":
            return record_comment(session, message)
        if command == "/reject":
            return record_rejection(session, message, settings)
        if chat.get("type") != "private" or not isinstance(chat.get("id"), int):
            return None
        chat_id = str(chat["id"])
        if command in {"/subscribe", "/id"}:
            sender = message.get("from") or {}
            if chat["id"] <= 0 or (sender and sender.get("id") != chat["id"]):
                return None
            if command == "/id":
                return chat_id, f"Your Telegram user ID is {chat_id}."
            if not subscriber_allowed(session, chat_id):
                return chat_id, ("Subscriptions are restricted. Ask an MCAD administrator to allow "
                                 f"your Telegram user ID {chat_id}, then send /subscribe.")
            set_subscription(session, chat_id, True)
            reply = "Subscribed. You will receive MCAD incident alerts. Historical records are not sent."
        elif command == "/unsubscribe":
            set_subscription(session, chat_id, False)
            reply = "Unsubscribed. MCAD incident alerts are stopped."
        elif command == "/latest":
            incident = session.scalar(select(Incident).where(Incident.status == "published").order_by(Incident.created_at.desc(), Incident.id).limit(1))
            reply = notification_text({"id": incident.id, "title": incident.title, "year": incident.year, "incidentCountry": incident.incident_country, "sourceUrl": incident.source_url}, base_url).replace("New verified MCAD incident", "Latest verified database record", 1) if incident else "No verified incidents are available yet."
        elif command == "/map":
            reply = safe_url(base_url) if base_url else "The public map URL is not configured yet."
        elif command == "/menu":
            reply = "MCAD · Maritime cyber incidents\nChoose an action below or send a missing report for review."
        elif command in {"/start", "/help"}:
            reply = HELP
        else:
            return None
        return chat_id, reply


def feed_poll_once(factory, articles=None):
    from filters import matching_keywords
    if articles is None:
        from news import read_articles
        articles = read_articles()
    with factory.begin() as session:
        state = session.get(WorkerState, "feed_baseline")
        baseline = state is None
        added = 0
        for article in articles:
            keywords = matching_keywords(article)
            if not keywords:
                continue
            try:
                source_url = safe_url(article.get("link"))
            except ValueError:
                continue
            if not source_url or session.scalar(select(Candidate.id).where(Candidate.source_url == source_url)):
                continue
            session.add(Candidate(source_url=source_url, title=clean_text(article.get("title"))[:4000] or "Untitled source report", summary=clean_text(article.get("summary"))[:100000], matched_keywords=keywords, baseline=baseline))
            session.flush()
            added += 1
        if state is None:
            session.add(WorkerState(name="feed_baseline", value={"completedAt": utcnow().isoformat()}))
        return added


class WorkerController:
    def __init__(self, factory, settings):
        self.factory, self.settings = factory, settings
        self.owner = str(uuid4())
        self.stopped = threading.Event()
        self.threads = []
        self.client = TelegramClient(settings.telegram_bot_token, feedback_enabled=False) if settings.telegram_bot_token else None

    def start(self):
        jobs = []
        if self.client:
            jobs.append(("telegram_delivery", self._delivery_loop))
            if self.settings.enable_telegram_polling:
                jobs.append(("telegram_polling", self._poll_loop))
        if self.settings.enable_feed_polling:
            jobs.append(("feed_polling", self._feed_loop))
        if self.settings.enable_ai_search:
            jobs.append(("ai_monitor", self._ai_loop))
        if self.settings.enable_ai_feedback and self.settings.openai_api_key:
            jobs.append(("prompt_feedback", self._prompt_feedback_loop))
        for name, target in jobs:
            thread = threading.Thread(name=f"mcad-{name}", target=self._guard, args=(name, target), daemon=True)
            thread.start()
            self.threads.append(thread)

    def stop(self):
        self.stopped.set()
        for thread in self.threads:
            thread.join(timeout=1)

    def _guard(self, name, target):
        while not self.stopped.is_set():
            try:
                target()
            except Exception:
                # Deliberately omit exception repr/traceback containing remote URLs.
                logger.error("MCAD %s worker temporarily unavailable; restarting.", name)
                self.stopped.wait(10)
            finally:
                try:
                    release_lease(self.factory, name, self.owner)
                except Exception:
                    pass

    def _delivery_loop(self):
        while not self.stopped.is_set():
            try:
                if claim_lease(self.factory, "telegram_delivery", self.owner):
                    sent = deliver_one(self.factory, self.client, self.settings.public_base_url, self.owner,
                                       message_format=self.settings.telegram_message_format)
                    if not sent:
                        review_chat = self.settings.telegram_review_destination
                        deliver_candidate_one(self.factory, self.client, self.settings.public_base_url, self.owner,
                                              message_format=self.settings.telegram_message_format, review_chat_id=review_chat,
                                              classification_enabled=self.settings.enable_telegram_classification_actions)
            except Exception:
                logger.warning("MCAD delivery temporarily unavailable; retrying.")
            self.stopped.wait(1.05)

    def _poll_loop(self):
        while not self.stopped.is_set():
            if not claim_lease(self.factory, "telegram_polling", self.owner):
                self.stopped.wait(5)
                continue
            with self.factory() as session:
                state = session.get(WorkerState, "telegram_offset")
                offset = state.value.get("offset", 0) if state else 0
            data = self.client.get_updates(offset)
            if not data.get("ok"):
                logger.warning("MCAD Telegram polling unavailable; check token and ensure old listeners are stopped.")
                self.stopped.wait(30)
                continue
            for item in data.get("result", []):
                if self.stopped.is_set() or not claim_lease(self.factory, "telegram_polling", self.owner):
                    break
                reply = process_update(self.factory, item, self.settings.public_base_url, settings=self.settings)
                if isinstance(reply, CallbackAnswer):
                    self.client.answer_callback(reply.query_id, reply.text)
                    if reply.markup is not None and reply.chat_id and reply.message_id:
                        self.client.edit_review_markup(reply.chat_id, reply.message_id, reply.markup)
                elif reply:
                    if ((item.get("message") or {}).get("chat") or {}).get("type") == "private":
                        with self.factory() as session:
                            keyboard = private_keyboard(session, reply[0])
                        self.client.send_menu(*reply, keyboard)
                    else:
                        self.client.send(*reply)
                    self.stopped.wait(1.05)

    def _feed_loop(self):
        while not self.stopped.is_set():
            try:
                if claim_lease(self.factory, "feed_polling", self.owner, seconds=120):
                    with self.factory() as session:
                        state = session.get(WorkerState, "feed_last_poll")
                        due = not state or utcnow().timestamp() - state.value.get("timestamp", 0) >= 900
                    if due:
                        feed_poll_once(self.factory)
                        with self.factory.begin() as session:
                            state = session.get(WorkerState, "feed_last_poll")
                            if state:
                                state.value = {"timestamp": utcnow().timestamp()}
                            else:
                                session.add(WorkerState(name="feed_last_poll", value={"timestamp": utcnow().timestamp()}))
            except Exception:
                logger.warning("MCAD feed review queue temporarily unavailable; retrying.")
            self.stopped.wait(60)

    def _ai_loop(self):
        from .ai_monitor import AIUnavailable, monitor_due, run_monitor_once

        while not self.stopped.is_set():
            try:
                # Both the server gate and saved administrator setting are checked
                # again when claiming a run. A configured API key alone does nothing.
                if monitor_due(self.factory, self.settings):
                    run_monitor_once(self.factory, self.settings, trigger="scheduled")
            except AIUnavailable:
                pass
            except Exception:
                logger.warning("MCAD AI monitor temporarily unavailable; check administrator run history.")
            self.stopped.wait(60)

    def _prompt_feedback_loop(self):
        from fastapi import HTTPException
        from .prompt_learning import propose_editorial_draft_once

        while not self.stopped.is_set():
            try:
                propose_editorial_draft_once(self.factory, self.settings)
            except HTTPException as error:
                if error.status_code not in {409, 429}:
                    logger.warning("MCAD prompt feedback temporarily unavailable; retrying later.")
            except Exception:
                logger.warning("MCAD prompt feedback temporarily unavailable; retrying later.")
            self.stopped.wait(60)
