"""Headline text, reduced to what matters when comparing two headlines."""

import re
import unicodedata

# Portuguese function words, plus terms so common in these headlines that they say nothing
# about which story it is.
_COMMON = """
a ao aos as ate com como da das de do dos e em entre essa esse esta este foi mais mas na nas no
nos o os ou para pela pelas pelo pelos por que se sem ser seu seus sob sobre sua suas um uma apos
enel sp rio
"""
_IGNORED = frozenset(_COMMON.split())
_STEM_LENGTH = 6


def normalize_title(title: str) -> str:
    plain = unicodedata.normalize("NFKD", title.lower()).encode("ascii", "ignore").decode()
    return " ".join(re.findall(r"[a-z0-9]+", plain))


def story_words(title: str) -> frozenset[str]:
    """Distinctive words, cut to a rough stem so "reconhece" matches "reconheceu"."""
    return frozenset(
        word[:_STEM_LENGTH]
        for word in normalize_title(title).split()
        if len(word) > 1 and word not in _IGNORED
    )
