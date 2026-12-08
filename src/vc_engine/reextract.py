"""Safe re-extraction: refresh 'done' firms whose stored extraction predates the
investor_type field (null), and process candidate firms that never got a row
(e.g. hung during a bulk run). Never replaces a good row with a failure:
if today's fetch/extract fails for a firm with an old row, the old row stays.

    PYTHONPATH=src python3 -u -m vc_engine.reextract --db data/vc_engine.db \
        --api-key-file KEY --max-cost 1.0 --workers 6 [--limit 3]
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from vc_engine import crawl_run as cr
from vc_engine import extract as ex
from vc_engine.classify import classify_all
from vc_engine.discover import rank_team_links
from vc_engine.fetch import fetch_ladder
from vc_engine.maintain import ensure as ensure_pages
from vc_engine.maintain import now_iso

_lock = threading.Lock()
_spent = 0.0
_tok_in = 0
_tok_out = 0


def targets(db: Path, conn: sqlite3.Connection) -> list[dict]:
    out = []
    for fid, website, dj in conn.execute(
            "SELECT f.id, f.website, e.data_json FROM extractions e "
            "JOIN firms f ON f.id = e.firm_id WHERE e.status = 'done'"):
        old = json.loads(dj) if dj else {}
        if old.get("investor_type") is None and website:
            out.append({"id": fid, "website": website, "old": old})
    have = {r[0] for r in conn.execute("SELECT firm_id FROM extractions")}
    for r in cr.candidates(db, conn):  # candidates with no row: hung in the bulk run
        out.append({"id": r["id"], "website": r["website"], "old": None})
    return out


def process_safe(firm: dict, conn: sqlite3.Connection, key: str) -> tuple[str, str | None, float]:
    """Returns (outcome, note, cost). 'done' wrote a row; 'kept_old' changed nothing
    (old row preserved, or failure row written when there was none)."""
    url = firm["website"].rstrip("/") + "/"
    old = firm.get("old")
    log: list[dict] = []
    try:
        home = fetch_ladder(url)
        if not home.ok:
            return _fail(conn, firm, home.error, log)
        thin = home.pruned_chars < 50
        pages = {} if thin else {home.final_url or url: home}
        for link in rank_team_links(home.extra.get("links", []), home.final_url or url,
                                    limit=2 if thin else 1):
            sub = fetch_ladder(link)
            if sub.ok and sub.pruned_chars >= 50:
                pages[link] = sub
        if not pages:
            return _fail(conn, firm, "no usable pages", log)
        results = []
        for page_url, f in pages.items():
            d = ex.extract_page(key, page_url, f.pruned_text[:cr.PAGE_CHARS], log)
            if d:
                results.append(d)
        if not results:
            return _fail(conn, firm, "extract_failed", log)
        data = cr.merge(results)
        if old:
            data = cr.merge([data, old])
        if data.get("investor_type") is None:
            # merge() drops "unknown" so a later page can win; if nothing won,
            # record the honest "unknown" instead of leaving a hole that
            # targets() would retry forever.
            data["investor_type"] = "unknown"
        cost = sum(e.get("cost_usd_est", 0) for e in log)
        with _lock:
            ensure_pages(conn)
            for page_url, f in pages.items():
                conn.execute(
                    "INSERT OR REPLACE INTO pages (url, firm_id, tier, content_hash, fetch_method, "
                    "last_fetched_at, last_changed_at, next_due_at, needs_extraction) "
                    "VALUES (?,?,?,?,?,?,?,?,0)",
                    (page_url, firm["id"], "B", f.hash, "rendered" if f.extra.get("rendered") else "plain",
                     now_iso(), now_iso(), now_iso()))
            conn.execute(
                "INSERT OR REPLACE INTO extractions (firm_id, status, data_json, pages_json, cost_usd, at, note) "
                "VALUES (?,?,?,?,?,?,?)",
                (firm["id"], "done", json.dumps(data), json.dumps(list(pages)), cost, now_iso(),
                 "reextract 2026-12-08 (investor_type backfill)" if old else "reextract 2026-12-08 (hung retry)"))
            conn.commit()
        return "done", None, cost
    except Exception as exc:
        return _fail(conn, firm, f"{type(exc).__name__}: {str(exc)[:180]}", log)


def _fail(conn, firm, note, log):
    cost = sum(e.get("cost_usd_est", 0) for e in log)
    if firm.get("old") is None:  # no row to protect: record the failure
        with _lock:
            conn.execute(
                "INSERT OR REPLACE INTO extractions (firm_id, status, data_json, pages_json, cost_usd, at, note) "
                "VALUES (?,?,?,?,?,?,?)",
                (firm["id"], "fetch_failed", None, "[]", cost, now_iso(), note))
            conn.commit()
    return "kept_old", note, cost


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=Path("data/vc_engine.db"))
    ap.add_argument("--api-key-file", type=Path, required=True)
    ap.add_argument("--provider", default="subq")
    ap.add_argument("--max-cost", type=float, default=1.0)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--firm-timeout", type=float, default=240)
    ap.add_argument("--attempted-file", type=Path, default=None,
                    help="firm IDs already tried this campaign are skipped and appended")
    a = ap.parse_args()
    ex.use_provider(a.provider)
    key = a.api_key_file.read_text().strip()
    conn = sqlite3.connect(a.db, check_same_thread=False)
    todo = targets(a.db, conn)
    attempted = set()
    if a.attempted_file and a.attempted_file.exists():
        attempted = {int(x) for x in a.attempted_file.read_text().split() if x.strip()}
    if attempted:
        todo = [f for f in todo if f["id"] not in attempted]
    if a.limit:
        todo = todo[: a.limit]
    print(f"reextract: {len(todo)} target firms, ceiling US${a.max_cost}", flush=True)

    counts = {"done": 0, "kept_old": 0}
    def job2(firm, idx):
        global _spent, _tok_in, _tok_out
        if _spent >= a.max_cost:
            print(f"[{idx}] firm {firm['id']} skipped: ceiling", flush=True)
            return
        holder = {}
        def call():
            holder["r"] = process_safe(firm, conn, key)
        finished, _ = cr.run_with_deadline(call, a.firm_timeout)
        if not finished:
            outcome, note, cost = "kept_old", f"timeout after {a.firm_timeout:.0f}s", 0.0
        else:
            outcome, note, cost = holder.get("r", ("kept_old", "no result", 0.0))
        with _lock:
            _spent += cost
            counts[outcome] = counts.get(outcome, 0) + 1
            if a.attempted_file:
                with a.attempted_file.open("a") as fh:
                    fh.write(f"{firm['id']}\n")
        print(f"[{idx}/{len(todo)}] firm {firm['id']} {outcome} {note or ''} "
              f"spent=${_spent:.4f}", flush=True)

    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        list(pool.map(lambda t: job2(t[1], t[0]), enumerate(todo, 1)))
    print(f"finished: {counts}, US${_spent:.4f} spent of US${a.max_cost} ceiling", flush=True)


if __name__ == "__main__":
    main()
