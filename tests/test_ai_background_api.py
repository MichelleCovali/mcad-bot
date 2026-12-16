"""Manual runs reserve the same daily budget and lease in both HTTP modes."""
from datetime import datetime, timedelta
from unittest.mock import patch

import pytest
from fastapi import BackgroundTasks
from fastapi.testclient import TestClient
from sqlalchemy import select

from mcad import ai_monitor
from mcad.api import create_app
from mcad.config import Settings
from mcad.db import make_engine
from mcad.migrations import migrate
from mcad.models import AIRun, WorkerLease
from test_ai_monitor import FakeClient, response


STATUS = "/api/admin/ai-monitor"
RUN = STATUS + "/runs"
BACKGROUND = RUN + "?background=true"
ADMIN = {"Authorization": "Bearer synthetic-admin"}


@pytest.fixture
def engine():
    database = make_engine("sqlite+pysqlite:///:memory:")
    try:
        migrate(database)
        yield database
    finally:
        database.dispose()


def api(engine, *, enabled=True, key="synthetic-key"):
    settings = Settings(admin_api_token="synthetic-admin", enable_workers=False,
                        enable_ai_search=enabled, openai_api_key=key)
    return TestClient(create_app(settings, engine))


def enable(client):
    result = client.patch(STATUS, headers=ADMIN, json={"enabled": True})
    assert result.status_code == 200 and result.json()["effectiveEnabled"]


@pytest.mark.parametrize("endpoint", [BACKGROUND, RUN, RUN + "?background=false"])
def test_manual_run_uses_one_claim_and_one_ledger_entry(engine, endpoint):
    provider = FakeClient(response({"candidates": []}), response({"candidates": []}))
    with api(engine) as client, patch.object(ai_monitor, "OpenAIResponsesClient", return_value=provider), \
            patch.object(ai_monitor, "_claim", wraps=ai_monitor._claim) as claim:
        enable(client)
        result = client.post(endpoint, headers=ADMIN, json={})
        claim.assert_called_once()
        # TestClient awaits background tasks. The body still reflects acceptance.
        status = client.get(STATUS, headers=ADMIN).json()
        assert status["usageToday"]["runs"] == 1
        run, = status["runs"]
        assert run["status"] == "completed" and run["trigger"] == "manual"
        assert len(provider.requests) == 2
        if endpoint == BACKGROUND:
            assert result.status_code == 202
            assert result.json() == {"id": run["id"], "status": "running"}
        else:
            assert result.status_code == 200 and result.json() == run
        with client.app.state.session_factory() as session:
            assert session.get(WorkerLease, ai_monitor.LEASE_NAME) is None


def test_reserved_run_is_visible_blocks_a_second_request_and_honours_pause(engine):
    with api(engine) as client, patch.object(BackgroundTasks, "add_task") as enqueue:
        enable(client)
        result = client.post(BACKGROUND, headers=ADMIN)
        assert result.status_code == 202
        status = client.get(STATUS, headers=ADMIN).json()
        run, = status["runs"]
        assert run["status"] == "running" and run["id"] == result.json()["id"]
        assert status["usageToday"]["runs"] == 1
        for endpoint in (BACKGROUND, RUN):
            conflict = client.post(endpoint, headers=ADMIN)
            assert conflict.status_code == 409 and "in progress" in conflict.json()["detail"]
        enqueue.assert_called_once()
        assert client.patch(STATUS, headers=ADMIN, json={"enabled": False}).status_code == 200
        task, *args = enqueue.call_args.args
        provider = FakeClient()
        with patch.object(ai_monitor, "OpenAIResponsesClient", return_value=provider):
            task(*args, **enqueue.call_args.kwargs)
        assert provider.requests == []
        stopped, = client.get(STATUS, headers=ADMIN).json()["runs"]
        assert stopped["id"] == run["id"] and stopped["status"] == "failed"
        assert "paused" in stopped["error"]
        with client.app.state.session_factory() as session:
            assert session.get(WorkerLease, ai_monitor.LEASE_NAME) is None


