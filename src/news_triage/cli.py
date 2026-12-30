"""Command line: `news-triage`."""

import argparse
import json
import time
from collections import Counter
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import httpx

from news_triage.adapters.google_news import GoogleNews
from news_triage.adapters.store import SampleExists, Store
from news_triage.application.collect import QUERIES, CollectReport, collect, weekly_windows
from news_triage.domain.models import Split
from news_triage.domain.sampling import (
    TEST_WEEKS,
    TRAIN_WEEKS,
    NotEnoughStories,
    draw_sample,
)
from news_triage.domain.stories import SAME_STORY, borderline_pairs, group_stories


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

    if args.command == "sample":
        return _SAMPLE_ACTIONS[args.action](store, args)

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

    actions = commands.add_parser("sample", help="choose what to label").add_subparsers(
        dest="action", required=True
    )
    check = actions.add_parser("check", help="count stories per week, changing nothing")
    draw = actions.add_parser("draw", help="draw the sample, once")
    pairs = actions.add_parser("pairs", help="headline pairs near the same-story limit")
    draw.add_argument("--seed", type=int, required=True)
    for action in (check, draw):
        action.add_argument("--end", type=date.fromisoformat, required=True, help="not included")
        action.add_argument("--threshold", type=float, default=SAME_STORY)
    pairs.add_argument("--low", type=float, default=0.25)
    pairs.add_argument("--high", type=float, default=0.45)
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


def _sample_check(store: Store, args: argparse.Namespace) -> int:
    articles = store.articles()
    stories = group_stories(articles, args.threshold)
    print("Week         Articles  Stories")
    for _, start, end in weekly_windows(["any"], args.end):
        in_week = [a for a in articles if start <= a.published_at.date() < end]
        first_in_week = [s for s in stories if start <= s[0].published_at.date() < end]
        print(f"{start}  {len(in_week):8}  {len(first_in_week):7}")
    print(f"Total        {len(articles):8}  {len(stories):7}")
    gaps = _unfinished(store, args.end)
    if gaps:
        print(f"Collection is not finished: {gaps} periods are missing.")
    try:
        draw_sample(stories, args.end, seed=0, threshold=args.threshold)
    except NotEnoughStories as error:
        _print_shortage(error)
        return 1
    print("There are enough stories.")
    return 1 if gaps else 0


def _sample_draw(store: Store, args: argparse.Namespace) -> int:
    if gaps := _unfinished(store, args.end):
        print(f"Collection is not finished: {gaps} periods are missing. Run the backfill again.")
        return 1
    stories = group_stories(store.articles(), args.threshold)
    try:
        items = draw_sample(stories, args.end, args.seed, threshold=args.threshold)
        store.save_sample(items)
    except NotEnoughStories as error:
        _print_shortage(error)
        return 1
    except SampleExists:
        print("A sample already exists. It was not changed.")
        return 1
    counts = Counter(item.split for item in items)
    _write_manifest(
        args.data,
        {
            "start": str(args.end - timedelta(weeks=TRAIN_WEEKS + TEST_WEEKS)),
            "cutoff": str(args.end - timedelta(weeks=TEST_WEEKS)),
            "end": str(args.end),
            "seed": args.seed,
            "story_threshold": args.threshold,
            "train": counts[Split.TRAIN],
            "test": counts[Split.TEST],
            "test_extensions": [],
        },
    )
    print(f"Drawn: {counts[Split.TRAIN]} for training and {counts[Split.TEST]} for test.")
    return 0


def _sample_pairs(store: Store, args: argparse.Namespace) -> int:
    for score, a, b in borderline_pairs(store.articles(), args.low, args.high, limit=40):
        print(f"{score:.2f}  {a.title}\n      {b.title}\n")
    return 0


_SAMPLE_ACTIONS = {"check": _sample_check, "draw": _sample_draw, "pairs": _sample_pairs}


def _unfinished(store: Store, end: date) -> int:
    return len(set(weekly_windows(QUERIES, end)) - store.done_windows())


def _print_shortage(error: NotEnoughStories) -> None:
    print(f"Not enough stories: {error}. Usable stories per week:")
    for week, count in error.per_week.items():
        print(f"{week}  {count:4}")


def _write_manifest(data: Path, manifest: dict) -> None:
    text = json.dumps(manifest, indent=2) + "\n"
    (data / "sample-manifest.json").write_text(text, encoding="utf-8")
