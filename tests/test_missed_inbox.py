"""The administration list only reads existing unverified Telegram links."""
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from mcad.api import create_app
from mcad.config import Settings
from mcad.db import make_engine
from mcad.migrations import migrate
from mcad.models import Candidate, CandidateNotification, Incident, OutboxEvent, TelegramMissedEvent, utcnow
from mcad.workers import process_update


def test_missed_inbox_admin_only_and_side_effect_free(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'missed.sqlite3'}")
    migrate(engine)
    origin = "http://127.0.0.1:8090"
    admin = {"Authorization": "Bearer isolated-admin"}
    app = create_app(Settings(admin_api_token="isolated-admin", enable_workers=False), engine)
    path = "/api/admin/telegram/missed-events"
    factory = app.state.session_factory
    try:
        # Exercise the actual bot submission handler; no Telegram API calls.
        for update_id, link in enumerate(("https://example.test/a", "https://example.test/b", "https://example.test/c"), start=1):
            reply = process_update(factory, {"update_id": update_id, "message": {
                "text": f"/missed {link}", "chat": {"type": "private", "id": 123456789},
                "from": {"id": 123456789, "is_bot": False},
            }})
            assert reply
        with factory.begin() as session:
            now = utcnow()
            for row in session.scalars(select(TelegramMissedEvent)):
                row.created_at = now + timedelta(seconds=row.update_id)
        with TestClient(app, base_url=origin, headers={"Origin": origin, "X-MCAD-Request": "1"}) as client:
            assert client.get(path).status_code == 401
            invite = client.post("/api/admin/team/invites", headers=admin, json={
                "email": "reviewer@example.test", "role": "reviewer"
            })
            assert invite.status_code == 201
            assert client.post("/api/auth/accept-invite", json={
                "token": invite.json()["token"], "password": "fixture-password-for-reviewer"
            }).status_code == 200
            assert client.get(path).status_code == 403
            response = client.get(path, headers=admin, params={"limit": 2})
            assert response.status_code == 200
            assert response.headers["cache-control"] == "no-store"
            assert "123456789" not in response.text
            result = response.json()
            assert result["total"] == 3 and result["limit"] == 2 and result["offset"] == 0
            assert [row["sourceUrl"] for row in result["items"]] == ["https://example.test/c", "https://example.test/b"]
            assert set(result["items"][0]) == {"id", "sourceUrl", "submittedAt"}
            next_page = client.get(path, headers=admin, params={"limit": 2, "offset": 2}).json()
            assert [row["sourceUrl"] for row in next_page["items"]] == ["https://example.test/a"]
            assert client.get(path, headers=admin, params={"limit": 101}).status_code == 422
            assert client.get(path, headers=admin, params={"offset": -1}).status_code == 422
            assert client.get(path, headers=admin, params={"offset": 100}).json()["items"] == []
            assert client.post(path, headers=admin).status_code == 405
        with factory() as session:
            assert session.scalar(select(func.count()).select_from(TelegramMissedEvent)) == 3
            for model in (Candidate, CandidateNotification, Incident, OutboxEvent):
                assert session.scalar(select(func.count()).select_from(model)) == 0
    finally:
        engine.dispose()
