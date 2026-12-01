"""A persisted visit journal reduces repeated work without inventing evidence."""
from datetime import datetime, timedelta

import pytest
from sqlalchemy import inspect, select

from mcad.db import get_session_factory, make_engine
from mcad.migrations import MIGRATIONS, migrate
from mcad.models import AIRun, ResearchResource, SchemaVersion
from mcad.research_journal import canonical_resource_url, journal_context, record_response_resources


NOW = datetime(2026, 11, 23, 12)
ARTICLE = "https://news.example.org/article?record=12"


@pytest.fixture
def journal():
    engine = make_engine("sqlite+pysqlite:///:memory:")
    migrate(engine)
    try:
        yield engine, get_session_factory(engine)
    finally:
        engine.dispose()


def visit(url=ARTICLE, *, action="open_page", status="completed"):
    return {"type": "web_search_call", "status": status, "action": {"type": action, "url": url}}


def response(*items, status="completed"):
    return {"status": status, "output": list(items)}


def test_only_completed_opens_are_visits(journal):
    _, factory = journal
    result = record_response_resources(factory, response(
        {"type": "web_search_call", "action": {"type": "search", "sources": [{"url": "https://elsewhere.example.org/"}]}},
        visit(status="in_progress"), visit(status="failed"), visit(action="find_in_page"),
        visit(), visit("https://other.example.org/report", action="open"),
        {"type": "message", "content": [{"text": "https://not-visited.example.org/"}]},
    ), "run-1", NOW)
    assert result == {"openedResources": 2, "repeatedResourceOpens": 0}
    context = journal_context(factory, NOW)
    assert {item["url"] for item in context["checkedResources"]} == {ARTICLE, "https://other.example.org/report"}
    assert all(item["checkedAt"] == "2026-11-23T12:00:00Z" for item in context["checkedResources"])
    # No cached truth, source role, snippet or verification status is manufactured.
    assert all(set(item) == {"url", "checkedAt"} for item in context["checkedResources"])


def test_actual_open_survives_enclosing_response_failure(journal):
    _, factory = journal
    result = record_response_resources(factory, response(visit(), status="incomplete"), "failed-run", NOW)
    assert result["openedResources"] == 1
    assert len(journal_context(factory, NOW)["checkedResources"]) == 1


def test_repeats_across_stages_runs_and_tracking_variants_are_observed(journal):
    _, factory = journal
    first = record_response_resources(factory, response(visit(), visit(ARTICLE + "&utm_source=test#anchor")), "run-1", NOW)
    second = record_response_resources(factory, response(visit(ARTICLE + "&fbclid=ignored")), "run-2", NOW + timedelta(hours=1))
    assert first == {"openedResources": 2, "repeatedResourceOpens": 1}
    assert second == {"openedResources": 1, "repeatedResourceOpens": 1}
    with factory() as session:
        row = session.scalar(select(ResearchResource))
        assert row.open_count == 3
        assert row.first_checked_at == NOW
        assert row.last_checked_at == NOW + timedelta(hours=1)
        assert row.last_run_id == "run-2"
    # New incident URLs at the same publisher remain eligible.
    third = record_response_resources(factory, response(visit(ARTICLE.replace("12", "13"))), "run-2", NOW + timedelta(hours=1))
    assert third["repeatedResourceOpens"] == 0
    assert len(journal_context(factory, NOW + timedelta(hours=1))["checkedResources"]) == 2


def test_expired_visit_is_pruned_and_can_be_checked_again(journal):
    _, factory = journal
    record_response_resources(factory, response(visit()), "run-1", NOW)
    assert journal_context(factory, NOW + timedelta(hours=24))["checkedResources"] == []
    result = record_response_resources(factory, response(visit()), "run-2", NOW + timedelta(hours=24))
    assert result == {"openedResources": 1, "repeatedResourceOpens": 0}


@pytest.mark.parametrize("url", [
    None, "", "javascript:alert(1)", "file:///tmp/report", "https://user:secret@example.org/report",
    "http://localhost/page", "http://host.internal/page", "https://router.local/",
    "http://127.0.0.1/", "http://10.2.3.4/", "http://169.254.169.254/", "http://[::1]/",
    "http://example.org:bad/", "https://example.org/\nsecret", {"url": ARTICLE},
])
def test_non_public_or_malformed_resources_are_not_journaled(journal, url):
    _, factory = journal
    assert canonical_resource_url(url) is None
    assert record_response_resources(factory, response(visit(url)), "run", NOW)["openedResources"] == 0
    assert journal_context(factory, NOW)["checkedResources"] == []


