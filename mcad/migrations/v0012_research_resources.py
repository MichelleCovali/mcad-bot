"""Keep a bounded journal of pages actually opened by research tools."""
from sqlalchemy import Column, DateTime, Index, Integer, MetaData, String, Table, Text


resources = Table("ai_research_resources", MetaData(),
    Column("url_hash", String(64), primary_key=True),
    Column("url", Text, nullable=False),
    Column("first_checked_at", DateTime, nullable=False),
    Column("last_checked_at", DateTime, nullable=False),
    Column("expires_at", DateTime, nullable=False),
    Column("last_run_id", String(36), nullable=False),
    Column("open_count", Integer, nullable=False),
)
Index("ix_ai_research_resources_last_checked_at", resources.c.last_checked_at)
Index("ix_ai_research_resources_expires_at", resources.c.expires_at)


def upgrade(connection):
    resources.create(connection, checkfirst=True)
