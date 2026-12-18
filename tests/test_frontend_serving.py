"""Regression for incorrect OS MIME guesses (notably on Windows)."""
from fastapi.testclient import TestClient

from mcad.api import create_app
from mcad.config import Settings
from mcad.db import make_engine
from mcad.migrations import migrate


def test_frontend_modules_and_styles_override_os_mime_guesses(tmp_path, monkeypatch):
    static = tmp_path / "dist"
    assets = static / "assets"
    assets.mkdir(parents=True)
    (static / "index.html").write_text("<html>MCAD</html>")
    for name in ("app.js", "module.mjs", "main.css", "UPPER.JS"):
        (assets / name).write_text("fixture")
    # Simulate an OS with incorrect MIME associations without global registry edits.
    monkeypatch.setattr("starlette.responses.guess_type", lambda *_a, **_kw: ("text/plain", None))
    engine = make_engine("sqlite+pysqlite:///:memory:")
    migrate(engine)
    try:
        with TestClient(create_app(Settings(static_dir=static, enable_workers=False), engine)) as client:
            for name in ("app.js", "module.mjs", "UPPER.JS"):
                response = client.get(f"/assets/{name}")
                assert response.status_code == 200 and response.text == "fixture"
                assert response.headers["content-type"].split(";")[0] == "application/javascript"
            assert client.get("/assets/main.css").headers["content-type"].startswith("text/css")
            for path in ("/", "/admin", "/index.html"):
                response = client.get(path)
                assert response.status_code == 200
                assert response.headers["content-type"].startswith("text/html")
            assert client.get("/assets/missing.js").status_code == 404
            assert client.get("/api/nonexistent").status_code == 404
    finally:
        engine.dispose()
