from datetime import date
from pathlib import Path

import httpx
import pytest

from news_triage.cli import main

FEED = (Path(__file__).parent / "fixtures" / "google_news.xml").read_bytes()


@pytest.fixture
def run(tmp_path):
    def run(*args, status=200, seen=None):
        def handler(request):
            if seen is not None:
                seen.append(request.url.params["q"])
            return httpx.Response(status, content=FEED)

        return main(
            ["--data", str(tmp_path), *args],
            client=httpx.Client(transport=httpx.MockTransport(handler)),
            sleep=lambda seconds: None,
            today=date(2026, 12, 29),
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
