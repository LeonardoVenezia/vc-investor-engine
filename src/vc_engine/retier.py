"""Assign staleness tiers from firm value and re-schedule each page from its own
last fetch. crawl_run stamps every page `next_due_at = now`, which queues the
whole base at once; this spreads the queue so the maintenance loop is affordable
and re-checks the firms that matter most, most often.

Tier A (30 days): real team page or published emails -- these change.
Tier B (90 days): some substance, no team/email signal.
Tier C (180 days): thin, dead or unclassifiable pages.

    PYTHONPATH=src python3 -m vc_engine.retier --db data/vc_engine.db [--dry-run]
"""
from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from vc_engine.maintain import TIER_DAYS, ensure

HIGH_VALUE_TYPES = ("venture_capital", "corporate_vc")


def tier_for(data: dict, pitch: list[str]) -> str:
    """Transparent scoring: every point is a signal that the page carries value."""
    team = [m for m in (data.get("team") or [])
            if isinstance(m, dict) and (m.get("name") or "").strip()]
    score = 0
    if team:
        score += 2
    if len(team) >= 5:
        score += 2
    if data.get("emails"):
        score += 2
    if data.get("contact_url"):
        score += 1
    if pitch:
        score += 1
    if (data.get("investor_type") or "") in HIGH_VALUE_TYPES:
        score += 1
    return "A" if score >= 5 else "B" if score >= 2 else "C"


def plan(conn: sqlite3.Connection, now: datetime | None = None) -> list[tuple[str, str, str, str]]:
    """(url, old_tier, new_tier, next_due_at) for every page that is not blocked."""
    now = now or datetime.now(timezone.utc)
    data = {}
    for fid, dj in conn.execute("SELECT firm_id, data_json FROM extractions WHERE status='done'"):
        try:
            data[fid] = json.loads(dj) if dj else {}
        except json.JSONDecodeError:
            data[fid] = {}
    pitch: dict[int, list[str]] = {}
    try:
        for fid, pj in conn.execute("SELECT firm_id, pitch_json FROM channels"):
            pitch[fid] = json.loads(pj)
    except sqlite3.OperationalError:  # channels table not built yet
        pass

    out = []
    for url, fid, tier, last in conn.execute(
            "SELECT url, firm_id, tier, last_fetched_at FROM pages WHERE status != 'blocked'"):
        d = data.get(fid, {})
        new = tier_for(d, pitch.get(fid, []))
        base = now
        if last:
            try:
                base = datetime.fromisoformat(last)
            except ValueError:
                pass
        nxt = (base + timedelta(days=TIER_DAYS[new])).isoformat(timespec="seconds")
        out.append((url, tier, new, nxt))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=Path("data/vc_engine.db"))
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    conn = sqlite3.connect(a.db)
    ensure(conn)
    rows = plan(conn)
    moves = sum(1 for _, old, new, _ in rows if old != new)
    by_tier: dict[str, int] = {}
    for _, _, new, _ in rows:
        by_tier[new] = by_tier.get(new, 0) + 1
    if not a.dry_run:
        conn.executemany("UPDATE pages SET tier=?, next_due_at=? WHERE url=?",
                         [(new, nxt, url) for url, _, new, nxt in rows])
        conn.commit()
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    due_now = conn.execute("SELECT count(*) FROM pages WHERE next_due_at <= ? AND status != 'blocked'",
                           (now,)).fetchone()[0]
    print(f"{'would retier' if a.dry_run else 'retiered'}: {len(rows)} pages, {moves} tier changes, "
          f"tiers {by_tier}, due now {due_now}")


if __name__ == "__main__":
    main()
