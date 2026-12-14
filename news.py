from io import BytesIO

import requests
import feedparser


FEED_URL = "https://" + "www.bleepingcomputer.com" + "/feed/"


class FeedUnavailable(Exception):
    """The feed could not be read reliably on this attempt."""


def read_articles():
    """Read the latest articles from BleepingComputer."""
    try:
        response = requests.get(
            FEED_URL,
            headers={"User-Agent": "MCAD-Student-Prototype/0.1"},
            timeout=30,
        )
        response.raise_for_status()

    except requests.RequestException as error:
        raise FeedUnavailable("Could not retrieve the news feed.") from error

    feed = feedparser.parse(BytesIO(response.content))
    if feed.bozo or not feed.get("version", "").startswith(("rss", "atom")):
        raise FeedUnavailable("Could not read the news feed.")

    return [
        {
            "title": entry.get("title", ""),
            "link": entry.get("link", ""),
            "summary": entry.get("summary", ""),
        }
        for entry in feed.entries
        if entry.get("link")
    ]


def fetch_articles():
    """Keep the standalone scripts' list-returning interface."""
    try:
        return read_articles()
    except FeedUnavailable as error:
        print(str(error))
        return []


if __name__ == "__main__":
    articles = fetch_articles()
    print(f"Found {len(articles)} articles.\n")

    for article in articles[:5]:
        print(article["title"])
        print(article["link"])
        print()