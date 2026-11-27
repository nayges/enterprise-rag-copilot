"""Document parsing: plain text, Markdown, HTML and PDF -> normalised text."""
from __future__ import annotations

import html
import io
import re
import unicodedata

SUPPORTED_EXTENSIONS = {".txt": "text/plain", ".md": "text/markdown", ".html": "text/html", ".htm": "text/html", ".pdf": "application/pdf"}


class ParseError(ValueError):
    pass


def _normalise(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    # Drop control and zero-width characters often used to hide instructions.
    text = re.sub(r"[\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff]", "", text)
    text = "".join(ch for ch in text if ch in "\n\t" or unicodedata.category(ch)[0] != "C")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _html_to_text(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", raw)
    raw = re.sub(r"(?is)<!--.*?-->", " ", raw)
    raw = re.sub(r"(?i)<h([1-6])[^>]*>", lambda m: "\n\n" + "#" * int(m.group(1)) + " ", raw)
    raw = re.sub(r"(?i)</?(p|div|li|br|tr|h[1-6])[^>]*>", "\n", raw)
    raw = re.sub(r"<[^>]+>", " ", raw)
    return html.unescape(raw)


def extension_of(filename: str) -> str:
    m = re.search(r"(\.[A-Za-z0-9]+)$", filename or "")
    return m.group(1).lower() if m else ""


def parse_document(filename: str, data: bytes) -> tuple[str, str]:
    """Return (mime_type, text). Raises ParseError for unsupported or unreadable files."""
    ext = extension_of(filename)
    if ext not in SUPPORTED_EXTENSIONS:
        raise ParseError(f"Unsupported file type '{ext or 'none'}'. Supported: {', '.join(sorted(SUPPORTED_EXTENSIONS))}")
    mime = SUPPORTED_EXTENSIONS[ext]
    if ext == ".pdf":
        if not data.startswith(b"%PDF"):
            raise ParseError("File does not look like a PDF")
        try:
            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(data))
            text = "\n\n".join((page.extract_text() or "") for page in reader.pages)
        except Exception as exc:  # pypdf raises many exception types
            raise ParseError(f"Could not read PDF: {type(exc).__name__}") from exc
    else:
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ParseError("Text files must be UTF-8 encoded") from exc
        if ext in (".html", ".htm"):
            text = _html_to_text(text)
    text = _normalise(text)
    if len(text) < 20:
        raise ParseError("Document contains no extractable text")
    return mime, text
