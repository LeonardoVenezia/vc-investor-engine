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
import socket
import threading
import time
import urllib.parse
import urllib.error
import urllib.request
import urllib.robotparser
from dataclasses import dataclass, field
from pathlib import Path

from vc_engine.discover import harvest_links
from vc_engine.prune import THIN_PRUNE_CHARS, content_hash, prune_html

# urllib's robots.txt reader has no timeout of its own; without this one dead host can hang a run.
socket.setdefaulttimeout(20)

DEFAULT_UA = "vc-investor-engine/0.1 (research; contact: leovenezia@outlook.com.ar)"
MIN_HOST_DELAY_S = 2.0
_robots: dict[str, urllib.robotparser.RobotFileParser] = {}
_last_hit: dict[str, float] = {}
_gate = threading.Lock()


def set_host_delay(seconds: float) -> None:
    """Widen (or narrow) the per-host spacing for a whole run."""
    global MIN_HOST_DELAY_S
    MIN_HOST_DELAY_S = max(0.0, float(seconds))


def _host_slot(host: str) -> None:
    """Reserve this host's next request slot, atomically.

    The old check-then-set let two workers read the same stale timestamp and fire
    together, which is how a batch of 366 sites produced 76 HTTP 429s at 16 workers.
    """
    while True:
        with _gate:
            now = time.monotonic()
            wait = MIN_HOST_DELAY_S - (now - _last_hit.get(host, 0.0))
            if wait <= 0:
                _last_hit[host] = now
                return
        time.sleep(min(wait, 1.0))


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


class _Redirect308(urllib.request.HTTPRedirectHandler):
    """Python 3.10's urllib does not follow 308; many sites answer robots.txt with one."""
    def http_error_308(self, req, fp, code, msg, headers):
        return self.http_error_302(req, fp, code, msg, headers)

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # urllib only whitelists 301/302/303/307; 308 behaves like 307 (same method, permanent).
        return super().redirect_request(req, fp, 307 if code == 308 else code, msg, headers, newurl)


_opener = urllib.request.build_opener(_Redirect308)


def _load_robots(url: str, user_agent: str) -> urllib.robotparser.RobotFileParser:
    """Fetch robots.txt ourselves (the stdlib reader has no timeout, no 308, and treats any
    unparsed file as 'disallow everything', which wrongly blocked sites that allow crawling).
    Rules follow RFC 9309: 2xx parse; 401/403 and 5xx = disallow all (conservative);
    other 4xx = no robots file = allowed; network error = allowed but logged by the caller."""
    u = urllib.parse.urlparse(url)
    robots_url = f"{u.scheme.lower()}://{u.netloc.lower()}/robots.txt"
    rp = urllib.robotparser.RobotFileParser()
    try:
        req = urllib.request.Request(robots_url, headers={"User-Agent": user_agent})
        with _opener.open(req, timeout=15) as resp:
            rp.parse(resp.read(500_000).decode("utf-8", errors="replace").splitlines())
    except urllib.error.HTTPError as err:
        if err.code in (401, 403) or err.code >= 500:
            rp.parse(["User-agent: *", "Disallow: /"])
        else:
            rp.parse([])
    except Exception:
        rp.parse([])
    return rp


def allowed_by_robots(url: str, user_agent: str) -> bool:
    host = _host(url)
    if host not in _robots:
        _robots[host] = _load_robots(url, user_agent)
    return _robots[host].can_fetch(user_agent, url)


def fetch(url: str, user_agent: str = DEFAULT_UA, timeout: int = 30) -> FetchResult:
    if not allowed_by_robots(url, user_agent):
        return FetchResult(url=url, ok=False, error="disallowed by robots.txt")
    _host_slot(_host(url))
    req = urllib.request.Request(url, headers={"User-Agent": user_agent})
    try:
        with _opener.open(req, timeout=timeout) as resp:
            body = resp.read(2_000_000)
            html = body.decode(resp.headers.get_content_charset() or "utf-8", errors="replace")
            text = prune_html(html, base_url=str(resp.url))
            if len(text) < THIN_PRUNE_CHARS:
                alt = prune_html(html, base_url=str(resp.url), drop_boilerplate=False)
                if len(alt) > len(text):
                    text = alt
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


# Each headless Chrome costs ~300 MB; on a 2 GB box more than 2 at once thrashes the machine.
_chrome_slots = threading.Semaphore(2)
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
    _host_slot(_host(url))
    cmd = [exe, "--headless=new", "--disable-gpu", "--no-sandbox", f"--user-agent={user_agent}",
           "--virtual-time-budget=8000", "--dump-dom", url]
    try:
        with _chrome_slots:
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
