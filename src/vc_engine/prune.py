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
HEADING_TAGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
HEADING_MARK = "## "      # a line starting with this is a heading, not content
INLINE_TAGS = {"small", "span", "b", "strong", "em", "i", "u", "sup", "sub", "abbr"}
TAG_SKIP = {"nav", "footer"}  # boilerplate by definition, class or not
# Closing one of these ends a visual block: two lines inside the same block belong together,
# two lines in different blocks do not. That is the difference between "Ana Ruiz" followed by
# her role and "Ana Ruiz" followed by a role that belongs to somebody else's column.
LINE_BREAK = "\x01"   # a new line inside the same block
BLOCK_BREAK = "\x02"  # end of a visual block
CONTAINER_TAGS = {"div", "section", "article", "li", "tr", "td", "th", "aside", "header", "footer"}
BLOCK_TAGS = {
    "p", "div", "section", "article", "main", "li", "ul", "ol", "table", "tr",
    "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "figcaption", "td", "th",
    "br", "hr", "label", "dt", "dd",
}


# Bumped whenever the pruned text representation changes. Hashes are only comparable within one
# version: maintain re-baselines instead of reporting a site change on the first pass after a bump.
PRUNE_VERSION = 4
THIN_PRUNE_CHARS = 300
KEEP_RATIO = 0.0      # whole-page rescue to the unfiltered text; 0 = off, the block logic below
                      # covers the cases that needed it, without letting nav and footers back in
MIN_BLOCK_SHARE = 0.10  # a class-matched block this big (share of the page) is content, not chrome
# A class-matched block is also content when it looks like one, whatever its size: a "team"
# heading, an email, or a "Name Surname, Role" line. Nav strips and cookie banners have none.
BLOCK_SIGNAL_HEADING = re.compile(r"team|people|about|leadership|who we are|contact|equipo|nosotros", re.IGNORECASE)
BLOCK_SIGNAL_PERSON = re.compile(
    r"[A-Z][\w'-]+(?:\s+[A-Z][\w'-]+)+\s*,\s*(?:Managing|General|Founding|Partner|Principal|Associate|"
    r"Analyst|Director|Vice|Head|Chief|Founder|Socio|Directora?|Socia?|Analista)\b")
BLOCK_SIGNAL_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]{2,}")


