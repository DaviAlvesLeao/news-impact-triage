from datetime import UTC, date, datetime, timedelta

import pytest

from news_triage.adapters.store import Store
from news_triage.application.labelling import Labelling, Round
from news_triage.domain.models import Label, Split
from news_triage.domain.sampling import SampleItem

NOW = datetime(2027, 1, 4, 12, tzinfo=UTC)


class Clock:
    def __init__(self):
        self.now = NOW

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def labelling(store, make_article, clock):
    articles = [make_article(f"{n:03}") for n in range(500)]
    store.save_window("Enel", date(2026, 9, 7), date(2026, 9, 14), "done", articles)
    store.save_sample(
        [
            SampleItem(a, Split.TRAIN if n < 300 else Split.TEST, date(2026, 9, 7))
            for n, a in enumerate(articles)
        ]
    )
    return Labelling(store, clock, seed=1)


def label_all(labelling, round, label=Label.NEUTRAL):
    items = labelling.queue(round)
    for item in items:
        labelling.answer(item.article.id, round, label)
    return items


def ids(items):
    return {item.article.id for item in items}


def test_calibration_is_50_training_items(labelling):
    queue = labelling.queue(Round.CALIBRATION)
    assert len(queue) == 50
    assert {item.split for item in queue} == {Split.TRAIN}


def test_main_opens_after_calibration_with_every_item_mixed(labelling):
    assert labelling.queue(Round.MAIN) == []
    calibration = label_all(labelling, Round.CALIBRATION)
    main = labelling.queue(Round.MAIN)
    assert len(main) == 500
    assert ids(calibration) < ids(main)
    assert {item.split for item in main[:50]} == {Split.TRAIN, Split.TEST}


def test_an_answer_leaves_the_queue_and_the_order_stays(labelling):
    label_all(labelling, Round.CALIBRATION)
    before = labelling.queue(Round.MAIN)
    labelling.answer(before[0].article.id, Round.MAIN, Label.NEGATIVE)
    assert labelling.queue(Round.MAIN) == before[1:]


def test_agreement_opens_seven_days_after_each_main_label(labelling, clock):
    calibration = label_all(labelling, Round.CALIBRATION)
    label_all(labelling, Round.MAIN)
    clock.now = NOW + timedelta(days=6, hours=23)
    assert labelling.queue(Round.AGREEMENT) == []
    clock.now = NOW + timedelta(days=7)
    agreement = labelling.queue(Round.AGREEMENT)
    assert len(agreement) == 50
    assert {item.split for item in agreement} == {Split.TRAIN}
    assert not ids(agreement) & ids(calibration)


def test_a_new_answer_replaces_the_old_one_and_history_keeps_both(labelling, store):
    item = labelling.queue(Round.CALIBRATION)[0].article.id
    labelling.answer(item, Round.CALIBRATION, Label.POSITIVE)
    labelling.answer(item, Round.CALIBRATION, Label.NEGATIVE)
    assert store.labels(Round.CALIBRATION) == {item: (Label.NEGATIVE, NOW)}
    assert store.label_history(item, Round.CALIBRATION) == [Label.POSITIVE, Label.NEGATIVE]


def test_an_item_outside_the_round_is_refused(labelling):
    test_item = next(i for i in labelling.sample if i.split is Split.TEST)
    with pytest.raises(ValueError):
        labelling.answer(test_item.article.id, Round.CALIBRATION, Label.NEUTRAL)


def test_answers_survive_reopening(labelling, tmp_path):
    item = labelling.queue(Round.CALIBRATION)[0].article.id
    labelling.answer(item, Round.CALIBRATION, Label.POSITIVE)
    assert Store(tmp_path / "news.db").labels(Round.CALIBRATION)[item][0] is Label.POSITIVE


def test_progress_counts_each_round(labelling):
    item = labelling.queue(Round.CALIBRATION)[0].article.id
    labelling.answer(item, Round.CALIBRATION, Label.POSITIVE)
    assert labelling.progress() == {
        Round.CALIBRATION: (1, 50),
        Round.MAIN: (0, 500),
        Round.AGREEMENT: (0, 50),
    }


def test_negatives_are_counted_only_in_the_test(labelling):
    label_all(labelling, Round.CALIBRATION, Label.NEGATIVE)
    main = labelling.queue(Round.MAIN)
    for split in Split:
        item = next(i for i in main if i.split is split)
        labelling.answer(item.article.id, Round.MAIN, Label.NEGATIVE)
    assert labelling.test_negatives() == 1
