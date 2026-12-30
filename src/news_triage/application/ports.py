"""What the application needs from the outside world."""

from dataclasses import dataclass
from datetime import date
from typing import Protocol

from news_triage.domain.models import Article

Window = tuple[str, date, date]  # query, first day, day after the last


class RateLimited(Exception):
    """The source refuses more requests for now."""


class FeedError(Exception):
    """The source did not answer with a usable feed."""


@dataclass(frozen=True)
class SearchResult:
    articles: list[Article]
    found: int  # items in the answer, before any filter


class NewsSource(Protocol):
    def search(self, query: str, start: date, end: date) -> SearchResult: ...
