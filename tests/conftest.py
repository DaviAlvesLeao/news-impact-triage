from datetime import UTC, datetime

import pytest

from news_triage.adapters.store import Store
from news_triage.domain.models import Article


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "news.db")


@pytest.fixture
def make_article():
    def make(id, title=None, day="2026-09-08", outlet="O Povo", query="Enel"):
        published = datetime.fromisoformat(day).replace(hour=7, tzinfo=UTC)
        return Article(
            id, title or f"Notícia {id}", outlet, "opovo.com.br", published, "https://x", query
        )

    return make
