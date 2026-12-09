"""Mine published emails from each firm's pitch/apply/contact pages (the URLs
pitchlinks found). Regex on pruned text plus mailto: links; no LLM, no probing,
robots-respecting via fetch_ladder. Results in the `pitch_emails` table and
data/vc_pitch_emails.csv.

    PYTHONPATH=src python3 -u -m vc_engine.pitchmine --db data/vc_engine.db \
        --workers 12 [--limit 100] [--out data/vc_pitch_emails.csv]
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from vc_engine.fetch import fetch_ladder
from vc_engine.maintain import now_iso

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
JUNK_LOCAL = ("noreply", "no-reply", "example", "yourname", "name@", "email@",
              "sentry", "wixpress", "godaddy", "squarespace", "u003")
JUNK_DOMAIN = ("example.", "sentry.", "wixpress", "godaddy", "squarespace",
               "sentry.io", "wix.com", "schema.org", ".png", ".jpg", ".gif")

SCHEMA = """
CREATE TABLE IF NOT EXISTS pitch_emails (
    firm_id INTEGER NOT NULL,
    url TEXT NOT NULL,
    emails_json TEXT NOT NULL,
    at TEXT NOT NULL,
    PRIMARY KEY (firm_id, url)
);
"""


def clean(emails: list[str]) -> list[str]:
    out = []
    for e in emails:
        e = e.strip().strip(".").lower()
        local, _, dom = e.partition("@")
        if not dom or any(j in local for j in JUNK_LOCAL) or any(j in dom for j in JUNK_DOMAIN):
            continue
        if len(local) > 64 or len(e) > 120:
            continue
        if e not in out:
            out.append(e)
    return sorted(out)


def mine_text(text: str, links: list[tuple[str, str]]) -> list[str]:
    found = EMAIL_RE.findall(text)
    for url, _ in links:
        if url.lower().startswith("mailto:"):
            addr = url[7:].split("?")[0]
            if EMAIL_RE.fullmatch(addr):
                found.append(addr)
    return clean(found)


def targets(conn: sqlite3.Connection, done: set[tuple[int, str]]) -> list[tuple[int, str]]:
    rows = conn.execute("SELECT firm_id, pitch_json FROM channels").fetchall()
    out = []
    for fid, pj in rows:
        for url in json.loads(pj):
            if (fid, url) not in done:
                out.append((fid, url))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=Path("data/vc_engine.db"))
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--out", type=Path, default=Path("data/vc_pitch_emails.csv"))
    ap.add_argument("--attempted-file", type=Path, default=None)
    a = ap.parse_args()
    conn = sqlite3.connect(a.db, check_same_thread=False)
    conn.execute(SCHEMA)
    done = {(r[0], r[1]) for r in conn.execute("SELECT firm_id, url FROM pitch_emails")}
    todo = targets(conn, done)
    if a.attempted_file and a.attempted_file.exists():
        att = {x.strip() for x in a.attempted_file.read_text().splitlines() if x.strip()}
        todo = [t for t in todo if f"{t[0]}|{t[1]}" not in att]
    if a.limit:
        todo = todo[: a.limit]
    print(f"pitchmine: {len(todo)} pages to mine", flush=True)

    def job(item):
        fid, url = item
        try:
            r = fetch_ladder(url)
            if not r.ok:
                return fid, url, None, r.error
            emails = mine_text(r.pruned_text, r.extra.get("links", []))
            return fid, url, emails, None
        except Exception as exc:
            return fid, url, None, f"{type(exc).__name__}: {str(exc)[:120]}"

    n_ok = n_fail = n_with = 0
    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        for fid, url, emails, err in pool.map(job, todo):
            if a.attempted_file:
                with a.attempted_file.open("a") as fh:
                    fh.write(f"{fid}|{url}\n")
            if emails is None:
                n_fail += 1
                continue
            conn.execute("INSERT OR REPLACE INTO pitch_emails (firm_id, url, emails_json, at) VALUES (?,?,?,?)",
                         (fid, url, json.dumps(emails), now_iso()))
            conn.commit()
            n_ok += 1
            if emails:
                n_with += 1
            if (n_ok + n_fail) % 100 == 0:
                print(f"  {n_ok + n_fail}/{len(todo)} (fail {n_fail}, with emails {n_with})", flush=True)

    with a.out.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["firm_id", "email", "source_url"])
        for fid, url, ej in conn.execute("SELECT firm_id, url, emails_json FROM pitch_emails ORDER BY firm_id"):
            for e in json.loads(ej):
                w.writerow([fid, e, url])
    print(f"finished: {n_ok} mined, {n_fail} fetch failures, {n_with} pages with emails, csv -> {a.out}", flush=True)


if __name__ == "__main__":
    main()
