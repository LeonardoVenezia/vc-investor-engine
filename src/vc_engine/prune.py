"""HTML pruning: turn a raw page into dense text for LLM extraction.

Measured cost benchmarks (docs/research-scraping-2026.md) show this step is the
single biggest lever on extraction cost: stripping scripts, styles, nav and
boilerplate cuts ~65% of tokens before the model sees anything. Stdlib only.

The output keeps what extraction schemas need from fund sites: headings,
paragraphs, list items, table cells as lines, and links as `text <url>` so the
LLM can return LinkedIn/email/contact URLs as data.
"""

from __future__ import annotations

import hashlib
import re
from html import unescape
from html.parser import HTMLParser

DROP_TAGS = {"script", "style", "noscript", "svg", "canvas", "template", "iframe"}
SKIP_CLASSES = re.compile(
    r"nav|menu|footer|header|cookie|banner|popup|modal|sidebar|newsletter|subscribe",
    re.IGNORECASE,
)
BLOCK_TAGS = {
    "p", "div", "section", "article", "main", "li", "ul", "ol", "table", "tr",
    "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "figcaption", "td", "th",
    "br", "hr", "label", "dt", "dd",
}


class _Pruner(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._drop_depth = 0
        self._skip_depth = 0
        self._anchor_href: str | None = None
        self._anchor_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self._drop_depth:
            self._drop_depth += int(tag in DROP_TAGS)
            return
        if tag in DROP_TAGS:
            self._drop_depth = 1
            return
        attr = dict(attrs)
        classes = attr.get("class") or ""
        role = attr.get("role") or ""
        if self._skip_depth:
            self._skip_depth += 1
            return
        if SKIP_CLASSES.search(classes) or role in ("navigation", "banner", "contentinfo"):
            self._skip_depth = 1
            return
        if tag == "a":
            self._anchor_href = attr.get("href") or None
            self._anchor_text = []
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if self._drop_depth:
            self._drop_depth -= 1
            return
        if self._skip_depth:
            self._skip_depth -= 1
            return
        if tag == "a":
            text = " ".join("".join(self._anchor_text).split())
            href = self._anchor_href or ""
            if text and href and not href.startswith(("#", "javascript:")):
                self.parts.append(f"{text} <{href}>")
            elif text:
                self.parts.append(text)
            self._anchor_href = None
            self._anchor_text = []
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._drop_depth or self._skip_depth:
            return
        if self._anchor_href is not None:
            self._anchor_text.append(data)
        else:
            self.parts.append(data)


def prune_html(html: str, base_url: str | None = None) -> str:
    """Raw HTML -> dense text. Relative links resolve against base_url."""
    parser = _Pruner()
    parser.feed(html)
    parser.close()
    text = unescape("".join(parser.parts))
    lines = [" ".join(line.split()) for line in text.split("\n")]
    text = "\n".join(line for line in lines if line)
    if base_url:
        text = _absolutize(text, base_url)
    return text


def _absolutize(text: str, base_url: str) -> str:
    from urllib.parse import urljoin

    def repl(match: re.Match[str]) -> str:
        return f"<{urljoin(base_url, match.group(1))}>"

    return re.sub(r"<(/[^>]+)>", repl, text)


def content_hash(text: str) -> str:
    """Stable hash of pruned content; unchanged pages skip re-extraction."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
