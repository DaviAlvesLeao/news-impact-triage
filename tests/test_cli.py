import json
from datetime import date, timedelta
from pathlib import Path

import httpx
import pytest

from news_triage.adapters.store import Store
from news_triage.application.collect import QUERIES, weekly_windows
from news_triage.cli import main
from news_triage.domain.models import Label

FEED = (Path(__file__).parent / "fixtures" / "google_news.xml").read_bytes()


@pytest.fixture
def run(tmp_path):
    def run(*args, status=200, seen=None, read_key=None):
        def handler(request):
            if seen is not None:
                seen.append(request.url.params["q"])
            return httpx.Response(status, content=FEED)

        return main(
            ["--data", str(tmp_path), *args],
            client=httpx.Client(transport=httpx.MockTransport(handler)),
            sleep=lambda seconds: None,
            today=date(2026, 12, 29),
            read_key=read_key,
        )

    return run


def test_backfill_asks_four_queries_for_each_of_26_weeks(run, capsys):
    seen = []
    assert run("collect", "backfill", "--end", "2026-12-28", seen=seen) == 0
    assert len(seen) == 104
    assert seen[0] == "Enel after:2026-06-29 before:2026-07-06"
    assert {q.split(" after")[0] for q in seen} == {
        "Enel",
        "Enel Ceará",
        "Enel São Paulo",
        "Enel Rio",
    }
    assert "New articles: 3" in capsys.readouterr().out


def test_backfill_refuses_days_that_are_not_over(run):
    with pytest.raises(SystemExit):
        run("collect", "backfill", "--end", "2026-12-30")


def test_daily_covers_yesterday_and_today(run):
    seen = []
    run("collect", "daily", seen=seen)
    assert seen[0] == "Enel after:2026-12-28 before:2026-12-30"
    assert len(seen) == 4


def test_a_failure_gives_a_non_zero_exit(run, capsys):
    assert run("collect", "daily", status=500) == 1
    assert "Failed" in capsys.readouterr().out


def fill(tmp_path, make_article, per_week=25, windows=True):
    """A finished collection with `per_week` unrelated stories in each of the 26 weeks."""
    store = Store(tmp_path / "news.db")
    for n, (query, start, end) in enumerate(weekly_windows(QUERIES, date(2026, 12, 28))):
        articles = [
            make_article(f"{n}-{i}", f"x{n}y{i}", day=str(start + timedelta(days=i % 7)))
            for i in range(per_week if query == "Enel" else 0)
        ]
        store.save_window(query, start, end, "done" if windows else "failed", articles)
    return store


DRAW = ("sample", "draw", "--end", "2026-12-28", "--seed", "7")


def test_draw_saves_the_sample_and_a_manifest_without_headlines(run, tmp_path, make_article):
    store = fill(tmp_path, make_article)
    assert run(*DRAW) == 0
    assert len(store.sample()) == 500
    text = (tmp_path / "sample-manifest.json").read_text()
    assert json.loads(text) == {
        "start": "2026-06-29",
        "cutoff": "2026-10-19",
        "end": "2026-12-28",
        "seed": 7,
        "story_threshold": 0.4,
        "train": 300,
        "test": 200,
        "test_extensions": [],
    }


def test_draw_refuses_an_unfinished_collection(run, tmp_path, make_article, capsys):
    store = fill(tmp_path, make_article, windows=False)
    assert run(*DRAW) == 1
    assert store.sample() == []
    assert "104 periods" in capsys.readouterr().out


def test_draw_twice_keeps_the_first_sample(run, tmp_path, make_article):
    store = fill(tmp_path, make_article)
    run(*DRAW)
    first = store.sample()
    assert run(*DRAW[:-1], "8") == 1
    assert store.sample() == first
    assert json.loads((tmp_path / "sample-manifest.json").read_text())["seed"] == 7


