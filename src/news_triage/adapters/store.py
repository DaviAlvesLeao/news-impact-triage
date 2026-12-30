"""Everything the project remembers, in one SQLite file."""

import sqlite3
from datetime import date, datetime
from pathlib import Path

from news_triage.application.ports import Window
from news_triage.domain.models import Article
from news_triage.domain.text import normalize_title

_SCHEMA = """
CREATE TABLE IF NOT EXISTS articles (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    normalized_title TEXT NOT NULL,
    outlet TEXT NOT NULL,
    outlet_domain TEXT NOT NULL,
    published_at TEXT NOT NULL,
    url TEXT NOT NULL,
    query TEXT NOT NULL,
    UNIQUE (normalized_title, outlet)
);
CREATE TABLE IF NOT EXISTS windows (
    query TEXT NOT NULL,
    start TEXT NOT NULL,
    end TEXT NOT NULL,
    status TEXT NOT NULL,
    PRIMARY KEY (query, start, end)
);
"""


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path)
        self._db.executescript(_SCHEMA)

    def save_window(
        self, query: str, start: date, end: date, status: str, articles: list[Article]
    ) -> int:
        """Store what a request returned and its status together. Returns how many were new."""
        with self._db:
            before = self._db.total_changes
            self._db.executemany(
                "INSERT OR IGNORE INTO articles VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        a.id,
                        a.title,
                        normalize_title(a.title),
                        a.outlet,
                        a.outlet_domain,
                        a.published_at.isoformat(),
                        a.url,
                        a.query,
                    )
                    for a in articles
                ],
            )
            new = self._db.total_changes - before
            self._db.execute(
                "INSERT OR REPLACE INTO windows VALUES (?, ?, ?, ?)",
                (query, start.isoformat(), end.isoformat(), status),
            )
        return new

    def done_windows(self) -> set[Window]:
        rows = self._db.execute("SELECT query, start, end FROM windows WHERE status = 'done'")
        return {(q, date.fromisoformat(start), date.fromisoformat(end)) for q, start, end in rows}

    def articles(self) -> list[Article]:
        rows = self._db.execute(
            "SELECT id, title, outlet, outlet_domain, published_at, url, query"
            " FROM articles ORDER BY published_at, id"
        )
        return [_article(row) for row in rows]


def _article(row: tuple) -> Article:
    id, title, outlet, domain, published_at, url, query = row
    return Article(id, title, outlet, domain, datetime.fromisoformat(published_at), url, query)
