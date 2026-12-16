"""Store unsolicited report links separately from incidents and alert queues."""
from sqlalchemy import BigInteger, Column, DateTime, Index, MetaData, String, Table, Text, UniqueConstraint


reports = Table("telegram_missed_events", MetaData(),
    Column("update_id", BigInteger, primary_key=True, autoincrement=False),
    Column("sender_id", String(24), nullable=False),
    Column("message_id", BigInteger),
    Column("source_url", Text, nullable=False),
    Column("url_hash", String(64), nullable=False),
    Column("created_at", DateTime, nullable=False),
    UniqueConstraint("sender_id", "url_hash", name="uq_telegram_missed_sender_url"),
)
Index("ix_telegram_missed_events_created_at", reports.c.created_at)


def upgrade(connection):
    reports.create(connection, checkfirst=True)
