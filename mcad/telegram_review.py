"""Moderate only the exact draft shown to an authorized Telegram reviewer."""
import re
import secrets
from datetime import datetime, timedelta
from urllib.parse import quote, urlsplit

from fastapi import HTTPException
from sqlalchemy import select

from .models import Candidate, CandidateDelivery, CandidateNotification, WorkerState, utcnow
from .research_followups import _snapshot
from .service import safe_url
from .telegram_access import LISTED_REVIEWERS, listed_reviewer
from .telegram_feedback import CallbackAnswer


REVIEW_CALLBACK_PREFIX = "mcad:review:"
REVIEW_CALLBACK = re.compile(
    r"mcad:review:([0-9a-f-]{36}):(accept|update|locked|reject|classify|cv|cm|[vm][a-z]|save:[A-Za-z0-9_-]{8}|cancel)\Z"
)
MAX_SOURCE_LINK_UNITS = 800

# Deliberately small, client-reviewable choices. More specific classifications
# require the web editor; Telegram must never accept arbitrary callback text.
CLASSIFICATION_FIELDS = {"v": "victimType", "m": "method"}
CLASSIFICATION_CHOICES = {
    "v": {"v": "Vessel", "p": "Port", "o": "Offshore infrastructure",
          "u": "Undersea infrastructure", "i": "Other maritime infrastructure"},
    "m": {"a": "AIS spoofing", "g": "GPS spoofing", "j": "GPS jamming",
          "r": "Ransomware", "o": "Other / undetermined"},
}
CLASSIFICATION_REVIEW_MINUTES = 15


def _display(value, max_units):
    clean = "".join(character for character in str(value or "") if character in "\n\t" or ord(character) >= 32)
    encoded = clean.encode("utf-16-le", errors="ignore")
    if len(encoded) <= max_units * 2:
        return clean
    return encoded[:(max_units - 1) * 2].decode("utf-16-le", errors="ignore").rstrip() + "…"


def _source_lines(values):
    seen = set()
    for value in values:
        try:
            url = safe_url(value)
        except ValueError:
            continue
        if not url or url in seen:
            continue
        seen.add(url)
        if _fits_source_link(url):
            yield url
        else:
            yield f"{_display(urlsplit(url).hostname, 200)} · full link in MCAD"
        if len(seen) >= 2:
            break


def _fits_source_link(url):
    try:
        return len(url.encode("utf-16-le")) // 2 <= MAX_SOURCE_LINK_UNITS and not any(char.isspace() for char in url)
    except UnicodeEncodeError:
        return False


def _visible_corroboration(candidate):
    from .editorial import telegram_corroborating_urls

    if _needs_relationship_review(candidate) or candidate.baseline:
        return ()
    return telegram_corroborating_urls(candidate, url_filter=_fits_source_link)


def _needs_relationship_review(candidate):
    evidence = candidate.evidence or {}
    target = evidence.get("suggestedIncidentId")
    return (candidate.relationship_type == "possible_duplicate"
            or bool(target) != bool(evidence.get("materialUpdate"))
            or (candidate.relationship_type == "possible_update" and not target)
            or (candidate.related_incident_id is not None and candidate.related_incident_id != target))


def _locked_reason(candidate):
    if _needs_relationship_review(candidate):
        return "Review the match with the existing incident in MCAD before publishing."
    if candidate.verification_status == "contradicted":
        return "Resolve conflicting reports in MCAD and confirm two independent sources before publishing."
    return "Confirm the sources in the web review queue. Publication requires two checked, independent sources."


def remember_review(event, delivery_id, candidate):
    """Keep a digest per delivered card. Other editors may still see an older version."""
    snapshots = event.payload.get("reviewSnapshots", {})
    event.payload = {**event.payload, "reviewSnapshots": {**snapshots, delivery_id: _snapshot(candidate)}}


def _stale_review(event, delivery_id, candidate):
    snapshots = event.payload.get("reviewSnapshots")
    if snapshots is None:
        # Older single-chat cards predate snapshots. Listed cards never do.
        return event.payload.get("reviewChatId") == LISTED_REVIEWERS
    return snapshots.get(delivery_id) != _snapshot(candidate)


def _classification_available(candidate):
    evidence = candidate.evidence or {}
    return (candidate.status == "pending" and candidate.origin == "ai"
            and candidate.verification_status == "supported" and not candidate.baseline
            and not _needs_relationship_review(candidate)
            and not evidence.get("suggestedIncidentId") and not evidence.get("materialUpdate"))


