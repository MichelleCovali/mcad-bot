"""Collect untrusted links for later review. Never resolve or fetch a submission."""
from datetime import datetime, timedelta
from hashlib import sha256
import json
import re
import unicodedata
from urllib.parse import unquote, urlsplit

from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from .models import TelegramMissedEvent, WorkerState, utcnow
from .service import safe_url, source_reference_key
from .telegram_access import MAX_USER_ID, subscriber_allowed


WAIT = timedelta(minutes=15)
PREFIX = "telegram_missed:"
PROMPT = "Send one public article link (https:// or http://) within 15 minutes. Use /cancel to stop."
PRIVATE_SUFFIXES = {"localhost", "local", "internal", "lan", "home", "arpa", "localdomain", "onion"}


def _article(value):
    """Validate URL syntax and a public-looking DNS name without making a DNS query."""
    if (not value or len(value) > 4096 or "\\" in value or any(char.isspace() for char in value)
            or re.search(r"%(?![0-9A-Fa-f]{2})", value)):
        return None
    try:
        if any(unicodedata.category(char).startswith("C") for char in unquote(value, errors="strict")):
            return None
        url = safe_url(value)
        parts = urlsplit(url)
        if "@" in parts.netloc or "[" in parts.netloc or parts.netloc.endswith(":") or parts.port == 0:
            return None
        host = parts.hostname.encode("idna").decode("ascii").lower().removesuffix(".")
    except (UnicodeError, ValueError):
        return None
    # An alphabetic or internationalized suffix excludes IP literals, integer
    # addresses and alternative dotted hexadecimal/octal forms.
    labels = host.split(".")
    if (len(host) > 253 or len(labels) < 2 or labels[-1] in PRIVATE_SUFFIXES
            or not re.fullmatch(r"[a-z]{2,63}|xn--[a-z0-9-]+", labels[-1])
            or any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in labels)):
        return None
    return url


def _pending(session, sender_id):
    row = session.get(WorkerState, PREFIX + sender_id)
    if row in session.deleted:
        return None
    if row and datetime.fromisoformat(row.value["expiresAt"]) <= utcnow():
        session.delete(row)
        session.flush()
        return None
    return row


def awaiting_link(session, chat_id):
    """The keyboard should only show cancellation while a request is live."""
    return bool(_pending(session, str(chat_id)) and subscriber_allowed(session, str(chat_id)))


def handle_missed(session, message, command, update_id):
    """Run inside the worker's processed-update transaction. Return a private reply."""
    if not isinstance(message, dict) or type(update_id) is not int or not 0 <= update_id < 2**63:
        return None
    chat, sender = message.get("chat"), message.get("from")
    if not isinstance(chat, dict) or not isinstance(sender, dict) or chat.get("type") != "private":
        return None
    person = sender.get("id")
    if (type(person) is not int or not 0 < person <= MAX_USER_ID or sender.get("is_bot", False) is not False
            or type(chat.get("id")) is not int or person != chat["id"]):
        return None
    sender_id = str(person)
    pending = _pending(session, sender_id)
    if command.startswith("/") and command != "/missed":
        if pending:
            session.delete(pending)
        return "Submission cancelled." if command == "/cancel" else None
    if not pending and command != "/missed":
        return None
    if not subscriber_allowed(session, sender_id):
        if pending:
            session.delete(pending)
        return "Submissions are restricted. Ask an MCAD administrator for access."
    text = message.get("text")
    if not isinstance(text, str):
        return None
    value = text.strip(" ")
    if command == "/missed":
        # A reply-keyboard label also maps to /missed, without an inline URL.
        match = re.match(r"/missed(?:@\w+)?(?=\s|$)", value, re.I)
        value = value[match.end():].strip(" ") if match else ""
    url = _article(value)
    if not url:
        if pending and command == "/missed":
            pending.value = {"expiresAt": (utcnow() + WAIT).isoformat()}
        elif not pending:
            session.add(WorkerState(name=PREFIX + sender_id, value={"expiresAt": (utcnow() + WAIT).isoformat()}))
        return ("Invalid link. " if value else "") + PROMPT

    message_id = message.get("message_id")
    key = json.dumps(source_reference_key(url), ensure_ascii=False).encode()
    insert = postgres_insert if session.bind.dialect.name == "postgresql" else sqlite_insert
    recorded = session.scalar(insert(TelegramMissedEvent).values(
        update_id=update_id, sender_id=sender_id, source_url=url, url_hash=sha256(key).hexdigest(),
        message_id=message_id if type(message_id) is int and 0 < message_id < 2**63 else None,
    ).on_conflict_do_nothing().returning(TelegramMissedEvent.update_id))
    if recorded is None and session.get(TelegramMissedEvent, update_id):
        return None
    if pending:
        session.delete(pending)
    if recorded is None:
        return "You already submitted this link for review."
    return "Saved for review. This link has not been verified or published."
