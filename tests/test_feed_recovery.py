from datetime import datetime, timedelta
from unittest.mock import Mock

import pytest
import requests
from sqlalchemy import select

import news
from mcad import workers
from mcad.config import Settings
from mcad.db import get_session_factory, make_engine
from mcad.migrations import migrate
from mcad.models import Candidate, WorkerState


def response(body, status=200):
    result = requests.Response()
    result.status_code = status
    result._content = body.encode()
    return result


def rss(*titles):
    items = "".join(
        f"<item><title>{title}</title><link>https://example.invalid/{index}</link></item>"
        for index, title in enumerate(titles)
    )
    return f'<rss version="2.0"><channel>{items}</channel></rss>'


@pytest.mark.parametrize("reply", [
    requests.Timeout(), requests.ConnectionError(), response("", 503),
    response(""), response("<html>Unavailable</html>"), response("<status/>"),
    response(rss("Maritime bulletin")[:-6]),
])
def test_unreadable_feed_signals_failure_and_legacy_reader_returns_list(monkeypatch, reply):
    get = Mock(side_effect=reply) if isinstance(reply, Exception) else Mock(return_value=reply)
    monkeypatch.setattr(news.requests, "get", get)
    with pytest.raises(news.FeedUnavailable):
        news.read_articles()
    assert news.fetch_articles() == []


@pytest.mark.parametrize("body", [rss(), '<feed xmlns="http://www.w3.org/2005/Atom"/>'])
def test_readable_empty_feeds_succeed(monkeypatch, body):
    monkeypatch.setattr(news.requests, "get", Mock(return_value=response(body)))
    assert news.read_articles() == []


@pytest.mark.parametrize("first_titles", [(), ("Weather bulletin",), ("Maritime bulletin",)])
def test_worker_retries_until_first_success_and_preserves_history(monkeypatch, tmp_path, first_titles):
    engine = make_engine(f"sqlite:///{tmp_path / 'feed.db'}")
    migrate(engine)
    factory = get_session_factory(engine)
    worker = workers.WorkerController(factory, Settings())
    # End each loop after one tick, without waiting a real minute.
    monkeypatch.setattr(worker.stopped, "wait", lambda seconds: worker.stopped.set())
    get = Mock(side_effect=[
        requests.Timeout(), response("<html/>"), response(rss(*first_titles)),
        response("", 502), response(rss(*first_titles, "Shipping update")),
    ])
    monkeypatch.setattr(news.requests, "get", get)
    start = datetime(2026, 12, 15, 10)

    def tick(minutes):
        now = start + timedelta(minutes=minutes)
        monkeypatch.setattr(workers, "utcnow", lambda: now)
        worker.stopped.clear()
        worker._feed_loop()
        with factory() as session:
            baseline = session.get(WorkerState, "feed_baseline")
            last = session.get(WorkerState, "feed_last_poll")
            stories = dict(session.execute(select(Candidate.title, Candidate.baseline)).all())
            return (baseline.value if baseline else None, last.value if last else None, stories)

    assert tick(0) == tick(1) == (None, None, {})
    first = start + timedelta(minutes=2)
    baseline = {"completedAt": first.isoformat()}
    old = {"Maritime bulletin": True} if "Maritime bulletin" in first_titles else {}
    saved = baseline, {"timestamp": first.timestamp()}, old
    assert tick(2) == saved
    assert tick(16) == saved
    assert get.call_count == 3  # Still inside the successful 15-minute interval.
    assert tick(17) == saved  # Failed later poll preserves both timestamps.
    final = tick(18)
    assert final == (baseline, {"timestamp": (start + timedelta(minutes=18)).timestamp()},
                     {**old, "Shipping update": False})
    assert get.call_count == 5
    engine.dispose()
