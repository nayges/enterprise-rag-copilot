"""Section-aware chunking that keeps character offsets into the parsed document text."""
from __future__ import annotations

import re
from dataclasses import dataclass

HEADING = re.compile(r"^(#{1,6})\s+(.+)$")


@dataclass(frozen=True)
class ChunkSpan:
    ordinal: int
    section: str
    text: str
    char_start: int
    char_end: int


def chunk_text(text: str, max_chars: int = 900, overlap_chars: int = 120) -> list[ChunkSpan]:
    """Split on headings and paragraphs; pack paragraphs up to `max_chars`.

    Long paragraphs are split on sentence boundaries; a small overlap from the previous
    chunk is kept only inside the same section so citations never straddle sections.
    """
    if max_chars < 200:
        raise ValueError("max_chars must be >= 200")
    # (start, end, section) paragraph spans
    paragraphs: list[tuple[int, int, str]] = []
    section = ""
    for m in re.finditer(r"[^\n]+(?:\n(?!\n)[^\n]+)*", text):
        block = m.group(0).strip()
        if not block:
            continue
        h = HEADING.match(block.split("\n", 1)[0])
        if h:
            section = h.group(2).strip()[:200]
            rest = block.split("\n", 1)[1] if "\n" in block else ""
            if not rest.strip():
                continue
            offset = m.start() + block.index(rest)
            paragraphs.append((offset, offset + len(rest), section))
        else:
            start = m.start() + (len(m.group(0)) - len(m.group(0).lstrip()))
            paragraphs.append((start, start + len(block), section))

    # Split oversized paragraphs at sentence boundaries.
    pieces: list[tuple[int, int, str]] = []
    for start, end, sec in paragraphs:
        if end - start <= max_chars:
            pieces.append((start, end, sec))
            continue
        cur = start
        for sm in re.finditer(r"[^.!?]+[.!?]+(\s+|$)|[^.!?]+$", text[start:end]):
            s_end = start + sm.end()
            if s_end - cur > max_chars and s_end > cur:
                split = start + sm.start()
                if split > cur:
                    pieces.append((cur, split, sec))
                    cur = split
        while end - cur > max_chars:  # no sentence boundary: hard split
            pieces.append((cur, cur + max_chars, sec))
            cur += max_chars
        if end > cur:
            pieces.append((cur, end, sec))

    chunks: list[ChunkSpan] = []
    buf_start = buf_end = None
    buf_sec = ""
    for start, end, sec in pieces:
        if buf_start is not None and (sec != buf_sec or end - buf_start > max_chars):
            chunks.append(_make(text, len(chunks), buf_sec, buf_start, buf_end))
            # overlap only within the same section
            if sec == buf_sec and overlap_chars:
                ov = max(buf_start, buf_end - overlap_chars)
                ws = text.find(" ", ov, buf_end)
                ov = ws + 1 if ws != -1 else ov
                buf_start = ov if end - ov <= max_chars else start
            else:
                buf_start = start
            buf_end, buf_sec = end, sec
        else:
            if buf_start is None:
                buf_start, buf_sec = start, sec
            buf_end = end
    if buf_start is not None:
        chunks.append(_make(text, len(chunks), buf_sec, buf_start, buf_end))
    return chunks


def _make(text: str, ordinal: int, section: str, start: int, end: int) -> ChunkSpan:
    raw = text[start:end]
    lead = len(raw) - len(raw.lstrip())
    trail = len(raw) - len(raw.rstrip())
    return ChunkSpan(ordinal, section, raw.strip(), start + lead, end - trail)
