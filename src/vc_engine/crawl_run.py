"""Resumable bulk run: for each candidate VC firm, fetch the homepage (+ best team page),
extract with the LLM, store the result. Built for a long unattended run:

- resumable: finished firms are rows in `extractions`; re-running skips them
- hard cost ceiling shared by all workers (stops starting new firms once reached)
- polite: robots.txt, per-host delay, a refusal (429/403/robots) is never routed around
- every fetched page is also registered in `pages` (hash baseline) for maintain.py
- errors are stored per firm and never stop the run

CLI:
    PYTHONPATH=src python3 -u -m vc_engine.crawl_run --db data/vc_engine.db \
        --api-key-file KEY --max-cost 5 --workers 6 [--limit 50]
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from vc_engine import extract as ex
from vc_engine import fetch as fetch_mod
from vc_engine.classify import SOCIAL, classify_all
from vc_engine.discover import rank_team_links
from vc_engine.fetch import fetch_ladder
from vc_engine.maintain import ensure as ensure_pages
from vc_engine.maintain import now_iso

PAGE_CHARS = 20000
SCHEMA = """
CREATE TABLE IF NOT EXISTS extractions (
    firm_id INTEGER PRIMARY KEY,
    status TEXT NOT NULL,            -- done | blocked | fetch_failed | extract_failed | error
    data_json TEXT,
    pages_json TEXT,
    cost_usd REAL NOT NULL DEFAULT 0,
    at TEXT NOT NULL,
    note TEXT
);
"""

_lock = threading.Lock()
_spent = 0.0


def candidates(db: Path, conn: sqlite3.Connection,
               buckets: tuple[str, ...] = ("likely_vc", "review")) -> list[dict]:
    done = {r[0] for r in conn.execute("SELECT firm_id FROM extractions")}
    out = [r for r in classify_all(db)
           if r["bucket"] in buckets and r["website"]
           and r["website"].lower().startswith("http") and not SOCIAL.search(r["website"])
           and r["id"] not in done]
    out.sort(key=lambda r: -r["score"])
    return out


def merge(results: list[dict]) -> dict:
    merged: dict = {"team": [], "emails": []}
    for d in results:
        for k in ("firm_name", "description", "stages", "sectors", "geographies", "contact_url",
                  "investor_type", "invests_in_startups"):
            v = d.get(k)
            if v not in (None, "", [], "unknown") and not merged.get(k):
                merged[k] = v
        merged["team"] += [m for m in d.get("team", []) if isinstance(m, dict)]
        merged["emails"] += [e for e in d.get("emails", []) if isinstance(e, str)]
    seen, team = set(), []
    for m in merged["team"]:
        key = (m.get("name") or "").strip().lower()
        if key and key not in seen:
            seen.add(key); team.append(m)
    merged["team"] = team
    merged["emails"] = sorted(set(merged["emails"]))
    if merged.get("investor_type") is None:
        # merge() drops "unknown" so a later page can win; if nothing won, record the
        # honest "unknown" instead of leaving a null that looks like an old schema.
        merged["investor_type"] = "unknown"
    return merged


def process(firm: dict, conn: sqlite3.Connection, key: str, max_cost: float) -> None:
    global _spent
    url = firm["website"].rstrip("/") + "/"
    row = {"firm_id": firm["id"], "status": "error", "data": None, "pages": [], "cost": 0.0, "note": None}
    log: list[dict] = []
    try:
        home = fetch_ladder(url)
        if home.error == "disallowed by robots.txt":
            row.update(status="blocked", note=home.error)
        elif not home.ok:
            row.update(status="fetch_failed", note=home.error)
        else:
            thin = home.pruned_chars < 50   # menu-only homepage: the people are on a sub-page
            pages = {} if thin else {home.final_url or url: home}
            for link in rank_team_links(home.extra.get("links", []), home.final_url or url, limit=2 if thin else 1):
                sub = fetch_ladder(link)
                if sub.ok and sub.pruned_chars >= 50:
                    pages[link] = sub
            if not pages:
                row.update(status="fetch_failed", note=f"empty page ({home.pruned_chars} chars), no usable team/about link")
            results = []
            for page_url, f in pages.items():
                d = ex.extract_page(key, page_url, f.pruned_text[:PAGE_CHARS], log)
                if d:
                    results.append(d)
            if results:
                data = merge(results)
                data["emails"] = ex.clean_emails(data.get("emails", []))
                data["team"], data["_evidence"] = ex.keep_evidenced(
                    data.get("team", []), [f.pruned_text for f in pages.values()])
                row.update(status="done", data=data, pages=list(pages))
            elif pages:
                row.update(status="extract_failed", note="no valid JSON after retry")
            with _lock:
                ensure_pages(conn)
                for page_url, f in pages.items():
                    conn.execute(
                        "INSERT OR REPLACE INTO pages (url, firm_id, tier, content_hash, fetch_method, last_fetched_at, "
                        "last_changed_at, next_due_at, needs_extraction) VALUES (?,?,?,?,?,?,?,?,0)",
                        (page_url, firm["id"], "B", f.hash, "rendered" if f.extra.get("rendered") else "plain",
                         now_iso(), now_iso(), now_iso()))
    except Exception as exc:  # one firm's failure never stops the run
        row.update(status="error", note=f"{type(exc).__name__}: {str(exc)[:200]}")
    cost = sum(e.get("cost_usd_est", 0) for e in log)
    with _lock:
        _spent += cost
        conn.execute("INSERT OR REPLACE INTO extractions (firm_id, status, data_json, pages_json, cost_usd, at, note) "
                     "VALUES (?,?,?,?,?,?,?)",
                     (row["firm_id"], row["status"], json.dumps(row["data"]) if row["data"] else None,
                      json.dumps(row["pages"]), cost, now_iso(), row["note"]))
        conn.commit()


def run_with_deadline(fn, seconds: float):
    """Run fn() in a daemon thread. Return (finished, result). A hung fetch cannot be killed,
    but it no longer blocks its worker slot or the end of the run."""
    box: dict = {}

    def target():
        try:
            box["result"] = fn()
        except Exception as exc:  # noqa: BLE001
            box["exc"] = exc

    t = threading.Thread(target=target, daemon=True)
    t.start()
    t.join(seconds)
    if t.is_alive():
        return False, None
    if "exc" in box:
        raise box["exc"]
    return True, box.get("result")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=Path("data/vc_engine.db"))
    ap.add_argument("--api-key-file", type=Path, required=True)
    ap.add_argument("--provider", default="subq")
    ap.add_argument("--max-cost", type=float, default=5.0)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--firm-timeout", type=float, default=240, help="hard seconds per firm")
    ap.add_argument("--buckets", default="likely_vc,review",
                    help="classifier buckets to crawl (e.g. 'unlikely' to sweep the long tail)")
    ap.add_argument("--delay-per-domain", type=float, default=0.0,
                    help="seconds between requests to the same host (0 keeps the built-in 2s)")
    a = ap.parse_args()
    ex.use_provider(a.provider)
    if a.delay_per_domain:
        fetch_mod.set_host_delay(a.delay_per_domain)
    key = a.api_key_file.read_text().strip()
    conn = sqlite3.connect(a.db, check_same_thread=False)
    conn.executescript(SCHEMA)
    todo = candidates(a.db, conn, tuple(b.strip() for b in a.buckets.split(",") if b.strip()))
    if a.limit:
        todo = todo[:a.limit]
    print(f"{len(todo)} firms to process, ceiling US${a.max_cost}", flush=True)
    t0, n = time.time(), 0

    def job(firm):
        nonlocal n
        if _spent >= a.max_cost:
            return
        ok, _ = run_with_deadline(lambda: process(firm, conn, key, a.max_cost), a.firm_timeout)
        if not ok:
            with _lock:
                conn.execute("INSERT OR IGNORE INTO extractions (firm_id, status, data_json, pages_json, cost_usd, at, note) "
                             "VALUES (?,?,?,?,?,?,?)",
                             (firm["id"], "fetch_failed", None, "[]", 0.0, now_iso(), f"timeout after {a.firm_timeout:.0f}s"))
                conn.commit()
        n += 1
        if n % 25 == 0:
            print(f"{n} done, US${_spent:.3f} spent, {time.time()-t0:.0f}s", flush=True)

    with ThreadPoolExecutor(a.workers) as pool:
        list(pool.map(job, todo))
    print(f"finished: {n} firms, US${_spent:.3f}, ceiling hit: {_spent >= a.max_cost}", flush=True)
    for st, c in conn.execute("SELECT status, count(*) FROM extractions GROUP BY 1"):
        print(st, c)


if __name__ == "__main__":
    main()
