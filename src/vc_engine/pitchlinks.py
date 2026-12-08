"""Pitch/apply pages and X (Twitter) handles, harvested from each firm's own
homepage links. No LLM, no email probing: link discovery only, robots-respecting
(via fetch_ladder). Results go to a `channels` table and data/vc_pitch_links.csv.

    PYTHONPATH=src python3 -u -m vc_engine.pitchlinks --db data/vc_engine.db \
        --workers 6 [--limit 50] [--out data/vc_pitch_links.csv]
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse

from vc_engine.fetch import fetch_ladder
from vc_engine.maintain import now_iso

PITCH = re.compile(r"submit|pitch|apply|application|deck|get[-_ ]?funded|contact", re.I)
XHOST = re.compile(r"(?:^|\.)(?:x\.com|twitter\.com)$", re.I)
BAD_HANDLES = {"share", "home", "search", "hashtag", "intent", "i", "explore", "settings", "privacy"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS channels (
    firm_id INTEGER PRIMARY KEY,
    pitch_json TEXT NOT NULL,
    x_json TEXT NOT NULL,
    at TEXT NOT NULL
);
"""


def harvest(links: list[tuple[str, str]], site_url: str) -> tuple[list[str], list[str]]:
    """From (url, text) link pairs on a firm's homepage: same-host links that look
    like pitch/apply/contact pages, plus X/Twitter handles anywhere."""
    host = urlparse(site_url).netloc.lower().removeprefix("www.")
    pitch: list[str] = []
    handles: list[str] = []
    for url, text in links:
        u = urlparse(url)
        h = u.netloc.lower()
        if XHOST.search(h):
            handle = u.path.strip("/").split("/")[0]
            if handle and handle.lower() not in BAD_HANDLES and handle not in handles:
                handles.append(handle)
            continue
        if h.removeprefix("www.") == host and u.path.strip("/") and \
                (PITCH.search(u.path) or PITCH.search(text or "")):
            if url not in pitch:
                pitch.append(url)
    return pitch[:3], handles[:3]


def targets(conn: sqlite3.Connection, done_ids: set[int]) -> list[tuple[int, str]]:
    rows = conn.execute(
        "SELECT f.id, f.website FROM firms f JOIN extractions e ON e.firm_id = f.id "
        "WHERE e.status = 'done' AND f.website LIKE 'http%'").fetchall()
    return [(fid, w) for fid, w in rows if fid not in done_ids]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=Path("data/vc_engine.db"))
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--out", type=Path, default=Path("data/vc_pitch_links.csv"))
    ap.add_argument("--attempted-file", type=Path, default=None,
                    help="firm IDs already tried this campaign are skipped and appended")
    a = ap.parse_args()
    conn = sqlite3.connect(a.db, check_same_thread=False)
    conn.execute(SCHEMA)
    done_ids = {r[0] for r in conn.execute("SELECT firm_id FROM channels")}
    todo = targets(conn, done_ids)
    attempted = set()
    if a.attempted_file and a.attempted_file.exists():
        attempted = {int(x) for x in a.attempted_file.read_text().split() if x.strip()}
    if attempted:
        todo = [t for t in todo if t[0] not in attempted]
    if a.limit:
        todo = todo[: a.limit]
    print(f"pitchlinks: {len(todo)} firms to scan", flush=True)

    def job(item):
        fid, website = item
        url = website.rstrip("/") + "/"
        try:
            home = fetch_ladder(url)
            if not home.ok:
                return fid, None, home.error
            pitch, handles = harvest(home.extra.get("links", []), home.final_url or url)
            return fid, (pitch, handles), None
        except Exception as exc:
            return fid, None, f"{type(exc).__name__}: {str(exc)[:120]}"

    n_ok = n_fail = 0
    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        for fid, res, err in pool.map(job, todo):
            if a.attempted_file:
                with a.attempted_file.open("a") as fh:
                    fh.write(f"{fid}\n")
            if res is None:
                n_fail += 1
                continue
            pitch, handles = res
            conn.execute("INSERT OR REPLACE INTO channels (firm_id, pitch_json, x_json, at) VALUES (?,?,?,?)",
                         (fid, json.dumps(pitch), json.dumps(handles), now_iso()))
            conn.commit()
            n_ok += 1
            if (n_ok + n_fail) % 100 == 0:
                print(f"  {n_ok + n_fail}/{len(todo)} (fail {n_fail})", flush=True)

    with a.out.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["firm_id", "pitch_url", "x_handle"])
        for fid, pj, xj in conn.execute("SELECT firm_id, pitch_json, x_json FROM channels ORDER BY firm_id"):
            for u in json.loads(pj):
                w.writerow([fid, u, ""])
            for h in json.loads(xj):
                w.writerow([fid, "", h])
    print(f"finished: {n_ok} scanned, {n_fail} fetch failures, csv -> {a.out}", flush=True)


if __name__ == "__main__":
    main()
