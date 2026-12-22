"""Maintenance loop: staleness tiers, change detection, health checks.

No LLM here. A page whose pruned-content hash is unchanged never reaches extraction,
which is what keeps upkeep cheap. Changed pages are queued (`needs_extraction=1`) and a
`change_events` row records it. Failures are counted, never auto-deleted: after
FAIL_REVIEW consecutive failures a page is flagged `review` for a human or a second signal.

CLI:
    PYTHONPATH=src python3 -m vc_engine.maintain --db data/vc_engine.db --limit 10 [--seed 10]
"""
from __future__ import annotations

import argparse
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from vc_engine.fetch import FetchResult, fetch_ladder
from vc_engine.prune import PRUNE_VERSION

TIER_DAYS = {"A": 30, "B": 90, "C": 180}
FAIL_REVIEW = 3
MIN_CHARS = 50
BREAKER_MIN_CHECKED = 10   # no se corta por proporción con menos de 10 páginas revisadas
BREAKER_FAIL_SHARE = 0.4   # 40% o más de fallos en la corrida -> se corta la corrida, no el motor

SCHEMA = """
CREATE TABLE IF NOT EXISTS pages (
    url TEXT PRIMARY KEY,
    firm_id INTEGER NOT NULL,
    tier TEXT NOT NULL DEFAULT 'B',
    content_hash TEXT,
    hash_version INTEGER,                     -- pruning representation the hash belongs to
    fetch_method TEXT,                        -- plain | rendered: hashes are only comparable within one method
    last_fetched_at TEXT,
    last_changed_at TEXT,
    next_due_at TEXT NOT NULL,
    fail_count INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    status TEXT NOT NULL DEFAULT 'ok',        -- ok | review | blocked
    needs_extraction INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS change_events (
    id INTEGER PRIMARY KEY,
    url TEXT NOT NULL,
    at TEXT NOT NULL,
    kind TEXT NOT NULL,                       -- new | changed | failed | review | blocked | recovered
    old_hash TEXT,
    new_hash TEXT,
    note TEXT
);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def ensure(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    cols = {r[1] for r in conn.execute("PRAGMA table_info(pages)")}
    if "hash_version" not in cols:          # existing databases get the column, no data migration
        conn.execute("ALTER TABLE pages ADD COLUMN hash_version INTEGER")


def seed_pages(conn: sqlite3.Connection, firm_ids: list[int], now: str, tier: str = "B") -> int:
    n = 0
    for fid in firm_ids:
        row = conn.execute("SELECT website FROM firms WHERE id=?", (fid,)).fetchone()
        if not row or not row[0] or not row[0].lower().startswith("http"):
            continue
        url = row[0].rstrip("/") + "/"
        cur = conn.execute("INSERT OR IGNORE INTO pages (url, firm_id, tier, next_due_at) VALUES (?,?,?,?)",
                           (url, fid, tier, now))
        n += cur.rowcount
    conn.commit()
    return n


def due(conn: sqlite3.Connection, now: str, limit: int) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM pages WHERE next_due_at <= ? AND status != 'blocked' "
                        "ORDER BY next_due_at LIMIT ?", (now, limit)).fetchall()


def _event(conn, url, now, kind, old=None, new=None, note=None):
    conn.execute("INSERT INTO change_events (url, at, kind, old_hash, new_hash, note) VALUES (?,?,?,?,?,?)",
                 (url, now, kind, old, new, note))


def run(conn: sqlite3.Connection, limit: int = 20, now: str | None = None,
        fetcher: Callable[[str], FetchResult] = fetch_ladder) -> dict:
    ensure(conn)
    now = now or now_iso()
    stats = {"checked": 0, "new": 0, "changed": 0, "unchanged": 0, "failed": 0,
             "blocked": 0, "review": 0, "stopped_by_breaker": False}
    for p in due(conn, now, limit):
        # Corte por proporción, no por racha: con 90 páginas por corrida, cinco sitios muertos
        # seguidos son normales y no dicen nada del resto. Lo que sí es señal es que falle una
        # parte grande de lo revisado.
        if (stats["checked"] >= BREAKER_MIN_CHECKED
                and stats["failed"] / stats["checked"] >= BREAKER_FAIL_SHARE):
            stats["stopped_by_breaker"] = True
            break
        r = fetcher(p["url"])
        stats["checked"] += 1
        nxt = (datetime.fromisoformat(now) + timedelta(days=TIER_DAYS[p["tier"]])).isoformat(timespec="seconds")
        if r.error == "disallowed by robots.txt":
            conn.execute("UPDATE pages SET status='blocked', last_fetched_at=?, last_error=?, next_due_at=? WHERE url=?",
                         (now, r.error, (datetime.fromisoformat(now) + timedelta(days=TIER_DAYS["C"])).isoformat(timespec="seconds"), p["url"]))
            _event(conn, p["url"], now, "blocked", note=r.error)
            stats["blocked"] += 1
            continue
        if not r.ok:
            fails = p["fail_count"] + 1
            status = "review" if fails >= FAIL_REVIEW else p["status"]
            retry = (datetime.fromisoformat(now) + timedelta(days=1)).isoformat(timespec="seconds")
            conn.execute("UPDATE pages SET fail_count=?, last_error=?, status=?, last_fetched_at=?, next_due_at=? WHERE url=?",
                         (fails, r.error, status, now, retry, p["url"]))
            _event(conn, p["url"], now, "failed", note=r.error)
            stats["failed"] += 1
            if status == "review" and p["status"] != "review":
                _event(conn, p["url"], now, "review", note=f"{fails} consecutive failures")
                stats["review"] += 1
            continue
        method = "rendered" if r.extra.get("rendered") else "plain"
        if r.pruned_chars < MIN_CHARS:       # an "ok" fetch with no content is a health problem, not a page
            r = FetchResult(url=r.url, ok=False, error=f"empty page ({r.pruned_chars} chars)")
        if not r.ok:
            fails = p["fail_count"] + 1
            status = "review" if fails >= FAIL_REVIEW else p["status"]
            retry = (datetime.fromisoformat(now) + timedelta(days=1)).isoformat(timespec="seconds")
            conn.execute("UPDATE pages SET fail_count=?, last_error=?, status=?, last_fetched_at=?, next_due_at=? WHERE url=?",
                         (fails, r.error, status, now, retry, p["url"]))
            _event(conn, p["url"], now, "failed", note=r.error)
            stats["failed"] += 1
            if status == "review" and p["status"] != "review":
                _event(conn, p["url"], now, "review", note=f"{fails} consecutive failures")
                stats["review"] += 1
            continue
        streak = 0
        old = p["content_hash"]
        old_version = p["hash_version"] if "hash_version" in p.keys() else None
        if old is not None and old_version != PRUNE_VERSION:
            # the representation changed, not the site: re-baseline quietly
            _event(conn, p["url"], now, "rebaselined", old, r.hash,
                   f"prune v{old_version} -> v{PRUNE_VERSION}")
            conn.execute("UPDATE pages SET content_hash=?, hash_version=?, fetch_method=?, "
                         "last_fetched_at=?, fail_count=0, last_error=NULL, status='ok', next_due_at=? WHERE url=?",
                         (r.hash, PRUNE_VERSION, method, now, nxt, p["url"]))
            stats["rebaselined"] = stats.get("rebaselined", 0) + 1
            continue
        if old is not None and p["fetch_method"] not in (None, method):
            _event(conn, p["url"], now, "rebaselined", old, r.hash, f"{p['fetch_method']} -> {method}")
            conn.execute("UPDATE pages SET content_hash=?, fetch_method=?, last_fetched_at=?, fail_count=0, "
                         "last_error=NULL, status='ok', next_due_at=? WHERE url=?", (r.hash, method, now, nxt, p["url"]))
            stats["rebaselined"] = stats.get("rebaselined", 0) + 1
            continue
        if p["fail_count"]:
            _event(conn, p["url"], now, "recovered", old, r.hash)
        if old is None:
            kind = "new"; stats["new"] += 1
        elif old != r.hash:
            kind = "changed"; stats["changed"] += 1
        else:
            kind = None; stats["unchanged"] += 1
        if kind:
            _event(conn, p["url"], now, kind, old, r.hash)
            conn.execute("UPDATE pages SET content_hash=?, hash_version=?, fetch_method=?, last_changed_at=?, needs_extraction=1 WHERE url=?",
                         (r.hash, PRUNE_VERSION, method, now, p["url"]))
        conn.execute("UPDATE pages SET hash_version=?, last_fetched_at=?, fail_count=0, last_error=NULL, status='ok', next_due_at=? WHERE url=?",
                     (PRUNE_VERSION, now, nxt, p["url"]))
    conn.commit()
    return stats


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=Path("data/vc_engine.db"))
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--seed", type=int, default=0, help="seed N top likely-VC firms with a website first")
    ap.add_argument("--now", default=None, help="override the clock (ISO), for testing")
    a = ap.parse_args()
    conn = sqlite3.connect(a.db)
    conn.row_factory = sqlite3.Row
    ensure(conn)
    if a.seed:
        from vc_engine.classify import classify_all, SOCIAL
        ranked = [r for r in classify_all(a.db) if r["bucket"] == "likely_vc" and r["website"]
                  and r["website"].lower().startswith("http") and not SOCIAL.search(r["website"])]
        ranked.sort(key=lambda r: -r["score"])
        print("seeded", seed_pages(conn, [r["id"] for r in ranked[:a.seed]], a.now or now_iso()))
    print(run(conn, a.limit, a.now))


if __name__ == "__main__":
    main()
