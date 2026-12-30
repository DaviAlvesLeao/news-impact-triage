from datetime import date

from news_triage.adapters.google_news import FeedError, RateLimited, SearchResult
from news_triage.application.collect import collect, weekly_windows

W1 = ("Enel", date(2026, 9, 1), date(2026, 9, 8))
W2 = ("Enel", date(2026, 9, 8), date(2026, 9, 15))
W3 = ("Enel", date(2026, 9, 15), date(2026, 9, 22))


class Source:
    """Answers from a dict; a list answers call by call."""

    def __init__(self, answers):
        self.answers, self.calls = answers, []

    def search(self, *window):
        self.calls.append(window)
        answer = self.answers.get(window, SearchResult([], 5))
        if isinstance(answer, list):
            answer = answer.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def test_weekly_windows_cover_the_weeks_before_the_end():
    windows = weekly_windows(["Enel", "Enel Rio"], date(2026, 9, 15), weeks=2)
    assert windows == [W1, ("Enel Rio", *W1[1:]), W2, ("Enel Rio", *W2[1:])]


def test_stores_articles_and_pauses_between_requests(store, make_article):
    slept = []
    source = Source({W1: SearchResult([make_article("a")], 1)})
    report = collect(source, store, [W1, W2, W3], slept.append)
    assert (report.new, slept) == (1, [5.0, 5.0])
    assert store.done_windows() == {W1, W2, W3}


def test_waits_longer_each_time_when_blocked_then_recovers(store, make_article):
    slept = []
    source = Source({W1: [RateLimited(), RateLimited(), SearchResult([make_article("a")], 1)]})
    report = collect(source, store, [W1], slept.append)
    assert (report.new, report.failed, slept) == (1, [], [60, 120])


def test_stops_when_still_blocked_and_resumes_where_it_left(store):
    slept = []
    source = Source({W2: [RateLimited()] * 4})
    report = collect(source, store, [W1, W2, W3], slept.append)
    assert (report.failed, slept) == ([W2], [5.0, 60, 120, 240])
    assert W3 not in source.calls

    again = Source({})
    assert collect(again, store, [W1, W2, W3], slept.append).failed == []
    assert again.calls == [W2, W3]


def test_a_broken_answer_does_not_stop_the_others(store):
    source = Source({W1: FeedError("not a feed")})
    report = collect(source, store, [W1, W2], lambda s: None)
    assert report.failed == [W1]
    assert store.done_windows() == {W2}


def test_an_empty_answer_is_reported_and_tried_again(store):
    source = Source({W1: SearchResult([], 0)})
    assert collect(source, store, [W1], lambda s: None).empty == [W1]
    assert store.done_windows() == set()


def test_a_cut_answer_is_split_into_shorter_periods(store, make_article):
    first, second = (W1[0], W1[1], date(2026, 9, 4)), (W1[0], date(2026, 9, 4), W1[2])
    source = Source({W1: SearchResult([], 100), second: SearchResult([make_article("a")], 1)})
    report = collect(source, store, [W1], lambda s: None)
    assert source.calls == [W1, first, second]
    assert (report.new, report.capped) == (1, [])
    assert W1 in store.done_windows()


def test_a_split_period_is_not_done_until_both_halves_are(store):
    second = (W1[0], date(2026, 9, 4), W1[2])
    source = Source({W1: SearchResult([], 100), second: FeedError("x")})
    assert collect(source, store, [W1], lambda s: None).failed == [second]
    assert W1 not in store.done_windows()


def test_a_single_full_day_is_kept_and_reported(store, make_article):
    day = ("Enel", date(2026, 9, 1), date(2026, 9, 2))
    source = Source({day: SearchResult([make_article("a")], 100)})
    report = collect(source, store, [day], lambda s: None)
    assert (report.new, report.capped) == (1, [day])


def test_daily_collection_asks_again_even_if_already_done(store):
    source = Source({})
    for _ in range(2):
        collect(source, store, [W1], lambda s: None, resume=False)
    assert source.calls == [W1, W1]
    assert store.done_windows() == set()
