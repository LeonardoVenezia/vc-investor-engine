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

# Columns are resolved by header name, not position: the ERA roster has 171
# columns and the RIA roster 448, and the SEC has changed layouts over time.
# Each entry lists accepted header names in preference order.
COL_SPECS = {
    "crd": ["Organization CRD#"],
    "name": ["Primary Business Name"],
    "legal_name": ["Legal Name"],
    "city": ["Main Office City"],
    "state": ["Main Office State"],
    "country": ["Main Office Country"],
    "phone": ["Main Office Telephone Number"],
    "status": ["SEC Current Status", "Current Status"],
    "latest_filing": ["Latest ADV Filing Date"],
    "website": ["Website Address"],
    "any_pe": ["Any PE Funds"],
    "total_pe": ["Total number of PE funds"],
    "any_vc": ["Any VC Funds"],
    "total_vc": ["Total number of VC funds"],
    "gross_assets": ["Total Gross Assets of Private Funds"],
}


def resolve_columns(header: list[str]) -> dict[str, int | None]:
    by_name = {h.strip(): i for i, h in enumerate(header)}
    cols: dict[str, int | None] = {}
    for key, candidates in COL_SPECS.items():
        cols[key] = next((by_name[c] for c in candidates if c in by_name), None)
    for required in ("crd", "name", "any_vc", "total_vc"):
        if cols[required] is None:
            raise RuntimeError(
                f"roster layout changed: required column for {required!r}"
                f" not found (looked for {COL_SPECS[required]})"
            )
    return cols


def cell(row: list[str], cols: dict[str, int | None], key: str) -> str:
    idx = cols[key]
    if idx is None or idx >= len(row):
        return ""
    return row[idx].strip()


def http_get(url: str, user_agent: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": user_agent})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read()


def roster_links(user_agent: str, kind: str) -> list[str]:
    """All roster ZIP links for a kind ('sec_era' or 'sec_ria'), newest first."""
    html = http_get(INDEX_URL, user_agent).decode("utf-8", errors="replace")
    links = re.findall(r'href="([^"]*\.zip)"', html)
    pattern = r"-exempt\.zip$" if kind == "sec_era" else r"(ia\d+)\.zip$|(-registered\.zip$)"
    matches = [SEC_FILES + l for l in links if re.search(pattern, l)]
    if not matches:
        raise RuntimeError(f"no roster link for {kind!r} on {INDEX_URL}")
    return matches


def read_roster(zip_path: Path) -> tuple[list[str], list[list[str]]]:
    with zipfile.ZipFile(zip_path) as z:
        inner = z.namelist()[0]
        text = z.read(inner).decode("utf-8-sig", errors="replace")
    rows = list(csv.reader(io.StringIO(text)))
    return rows[0], rows[1:]


def roster_location_map(zip_path: Path) -> dict[str, tuple[str, str, str]]:
    """CRD# -> (city, state, country) from every row of a roster ZIP.

    Recent SEC roster files dropped the location fields for some rows; the SEC
    itself suggests cross-referencing earlier spreadsheet reports, so the
    caller uses this to backfill missing locations by CRD#.
    """
    header, data = read_roster(zip_path)
    cols = resolve_columns(header)
    out: dict[str, tuple[str, str, str]] = {}
    for r in data:
        crd = cell(r, cols, "crd")
        loc = (cell(r, cols, "city"), cell(r, cols, "state"), cell(r, cols, "country"))
        if crd and any(loc):
            out[crd] = loc
    return out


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
    header, data = read_roster(zip_path)
    cols = resolve_columns(header)
    firms: list[dict] = []
    for r in data:
        any_vc = cell(r, cols, "any_vc").upper() == "Y"
        total_vc = _to_int(cell(r, cols, "total_vc"))
        if not any_vc and not total_vc:
            continue  # keep only advisers that advise venture capital funds
        firms.append(
            {
                "source": source,
                "source_id": cell(r, cols, "crd"),
                "name": cell(r, cols, "name"),
                "legal_name": cell(r, cols, "legal_name") or None,
                "kind": "vc",
                "website": cell(r, cols, "website") or None,
                "email": None,
                "phone": cell(r, cols, "phone") or None,
                "city": cell(r, cols, "city") or None,
                "region": cell(r, cols, "state") or None,
                "country": cell(r, cols, "country") or None,
                "vc_funds": total_vc,
                "pe_funds": _to_int(cell(r, cols, "total_pe")),
                "gross_assets_usd": _to_float(cell(r, cols, "gross_assets")),
                "status": cell(r, cols, "status") or None,
                "last_filing_at": cell(r, cols, "latest_filing") or None,
                "raw_json": json.dumps(dict(zip(header, r)), ensure_ascii=False),
            }
        )
    return firms, len(data)


def run(data_dir: Path, db_path: Path, user_agent: str, include_registered: bool) -> dict:
    data_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    sources = ["sec_era", "sec_ria"] if include_registered else ["sec_era"]
    links = {s: roster_links(user_agent, s) for s in sources}

    conn = connect(db_path)
    stats: dict = {"sources": {}}
    with conn:
        for source in sources:
            zip_path = data_dir / f"{source}-{now[:10]}.zip"
            if not zip_path.exists():
                zip_path.write_bytes(http_get(links[source][0], user_agent))
            firms, total_rows = parse_roster(zip_path, source)
            for firm in firms:
                upsert_firm(conn, firm, now)
            log_ingest(conn, source, now, total_rows, len(firms), links[source][0])
            stats["sources"][source] = {
                "roster_url": links[source][0],
                "roster_rows": total_rows,
                "vc_firms_written": len(firms),
            }

        # Backfill missing locations from older rosters (recent SEC files
        # dropped the location fields for some rows; the SEC recommends
        # cross-referencing earlier spreadsheet reports). Walk the archive
        # newest-first until nearly everything is filled.
        backfill: dict = {"missing_before": None, "filled": 0, "files_tried": []}
        for older_url in links["sec_era"][1:8]:
            missing_rows = conn.execute(
                "SELECT source, source_id FROM firms"
                " WHERE country IS NULL OR country = ''"
            ).fetchall()
            if backfill["missing_before"] is None:
                backfill["missing_before"] = len(missing_rows)
            if not missing_rows or len(missing_rows) <= 0.05 * backfill["missing_before"]:
                break  # nearly everything filled (or nothing was missing)
            tag = older_url.rsplit("/", 1)[-1].replace(".zip", "")
            prev_path = data_dir / f"sec_era-backfill-{tag}.zip"
            if not prev_path.exists():
                prev_path.write_bytes(http_get(older_url, user_agent))
            loc_map = roster_location_map(prev_path)
            filled_this = 0
            for row in missing_rows:
                loc = loc_map.get(row["source_id"])
                if loc:
                    conn.execute(
                        "UPDATE firms SET city = COALESCE(NULLIF(city, ''), ?),"
                        " region = COALESCE(NULLIF(region, ''), ?), country = ?"
                        " WHERE source = ? AND source_id = ?",
                        (*loc, row["source"], row["source_id"]),
                    )
                    filled_this += 1
            backfill["filled"] += filled_this
            backfill["files_tried"].append({"url": older_url, "filled": filled_this})
        if backfill["missing_before"]:
            backfill["missing_after"] = conn.execute(
                "SELECT COUNT(*) AS n FROM firms WHERE country IS NULL OR country = ''"
            ).fetchone()["n"]
            stats["location_backfill"] = backfill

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
