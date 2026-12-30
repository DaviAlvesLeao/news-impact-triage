"""Draws the headlines to label: spread over the weeks, one per story, split by date."""

import random
from dataclasses import dataclass
from datetime import date, timedelta

from news_triage.domain.models import Article, Split
from news_triage.domain.stories import SAME_STORY, similarity

TRAIN_WEEKS, TEST_WEEKS = 16, 10
TRAIN_SIZE, TEST_SIZE = 300, 200
# Training stories this close to the cutoff are compared with the test: a long-running event
# must not appear on both sides.
BOUNDARY = timedelta(days=7)

Story = list[Article]


class NotEnoughStories(Exception):
    def __init__(self, split: Split, needed: int, per_week: dict[date, int]):
        super().__init__(f"{split}: needs {needed} stories")
        self.split, self.needed, self.per_week = split, needed, per_week


@dataclass(frozen=True)
class SampleItem:
    article: Article
    split: Split
    week: date


def draw_sample(
    stories: list[Story],
    end: date,
    seed: int,
    train_weeks: int = TRAIN_WEEKS,
    test_weeks: int = TEST_WEEKS,
    train_size: int = TRAIN_SIZE,
    test_size: int = TEST_SIZE,
    threshold: float = SAME_STORY,
) -> list[SampleItem]:
    """The most recent `test_weeks` are the test; the `train_weeks` before them, the training."""
    rng = random.Random(seed)
    weeks = _by_week(stories, end, train_weeks, test_weeks, threshold)
    sides = [
        (Split.TRAIN, list(weeks)[:train_weeks], train_size),
        (Split.TEST, list(weeks)[train_weeks:], test_size),
    ]
    sample = []
    for split, side, size in sides:
        available = {week: weeks[week] for week in side}
        if sum(map(len, available.values())) < size:
            raise NotEnoughStories(split, size, {w: len(s) for w, s in weeks.items()})
        drawn = _spread(available, size, rng)
        sample += [SampleItem(rng.choice(story), split, week) for week, story in drawn]
    return sample


def extend_test(
    stories: list[Story],
    sample: list[SampleItem],
    end: date,
    seed: int,
    count: int,
    train_weeks: int = TRAIN_WEEKS,
    test_weeks: int = TEST_WEEKS,
) -> list[SampleItem]:
    """More test items from the same weeks. Returns fewer when the stories run out."""
    rng = random.Random(seed)
    used = {item.article.id for item in sample}
    weeks = _by_week(stories, end, train_weeks, test_weeks)
    left = [
        (week, story)
        for week in list(weeks)[train_weeks:]
        for story in weeks[week]
        if not any(article.id in used for article in story)
    ]
    chosen = rng.sample(left, min(count, len(left)))
    return [SampleItem(rng.choice(story), Split.TEST, week) for week, story in chosen]


def _by_week(
    stories: list[Story],
    end: date,
    train_weeks: int,
    test_weeks: int,
    threshold: float = SAME_STORY,
) -> dict[date, list[Story]]:
    """Usable stories, under the week of their first article. Weeks are in order."""
    total = train_weeks + test_weeks
    start = end - timedelta(weeks=total)
    cutoff = end - timedelta(weeks=test_weeks)
    weeks: dict[date, list[Story]] = {start + timedelta(weeks=n): [] for n in range(total)}
    for story in stories:
        days = [article.published_at.date() for article in story]
        crosses = min(days) < cutoff <= max(days)
        if min(days) >= start and max(days) < end and not crosses:
            weeks[start + timedelta(weeks=(min(days) - start).days // 7)].append(story)

    test_titles = [
        a.title for week, found in weeks.items() if week >= cutoff for story in found for a in story
    ]
    last_week = cutoff - BOUNDARY
    if last_week in weeks:
        weeks[last_week] = [
            story
            for story in weeks[last_week]
            if not any(similarity(a.title, t) >= threshold for a in story for t in test_titles)
        ]
    return weeks


def _spread(
    available: dict[date, list[Story]], size: int, rng: random.Random
) -> list[tuple[date, Story]]:
    """An equal share per week. What a weak week lacks comes from the others."""
    share, extra = divmod(size, len(available))
    larger = set(rng.sample(sorted(available), extra))
    drawn, left = [], []
    for week, stories in available.items():
        shuffled = [(week, story) for story in rng.sample(stories, len(stories))]
        quota = share + (week in larger)
        drawn += shuffled[:quota]
        left += shuffled[quota:]
    return drawn + rng.sample(left, size - len(drawn))
