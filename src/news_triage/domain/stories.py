"""Groups headlines from different outlets that report the same event."""

from collections.abc import Iterable
from datetime import timedelta

from news_triage.domain.models import Article
from news_triage.domain.text import story_words

SAME_STORY = 0.40
STORY_WINDOW = timedelta(days=3)


def similarity(a: str, b: str) -> float:
    """Share of distinctive words the two headlines have in common, from 0 to 1."""
    return _overlap(story_words(a), story_words(b))


def group_stories(
    articles: Iterable[Article],
    threshold: float = SAME_STORY,
    window: timedelta = STORY_WINDOW,
) -> list[list[Article]]:
    """Compare each article with the first one of each story.

    Comparing with any member would let A match B and B match C until unrelated events merge.
    """
    stories: list[tuple[frozenset[str], list[Article]]] = []
    for article in sorted(articles, key=lambda a: (a.published_at, a.id)):
        words = story_words(article.title)
        open_stories = (
            (_overlap(words, first_words), story)
            for first_words, story in stories
            if article.published_at - story[0].published_at <= window
        )
        score, best = max(open_stories, key=lambda match: match[0], default=(0.0, None))
        if best is not None and score >= threshold:
            best.append(article)
        else:
            stories.append((words, [article]))
    return [story for _, story in stories]


def _overlap(a: frozenset[str], b: frozenset[str]) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def borderline_pairs(
    articles: Iterable[Article],
    low: float,
    high: float,
    limit: int,
    window: timedelta = STORY_WINDOW,
) -> list[tuple[float, Article, Article]]:
    """Pairs near the limit, for a person to judge. Spread over the range, highest first."""
    ordered = sorted(articles, key=lambda a: (a.published_at, a.id))
    words = [story_words(a.title) for a in ordered]
    pairs = []
    for i, first in enumerate(ordered):
        for j in range(i + 1, len(ordered)):
            if ordered[j].published_at - first.published_at > window:
                break
            score = _overlap(words[i], words[j])
            if low <= score <= high:
                pairs.append((score, first, ordered[j]))
    pairs.sort(key=lambda pair: -pair[0])
    if len(pairs) <= limit:
        return pairs
    return [pairs[round(n * (len(pairs) - 1) / (limit - 1))] for n in range(limit)]
