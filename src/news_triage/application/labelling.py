"""Labelling rounds: which headlines to label, and in which order."""

import hashlib
from collections.abc import Callable
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Protocol

from news_triage.domain.models import Label, Split
from news_triage.domain.sampling import SampleItem

ROUND_SIZE = 50
AGREEMENT_DELAY = timedelta(days=7)


class Round(StrEnum):
    CALIBRATION = "calibration"  # settles the guide, before any label that counts
    MAIN = "main"
    AGREEMENT = "agreement"  # the same headlines a week later, to see if the labels hold


class LabelStore(Protocol):
    def sample(self) -> list[SampleItem]: ...
    def add_label(self, item_id: str, round: str, label: str, at: datetime) -> None: ...
    def labels(self, round: str) -> dict[str, tuple[Label, datetime]]: ...


class Labelling:
    def __init__(self, store: LabelStore, now: Callable[[], datetime], seed: int):
        self._store, self._now = store, now
        self.sample = sorted(store.sample(), key=lambda item: _shuffle_key(seed, item))
        training = [item for item in self.sample if item.split is Split.TRAIN]
        self._items = {
            Round.CALIBRATION: training[:ROUND_SIZE],
            Round.AGREEMENT: training[ROUND_SIZE : 2 * ROUND_SIZE],
            # A second shuffle, or the calibration items would come first again.
            Round.MAIN: sorted(self.sample, key=lambda item: _shuffle_key(seed + 1, item)),
        }

    def queue(self, round: Round) -> list[SampleItem]:
        """What can be labelled now."""
        done = self._store.labels(round)
        left = [item for item in self._items[round] if item.article.id not in done]
        if round is Round.MAIN and self.queue(Round.CALIBRATION):
            return []
        if round is Round.AGREEMENT:
            first = self._store.labels(Round.MAIN)
            latest = self._now() - AGREEMENT_DELAY
            return [
                item
                for item in left
                if item.article.id in first and first[item.article.id][1] <= latest
            ]
        return left

    def answer(self, item_id: str, round: Round, label: Label) -> None:
        if all(item.article.id != item_id for item in self._items[round]):
            raise ValueError(f"{item_id} is not part of the {round} round")
        self._store.add_label(item_id, round, label, self._now())

    def progress(self) -> dict[Round, tuple[int, int]]:
        return {r: (len(self._store.labels(r)), len(self._items[r])) for r in Round}

    def test_negatives(self) -> int:
        labels = self._store.labels(Round.MAIN)
        return sum(
            labels[item.article.id][0] is Label.NEGATIVE
            for item in self.sample
            if item.split is Split.TEST and item.article.id in labels
        )


def _shuffle_key(seed: int, item: SampleItem) -> str:
    """A fixed random order that does not change when the sample grows."""
    return hashlib.sha256(f"{seed}:{item.article.id}".encode()).hexdigest()
