"""Everything the project remembers, in one SQLite file."""

import sqlite3
from datetime import date, datetime
from pathlib import Path

from news_triage.application.ports import Window
from news_triage.domain.models import Article, Label, Split
from news_triage.domain.sampling import SampleItem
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
CREATE TABLE IF NOT EXISTS sample (
    article_id TEXT PRIMARY KEY REFERENCES articles (id),
    split TEXT NOT NULL,
    week TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS labels (
    id INTEGER PRIMARY KEY,
    article_id TEXT NOT NULL REFERENCES sample (article_id),
    round TEXT NOT NULL,
    label TEXT NOT NULL,
    labelled_at TEXT NOT NULL
);
"""


class SampleExists(Exception):
    """A sample was already drawn. Drawing another would invalidate its labels."""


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
            f"SELECT {_ARTICLE_COLUMNS} FROM articles ORDER BY published_at, id"
        )
        return [_article(row) for row in rows]

    def save_sample(self, items: list[SampleItem]) -> None:
        if self.sample():
            raise SampleExists
        self.add_to_sample(items)

    def add_to_sample(self, items: list[SampleItem]) -> None:
        with self._db:
            self._db.executemany(
                "INSERT INTO sample VALUES (?, ?, ?)",
                [(item.article.id, item.split, item.week.isoformat()) for item in items],
            )

    def sample(self) -> list[SampleItem]:
        rows = self._db.execute(
            f"SELECT split, week, {_ARTICLE_COLUMNS}"
            " FROM sample JOIN articles ON id = article_id ORDER BY sample.rowid"
        )
        return [
            SampleItem(_article(row), Split(split), date.fromisoformat(week))
            for split, week, *row in rows
        ]

    def add_label(self, item_id: str, round: str, label: str, at: datetime) -> None:
        """Labels are only added. A correction is a newer row."""
        with self._db:
            self._db.execute(
                "INSERT INTO labels (article_id, round, label, labelled_at) VALUES (?, ?, ?, ?)",
                (item_id, round, label, at.isoformat()),
            )

    def labels(self, round: str) -> dict[str, tuple[Label, datetime]]:
        """The latest label of each item."""
        rows = self._db.execute(
            "SELECT article_id, label, labelled_at FROM labels WHERE round = ? ORDER BY id",
            (round,),
        )
        return {id: (Label(label), datetime.fromisoformat(at)) for id, label, at in rows}

    def label_history(self, item_id: str, round: str) -> list[Label]:
        rows = self._db.execute(
            "SELECT label FROM labels WHERE article_id = ? AND round = ? ORDER BY id",
            (item_id, round),
        )
        return [Label(label) for (label,) in rows]


_ARTICLE_COLUMNS = "id, title, outlet, outlet_domain, published_at, url, query"


def _article(row) -> Article:
    id, title, outlet, domain, published_at, url, query = row
    return Article(id, title, outlet, domain, datetime.fromisoformat(published_at), url, query)
