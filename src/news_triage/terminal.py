"""Labels headlines in the terminal, one key each."""

import sys
import termios
import tty
from collections import deque
from collections.abc import Callable

from news_triage.application.labelling import Labelling, Round
from news_triage.domain.models import Label

KEYS = {
    "1": Label.NOT_RELEVANT,
    "2": Label.NEGATIVE,
    "3": Label.NEUTRAL,
    "4": Label.POSITIVE,
}
_HELP = "1 not relevant   2 negative   3 neutral   4 positive   |   u undo   s skip   q quit"


def read_key() -> str:
    """One key press, without Enter. Ctrl+C still works."""
    if not sys.stdin.isatty():
        return sys.stdin.read(1) or "q"
    settings = termios.tcgetattr(sys.stdin)
    try:
        tty.setcbreak(sys.stdin)
        return sys.stdin.read(1)
    finally:
        termios.tcsetattr(sys.stdin, termios.TCSADRAIN, settings)


def label_round(labelling: Labelling, round: Round, read_key: Callable[[], str]) -> None:
    """Every answer is saved at once, so quitting at any point loses nothing."""
    waiting = deque(labelling.queue(round))
    answered = []
    while waiting:
        item = waiting[0]
        done, total = labelling.progress()[round]
        print(f"\n[{done}/{total}]  {item.article.title}\n{_HELP}")
        while (key := read_key()) not in KEYS and key not in ("u", "s", "q"):
            pass
        if key in KEYS:
            labelling.answer(item.article.id, round, KEYS[key])
            print(f"-> {KEYS[key].replace('_', ' ')}")
            answered.append(waiting.popleft())
        elif key == "s":
            waiting.rotate(-1)
        elif key == "u" and answered:
            waiting.appendleft(answered.pop())
        elif key == "q":
            return
    print("\nNothing left to label in this round.")
