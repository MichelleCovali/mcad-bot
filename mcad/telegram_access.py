"""Subscriber policy and explicitly enabled private editorial access."""
import re

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from .models import CandidateDelivery, CandidateNotification, Delivery, Subscriber, WorkerState


# A routing marker, never passed to Telegram as a chat ID.
LISTED_REVIEWERS = "listed_private_reviewers"
POLICY_KEY = "telegram_subscriber_access"
MAX_USER_ID = (1 << 52) - 1


class AccessPolicy(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    restricted: bool
    allowedUserIds: list[str] = Field(max_length=500)
    revision: int = Field(ge=0)

    @field_validator("allowedUserIds")
    @classmethod
    def validate_users(cls, ids):
        for value in ids:
            if not re.fullmatch(r"[1-9][0-9]{0,15}", value) or int(value) > MAX_USER_ID:
                raise ValueError("Use a positive numeric Telegram user ID.")
        if len(set(ids)) != len(ids):
            raise ValueError("Each Telegram user ID must be unique.")
        return ids

    def allows(self, chat_id):
        return not self.restricted or chat_id in self.allowedUserIds


class StalePolicy(Exception):
    pass


def _open_policy():
    return AccessPolicy(restricted=False, allowedUserIds=[], revision=0)


def _policy(session, *, lock=False):
    """Match the worker's existing state store. Only a missing row defaults to open."""
    query = select(WorkerState.value).where(WorkerState.name == POLICY_KEY)
    if lock:
        insert = postgres_insert if session.bind.dialect.name == "postgresql" else sqlite_insert
        session.execute(insert(WorkerState).values(name=POLICY_KEY, value=_open_policy().model_dump())
                        .on_conflict_do_nothing(index_elements=["name"]))
        query = query.with_for_update()
    value = session.scalar(query)
    return _open_policy() if value is None else AccessPolicy.model_validate(value)


def subscriber_allowed(session, chat_id):
    return _policy(session).allows(chat_id)


def listed_reviewer(session, chat_id):
    # Open subscription mode never confers approval rights by itself.
    subscriber = session.get(Subscriber, chat_id)
    return bool(subscriber and subscriber.active and chat_id in _policy(session).allowedUserIds)


def listed_recipients(session, created_at):
    return session.scalars(select(Subscriber.chat_id).where(
        Subscriber.active.is_(True), Subscriber.subscribed_at <= created_at,
        Subscriber.chat_id.in_(_policy(session).allowedUserIds)).order_by(Subscriber.chat_id))


def recipient_ids(session, created_at):
    """Take a snapshot of eligible subscribers for a new alert."""
    policy = _policy(session)
    query = select(Subscriber.chat_id).where(Subscriber.active.is_(True), Subscriber.subscribed_at <= created_at)
    if policy.restricted:
        query = query.where(Subscriber.chat_id.in_(policy.allowedUserIds))
    return session.scalars(query)


def access_status(session):
    policy = _policy(session)
    ids = list(session.scalars(select(Subscriber.chat_id).where(Subscriber.active.is_(True))
                               .order_by(Subscriber.chat_id)))
    return {**policy.model_dump(), "subscribedChatIds": ids,
            "eligibleSubscribers": sum(policy.allows(chat_id) for chat_id in ids)}


def save_access(session, proposal):
    current = _policy(session, lock=True)
    if current.revision != proposal.revision:
        raise StalePolicy
    value = proposal.model_dump()
    value["revision"] += 1
    session.execute(update(WorkerState).where(WorkerState.name == POLICY_KEY).values(value=value))
    if set(current.allowedUserIds) - set(proposal.allowedUserIds):
        listed = select(CandidateNotification.id).where(
            CandidateNotification.payload["reviewChatId"].as_string() == LISTED_REVIEWERS)
        session.execute(update(CandidateDelivery).where(
            CandidateDelivery.status.in_(("pending", "retry", "sending")),
            CandidateDelivery.event_id.in_(listed), CandidateDelivery.chat_id.not_in(proposal.allowedUserIds)
        ).values(status="cancelled", last_error="access_revoked", lease_owner=None, lease_until=None)
          .execution_options(synchronize_session=False))
    if proposal.restricted:
        # Keep subscription consent intact. Permanently discard queued messages
        # for removed recipients so that restoring access cannot replay them.
        for model in (Delivery, CandidateDelivery):
            cancel = update(model).where(model.status.in_(("pending", "retry", "sending")),
                                         model.chat_id.not_in(proposal.allowedUserIds))
            if model is CandidateDelivery:
                # The review destination also has a Subscriber row for its FK.
                subscriber_events = select(CandidateNotification.id).where(
                    CandidateNotification.payload["reviewChatId"].as_string().is_(None))
                cancel = cancel.where(model.event_id.in_(subscriber_events))
            session.execute(cancel.values(status="cancelled", last_error="access_revoked",
                                          lease_owner=None, lease_until=None)
                            .execution_options(synchronize_session=False))
    return access_status(session)
