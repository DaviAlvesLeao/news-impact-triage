from datetime import UTC, datetime, timedelta

from news_triage.domain.models import Article
from news_triage.domain.stories import borderline_pairs, group_stories, similarity

DAY = datetime(2026, 9, 8, 7, tzinfo=UTC)
COURT_SEES = "Justiça vê falhas da Enel em apagão que deixou 2,2 milhões de casas sem luz"
COURT_RULES = "Justiça condena Enel por falhas durante apagão que deixou 2,2 milhões sem energia"


def article(id, title, days=0):
    return Article(id, title, "O Povo", "opovo.com.br", DAY + timedelta(days=days), "u", "Enel")


def ids(stories):
    return [[a.id for a in story] for story in stories]


def test_same_event_on_the_same_day_is_one_story():
    assert ids(group_stories([article("a", COURT_SEES), article("b", COURT_RULES)])) == [["a", "b"]]


def test_similar_headlines_four_days_apart_are_two_stories():
    stories = group_stories([article("a", COURT_SEES), article("b", COURT_RULES, days=4)])
    assert ids(stories) == [["a"], ["b"]]


def test_different_events_are_two_stories():
    stories = group_stories(
        [
            article("a", "Enel Rio leva cinema ao ar livre à Praça São Pedro"),
            article("b", "Furtos de energia crescem 7% na área da Enel Rio"),
        ]
    )
    assert ids(stories) == [["a"], ["b"]]


def test_a_chain_of_resemblance_does_not_merge_different_events():
    a, b, c = "alfa beta gama delta", "beta gama delta epsilon", "gama delta epsilon zeta"
    assert similarity(b, c) >= 0.40 > similarity(a, c)
    stories = group_stories([article("a", a), article("b", b), article("c", c)])
    assert ids(stories) == [["a", "b"], ["c"]]


def test_input_order_does_not_matter():
    items = [
        article("a", COURT_SEES),
        article("b", COURT_RULES, days=1),
        article("c", "Aneel vota"),
    ]
    assert group_stories(items) == group_stories(reversed(items))


def test_headlines_made_only_of_ignored_words_never_match():
    assert similarity("Enel no Rio", "Enel em SP") == 0.0
    assert len(group_stories([article("a", "Enel no Rio"), article("b", "Enel em SP")])) == 2


def test_borderline_pairs_stay_in_the_range_and_in_the_window():
    items = [
        article("a", "alfa beta gama delta"),
        article("b", "alfa beta gama outro"),  # 0.60 with a: above the range
        article("c", "alfa beta mundo novo"),  # 0.33 with a and b
        article("d", "alfa beta mundo velho", days=5),  # 0.33 with a, but too late
    ]
    pairs = borderline_pairs(items, low=0.25, high=0.45, limit=40)
    assert [(a.id, b.id) for _, a, b in pairs] == [("a", "c"), ("b", "c")]


def test_borderline_pairs_are_spread_over_the_whole_range():
    items = [
        article("a", "alfa beta gama delta"),
        article("b", "alfa beta gama delta epsilon"),  # 0.80
        article("c", "alfa beta mundo novo"),  # 0.33 with a, 0.29 with b
    ]
    scores = [round(s, 2) for s, _, _ in borderline_pairs(items, low=0.0, high=1.0, limit=2)]
    assert scores == [0.80, 0.29]
