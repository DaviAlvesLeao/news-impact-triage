from datetime import UTC, datetime, timedelta

from news_triage.domain.models import Article
from news_triage.domain.stories import group_stories, similarity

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
