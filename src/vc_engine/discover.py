"""Find the team/people page of a fund site.

prune.py deliberately drops nav/header/footer text to save tokens, which also drops
the menu links that point at /team or /people. So links are harvested from the RAW html
here, before pruning, and ranked with transparent rules (no LLM)."""
from __future__ import annotations

import re
from html.parser import HTMLParser
from urllib.parse import urldefrag, urljoin, urlparse


class _Links(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[tuple[str, str]] = []
        self._href: str | None = None
        self._text: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self._href = dict(attrs).get("href")
            self._text = []

    def handle_data(self, data):
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._href is not None:
            self.links.append((self._href, " ".join("".join(self._text).split())))
            self._href = None


def harvest_links(html: str, base_url: str) -> list[tuple[str, str]]:
    p = _Links()
    p.feed(html)
    seen, out = set(), []
    for href, text in p.links:
        if not href or href.startswith(("mailto:", "tel:", "javascript:", "#")):
            continue
        url = urldefrag(urljoin(base_url, href.strip()))[0]
        u = urlparse(url)
        url = u._replace(scheme=u.scheme.lower(), netloc=u.netloc.lower()).geturl()
        if url not in seen:
            seen.add(url)
            out.append((url, text))
    return out


def _host(u: str) -> str:
    return urlparse(u).netloc.lower().removeprefix("www.")


STRONG = re.compile(r"(^|[/_-])(team|our-team|the-team|people|our-people|partners|"
                    r"leadership|who-we-are|meet-the-team|investment-team|professionals)([/_.-]|$)", re.I)
WEAK = re.compile(r"(^|[/_-])(about|about-us|firm|company|contact)([/_.-]|$)", re.I)
TEXT_STRONG = re.compile(r"^(our )?(team|people|partners|leadership|meet the team|the team)$", re.I)
BAD = re.compile(r"(blog|news|press|portfolio|insights|podcast|careers|jobs|login|privacy|terms|"
                 r"\.pdf$|\.(jpg|png)$|/tag/|/category/)", re.I)


def rank_team_links(links: list[tuple[str, str]], site_url: str, limit: int = 2) -> list[str]:
    host, scored = _host(site_url), []
    for url, text in links:
        if _host(url) != host or BAD.search(urlparse(url).path):
            continue
        path = urlparse(url).path
        s = 0
        if STRONG.search(path): s += 3
        if TEXT_STRONG.match(text.strip()): s += 3
        if WEAK.search(path): s += 1
        if s and path.strip("/"):
            scored.append((s, len(path), url))
    scored.sort(key=lambda t: (-t[0], t[1]))
    return [u for _, _, u in scored[:limit]]
