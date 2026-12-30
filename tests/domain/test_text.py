from news_triage.domain.text import normalize_title, story_words


def test_normalize_ignores_case_accents_and_punctuation():
    assert normalize_title("  Justiça VÊ falhas: Enel! ") == "justica ve falhas enel"


def test_story_words_drop_common_words_and_company_name():
    assert story_words("Justiça reconhece falhas da Enel em SP") == {"justic", "reconh", "falhas"}


def test_story_words_keep_numbers():
    assert "160" in story_words("Ceará registrou 160 mil raios")
