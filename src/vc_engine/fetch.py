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

from vc_engine.discover import harvest_links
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
                extra={"links": harvest_links(html, str(resp.url))},
            )
    except Exception as exc:  # ladder decision is the caller's: report, don't hide
        return FetchResult(url=url, ok=False, error=f"{type(exc).__name__}: {exc}")


THIN_CHARS = 400  # below this a plain-HTTP page is probably a JavaScript shell


def fetch_rendered(url: str, user_agent: str = DEFAULT_UA, timeout: int = 40) -> FetchResult:
    """Rung 2: headless Chrome renders the page, then the same pruner runs.
    Same robots.txt rule and per-host delay as rung 1."""
    import shutil
    import subprocess
    if not allowed_by_robots(url, user_agent):
        return FetchResult(url=url, ok=False, error="disallowed by robots.txt")
    exe = shutil.which("google-chrome") or shutil.which("chromium")
    if not exe:
        return FetchResult(url=url, ok=False, error="no Chrome/Chromium installed")
    host = _host(url)
    wait = MIN_HOST_DELAY_S - (time.monotonic() - _last_hit.get(host, 0))
    if wait > 0:
        time.sleep(wait)
    _last_hit[host] = time.monotonic()
    cmd = [exe, "--headless=new", "--disable-gpu", "--no-sandbox", f"--user-agent={user_agent}",
           "--virtual-time-budget=8000", "--dump-dom", url]
    try:
        out = subprocess.run(cmd, capture_output=True, timeout=timeout, text=True, errors="replace")
    except subprocess.TimeoutExpired:
        return FetchResult(url=url, ok=False, error="browser timeout")
    html = out.stdout
    if not html.strip():
        return FetchResult(url=url, ok=False, error="browser returned empty DOM")
    text = prune_html(html, base_url=url)
    return FetchResult(url=url, ok=True, status=200, final_url=url, raw_chars=len(html),
                       pruned_text=text, pruned_chars=len(text), hash=content_hash(text),
                       extra={"rendered": True})


def fetch_ladder(url: str, user_agent: str = DEFAULT_UA) -> FetchResult:
    """Plain HTTP first; escalate to the browser only when the plain page came back thin.
    A refusal (robots.txt, 429, 403, 5xx) is NOT a reason to escalate: it is the site asking us
    to stop or slow down, and rendering the same URL in a browser would just route around that.
    Those go back to the caller, which backs off (maintain.py retries the next day)."""
    r = fetch(url, user_agent)
    if not r.ok:
        return r
    if r.pruned_chars >= THIN_CHARS:
        return r
    b = fetch_rendered(url, user_agent)
    if b.ok and b.pruned_chars > r.pruned_chars:
        b.extra["plain_chars"] = r.pruned_chars
        return b
    return r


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
