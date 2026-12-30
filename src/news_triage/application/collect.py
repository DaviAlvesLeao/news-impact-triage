"""Collects headlines period by period, and can stop and resume at any point."""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Protocol

from news_triage.application.ports import (
    FeedError,
    NewsSource,
    RateLimited,
    SearchResult,
    Window,
)
from news_triage.domain.models import Article

QUERIES = ("Enel", "Enel Ceará", "Enel São Paulo", "Enel Rio")
FEED_LIMIT = 100  # the source never returns more, so a full answer may be a cut one
BACKOFF = (60, 120, 240)


class ArticleStore(Protocol):
    def save_window(
        self, query: str, start: date, end: date, status: str, articles: list[Article]
    ) -> int: ...
    def done_windows(self) -> set[Window]: ...


@dataclass
class CollectReport:
    new: int = 0
    failed: list[Window] = field(default_factory=list)
    empty: list[Window] = field(default_factory=list)
    capped: list[Window] = field(default_factory=list)
    blocked: bool = False


def weekly_windows(queries, end: date, weeks: int = 26) -> list[Window]:
    starts = [end - timedelta(weeks=n) for n in range(weeks, 0, -1)]
    return [(q, start, start + timedelta(weeks=1)) for start in starts for q in queries]


def collect(
    source: NewsSource,
    store: ArticleStore,
    windows: list[Window],
    sleep: Callable[[float], None],
    pause: float = 5.0,
    resume: bool = True,
) -> CollectReport:
    """With `resume`, finished periods are skipped. Without it, every period is asked again."""
    run = _Run(source, store, sleep, pause, resume)
    for window in windows:
        if run.report.blocked:
            break
        run.collect(window)
    return run.report


class _Run:
    def __init__(self, source, store, sleep, pause, resume):
        self._source, self._store, self._sleep = source, store, sleep
        self._pause = pause
        self._done = store.done_windows() if resume else set()
        # Today is still being written, so a daily period must never count as finished.
        self._finished = "done" if resume else "daily"
        self._asked = False
        self.report = CollectReport()

    def collect(self, window: Window) -> bool:
        """True when the period is complete."""
        if window in self._done:
            return True
        try:
            result = self._ask(window)
        except (FeedError, RateLimited) as error:
            self.report.blocked = isinstance(error, RateLimited)
            self.report.failed.append(window)
            self._store.save_window(*window, "failed", [])
            return False
        if result.found == 0:
            self.report.empty.append(window)
            self._store.save_window(*window, "empty", [])
            return False
        complete = True
        if result.found >= FEED_LIMIT:
            complete = self._split(window)
        self.report.new += self._store.save_window(
            *window, self._finished if complete else "failed", result.articles
        )
        return complete

    def _split(self, window: Window) -> bool:
        query, start, end = window
        days = (end - start).days
        if days == 1:
            self.report.capped.append(window)
            return True
        middle = start + timedelta(days=days // 2)
        first = self.collect((query, start, middle))
        return not self.report.blocked and self.collect((query, middle, end)) and first

    def _ask(self, window: Window) -> SearchResult:
        if self._asked:
            self._sleep(self._pause)
        self._asked = True
        for wait in BACKOFF:
            try:
                return self._source.search(*window)
            except RateLimited:
                self._sleep(wait)
        return self._source.search(*window)
