from datetime import date

import pytest

from news_triage.adapters.store import SampleExists, Store
from news_triage.domain.models import Split
from news_triage.domain.sampling import SampleItem

WINDOW = ("Enel", date(2026, 9, 8), date(2026, 9, 15))


def test_articles_survive_reopening(tmp_path, make_article):
    article = make_article("a", "Justiça vê falhas")
    Store(tmp_path / "news.db").save_window(*WINDOW, "done", [article])
    assert Store(tmp_path / "news.db").articles() == [article]


def test_the_same_id_is_stored_once(store, make_article):
    assert store.save_window(*WINDOW, "done", [make_article("a", "Um")]) == 1
    assert store.save_window(*WINDOW, "done", [make_article("a", "Dois")]) == 0
    assert len(store.articles()) == 1


def test_the_same_headline_is_stored_once_per_outlet(store, make_article):
    articles = [
        make_article("a", "Justiça vê falhas"),
        make_article("b", "JUSTICA ve falhas!"),
        make_article("c", "Justiça vê falhas", outlet="G1"),
    ]
    assert store.save_window(*WINDOW, "done", articles) == 2
    assert [a.id for a in store.articles()] == ["a", "c"]


def test_only_finished_windows_are_done(store):
    for query, status in [("A", "done"), ("B", "failed"), ("C", "empty"), ("D", "daily")]:
        store.save_window(query, *WINDOW[1:], status, [])
    assert store.done_windows() == {("A", *WINDOW[1:])}


def test_a_failed_window_can_finish_later(store):
    store.save_window(*WINDOW, "failed", [])
    store.save_window(*WINDOW, "done", [])
    assert store.done_windows() == {WINDOW}


def test_a_sample_is_kept_and_cannot_be_overwritten(store, make_article):
    article = make_article("a")
    store.save_window(*WINDOW, "done", [article])
    items = [SampleItem(article, Split.TEST, date(2026, 9, 7))]
    store.save_sample(items)
    assert store.sample() == items
    with pytest.raises(SampleExists):
        store.save_sample(items)


def test_a_sample_can_grow(store, make_article):
    first, second = make_article("a"), make_article("b")
    store.save_window(*WINDOW, "done", [first, second])
    store.save_sample([SampleItem(first, Split.TEST, date(2026, 9, 7))])
    store.add_to_sample([SampleItem(second, Split.TEST, date(2026, 9, 7))])
    assert [i.article.id for i in store.sample()] == ["a", "b"]
