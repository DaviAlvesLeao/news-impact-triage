from collections import Counter
from datetime import UTC, date, datetime, timedelta

import pytest

from news_triage.domain.models import Article, Split
from news_triage.domain.sampling import NotEnoughStories, draw_sample, extend_test

END = date(2026, 12, 28)
START = END - timedelta(weeks=26)
CUTOFF = END - timedelta(weeks=10)


def article(id, day, title=None):
    published = datetime(day.year, day.month, day.day, 7, tzinfo=UTC)
    # A word of its own keeps every generated headline different from the others.
    return Article(id, title or f"x{id}", "O Povo", "opovo.com.br", published, "u", "Enel")


def stories_per_week(count, weeks=26, start=START):
    return [
        [article(f"{w:02}{n:03}", start + timedelta(weeks=w, days=n % 7))]
        for w in range(weeks)
        for n in range(count)
    ]


def split_of(sample, split):
    return [item for item in sample if item.split is split]


def test_draws_300_for_training_and_200_for_test_evenly_by_week():
    sample = draw_sample(stories_per_week(30), END, seed=1)
    train = Counter(item.week for item in split_of(sample, Split.TRAIN))
    test = Counter(item.week for item in split_of(sample, Split.TEST))
    assert sum(train.values()) == 300
    assert len(train) == 16 and set(train.values()) == {18, 19}
    assert len(test) == 10 and set(test.values()) == {20}


def test_the_seed_decides_the_draw():
    stories = stories_per_week(30)
    assert draw_sample(stories, END, seed=1) == draw_sample(stories, END, seed=1)
    assert draw_sample(stories, END, seed=1) != draw_sample(stories, END, seed=2)


def test_takes_one_article_per_story_and_not_always_the_first():
    stories = [[*s, article(f"{s[0].id}b", s[0].published_at.date())] for s in stories_per_week(25)]
    ids = [item.article.id for item in draw_sample(stories, END, seed=1)]
    assert len({id.removesuffix("b") for id in ids}) == 500
    assert any(id.endswith("b") for id in ids) and not all(id.endswith("b") for id in ids)


def test_all_training_articles_come_before_all_test_articles():
    sample = draw_sample(stories_per_week(30), END, seed=1)
    latest = max(i.article.published_at for i in split_of(sample, Split.TRAIN))
    assert (
        latest.date()
        < CUTOFF
        <= min(i.article.published_at for i in split_of(sample, Split.TEST)).date()
    )


def small_draw(stories, train=1, test=1):
    return draw_sample(stories, END, seed=1, train_size=train, test_size=test)


def test_a_story_that_crosses_the_cutoff_is_left_out():
    crossing = [article("a", CUTOFF - timedelta(days=1)), article("b", CUTOFF)]
    stories = [crossing, [article("t", START)], [article("z", CUTOFF)]]
    assert {i.article.id for i in small_draw(stories)} == {"t", "z"}
    with pytest.raises(NotEnoughStories):
        small_draw(stories, train=2)


def test_training_near_the_cutoff_must_not_resemble_the_test():
    title = "Justiça reconhece falhas no apagão"
    test_story = [article("z", CUTOFF + timedelta(days=1), title)]
    near = [article("near", CUTOFF - timedelta(days=5), title)]
    far = [article("far", CUTOFF - timedelta(days=10), title)]
    with pytest.raises(NotEnoughStories):
        small_draw([near, test_story])
    assert {i.article.id for i in small_draw([far, test_story])} == {"far", "z"}


def test_a_weak_week_is_filled_from_the_same_side():
    stories = stories_per_week(30)
    weak = [s for s in stories if s[0].id < "00005" or s[0].id >= "01"]
    sample = draw_sample(weak, END, seed=1)
    per_week = Counter(item.week for item in sample)
    assert per_week[START] == 5
    assert len(split_of(sample, Split.TRAIN)) == 300
    assert len(split_of(sample, Split.TEST)) == 200


def test_too_few_stories_stops_with_the_count_per_week():
    with pytest.raises(NotEnoughStories) as error:
        draw_sample(stories_per_week(10), END, seed=1)
    assert len(error.value.per_week) == 26
    assert set(error.value.per_week.values()) == {10}


def test_articles_outside_the_period_are_ignored():
    outside = [[article("before", START - timedelta(days=1))], [article("after", END)]]
    with pytest.raises(NotEnoughStories):
        small_draw(outside)


def test_extending_the_test_never_repeats_a_story():
    stories = stories_per_week(21)
    sample = draw_sample(stories, END, seed=1)
    extra = extend_test(stories, sample, END, seed=1, count=20)
    assert len(extra) == 10  # 21 stories in each of 10 weeks, 200 already drawn
    assert all(i.split is Split.TEST and i.week >= CUTOFF for i in extra)
    assert not {i.article.id for i in extra} & {i.article.id for i in sample}
    assert len(extend_test(stories, sample, END, seed=1, count=4)) == 4
