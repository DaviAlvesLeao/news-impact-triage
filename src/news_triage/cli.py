"""Command line: `news-triage`."""

import argparse
import json
import time
from collections import Counter
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import httpx

from news_triage import terminal
from news_triage.adapters.google_news import GoogleNews
from news_triage.adapters.store import SampleExists, Store
from news_triage.application.collect import QUERIES, CollectReport, collect, weekly_windows
from news_triage.application.labelling import Labelling, Round
from news_triage.domain.models import Split
from news_triage.domain.sampling import (
    TEST_WEEKS,
    TRAIN_WEEKS,
    NotEnoughStories,
    draw_sample,
    extend_test,
)
from news_triage.domain.stories import SAME_STORY, borderline_pairs, group_stories

MIN_TEST_NEGATIVES = 60
TEST_EXTENSION = 20


def main(
    argv: list[str] | None = None,
    *,
    client: httpx.Client | None = None,
    sleep: Callable[[float], None] = time.sleep,
    today: date | None = None,
    read_key: Callable[[], str] | None = None,
) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    today = today or datetime.now(UTC).date()
    store = Store(args.data / "news.db")

    if args.command == "sample":
        return _SAMPLE_ACTIONS[args.action](store, args)
    if args.command == "label":
        return _label(store, args, read_key or terminal.read_key)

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
    actions.add_parser("extend-test", help="add 20 to the test while it has few negatives")
    draw.add_argument("--seed", type=int, required=True)
    for action in (check, draw):
        action.add_argument("--end", type=date.fromisoformat, required=True, help="not included")
        action.add_argument("--threshold", type=float, default=SAME_STORY)
    pairs.add_argument("--low", type=float, default=0.25)
    pairs.add_argument("--high", type=float, default=0.45)

    actions = commands.add_parser("label", help="label headlines by hand").add_subparsers(
        dest="action", required=True
    )
    for round in Round:
        actions.add_parser(round, help=f"label the {round} round")
    actions.add_parser("status", help="progress of each round")
    actions.add_parser("export", help="copy the labels to data/labels")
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


def _sample_extend_test(store: Store, args: argparse.Namespace) -> int:
    manifest = _read_manifest(args.data)
    labelling = _labelling(store, manifest)
    if labelling is None:
        return 1
    done, total = labelling.progress()[Round.MAIN]
    if done < total:
        print(f"Finish the main round first: {done}/{total}.")
        return 1
    negatives = labelling.test_negatives()
    if negatives >= MIN_TEST_NEGATIVES:
        print(f"The test has {negatives} negatives. Nothing to add.")
        return 0
    items = extend_test(
        group_stories(store.articles(), manifest["story_threshold"]),
        store.sample(),
        date.fromisoformat(manifest["end"]),
        seed=manifest["seed"] + len(manifest["test_extensions"]) + 1,
        count=TEST_EXTENSION,
    )
    if not items:
        print(f"The test has {negatives} negatives and there are no stories left to add.")
        return 1
    store.add_to_sample(items)
    manifest["test_extensions"].append({"added": len(items), "negatives_before": negatives})
    _write_manifest(args.data, manifest)
    print(f"The test had {negatives} negatives. Added {len(items)} headlines to the main round.")
    return 0


_SAMPLE_ACTIONS = {
    "check": _sample_check,
    "draw": _sample_draw,
    "pairs": _sample_pairs,
    "extend-test": _sample_extend_test,
}


def _label(store: Store, args: argparse.Namespace, read_key: Callable[[], str]) -> int:
    labelling = _labelling(store, _read_manifest(args.data))
    if labelling is None:
        return 1
    if args.action == "status":
        for round, (done, total) in labelling.progress().items():
            print(f"{round:12} {done:3}/{total}")
        print(f"Negatives in the test: {labelling.test_negatives()}")
        return 0
    if args.action == "export":
        return _export_labels(store, args.data / "labels")

    round = Round(args.action)
    done, total = labelling.progress()[round]
    if done < total and not labelling.queue(round):
        print(_NOT_OPEN[round])
        return 1
    terminal.label_round(labelling, round, read_key)
    return 0


_NOT_OPEN = {
    Round.MAIN: "Finish the calibration round first: news-triage label calibration",
    Round.AGREEMENT: "Nothing yet. A headline opens seven days after its main label.",
}


def _labelling(store: Store, manifest: dict | None) -> Labelling | None:
    if manifest is None:
        print("There is no sample yet. Run: news-triage sample draw")
        return None
    return Labelling(store, lambda: datetime.now(UTC), manifest["seed"])


def _export_labels(store: Store, folder: Path) -> int:
    folder.mkdir(parents=True, exist_ok=True)
    items = {item.article.id: item for item in store.sample()}
    for round in Round:
        lines = [
            json.dumps(
                {
                    "id": id,
                    "title": items[id].article.title,
                    "split": items[id].split,
                    "label": label,
                    "labelled_at": at.isoformat(),
                },
                ensure_ascii=False,
            )
            for id, (label, at) in store.labels(round).items()
        ]
        (folder / f"{round}.jsonl").write_text("".join(f"{line}\n" for line in lines), "utf-8")
        print(f"{round}: {len(lines)} labels")
    return 0


def _unfinished(store: Store, end: date) -> int:
    return len(set(weekly_windows(QUERIES, end)) - store.done_windows())


def _print_shortage(error: NotEnoughStories) -> None:
    print(f"Not enough stories: {error}. Usable stories per week:")
    for week, count in error.per_week.items():
        print(f"{week}  {count:4}")


def _read_manifest(data: Path) -> dict | None:
    path = data / "sample-manifest.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def _write_manifest(data: Path, manifest: dict) -> None:
    text = json.dumps(manifest, indent=2) + "\n"
    (data / "sample-manifest.json").write_text(text, encoding="utf-8")
