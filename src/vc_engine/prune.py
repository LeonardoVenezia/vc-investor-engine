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
TAG_SKIP = {"nav", "footer"}  # boilerplate by definition, class or not
BLOCK_TAGS = {
    "p", "div", "section", "article", "main", "li", "ul", "ol", "table", "tr",
    "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "figcaption", "td", "th",
    "br", "hr", "label", "dt", "dd",
}


class _Pruner(HTMLParser):
    """Stack-based pruner.

    Suppression is tracked per open element, so a skipped region ends exactly where its
    element ends. The earlier counter version drifted on void tags (img, br, input): every
    <img> inside a header bumped the counter without a matching close, and from there the
    rest of the page was thrown away. That silently cost us whole team pages.
    """

    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link",
            "meta", "param", "source", "track", "wbr"}

    def __init__(self, drop_boilerplate: bool = True) -> None:
        super().__init__(convert_charrefs=True)
        self.drop_boilerplate = drop_boilerplate
        self.parts: list[str] = []
        self._tags: list[str] = []
        self._supp: list[bool] = []
        self._anchor_href: str | None = None
        self._anchor_text: list[str] = []

    def _suppressed(self) -> bool:
        return bool(self._supp) and self._supp[-1]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self.VOID:
            return
        parent = self._suppressed()
        skip = tag in DROP_TAGS or (tag in TAG_SKIP and self.drop_boilerplate)
        if not skip and not parent and self.drop_boilerplate:
            attr = dict(attrs)
            classes = attr.get("class") or ""
            role = attr.get("role") or ""
            skip = bool(SKIP_CLASSES.search(classes)) or role in ("navigation", "banner", "contentinfo")
        self._tags.append(tag)
        self._supp.append(parent or skip)
        if parent or skip:
            return
        if tag == "a":
            self._anchor_href = dict(attrs).get("href") or None
            self._anchor_text = []
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.VOID or tag not in self._tags:
            return
        while self._tags:
            t = self._tags.pop()
            was = self._supp.pop()
            if t == tag:
                break
        if was:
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
        if self._suppressed():
            return
        if self._anchor_href is not None:
            self._anchor_text.append(data)
        else:
            self.parts.append(data)


THIN_PRUNE_CHARS = 300


def prune_html(html: str, base_url: str | None = None, drop_boilerplate: bool = True) -> str:
    """Raw HTML -> dense text. Relative links resolve against base_url.

    drop_boilerplate=False keeps nav/menu/header blocks. Use it as a fallback when the
    aggressive pass leaves almost nothing: a wrapper div whose class happens to contain
    "menu" or "header" otherwise swallows the entire page, team section included.
    """
    parser = _Pruner(drop_boilerplate)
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