def test_normalization_keeps_semantic_query_values():
    assert canonical_resource_url("HTTPS://NEWS.EXAMPLE.ORG:443/article?record=12&utm_medium=bot&lang=nl#part") == ARTICLE + "&lang=nl"
    assert canonical_resource_url(ARTICLE.replace("12", "13")) != ARTICLE


def test_recent_queries_are_bounded_normalized_and_exclude_current_run(journal):
    _, factory = journal
    with factory.begin() as session:
        session.add_all([
            AIRun(id="old", started_at=NOW - timedelta(hours=25), coverage={"passes": [{"queries": ["old query"]}]}),
            AIRun(id="prior", started_at=NOW - timedelta(hours=1), coverage={"passes": [
                {"queries": [" port   cyber incident ", "AIS spoofing", "PORT CYBER INCIDENT", 3, ""]}]}),
            AIRun(id="current", started_at=NOW, coverage={"passes": [{"queries": ["current query"]}]}),
            AIRun(id="future", started_at=NOW + timedelta(hours=1), coverage={"passes": [{"queries": ["future query"]}]}),
        ])
    context = journal_context(factory, NOW, exclude_run_id="current")
    assert context["recentQueries"] == ["port cyber incident", "AIS spoofing"]
    assert journal_context(factory, NOW, limit=1, exclude_run_id="current")["recentQueries"] == ["port cyber incident"]
    assert journal_context(factory, NOW, limit=0) == {"checkedResources": [], "recentQueries": []}


def test_journal_has_bounded_storage_and_prompt_context(journal, monkeypatch):
    _, factory = journal
    monkeypatch.setattr("mcad.research_journal.MAX_RESOURCES", 2)
    for index in range(4):
        record_response_resources(factory, response(visit(f"https://news.example.org/{index}")), "run", NOW + timedelta(minutes=index))
    with factory() as session:
        assert set(session.scalars(select(ResearchResource.url))) == {"https://news.example.org/2", "https://news.example.org/3"}
    context = journal_context(factory, NOW + timedelta(hours=1), limit=1)
    assert [item["url"] for item in context["checkedResources"]] == ["https://news.example.org/3"]


def test_long_resource_and_query_lists_have_character_budgets(journal, monkeypatch):
    _, factory = journal
    monkeypatch.setattr("mcad.research_journal.MAX_RESOURCE_CONTEXT_CHARS", len(ARTICLE))
    monkeypatch.setattr("mcad.research_journal.MAX_QUERY_CONTEXT_CHARS", 20)
    record_response_resources(factory, response(visit(), visit(ARTICLE.replace("12", "13"))), "prior", NOW)
    with factory.begin() as session:
        session.add(AIRun(id="prior", started_at=NOW, coverage={"passes": [
            {"queries": ["a" * 30, "maritime cyber", "another query"]}]}))
    context = journal_context(factory, NOW)
    assert len(context["checkedResources"]) == 1
    assert context["recentQueries"] == ["maritime cyber"]


def test_migration_from_v11_preserves_history_and_journal_on_repeat():
    engine = make_engine("sqlite+pysqlite:///:memory:")
    try:
        with engine.begin() as connection:
            SchemaVersion.__table__.create(connection)
            for version, upgrade in MIGRATIONS:
                if version >= 12:
                    break
                upgrade(connection)
                connection.execute(SchemaVersion.__table__.insert().values(version=version, applied_at=NOW))
            connection.execute(AIRun.__table__.insert().values(id="retained", started_at=NOW, coverage={"kept": True}))
        migrate(engine)
        factory = get_session_factory(engine)
        record_response_resources(factory, response(visit()), "retained", NOW)
        migrate(engine)
        with factory() as session:
            assert session.get(AIRun, "retained").coverage == {"kept": True}
            assert session.scalar(select(ResearchResource)).url == ARTICLE
        indexes = {item["name"] for item in inspect(engine).get_indexes("ai_research_resources")}
        assert indexes == {"ix_ai_research_resources_last_checked_at", "ix_ai_research_resources_expires_at"}
    finally:
        engine.dispose()