def _keyboard(delivery_id, rows):
    return {"inline_keyboard": [[{"text": label,
                                  "callback_data": f"{REVIEW_CALLBACK_PREFIX}{delivery_id}:{action}"}]
                                 for label, action in rows]}


def _menu_reply(query_id, chat_id, message_id, text, markup):
    return CallbackAnswer(query_id, text, chat_id, message_id, markup)


def _classification_state_key(reviewer_id):
    return f"tg_classify:{reviewer_id}"


def review_notification(candidate, delivery_id, base_url="", incident_title=None,
                        *, classification_enabled=False):
    evidence = candidate.evidence or {}
    fields = candidate.proposed_fields or {}
    update = evidence.get("materialUpdate") or {}
    target = evidence.get("suggestedIncidentId")
    title = _display(candidate.title, 270)
    description = _display(update.get("summary") or fields.get("summary") or candidate.summary, 1050)
    lines = ["MCAD  ·  Incident update" if target else "MCAD  ·  Incident review", "", title]
    if target:
        lines.append(f"Existing incident: {_display(incident_title or evidence.get('suggestedIncidentTitle') or target, 170)}")
    if description:
        lines.extend(["", description])
    sources = update.get("supportingUrls") if update else fields.get("referenceUrls")
    pair = _visible_corroboration(candidate)
    urls = pair or tuple(_source_lines(sources or [candidate.source_url]))
    if urls:
        lines.extend(["", "Independent sources" if pair else "Available sources", *urls])
    # The bounded title, summary and two complete links fit in one message.
    text = "\n".join(lines)
    if pair:
        text += ("\n\nCheck both sources before updating the existing record." if target else
                 "\n\nCheck both sources before accepting. Accept publishes this incident in MCAD.")
    else:
        text += "\n\nFurther verification required. " + _locked_reason(candidate)

    if pair:
        action, caption = ("update", "Apply update") if target else ("accept", "Accept")
    else:
        action, caption = "locked", "🔒 Accept"
    positive = {"text": caption, "callback_data": f"{REVIEW_CALLBACK_PREFIX}{delivery_id}:{action}"}
    if pair:
        positive["style"] = "success"
    rows = [[positive, {"text": "Reject", "style": "danger",
                        "callback_data": f"{REVIEW_CALLBACK_PREFIX}{delivery_id}:reject"}]]
    if classification_enabled and _classification_available(candidate):
        rows.append([{"text": "Correct classification",
                      "callback_data": f"{REVIEW_CALLBACK_PREFIX}{delivery_id}:classify"}])
    url = safe_url(base_url)
    if url:
        candidate_url = f"{url.rstrip('/')}/admin?candidate={quote(str(candidate.id), safe='')}"
        rows.append([{"text": "Open in MCAD", "url": candidate_url}])
    return text, {"inline_keyboard": rows}


def _telegram_id(value, *, positive=False):
    if type(value) is not int or not 0 < abs(value) < 10**20 or positive and value < 0:
        return None
    return str(value)


def _review_chat(settings, message, actor):
    if not settings or not settings.telegram_review_enabled:
        return None
    chat = message.get("chat") or {}
    chat_id = _telegram_id(chat.get("id"))
    user_id = _telegram_id(actor.get("id"), positive=True)
    if not chat_id or not user_id or actor.get("is_bot"):
        return None
    if settings.telegram_review_listed_users:
        return chat_id if chat.get("type") == "private" and chat_id == user_id else None
    if (chat_id != settings.telegram_review_chat_id or chat.get("type") not in {"private", "group", "supergroup"}
            or user_id not in settings.telegram_reviewer_ids):
        return None
    if chat["type"] == "private" and chat_id != user_id:
        return None
    return chat_id


def _review_from_message(session, settings, chat_id, message_id, delivery_id=None):
    route = LISTED_REVIEWERS if settings.telegram_review_listed_users else chat_id
    query = select(CandidateNotification, CandidateDelivery.id).join(CandidateDelivery).where(
        CandidateDelivery.chat_id == chat_id,
        CandidateDelivery.telegram_message_id == message_id,
        CandidateDelivery.status == "sent",
    )
    if delivery_id:
        query = query.where(CandidateDelivery.id == delivery_id)
    # Lock before reading the current delivery. A newly corroborated report can
    # replace a previously locked card with a different Telegram message ID.
    candidate_id = query.with_only_columns(CandidateNotification.candidate_id).limit(1).scalar_subquery()
    candidate = session.scalar(select(Candidate).where(Candidate.id == candidate_id).with_for_update())
    if not candidate or (settings.telegram_review_listed_users and not listed_reviewer(session, chat_id)):
        return None
    rows = session.execute(query.limit(2)).all()
    if len(rows) != 1:
        return None
    event, delivered_id = rows[0]
    if event.payload.get("reviewChatId") != route or event.candidate_id != candidate.id:
        return None
    return candidate, event, delivered_id