class _Pruner(HTMLParser):
    """Stack-based pruner.

    Suppression is tracked per open element, so a skipped region ends exactly where its
    element ends. The earlier counter version drifted on void tags (img, br, input): every
    <img> inside a header bumped the counter without a matching close, and from there the
    rest of the page was thrown away. That silently cost us whole team pages.
    """

    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link",
            "meta", "param", "source", "track", "wbr"}

    def __init__(self, drop_boilerplate: bool = True, total_chars: int = 0,
                 min_block_share: float = MIN_BLOCK_SHARE, block_signals: bool = True) -> None:
        super().__init__(convert_charrefs=True)
        self.drop_boilerplate = drop_boilerplate
        self.total_chars = total_chars
        self.min_block_share = min_block_share
        self.block_signals = block_signals
        # Text of a class-matched block is buffered, not dropped: at the end we keep it when it
        # is big enough to be content (a team list inside a "sidebar" wrapper) instead of chrome.
        # table rows are kept as one line ("name | role"): the pairing of a person with their
        # title is structural information that flattening throws away.
        self._row: list[str] | None = None
        self._cell: list[str] | None = None
        self._buf: list[str] | None = None
        self._buf_depth = 0
        self._buf_signal = False
        self._buf_heading = 0
        self._in_heading = False
        self.parts: list[str] = []
        self._tags: list[str] = []
        self._supp: list[bool] = []
        self._anchor_href: str | None = None
        self._anchor_text: list[str] = []
        # script/style text must die even inside a buffered block or a table cell: the buffer and
        # cell paths return before the suppression check, and a Squarespace page put 234k chars
        # of CSS and JS into the text the model saw (firma 307).
        self._drop = 0
        # La marca de encabezado se pone UNA vez por encabezado. Antes se ponía por cada trozo de
        # texto, y un nombre partido por etiquetas en línea salía "## Daniel## Portillo": el modelo
        # lo citaba como "Daniel Portillo", la cita no coincidía y el contrato descartaba a la
        # persona. Medido en firmas caras que devolvían cero (1058, 808, 723).
        self._heading_marked = False

    def _suppressed(self) -> bool:
        return bool(self._supp) and self._supp[-1]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in DROP_TAGS:
            self._drop += 1
        if tag in HEADING_TAGS:
            self._in_heading = True
        if tag in INLINE_TAGS:
            self.parts.append(" ")
        if tag == "tr":
            self._row = []
        elif tag in ("td", "th"):
            self._cell = []
        if tag in self.VOID:
            return
        parent = self._suppressed()
        skip = tag in DROP_TAGS or (tag in TAG_SKIP and self.drop_boilerplate)
        if self._buf is not None:
            self._buf_depth += 1
            if tag in ("h1", "h2", "h3", "h4"):
                self._buf_heading += 1
            return
        if not skip and not parent and self.drop_boilerplate:
            attr = dict(attrs)
            classes = attr.get("class") or ""
            role = attr.get("role") or ""
            if bool(SKIP_CLASSES.search(classes)) or role in ("navigation", "banner", "contentinfo"):
                self._buf = []
                self._buf_depth = 1
                return
        self._tags.append(tag)
        self._supp.append(parent or skip)
        if parent or skip:
            return
        if tag == "a":
            self._anchor_href = dict(attrs).get("href") or None
            self._anchor_text = []
        elif tag in BLOCK_TAGS:
            self.parts.append(LINE_BREAK)

    def handle_endtag(self, tag: str) -> None:
        if tag in DROP_TAGS and self._drop:
            self._drop -= 1
        if tag in HEADING_TAGS:
            self._in_heading = False
            self._heading_marked = False
            self.parts.append(LINE_BREAK)    # the heading stays with the block it introduces
        if tag in INLINE_TAGS:
            self.parts.append(" ")           # keep "Grace Kim<small>Principal</small>" readable
        if tag in ("td", "th") and self._cell is not None:
            cell = " ".join(" ".join(self._cell).split())
            if self._row is not None:
                self._row.append(cell)
            self._cell = None
            return
        if tag == "tr" and self._row is not None:
            cells = [c for c in self._row if c]
            if cells:
                self.parts.append("\n" + " | ".join(cells) + "\n")
            self._row = None
            return
        if self._buf is not None:
            self._buf_depth -= 1
            if tag in ("h1", "h2", "h3", "h4") and self._buf_heading:
                self._buf_heading -= 1
            if self._buf_depth > 0:
                return
            block = " ".join(" ".join(self._buf).split())
            signal = self.block_signals and (self._buf_signal or bool(
                BLOCK_SIGNAL_PERSON.search(block) or BLOCK_SIGNAL_EMAIL.search(block)))
            self._buf = None
            self._buf_signal = False
            self._buf_heading = 0
            if block and (signal or len(block) >= self.min_block_share * max(self.total_chars, 1)):
                self.parts.append("\n" + block + "\n")
            return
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
        elif tag in CONTAINER_TAGS:
            self.parts.append(BLOCK_BREAK)
        elif tag in BLOCK_TAGS:
            self.parts.append(LINE_BREAK)

    def handle_data(self, data: str) -> None:
        if self._drop:
            return
        if self._in_heading and data.strip() and not self._heading_marked:
            self.parts.append(HEADING_MARK)
            self._heading_marked = True
        if self._cell is not None:
            self._cell.append(data)
            return
        if self._buf is not None:
            self._buf.append(data)
            if self._buf_heading and BLOCK_SIGNAL_HEADING.search(data):
                self._buf_signal = True
            return
        if self._suppressed():
            return
        if self._anchor_href is not None:
            self._anchor_text.append(data)
        else:
            self.parts.append(data)




def prune_html(html: str, base_url: str | None = None, drop_boilerplate: bool = True,
               keep_ratio: float = KEEP_RATIO, min_block_share: float = MIN_BLOCK_SHARE,
               block_signals: bool = True) -> str:
    """Raw HTML -> dense text. Relative links resolve against base_url.

    drop_boilerplate=False keeps nav/menu/header blocks. Use it as a fallback when the
    aggressive pass leaves almost nothing: a wrapper div whose class happens to contain
    "menu" or "header" otherwise swallows the entire page, team section included.
    """
    def run(drop: bool, total: int = 0) -> str:
        parser = _Pruner(drop, total_chars=total, min_block_share=min_block_share,
                         block_signals=block_signals)
        parser.feed(html)
        parser.close()
        text = unescape("".join(parser.parts))
        # adjacent block tags emit a break on both open and close; collapse those first, then
        # turn a container boundary into a blank line (the block separator)
        text = re.sub(re.escape(LINE_BREAK) + "+", LINE_BREAK, text)
        text = text.replace(BLOCK_BREAK, LINE_BREAK * 2)
        lines = [" ".join(line.split()) for line in text.split(LINE_BREAK)]
        # blank lines are block separators and are kept (one at most)
        kept: list[str] = []
        for ln in lines:
            if ln:
                kept.append(ln)
            elif kept and kept[-1] != "":
                kept.append("")
        out = "\n".join(kept).strip()
        return _absolutize(out, base_url) if base_url else out

    full = run(False)
    if not drop_boilerplate:
        return full
    text = run(True, total=len(full))
    # Relative, not absolute: a short page must still get its chrome removed, and a page whose
    # wrapper class ate the body must not lose the body.
    if len(text) < keep_ratio * len(full):
        text = full
    return text


def _absolutize(text: str, base_url: str) -> str:
    from urllib.parse import urljoin

    def repl(match: re.Match[str]) -> str:
        return f"<{urljoin(base_url, match.group(1))}>"

    return re.sub(r"<(/[^>]+)>", repl, text)


def content_hash(text: str) -> str:
    """Stable hash of pruned content; unchanged pages skip re-extraction."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
