"""Seed/expansion source: SEC Form D data sets (quarterly, official, free).

Every US private placement (startup rounds AND fund raisings) files a Form D.
The quarterly data sets are flattened TSVs. For this engine the signal is:

- OFFERING rows with INDUSTRYGROUPTYPE='Pooled Investment Fund' and
  INVESTMENTFUNDTYPE like 'Venture Capital%' identify VC funds actively
  raising -- new funds show up here before any directory lists them
  (the expansion loop), and repeated filings mark a fund as active.
- RELATEDPERSONS names the people behind each issuer (partners); loading
  them is planned once the `people` table exists.

Source page: https://www.sec.gov/data-research/sec-markets-data/form-d-data-sets
SEC requires a declared User-Agent (see sec_adv.py).

CLI:
    python -m vc_engine.sources.sec_formd --data-dir data --db data/vc_engine.db \
        --user-agent "vc-investor-engine contact@example.com"
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from vc_engine.db import connect, log_ingest, upsert_firm
from vc_engine.sources.sec_adv import http_get

INDEX_URL = "https://www.sec.gov/data-research/sec-markets-data/form-d-data-sets"
SEC_FILES = "https://www.sec.gov"


def latest_dataset_url(user_agent: str) -> str:
    html = http_get(INDEX_URL, user_agent).decode("utf-8", errors="replace")
    links = re.findall(r'href="([^"]*form-d-data-sets[^"]*\.zip)"', html)
    if not links:
        raise RuntimeError(f"no Form D data set link on {INDEX_URL}")
    return SEC_FILES + links[0]  # page lists newest first


def _read_tsv(z: zipfile.ZipFile, suffix: str) -> list[dict]:
    name = next(n for n in z.namelist() if n.endswith(suffix))
    with z.open(name) as f:
        text = f.read().decode("utf-8-sig", errors="replace")
    return list(csv.DictReader(io.StringIO(text), delimiter="\t"))


def run(data_dir: Path, db_path: Path, user_agent: str) -> dict:
    data_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    url = latest_dataset_url(user_agent)
    tag = url.rsplit("/", 1)[-1].replace(".zip", "")
    zip_path = data_dir / f"formd-{tag}.zip"
    if not zip_path.exists():
        zip_path.write_bytes(http_get(url, user_agent))

    with zipfile.ZipFile(zip_path) as z:
        offerings = _read_tsv(z, "OFFERING.tsv")
        issuers = {r["ACCESSIONNUMBER"]: r for r in _read_tsv(z, "ISSUERS.tsv")
                   if r.get("IS_PRIMARYISSUER_FLAG") == "YES"}
        n_persons = sum(1 for _ in _read_tsv(z, "RELATEDPERSONS.tsv"))

    conn = connect(db_path)
    written = 0
    with conn:
        for off in offerings:
            if off.get("INDUSTRYGROUPTYPE") != "Pooled Investment Fund":
                continue
            fund_type = off.get("INVESTMENTFUNDTYPE") or ""
            if "venture capital" not in fund_type.lower():
                continue
            issuer = issuers.get(off["ACCESSIONNUMBER"])
            if not issuer:
                continue
            upsert_firm(conn, {
                "source": "sec_formd",
                "source_id": issuer.get("CIK") or off["ACCESSIONNUMBER"],
                "name": issuer["ENTITYNAME"],
                "legal_name": None,
                "kind": "vc_fund",  # the fund entity itself, not its adviser
                "website": None,
                "email": None,
                "phone": issuer.get("ISSUERPHONENUMBER") or None,
                "city": issuer.get("CITY") or None,
                "region": issuer.get("STATEORCOUNTRYDESCRIPTION") or None,
                "country": None,
                "vc_funds": None,
                "pe_funds": None,
                "gross_assets_usd": None,
                "status": "raising" if off.get("YETTOOCCUR") == "true" else None,
                "last_filing_at": off.get("SALE_DATE") or None,
                "raw_json": json.dumps({"offering": off, "issuer": issuer},
                                       ensure_ascii=False),
            }, now)
            written += 1
        log_ingest(conn, "sec_formd", now, len(offerings), written, url)

    stats = {
        "dataset_url": url,
        "offering_rows": len(offerings),
        "vc_fund_filings_written": written,
        "related_persons_rows_not_loaded_yet": n_persons,
    }
    conn.close()
    return stats


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-dir", type=Path, default=Path("data"))
    ap.add_argument("--db", type=Path, default=Path("data/vc_engine.db"))
    ap.add_argument("--user-agent", default=os.environ.get("SEC_USER_AGENT", ""))
    args = ap.parse_args()
    if not args.user_agent:
        ap.error("SEC requires a declared User-Agent; pass --user-agent or SEC_USER_AGENT")
    print(json.dumps(run(args.data_dir, args.db, args.user_agent), indent=2))


if __name__ == "__main__":
    main()