def test_check_counts_stories_and_changes_nothing(run, tmp_path, make_article, capsys):
    store = fill(tmp_path, make_article, per_week=10)
    assert run("sample", "check", "--end", "2026-12-28") == 1
    out = capsys.readouterr().out
    assert "2026-06-29" in out and "Not enough stories" in out
    assert store.sample() == []


def test_pairs_prints_both_headlines(run, tmp_path, make_article, capsys):
    store = Store(tmp_path / "news.db")
    pair = [make_article("a", "alfa beta gama delta"), make_article("b", "alfa beta mundo novo")]
    store.save_window("Enel", date(2026, 9, 7), date(2026, 9, 14), "done", pair)
    assert run("sample", "pairs") == 0
    out = capsys.readouterr().out
    assert "0.33" in out and "alfa beta gama delta" in out and "alfa beta mundo novo" in out


def keys(text):
    return iter(text).__next__


@pytest.fixture
def drawn(run, tmp_path, make_article):
    store = fill(tmp_path, make_article)
    run(*DRAW)
    return store


def test_labelling_shows_only_the_headline(run, drawn, capsys):
    capsys.readouterr()
    run("label", "calibration", read_key=keys("1q"))
    out = capsys.readouterr().out
    first = drawn.sample()[0].article
    assert any(item.article.title in out for item in drawn.sample())
    for hidden in (first.outlet, first.url, "2026-", "train", "test"):
        assert hidden not in out


def test_keys_label_undo_skip_and_quit(run, drawn):
    # negative, wrong key, skip, neutral, undo, positive, quit
    assert run("label", "calibration", read_key=keys("2xs3u4q")) == 0
    labels = [label for label, _ in drawn.labels("calibration").values()]
    assert labels == [Label.NEGATIVE, Label.POSITIVE]


def test_undo_reaches_an_answer_before_a_skip(run, drawn):
    run("label", "calibration", read_key=keys("2su4q"))
    assert [label for label, _ in drawn.labels("calibration").values()] == [Label.POSITIVE]


def test_a_skipped_headline_comes_back_at_the_end(run, drawn):
    run("label", "calibration", read_key=keys("s" + "3" * 50))
    assert len(drawn.labels("calibration")) == 50


def test_main_explains_that_calibration_comes_first(run, drawn, capsys):
    assert run("label", "main", read_key=keys("")) == 1
    assert "calibration" in capsys.readouterr().out


def test_labelling_without_a_sample_explains_what_to_do(run, capsys):
    assert run("label", "calibration", read_key=keys("")) == 1
    assert "sample draw" in capsys.readouterr().out


def test_status_and_export(run, drawn, tmp_path, capsys):
    run("label", "calibration", read_key=keys("22q"))
    assert run("label", "status") == 0
    assert "calibration    2/50" in capsys.readouterr().out
    assert run("label", "export") == 0
    lines = (tmp_path / "labels" / "calibration.jsonl").read_text().splitlines()
    assert len(lines) == 2
    assert json.loads(lines[0])["label"] == "negative"


def test_extending_needs_every_label_first(run, drawn):
    assert run("sample", "extend-test") == 1
    assert len(drawn.sample()) == 500


def test_extends_the_test_while_negatives_are_few(run, drawn, tmp_path):
    for round in ("calibration", "main"):
        run("label", round, read_key=lambda: "3")
    assert run("sample", "extend-test") == 0
    assert len(drawn.sample()) == 520
    manifest = json.loads((tmp_path / "sample-manifest.json").read_text())
    assert manifest["test_extensions"] == [{"added": 20, "negatives_before": 0}]
    run("label", "main", read_key=lambda: "3")
    assert len(drawn.labels("main")) == 520


def test_does_not_extend_with_enough_negatives(run, drawn):
    for round in ("calibration", "main"):
        run("label", round, read_key=lambda: "2")
    assert run("sample", "extend-test") == 0
    assert len(drawn.sample()) == 500
