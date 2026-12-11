"""Master per-firm export: one row joining everything we hold about a firm
(identity, classification, team counts, emails from crawl + pitch pages,
contact/pitch URLs, X handles). Internal use only; output to data/ (gitignored).

    PYTHONPATH=src python3 -m vc_engine.master_export --db data/vc_engine.db \
        --out data/vc_master_export.csv
"""
from __future__ import annotations

import argparse
import csv
import json
import sqlite3
from pathlib import Path

COLUMNS = [
    "firm_id", "name", "website", "city", "region", "country",
    "investor_type", "invests_in_startups", "description",
    "stages", "sectors", "geographies",
    "n_team", "n_team_verified", "n_team_unverified", "evidence_scheme",
    "n_team_linkedin", "n_team_email",
    "emails_crawl", "emails_pitch", "emails_all",
    "contact_url", "pitch_urls", "x_handles",
    "family_id", "family_size", "is_canonical",
]


def join(values: list[str]) -> str:
    return "; ".join(values)


def build_rows(db_path: Path) -> list[dict]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    firms = {r["id"]: r for r in conn.execute(
        "SELECT id, name, website, city, region, country FROM firms")}
    pitch = {}
    for fid, ej in conn.execute("SELECT firm_id, emails_json FROM pitch_emails"):
        pitch.setdefault(fid, set()).update(json.loads(ej))
    chans = {}
    for fid, pj, xj in conn.execute("SELECT firm_id, pitch_json, x_json FROM channels"):
        chans[fid] = (json.loads(pj), json.loads(xj))
    fam = {}
    try:  # firm_families is built by vc_engine.dedupe; absent on a fresh base
        for fid, family, size in conn.execute("SELECT firm_id, family_id, family_size FROM firm_families"):
            fam[fid] = (family, size)
    except sqlite3.OperationalError:
        pass

    rows = []
    for r in conn.execute("SELECT firm_id, data_json FROM extractions WHERE status='done' ORDER BY firm_id"):
        d = json.loads(r["data_json"])
        f = firms.get(r["firm_id"])
        if not f:
            continue
        team = [m for m in (d.get("team") or []) if isinstance(m, dict) and (m.get("name") or "").strip()]
        # People without a quote are kept in the row for audit but are NOT verified team:
        # rows extracted before the evidence contract carry no evidence keys at all, and they
        # are labelled legacy instead of being silently counted as verified.
        scheme = "quote" if any(("evidence" in m or "evidence_missing" in m) for m in team) else "legacy"
        verified = [m for m in team
                    if scheme == "quote" and m.get("evidence") and not m.get("evidence_missing")
                    and not m.get("pairing_unverified")]
        # anything without a verified quote is unverified, including every legacy row: those
        # people stay in the row for audit and never count as confirmed team.
        unverified = [m for m in team if m not in verified]
        crawl_emails = sorted(set(d.get("emails") or []))
        pitch_emails = sorted(pitch.get(r["firm_id"], set()))
        all_emails = sorted(set(crawl_emails) | set(pitch_emails))
        pitch_urls, x_handles = chans.get(r["firm_id"], ([], []))
        rows.append({
            "firm_id": r["firm_id"], "name": f["name"], "website": f["website"],
            "city": f["city"], "region": f["region"], "country": f["country"],
            "investor_type": d.get("investor_type") or "",
            "invests_in_startups": d.get("invests_in_startups"),
            "description": (d.get("description") or "").replace("\n", " "),
            "stages": join(d.get("stages") or []),
            "sectors": join(d.get("sectors") or []),
            "geographies": join(d.get("geographies") or []),
            "n_team": len(team),
            "n_team_verified": len(verified),
            "n_team_unverified": len(unverified),
            "evidence_scheme": scheme,
            "n_team_linkedin": sum(1 for m in team if m.get("linkedin")),
            "n_team_email": sum(1 for m in team if m.get("email")),
            "emails_crawl": join(crawl_emails),
            "emails_pitch": join(pitch_emails),
            "emails_all": join(all_emails),
            "contact_url": d.get("contact_url") or "",
            "pitch_urls": join(pitch_urls),
            "x_handles": join(x_handles),
            "family_id": fam.get(r["firm_id"], (r["firm_id"], 1))[0],
            "family_size": fam.get(r["firm_id"], (r["firm_id"], 1))[1],
            "is_canonical": int(fam.get(r["firm_id"], (r["firm_id"], 1))[0] == r["firm_id"]),
        })
    conn.close()
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=Path("data/vc_engine.db"))
    ap.add_argument("--out", type=Path, default=Path("data/vc_master_export.csv"))
    a = ap.parse_args()
    rows = build_rows(a.db)
    with a.out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(rows)
    with_email = sum(1 for r in rows if r["emails_all"])
    families = len({r["family_id"] for r in rows})
    canon = sum(1 for r in rows if r["is_canonical"])
    print(f"master export: {len(rows)} firms in {families} families ({canon} canonical), "
          f"{with_email} with at least one email -> {a.out}")


if __name__ == "__main__":
    main()
