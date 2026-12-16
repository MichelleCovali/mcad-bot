"""Versioned schema migrations; never change an already deployed migration."""

from sqlalchemy import inspect, select, text

from mcad.models import DEFAULT_MAX_TOOL_CALLS, AIConfig, SchemaVersion, utcnow
from .v0001_initial import upgrade as initial_schema
from .v0002_candidate_feedback import upgrade as candidate_feedback
from .v0003_ai_monitor import upgrade as ai_monitor
from .v0004_candidate_alerts import upgrade as candidate_alerts
from .v0005_admin_accounts import upgrade as admin_accounts
from .v0006_telegram_learning import upgrade as telegram_learning
from .v0007_discovery_operations import upgrade as discovery_operations
from .v0008_editorial_learning import upgrade as editorial_learning
from .v0009_integrated_candidate_relationships import upgrade as integrated_relationships
from .v0006_incident_revisions import upgrade as incident_revisions
from .v0011_research_coverage import upgrade as research_coverage
from .v0012_research_resources import upgrade as research_resources

from .v0013_edit_history import upgrade as edit_history
from .v0014_telegram_missed import upgrade as telegram_missed

MIGRATIONS = [
    (1, initial_schema),
    (2, candidate_feedback),
    (3, ai_monitor),
    (4, candidate_alerts),
    (5, admin_accounts),
    (6, telegram_learning),
    (7, discovery_operations),
    (8, editorial_learning),
    (9, integrated_relationships),
    (10, incident_revisions),
    (11, research_coverage),
    (12, research_resources),
    (13, edit_history),
    (14, telegram_missed),
]

def migrate(engine):
    with engine.begin() as connection:
        if engine.dialect.name == "postgresql":
            connection.execute(text("SELECT pg_advisory_xact_lock(681223941)"))
        SchemaVersion.__table__.create(connection, checkfirst=True)
        applied = set(connection.execute(select(SchemaVersion.version)).scalars())
        # The feature branch used 5/6 for different schema changes. Restore the
        # missing main steps before v8 can depend on Telegram learning tables.
        if {5, 6} & applied and "relationship_type" in {
            column["name"] for column in inspect(connection).get_columns("candidates")
        }:
            if 5 in applied and not inspect(connection).has_table("admin_users"):
                admin_accounts(connection)
            if 6 in applied and not inspect(connection).has_table("telegram_feedback"):
                telegram_learning(connection)
        for version, upgrade in MIGRATIONS:
            if version not in applied:
                upgrade(connection)
                connection.execute(SchemaVersion.__table__.insert().values(version=version, applied_at=utcnow()))
        # Frozen v3 seeds the original allowance. Only a brand-new database gets
        # today's default; upgrades preserve the administrator's explicit budget.
        if not applied:
            connection.execute(AIConfig.__table__.update().where(AIConfig.id == 1)
                .values(max_tool_calls=DEFAULT_MAX_TOOL_CALLS))
