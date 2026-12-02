"""Fetch layer, rung 1 of the ladder: polite plain-HTTP fetching.

The ladder (docs/architecture.md) escalates only on failure: plain HTTP ->
headless browser -> proxies. This module is the bottom rung, stdlib only.
It enforces robots.txt, a per-host delay, a declared User-Agent, and returns
the pruned content plus its hash so callers can skip unchanged pages.

CLI:
    PYTHONPATH=src python3 -m vc_engine.fetch https://example.com/team \
        --user-agent "vc-investor-engine you@example.com"
"""

from __future__ import annotations

import argparse
import json
import time
import urllib.parse
import urllib.request
import urllib.robotparser
from dataclasses import dataclass, field
from pathlib import Path

from vc_engine.prune import content_hash, prune_html

DEFAULT_UA = "vc-investor-engine/0.1 (research; contact: leovenezia@outlook.com.ar)"
MIN_HOST_DELAY_S = 2.0
_robots: dict[str, urllib.robotparser.RobotFileParser] = {}
_last_hit: dict[str, float] = {}


@dataclass
class FetchResult:
    url: str
    ok: bool
    status: int | None = None
    final_url: str | None = None
    raw_chars: int = 0
    pruned_text: str = ""
    pruned_chars: int = 0
    hash: str = ""
    error: str | None = None
    extra: dict = field(default_factory=dict)


def _host(url: str) -> str:
    return urllib.parse.urlparse(url).netloc.lower()


def allowed_by_robots(url: str, user_agent: str) -> bool:
    host = _host(url)
    if host not in _robots:
        rp = urllib.robotparser.RobotFileParser()
        robots_url = f"{urllib.parse.urlparse(url).scheme}://{host}/robots.txt"
        rp.set_url(robots_url)
        try:
            rp.read()
        except Exception:
            rp.parse([])  # unreachable robots.txt: treat as allowed, stay polite
        _robots[host] = rp
    return _robots[host].can_fetch(user_agent, url)


def fetch(url: str, user_agent: str = DEFAULT_UA, timeout: int = 30) -> FetchResult:
    if not allowed_by_robots(url, user_agent):
        return FetchResult(url=url, ok=False, error="disallowed by robots.txt")
    host = _host(url)
    wait = MIN_HOST_DELAY_S - (time.monotonic() - _last_hit.get(host, 0))
    if wait > 0:
        time.sleep(wait)
    _last_hit[host] = time.monotonic()
    req = urllib.request.Request(url, headers={"User-Agent": user_agent})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read(2_000_000)
            html = body.decode(resp.headers.get_content_charset() or "utf-8", errors="replace")
            text = prune_html(html, base_url=str(resp.url))
            return FetchResult(
                url=url,
                ok=True,
                status=resp.status,
                final_url=str(resp.url),
                raw_chars=len(html),
                pruned_text=text,
                pruned_chars=len(text),
                hash=content_hash(text),
            )
    except Exception as exc:  # ladder decision is the caller's: report, don't hide
        return FetchResult(url=url, ok=False, error=f"{type(exc).__name__}: {exc}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("url")
    ap.add_argument("--user-agent", default=DEFAULT_UA)
    ap.add_argument("--save", type=Path, help="save pruned text to this file")
    args = ap.parse_args()
    result = fetch(args.url, args.user_agent)
    print(json.dumps({
        "url": result.url, "ok": result.ok, "status": result.status,
        "final_url": result.final_url, "raw_chars": result.raw_chars,
        "pruned_chars": result.pruned_chars,
        "reduction": (f"{1 - result.pruned_chars / result.raw_chars:.0%}"
                      if result.raw_chars else None),
        "hash": result.hash[:12], "error": result.error,
    }, indent=2))
    if args.save and result.ok:
        args.save.write_text(result.pruned_text, encoding="utf-8")


if __name__ == "__main__":
    main()
