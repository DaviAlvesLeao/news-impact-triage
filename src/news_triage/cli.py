"""Command line: `news-triage`."""

import argparse
import time
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import httpx

from news_triage.adapters.google_news import GoogleNews
from news_triage.adapters.store import Store
from news_triage.application.collect import QUERIES, CollectReport, collect, weekly_windows


def main(
    argv: list[str] | None = None,
    *,
    client: httpx.Client | None = None,
    sleep: Callable[[float], None] = time.sleep,
    today: date | None = None,
) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    today = today or datetime.now(UTC).date()
    store = Store(args.data / "news.db")

    source = GoogleNews(client or httpx.Client(timeout=20))
    if args.action == "backfill":
        if args.end > today:
            parser.error("--end must not be after today: unfinished days would look complete")
        report = collect(source, store, weekly_windows(QUERIES, args.end), sleep)
    else:
        days = (today - timedelta(days=1), today + timedelta(days=1))
        report = collect(source, store, [(q, *days) for q in QUERIES], sleep, resume=False)
    return _print_report(report)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="news-triage")
    parser.add_argument("--data", type=Path, default=Path("data"), help="data folder")
    commands = parser.add_subparsers(dest="command", required=True)

    actions = commands.add_parser("collect", help="collect headlines").add_subparsers(
        dest="action", required=True
    )
    backfill = actions.add_parser("backfill", help="the 26 weeks before a date")
    backfill.add_argument("--end", type=date.fromisoformat, required=True, help="not included")
    actions.add_parser("daily", help="yesterday and today")
    return parser


def _print_report(report: CollectReport) -> int:
    print(f"New articles: {report.new}")
    for name, windows in [
        ("Failed", report.failed),
        ("Empty", report.empty),
        ("Possibly cut at 100 items", report.capped),
    ]:
        for query, start, end in windows:
            print(f"{name}: {query!r} from {start} to {end}")
    if report.blocked:
        print("The source is still blocking. Run the same command later to continue.")
    return 1 if report.failed else 0
