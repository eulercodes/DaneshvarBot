"""Text normalisation used to detect duplicates in the public catalog."""

from __future__ import annotations

import re
import unicodedata

_HONORIFICS = {
    "dr",
    "prof",
    "professor",
    "assoc",
    "associate",
    "assist",
    "assistant",
    "mr",
    "mrs",
    "ms",
    "eng",
    "ing",
    "doc",
    "pd",
    "habil",
    "phd",
}
_PUNCT = re.compile(r"[\.,;:()\[\]\"'`]")
_SPACES = re.compile(r"\s+")


def _base(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "").casefold()
    text = _PUNCT.sub(" ", text)
    return _SPACES.sub(" ", text).strip()


def norm_person(name: str) -> str:
    """Casefold, drop punctuation and leading honorifics ('Dr. Ada  Lovelace' == 'ada lovelace')."""
    tokens = _base(name).split(" ")
    while len(tokens) > 1 and tokens[0] in _HONORIFICS:
        tokens.pop(0)
    return " ".join(t for t in tokens if t)


def norm_org(name: str) -> str:
    """Normalise a university name ('The University of  Tehran' == 'university of tehran')."""
    text = _base(name)
    if text.startswith("the "):
        text = text[4:]
    return text


def norm_country(name: str) -> str:
    return _base(name)