def record_review_callback(session, callback, settings):
    query_id, data = callback.get("id"), callback.get("data")
    if not isinstance(query_id, str) or not 1 <= len(query_id) <= 128:
        return None
    match = REVIEW_CALLBACK.fullmatch(data) if isinstance(data, str) else None
    message = callback.get("message") or {}
    chat_id = _review_chat(settings, message, callback.get("from") or {})
    message_id = _telegram_id(message.get("message_id"), positive=True)
    unavailable = CallbackAnswer(query_id, "You cannot review this message.")
    if not (match and chat_id and message_id):
        return unavailable
    delivery_id, action = match.groups()
    review = _review_from_message(session, settings, chat_id, message_id, delivery_id)
    if not review:
        return unavailable
    candidate, event, delivery_id = review
    if candidate.status != "pending":
        return _menu_reply(query_id, chat_id, message_id, "This draft has already been reviewed.", {"inline_keyboard": []})
    if _stale_review(event, delivery_id, candidate):
        return _menu_reply(query_id, chat_id, message_id,
            "This draft changed. Review the latest version in MCAD.", {"inline_keyboard": []})
    if action == "locked":
        return CallbackAnswer(query_id, _locked_reason(candidate))
    if action not in {"accept", "update", "reject"}:
        if not getattr(settings, "enable_telegram_classification_actions", False) or not _classification_available(candidate):
            return unavailable
        reviewer_id = _telegram_id((callback.get("from") or {}).get("id"), positive=True)
        state = session.get(WorkerState, _classification_state_key(reviewer_id))
        if action == "classify":
            # Going back to the first menu abandons a previous confirmation.
            if state and state.value.get("deliveryId") == delivery_id:
                session.delete(state)
            return _menu_reply(query_id, chat_id, message_id,
                "Choose a field. Nothing is published.",
                _keyboard(delivery_id, [("Maritime category", "cv"), ("Incident method", "cm"),
                                        ("Cancel", "cancel")]))
        if action in {"cv", "cm"}:
            field_key = action[1]
            options = [(value, field_key + code) for code, value in CLASSIFICATION_CHOICES[field_key].items()]
            return _menu_reply(query_id, chat_id, message_id,
                "Choose the corrected classification.",
                _keyboard(delivery_id, [*options, ("Back", "classify"), ("Cancel", "cancel")]))
        if action == "cancel":
            if state and state.value.get("deliveryId") == delivery_id:
                session.delete(state)
            markup = review_notification(candidate, delivery_id, settings.public_base_url,
                classification_enabled=True)[1]
            return _menu_reply(query_id, chat_id, message_id, "Correction cancelled.", markup)
        if len(action) == 2 and action[0] in CLASSIFICATION_CHOICES:
            field_key, choice_key = action
            choice = CLASSIFICATION_CHOICES[field_key].get(choice_key)
            if not choice:
                return unavailable
            field = CLASSIFICATION_FIELDS[field_key]
            previous = (candidate.proposed_fields or {}).get(field)
            if previous == choice:
                return CallbackAnswer(query_id, "This classification is already selected.")
            nonce = secrets.token_urlsafe(6)
            value = {"candidateId": candidate.id, "deliveryId": delivery_id,
                     "chatId": chat_id, "field": field, "oldValue": previous,
                     "newValue": choice, "nonce": nonce,
                     "expiresAt": (utcnow() + timedelta(minutes=CLASSIFICATION_REVIEW_MINUTES)).isoformat()}
            if state:
                state.value = value
            else:
                session.add(WorkerState(name=_classification_state_key(reviewer_id), value=value))
            return _menu_reply(query_id, chat_id, message_id,
                f"Confirm {field}: {_display(previous or '(unset)', 60)} → {_display(choice, 60)}. This will not publish.",
                _keyboard(delivery_id, [("Save correction (no publication)", f"save:{nonce}"),
                                        ("Cancel", "cancel")]))
        if action.startswith("save:"):
            draft = state.value if state else {}
            if (draft.get("candidateId") != candidate.id or draft.get("deliveryId") != delivery_id
                    or draft.get("chatId") != chat_id or draft.get("nonce") != action[5:]):
                return CallbackAnswer(query_id, "This correction confirmation is no longer valid.")
            try:
                expires = datetime.fromisoformat(draft["expiresAt"])
            except (KeyError, TypeError, ValueError):
                return CallbackAnswer(query_id, "This correction confirmation is invalid.")
            if expires <= utcnow():
                session.delete(state)
                return CallbackAnswer(query_id, "Correction expired. Start again.")
            # Lock the same candidate row as the normal publishing pathway.
            candidate = session.scalar(select(Candidate).where(Candidate.id == candidate.id)
                                       .with_for_update().execution_options(populate_existing=True))
            if not candidate or not _classification_available(candidate):
                return CallbackAnswer(query_id, "This report can no longer be corrected.")
            field, old_value, new_value = draft.get("field"), draft.get("oldValue"), draft.get("newValue")
            key = next((key for key, name in CLASSIFICATION_FIELDS.items() if name == field), None)
            if (not key or new_value not in CLASSIFICATION_CHOICES[key].values()
                    or (candidate.proposed_fields or {}).get(field) != old_value):
                session.delete(state)
                return CallbackAnswer(query_id, "The classification changed. Review the current report again.")
            candidate.proposed_fields = {**(candidate.proposed_fields or {}), field: new_value}
            evidence = dict(candidate.evidence or {})
            history = evidence.get("classificationReviews")
            history = list(history) if isinstance(history, list) else []
            history.append({"field": field, "oldValue": old_value, "newValue": new_value,
                            "reviewerTelegramId": reviewer_id, "reviewedAt": utcnow().isoformat() + "Z"})
            evidence["classificationReviews"] = history
            candidate.evidence = evidence
            remember_review(event, delivery_id, candidate)
            session.delete(state)
            markup = review_notification(candidate, delivery_id, settings.public_base_url,
                classification_enabled=True)[1]
            return _menu_reply(query_id, chat_id, message_id,
                "Classification saved. Report still pending; nothing published.", markup)
        return unavailable
    if action == "reject":
        return CallbackAnswer(query_id, "Reply to the report with /reject and a reason. Example\n/reject The article describes a drill. No outage occurred.")

    from .editorial import approve_candidate

    target = (candidate.evidence or {}).get("suggestedIncidentId")
    if (action == "update") != bool(target):
        return CallbackAnswer(query_id, "The suggested action changed. Open the draft in MCAD.")
    if not _visible_corroboration(candidate):
        return CallbackAnswer(query_id, _locked_reason(candidate))
    payload = {"updateIncidentId": target} if target else {}
    try:
        with session.begin_nested():
            reviewer = _telegram_id((callback.get("from") or {}).get("id"), positive=True)
            approve_candidate(session, candidate.id, payload, via_telegram=True,
                              actor=f"Telegram reviewer {reviewer}" if reviewer else "Telegram reviewer")
    except HTTPException as error:
        return CallbackAnswer(query_id, str(error.detail))
    except ValueError:
        return CallbackAnswer(query_id, "The draft needs editing before publication. Open it in MCAD.")
    return _menu_reply(query_id, chat_id, message_id,
        "Existing incident updated." if target else "Incident published.", {"inline_keyboard": []})


def record_rejection(session, message, settings):
    chat_id = _review_chat(settings, message, message.get("from") or {})
    replied_to = message.get("reply_to_message") or {}
    message_id = _telegram_id(replied_to.get("message_id"), positive=True)
    if not (chat_id and message_id):
        return None
    review = _review_from_message(session, settings, chat_id, message_id)
    if not review:
        return None
    candidate, event, delivery_id = review
    if candidate.status != "pending":
        return chat_id, "This draft has already been reviewed."
    if _stale_review(event, delivery_id, candidate):
        return chat_id, "This draft changed. Review the latest version in MCAD before rejecting it."
    parts = message["text"].split(maxsplit=1)
    notes = "".join(character for character in parts[1] if character in "\n\t" or ord(character) >= 32).strip() if len(parts) == 2 else ""
    if not notes:
        return chat_id, "Please explain the rejection after /reject in your reply to the draft."

    from .editorial import reject_candidate

    try:
        with session.begin_nested():
            reject_candidate(session, candidate.id, "other", notes)
    except HTTPException as error:
        return chat_id, str(error.detail)
    return chat_id, "Draft rejected. Your explanation was saved for prompt improvements."
