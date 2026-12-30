"""What the project talks about: articles, labels and the train/test split."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class Label(StrEnum):
    NOT_RELEVANT = "not_relevant"
    NEGATIVE = "negative"
    NEUTRAL = "neutral"
    POSITIVE = "positive"


class Split(StrEnum):
    TRAIN = "train"
    TEST = "test"


@dataclass(frozen=True)
class Article:
    id: str
    title: str
    outlet: str
    outlet_domain: str
    published_at: datetime
    url: str
    query: str
