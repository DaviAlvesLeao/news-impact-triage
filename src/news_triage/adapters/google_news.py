"""Google News search feed, limited to a period."""

from datetime import UTC, date, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit
from xml.etree.ElementTree import Element, ParseError

import httpx
from defusedxml import DefusedXmlException
from defusedxml.ElementTree import fromstring

from news_triage.application.ports import FeedError, RateLimited, SearchResult
from news_triage.domain.models import Article

__all__ = ["FeedError", "GoogleNews", "RateLimited", "SearchResult"]

FEED_URL = "https://news.google.com/rss/search"
# The company's own pages are announcements, not press.
COMPANY_DOMAINS = ("enel.com", "enel.com.br", "enelx.com")


class GoogleNews:
    def __init__(self, client: httpx.Client):
        self._client = client

    def search(self, query: str, start: date, end: date) -> SearchResult:
        params = {
            "q": f"{query} after:{start} before:{end}",
            "hl": "pt-BR",
            "gl": "BR",
            "ceid": "BR:pt-419",
        }
        try:
            response = self._client.get(FEED_URL, params=params)
        except httpx.HTTPError as error:
            raise FeedError(f"request failed: {error}") from error
        if response.status_code == 429:
            raise RateLimited
        if response.status_code != 200:
            raise FeedError(f"status {response.status_code}")
        items = _items(response.content)
        articles = [a for item in items if (a := _article(item, query))]
        return SearchResult(
            [a for a in articles if start <= a.published_at.date() < end and not _is_company(a)],
            found=len(items),
        )


def _items(content: bytes) -> list[Element]:
    try:
        root = fromstring(content)
    except (ParseError, DefusedXmlException) as error:
        raise FeedError(f"invalid XML: {error}") from error
    if root.tag != "rss":
        raise FeedError(f"expected an RSS feed, got <{root.tag}>")
    return root.findall("./channel/item")


def _article(item: Element, query: str) -> Article | None:
    """None when the item lacks what every article needs."""
    outlet = (item.findtext("source") or "").strip()
    title = (item.findtext("title") or "").strip().removesuffix(f" - {outlet}").strip()
    guid, published = item.findtext("guid"), _time(item.findtext("pubDate"))
    if not (title and guid and published):
        return None
    source = item.find("source")
    domain = urlsplit(source.get("url", "")).hostname if source is not None else None
    return Article(guid, title, outlet, domain or "", published, item.findtext("link") or "", query)


def _time(text: str | None) -> datetime | None:
    try:
        parsed = parsedate_to_datetime(text or "")
    except ValueError:
        return None
    return parsed.astimezone(UTC) if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _is_company(article: Article) -> bool:
    domain = article.outlet_domain
    return any(domain == own or domain.endswith(f".{own}") for own in COMPANY_DOMAINS)
