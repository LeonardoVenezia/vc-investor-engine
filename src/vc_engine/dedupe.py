"""Fund families: group firms that share one website.

SEC ADV registers one row per legal entity, so a single fund family shows up as
several firms (Pitango has 6 ADV entities, Headline 6, IVP 5). Nothing is
deleted: each firm keeps its row, and `firm_families` maps it to a canonical
firm (the one with the most extracted people, then emails, then the oldest id).
Exports can then count distinct families as well as distinct entities.

Conservative by design: only an identical normalized website groups firms. Name
similarity is reported as a candidate list for review, never applied.

    PYTHONPATH=src python3 -m vc_engine.dedupe --db data/vc_engine.db \
        [--out data/vc_firm_families.csv] [--candidates-out data/vc_name_candidates.csv]
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sqlite3
from pathlib import Path

from vc_engine.maintain import now_iso

SCHEMA = """
CREATE TABLE IF NOT EXISTS firm_families (
    firm_id INTEGER PRIMARY KEY,
    family_id INTEGER NOT NULL,
    family_size INTEGER NOT NULL,
    at TEXT NOT NULL
);
"""

LEGAL = re.compile(
    r"\b(llc|l\.l\.c|lp|l\.p|ltd|limited|inc|incorporated|corp|corporation|co|company|"
    r"gmbh|mbh|plc|sa|s\.a|sarl|s\.a\.r\.l|ag|bv|b\.v|nv|pte|pty|kk|oy|ab|as|"
    r"management|managers?|advisors?|advisers?|holdings?|group)\b", re.I)


def norm_site(url: str | None) -> str | None:
    """Same host and path, ignoring scheme, www., case, trailing slash, query."""
    if not url:
        return None
    u = url.strip().lower()
    if not u.startswith("http"):
        return None
    u = re.sub(r"^https?://", "", u)
    u = re.sub(r"[?#].*$", "", u)
    if u.startswith("www."):
        u = u[4:]
    u = u.rstrip("/")
    return u or None


def norm_name(name: str | None) -> str:
    """Name with legal forms and punctuation removed, for candidate review only."""
    if not name:
        return ""
    n = re.sub(r"[^a-z0-9& ]+", " ", name.lower())
    n = LEGAL.sub(" ", n)
    return " ".join(n.split())


def group(conn: sqlite3.Connection) -> dict[int, list[int]]:
    """normalized site -> firm ids, only for sites shared by 2+ firms."""
    groups: dict[str, list[int]] = {}
    for fid, site in conn.execute("SELECT id, website FROM firms"):
        key = norm_site(site)
        if key:
            groups.setdefault(key, []).append(fid)
    return {k: v for k, v in groups.items() if len(v) > 1}


def _value(conn: sqlite3.Connection, fid: int) -> tuple[int, int]:
    row = conn.execute("SELECT data_json FROM extractions WHERE firm_id=? AND status='done'",
                       (fid,)).fetchone()
    if not row or not row[0]:
        return 0, 0
    try:
        d = json.loads(row[0])
    except json.JSONDecodeError:
        return 0, 0
    team = sum(1 for m in (d.get("team") or []) if isinstance(m, dict) and (m.get("name") or "").strip())
    return team, len(d.get("emails") or [])


def build(conn: sqlite3.Connection) -> list[tuple[int, int, int]]:
    """(firm_id, family_id, family_size) for every firm, singletons included."""
    groups = group(conn)
    out = []
    assigned = set()
    for key, fids in groups.items():
        ranked = sorted(fids, key=lambda f: (-_value(conn, f)[0], -_value(conn, f)[1], f))
        canon = ranked[0]
        for f in fids:
            out.append((f, canon, len(fids)))
            assigned.add(f)
    for (fid,) in conn.execute("SELECT id FROM firms"):
        if fid not in assigned:
            out.append((fid, fid, 1))
    return out


def name_candidates(conn: sqlite3.Connection) -> list[tuple[int, int, str]]:
    """Same normalized name, different websites: review list, never auto-merged."""
    by_name: dict[str, list[tuple[int, str]]] = {}
    for fid, name, site in conn.execute("SELECT id, name, website FROM firms"):
        key = norm_name(name)
        if len(key) < 4:
            continue
        by_name.setdefault(key, []).append((fid, norm_site(site) or ""))
    out = []
    for key, rows in by_name.items():
        sites = {s for _, s in rows}
        if len(rows) > 1 and len(sites) > 1:
            for i in range(len(rows)):
                for j in range(i + 1, len(rows)):
                    out.append((rows[i][0], rows[j][0], key))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=Path("data/vc_engine.db"))
    ap.add_argument("--out", type=Path, default=Path("data/vc_firm_families.csv"))
    ap.add_argument("--candidates-out", type=Path, default=Path("data/vc_name_candidates.csv"))
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    conn = sqlite3.connect(a.db)
    conn.execute(SCHEMA)
    rows = build(conn)
    if not a.dry_run:
        at = now_iso()
        conn.executemany("INSERT OR REPLACE INTO firm_families (firm_id, family_id, family_size, at) "
                         "VALUES (?,?,?,?)", [(f, fam, size, at) for f, fam, size in rows])
        conn.commit()
    families = len({fam for _, fam, _ in rows})
    in_groups = sum(1 for _, _, size in rows if size > 1)
    big = sorted({(fam, size) for _, fam, size in rows if size > 1}, key=lambda t: -t[1])[:5]
    with a.out.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["firm_id", "family_id", "family_size", "is_canonical"])
        for fid, fam, size in sorted(rows):
            w.writerow([fid, fam, size, int(fid == fam)])
    cands = name_candidates(conn)
    with a.candidates_out.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["firm_a", "firm_b", "normalized_name"])
        w.writerows(cands)
    print(f"{'would write' if a.dry_run else 'wrote'} {len(rows)} firms -> {families} families; "
          f"{in_groups} firms share a website; biggest families {big}; "
          f"{len(cands)} same-name candidates for review")


if __name__ == "__main__":
    main()
