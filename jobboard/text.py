"""Small text helpers: turn the API's HTML job descriptions into plain text."""

from __future__ import annotations

import re
from html.parser import HTMLParser

_BLOCK_TAGS = {
    "address", "article", "blockquote", "br", "dd", "div", "dl", "dt",
    "figcaption", "figure", "footer", "h1", "h2", "h3", "h4", "h5", "h6",
    "header", "hr", "li", "main", "nav", "ol", "p", "pre", "section",
    "table", "td", "th", "tr", "ul",
}
_SKIP_TAGS = {"script", "style"}

_TAG_RE = re.compile(r"<[^>]+>")
_SPACE_RE = re.compile(r"[ \t\f\v\u00a0]+")


class _PlainTextExtractor(HTMLParser):
    """Collect text nodes, turning block-level tags into line breaks."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _SKIP_TAGS:
            self._skip_depth += 1
        elif tag in _BLOCK_TAGS:
            self._parts.append("\n")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _BLOCK_TAGS:
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in _SKIP_TAGS:
            if self._skip_depth:
                self._skip_depth -= 1
        elif tag in _BLOCK_TAGS:
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip_depth:
            self._parts.append(data)

    @property
    def text(self) -> str:
        return "".join(self._parts)


def _collapse(value: str) -> str:
    """Collapse runs of spaces and blank lines while keeping paragraphs."""
    lines = []
    for raw_line in value.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = _SPACE_RE.sub(" ", raw_line).strip()
        if line:
            lines.append(line)
    return "\n".join(lines)


def _extract(value: str) -> str:
    """Run one HTML pass over `value` and return the text nodes."""
    parser = _PlainTextExtractor()
    try:
        parser.feed(value)
        parser.close()
        return parser.text
    except Exception:  # pragma: no cover - HTMLParser is very forgiving
        return _TAG_RE.sub(" ", value)


def strip_html(value: str | None) -> str:
    """Return readable plain text for an HTML fragment.

    >>> strip_html("<p>Hello <b>world</b></p><p>Second &amp; last</p>")
    'Hello world\\nSecond & last'
    """
    if not value:
        return ""
    if "<" not in value and "&" not in value:
        return _collapse(value)

    text = _collapse(_extract(value))
    if "<" in text:
        # Some feeds escape their markup twice, so "&lt;p&gt;" arrives as a
        # literal "<p>" after the first pass. One more pass clears it.
        text = _collapse(_extract(text))
    return text


def shorten(value: str, limit: int, suffix: str = "...") -> str:
    """Shorten a single-line string to at most `limit` characters."""
    value = " ".join(value.split())
    if len(value) <= limit:
        return value
    return value[: max(0, limit - len(suffix))].rstrip() + suffix
