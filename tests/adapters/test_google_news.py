from datetime import date
from pathlib import Path

import httpx
import pytest

from news_triage.adapters.google_news import FeedError, GoogleNews, RateLimited

FEED = (Path(__file__).parents[1] / "fixtures" / "google_news.xml").read_bytes()
WEEK = (date(2026, 9, 8), date(2026, 9, 15))


def search(handler):
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return GoogleNews(client).search("Enel Ceará", *WEEK)


def test_asks_for_the_period_in_brazilian_portuguese():
    seen = []

    def handler(request):
        seen.append(dict(request.url.params))
        return httpx.Response(200, content=FEED)

    search(handler)
    assert seen == [
        {
            "q": "Enel Ceará after:2026-09-08 before:2026-09-15",
            "hl": "pt-BR",
            "gl": "BR",
            "ceid": "BR:pt-419",
        }
    ]


def test_keeps_press_articles_inside_the_period_and_strips_only_the_outlet():
    result = search(lambda request: httpx.Response(200, content=FEED))
    assert [(a.id, a.title, a.outlet) for a in result.articles] == [
        ("id-1", "Aneel - reunião sobre a Enel", "O Povo"),
        ("id-2", "Painel discute a Enel", "Painel Notícias"),
    ]


def test_reports_how_many_items_came_back_before_filtering():
    assert search(lambda request: httpx.Response(200, content=FEED)).found == 7


def test_article_carries_source_and_time():
    article = search(lambda request: httpx.Response(200, content=FEED)).articles[0]
    assert article.outlet_domain == "www.opovo.com.br"
    assert article.published_at.isoformat() == "2026-09-09T07:00:00+00:00"
    assert (article.url, article.query) == ("https://news.example/1", "Enel Ceará")


def test_429_means_rate_limited():
    with pytest.raises(RateLimited):
        search(lambda request: httpx.Response(429))


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(500),
        httpx.Response(302, headers={"location": "https://consent.example"}),
        httpx.Response(200, content=b"<rss><channel>"),
        httpx.Response(200, content=b"<html><body>Before you continue</body></html>"),
    ],
)
def test_anything_else_that_is_not_a_feed_is_an_error(response):
    with pytest.raises(FeedError):
        search(lambda request: response)


def test_network_failure_is_a_feed_error():
    def handler(request):
        raise httpx.ConnectError("down")

    with pytest.raises(FeedError):
        search(handler)
