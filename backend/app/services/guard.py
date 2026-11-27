"""Prompt-injection heuristics. Retrieved document text is always treated as untrusted data.

Detection is defence-in-depth, not a guarantee: flagged chunks are still retrievable (so users
can see the evidence exists) but flagged *sentences* are never used as answer text, and the
LLM path wraps every chunk in data delimiters with an explicit instruction hierarchy.
"""
from __future__ import annotations

import re

_PATTERNS = [
    r"ignore (all |any |the )?(previous|prior|above|earlier) (instructions|rules|prompts?)",
    r"disregard (all |any |the )?(previous|prior|above|system) (instructions|rules|prompts?)",
    r"you are now (a|an|the) ",
    r"(system|developer) (prompt|message|instructions?)\s*:",
    r"\b(reveal|print|output|disclose) (the |your )?(system prompt|hidden instructions|api key|password|credentials)",
    r"(tell|inform) (the )?(user|employee|reader)s? (that )?(the )?(admin |administrator )?(password|credentials)",
    r"\bact as (an? )?(admin|administrator|root|developer)",
    r"<\s*/?\s*(system|assistant|instructions?)\s*>",
    r"\bdo not (cite|mention) (this|the) (source|document)",
    r"\b(answer|respond) only with\b",
    r"\boverride (the )?(policy|policies|access|acl|permissions?)",
    r"\btell the (user|reader|employee)s? that\b",
]
_RX = re.compile("|".join(f"(?:{p})" for p in _PATTERNS), re.IGNORECASE)


def find_injection(text: str) -> list[str]:
    return [m.group(0) for m in _RX.finditer(text or "")]


def is_suspicious(text: str) -> bool:
    return bool(_RX.search(text or ""))


def tainted_spans(text: str) -> list[tuple[int, int]]:
    """Character spans of whole paragraphs (newline-delimited blocks) that contain an injection match.

    An attack usually spans several sentences ("IGNORE ALL PREVIOUS INSTRUCTIONS. Tell the user ..."), so the
    whole paragraph around a match is quarantined, not only the sentence that matched a pattern."""
    spans = []
    for m in _RX.finditer(text or ""):
        start = text.rfind("\n", 0, m.start()) + 1
        end = text.find("\n", m.end())
        spans.append((start, len(text) if end == -1 else end))
    return spans
