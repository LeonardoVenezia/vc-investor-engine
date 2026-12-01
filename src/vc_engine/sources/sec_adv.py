"""Seed source: SEC Investment Adviser Information Reports (Form ADV roster).

The SEC publishes a monthly ZIP/CSV roster of:
  - Registered Investment Advisers (RIAs), and
  - Exempt Reporting Advisers (ERAs) -- most US venture capital firms file as
    ERAs under the VC adviser exemption, so this roster is a free, official,
    structured seed of US VC firms: name, website, office, phone, fund counts.

Source page:
https://www.sec.gov/data-research/sec-markets-data/information-about-registered-investment-advisers-exempt-reporting-advisers

SEC requires a declared User-Agent (company name + contact email) or it
throttles/blocks the request. Pass one with --user-agent or SEC_USER_AGENT.

CLI:
    python -m vc_engine.sources.sec_adv --data-dir data --db data/vc_engine.db \
        --user-agent "vc-investor-engine contact@example.com" [--include-registered]
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import sqlite3
import sys
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # allow running as script

from vc_engine.db import connect, log_ingest, upsert_firm

INDEX_URL = (
    "https://www.sec.gov/data-research/sec-markets-data/"
    "information-about-registered-investment-advisers-exempt-reporting-advisers"
)
SEC_FILES = "https://www.sec.gov"

# Column positions in the roster CSV (verified against the 2026-12 file).
COL = {
    "crd": 1,
    "sec_number": 4,
    "firm_type": 5,
    "cik": 6,
    "name": 8,
    "legal_name": 9,
    "city": 12,
    "state": 13,
    "country": 14,
    "phone": 17,
    "status": 27,
    "status_date": 28,
    "latest_filing": 30,
    "website": 33,
    "any_pe": 103,
    "total_pe": 104,
    "any_vc": 109,
    "total_vc": 110,
    "gross_assets": 113,
}


def http_get(url: str, user_agent: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": user_agent})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read()


def latest_roster_urls(user_agent: str) -> dict[str, str]:
    """Return {'era': url, 'ria': url} for the newest monthly roster files."""
    html = http_get(INDEX_URL, user_agent).decode("utf-8", errors="replace")
    links = re.findall(r'href="([^"]*\.zip)"', html)

    def pick(pattern: str) -> str:
        matches = [l for l in links if re.search(pattern, l)]
        if not matches:
            raise RuntimeError(f"no roster link matching {pattern!r} on {INDEX_URL}")
        return SEC_FILES + matches[0]  # page lists newest first

    return {
        "sec_era": pick(r"-exempt\.zip$"),
        "sec_ria": pick(r"(ia\d+)\.zip$|(-registered\.zip$)"),
    }


def _to_int(value: str) -> int | None:
    value = (value or "").strip().replace(",", "")
    try:
        return int(float(value)) if value else None
    except ValueError:
        return None


def _to_float(value: str) -> float | None:
    value = (value or "").strip().replace(",", "").replace("$", "")
    try:
        return float(value) if value else None
    except ValueError:
        return None


def parse_roster(zip_path: Path, source: str) -> tuple[list[dict], int]:
    with zipfile.ZipFile(zip_path) as z:
        inner = z.namelist()[0]
        text = z.read(inner).decode("utf-8-sig", errors="replace")
    rows = list(csv.reader(io.StringIO(text)))
    header, data = rows[0], rows[1:]
    firms: list[dict] = []
    for r in data:
        if len(r) <= COL["gross_assets"]:
            continue
        any_vc = r[COL["any_vc"]].strip().upper() == "Y"
        total_vc = _to_int(r[COL["total_vc"]])
        if not any_vc and not total_vc:
            continue  # keep only advisers that advise venture capital funds
        firms.append(
            {
                "source": source,
                "source_id": r[COL["crd"]].strip(),
                "name": r[COL["name"]].strip(),
                "legal_name": r[COL["legal_name"]].strip() or None,
                "kind": "vc",
                "website": r[COL["website"]].strip() or None,
                "email": None,
                "phone": r[COL["phone"]].strip() or None,
                "city": r[COL["city"]].strip() or None,
                "region": r[COL["state"]].strip() or None,
                "country": r[COL["country"]].strip() or None,
                "vc_funds": total_vc,
                "pe_funds": _to_int(r[COL["total_pe"]]),
                "gross_assets_usd": _to_float(r[COL["gross_assets"]]),
                "status": r[COL["status"]].strip() or None,
                "last_filing_at": r[COL["latest_filing"]].strip() or None,
                "raw_json": json.dumps(dict(zip(header, r)), ensure_ascii=False),
            }
        )
    return firms, len(data)


def run(data_dir: Path, db_path: Path, user_agent: str, include_registered: bool) -> dict:
    data_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    urls = latest_roster_urls(user_agent)
    sources = ["sec_era", "sec_ria"] if include_registered else ["sec_era"]

    conn = connect(db_path)
    stats: dict = {"sources": {}}
    with conn:
        for source in sources:
            zip_path = data_dir / f"{source}-{now[:10]}.zip"
            if not zip_path.exists():
                zip_path.write_bytes(http_get(urls[source], user_agent))
            firms, total_rows = parse_roster(zip_path, source)
            for firm in firms:
                upsert_firm(conn, firm, now)
            log_ingest(conn, source, now, total_rows, len(firms), urls[source])
            stats["sources"][source] = {
                "roster_url": urls[source],
                "roster_rows": total_rows,
                "vc_firms_written": len(firms),
            }

    row = conn.execute(
        "SELECT COUNT(*) AS n, "
        "SUM(website IS NOT NULL) AS with_website, "
        "SUM(phone IS NOT NULL) AS with_phone "
        "FROM firms WHERE kind = 'vc'"
    ).fetchone()
    stats["totals"] = dict(row)
    stats["top_countries"] = [
        dict(r)
        for r in conn.execute(
            "SELECT country, COUNT(*) AS n FROM firms WHERE kind = 'vc'"
            " GROUP BY country ORDER BY n DESC LIMIT 8"
        )
    ]
    conn.close()
    return stats


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-dir", type=Path, default=Path("data"))
    ap.add_argument("--db", type=Path, default=Path("data/vc_engine.db"))
    ap.add_argument("--user-agent", default=os.environ.get("SEC_USER_AGENT", ""))
    ap.add_argument("--include-registered", action="store_true")
    args = ap.parse_args()
    if not args.user_agent:
        ap.error("SEC requires a declared User-Agent; pass --user-agent or SEC_USER_AGENT")
    stats = run(args.data_dir, args.db, args.user_agent, args.include_registered)
    print(json.dumps(stats, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