@pytest.mark.parametrize("enabled,key,message", [
    (False, "synthetic-key", "server switch"), (True, "", "API key"), (True, "synthetic-key", "paused"),
])
def test_background_run_rejected_before_task_or_reservation(engine, enabled, key, message):
    with api(engine, enabled=enabled, key=key) as client, patch.object(BackgroundTasks, "add_task") as enqueue:
        assert client.post(BACKGROUND).status_code == 401
        denied = client.post(BACKGROUND, headers=ADMIN)
        assert denied.status_code == 409 and message in denied.json()["detail"]
        enqueue.assert_not_called()
        with client.app.state.session_factory() as session:
            assert session.scalar(select(AIRun)) is None


def test_background_run_refuses_exhausted_daily_quota(engine):
    with api(engine) as client, patch.object(BackgroundTasks, "add_task") as enqueue:
        enable(client)
        with client.app.state.session_factory.begin() as session:
            session.add_all(AIRun(status="completed") for _ in range(3))
        denied = client.post(BACKGROUND, headers=ADMIN)
        assert denied.status_code == 409 and "daily run limit" in denied.json()["detail"]
        enqueue.assert_not_called()
        assert client.get(STATUS, headers=ADMIN).json()["usageToday"]["runs"] == 3
        with client.app.state.session_factory() as session:
            assert session.get(WorkerLease, ai_monitor.LEASE_NAME) is None


@pytest.mark.parametrize("lease_state", ["expired", "missing", "replaced"])
def test_status_stops_tracking_a_run_without_its_live_lease(engine, lease_state):
    now = datetime(2026, 12, 16, 10)
    provider = FakeClient()
    with api(engine) as client, patch.object(BackgroundTasks, "add_task") as enqueue, \
            patch.object(ai_monitor, "utcnow", return_value=now), \
            patch.object(ai_monitor, "OpenAIResponsesClient", return_value=provider):
        enable(client)
        accepted = client.post(BACKGROUND, headers=ADMIN)
        assert accepted.status_code == 202
        with client.app.state.session_factory.begin() as session:
            lease = session.get(WorkerLease, ai_monitor.LEASE_NAME)
            if lease_state == "expired":
                lease.expires_at = now
            elif lease_state == "missing":
                session.delete(lease)
            else:
                lease.owner = "00000000-0000-4000-8000-000000000001"

        for _ in range(2):
            status = client.get(STATUS, headers=ADMIN).json()
            run, = status["runs"]
            assert run["id"] == accepted.json()["id"]
            assert run["status"] == "interrupted"
            assert status["usageToday"]["runs"] == 1
        enqueue.assert_called_once()
        assert provider.requests == []


def test_longer_lease_does_not_revive_a_stale_reservation_or_allow_its_delayed_task(engine):
    start = datetime(2026, 12, 16, 10)
    provider = FakeClient()
    with api(engine) as client, patch.object(BackgroundTasks, "add_task") as enqueue, \
            patch.object(ai_monitor, "utcnow", return_value=start) as clock, \
            patch.object(ai_monitor, "OpenAIResponsesClient", return_value=provider):
        enable(client)
        with patch.object(ai_monitor, "LEASE_SECONDS", 900):
            old = client.post(BACKGROUND, headers=ADMIN)
        assert old.status_code == 202
        delayed = enqueue.call_args
        old_id = old.json()["id"]

        clock.return_value = start + timedelta(minutes=15, seconds=1)
        with patch.object(ai_monitor, "LEASE_SECONDS", 1800):
            new = client.post(BACKGROUND, headers=ADMIN)
            assert new.status_code == 202
            new_id = new.json()["id"]
            factory = client.app.state.session_factory
            with factory() as session:
                assert session.get(AIRun, old_id).status == "interrupted"
                lease = session.get(WorkerLease, ai_monitor.LEASE_NAME)
                owner, expiry = lease.owner, lease.expires_at
                assert expiry == clock.return_value + timedelta(minutes=30)

            task, *args = delayed.args
            task(*args, **delayed.kwargs)
            assert provider.requests == []
            assert enqueue.call_count == 2
            with factory() as session:
                lease = session.get(WorkerLease, ai_monitor.LEASE_NAME)
                assert (lease.owner, lease.expires_at) == (owner, expiry)
                assert session.get(AIRun, old_id).status == "interrupted"
                assert session.get(AIRun, new_id).status == "running"
            status = client.get(STATUS, headers=ADMIN).json()
            assert status["usageToday"]["runs"] == 2
            assert {run["id"]: run["status"] for run in status["runs"]} == {
                old_id: "interrupted", new_id: "running",
            }
