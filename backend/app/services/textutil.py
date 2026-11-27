"""Tokenisation helpers shared by the hashing embedder, lexical scoring and the extractive answerer."""
from __future__ import annotations

import re

STOPWORDS = frozenset("""
a about above after again against all am an and any are as at be because been before being below between both but by
can could did do does doing down during each few for from further had has have having he her here hers herself him
himself his how i if in into is it its itself just me more most my myself no nor not now of off on once only or other
our ours ourselves out over own same she should so some such than that the their theirs them themselves then there
these they this those through to too under until up very was we were what when where which while who whom why will
with would you your yours yourself yourselves tell please know need get may us also many much per via within without
""".split())

_TOKEN = re.compile(r"[a-z0-9]+(?:[-'][a-z0-9]+)*")
_SENT = re.compile(r"[^.!?\n]+(?:[.!?]+|$)")


def stem(word: str) -> str:
    """Very small suffix-stripping stemmer (deterministic, dependency-free)."""
    if len(word) <= 3:
        return word
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("ied") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith(("ches", "shes", "sses", "xes", "zes")):
        return word[:-2]
    for suf in ("ational", "ization", "ments", "ment", "ings", "ing", "edly", "ed", "ly"):
        if word.endswith(suf) and len(word) - len(suf) >= 3:
            word = word[: -len(suf)]
            break
    else:
        if word.endswith("s") and not word.endswith(("ss", "us", "is")):
            word = word[:-1]
    # "approved" -> "approv" and "approve" -> "approv": drop a trailing e consistently
    if word.endswith("e") and len(word) > 4:
        word = word[:-1]
    return word


def tokens(text: str) -> list[str]:
    return [t for t in _TOKEN.findall((text or "").lower())]


def content_terms(text: str) -> list[str]:
    """Lower-cased, stemmed, stop-word-free terms."""
    return [stem(t.replace("'", "")) for t in tokens(text) if t not in STOPWORDS and len(t) > 1]


def sentences(text: str) -> list[tuple[int, int]]:
    """Return (start, end) spans of sentences / list items in `text`."""
    spans = []
    for m in _SENT.finditer(text):
        raw = m.group(0)
        if not raw.strip():
            continue
        lead = len(raw) - len(raw.lstrip(" -*\t"))
        s, e = m.start() + lead, m.end() - (len(raw) - len(raw.rstrip()))
        if e - s >= 3:
            spans.append((s, e))
    return spans
