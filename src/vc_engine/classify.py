"""Real-VC filter. SEC data says an adviser *advises a VC fund*, which also
catches PE shops, family offices and hedge funds with one side fund.
This module scores each firm with transparent, cheap signals (no LLM) and
buckets it as 'likely_vc', 'review' or 'unlikely'.

Signals (all from the SEC row already in the DB):
  + vc_funds share of all private funds it reports (vc / (vc + pe))
  + name words: ventures, venture, capital partners, seed, angels, vc ...
  - name words: realty, real estate, insurance, bank, trust, wealth, family office,
    energy infrastructure, credit, mortgage, hedge ...
  - gross assets above 5B USD (usually large multi-strategy managers)
  - PE funds outnumber VC funds
  = website: own domain gets a point; social URLs are flagged 'website_social'
    (the real site must be discovered later, see docs).
"""
from __future__ import annotations

import argparse
import re
import sqlite3
from pathlib import Path

POS = re.compile(r"\b(ventures?|vc|seed|angels?|venture partners|labs?|founders?|accelerator|"
                 r"early stage|growth equity)\b", re.I)
NEG = re.compile(r"\b(realty|real estate|properties|insurance|bank|trust|wealth|family office|"
                 r"infrastructure|credit|mortgage|hedge|lending|reit|royalty|private equity|buyout|"
                 r"municipal|retirement|financial planning|advisors? group)\b", re.I)
SOCIAL = re.compile(r"(linkedin|twitter|x\.com|facebook|instagram|medium\.com|crunchbase|angel\.co)", re.I)


def score(row: dict) -> tuple[float, list[str]]:
    s, why = 0.0, []
    vc, pe = row.get("vc_funds") or 0, row.get("pe_funds") or 0
    share = vc / (vc + pe) if vc + pe else 0
    s += 2 * share
    why.append(f"vc_share={share:.2f}")
    name = row.get("name") or ""
    if POS.search(name):
        s += 1.5; why.append("name+")
    if NEG.search(name):
        s -= 2.0; why.append("name-")
    if (row.get("gross_assets_usd") or 0) > 5e9 and pe > 0:
        s -= 1.0; why.append("assets>5B&pe")
    if pe > vc:
        s -= 1.0; why.append("pe>vc")
    site = row.get("website") or ""
    if site.startswith(("http", "HTTP")) and not SOCIAL.search(site):
        s += 0.5; why.append("own_site")
    elif SOCIAL.search(site):
        why.append("website_social")
    elif not site:
        why.append("no_site")
    return s, why


def bucket(s: float) -> str:
    return "likely_vc" if s >= 2.5 else "review" if s >= 1.2 else "unlikely"


def classify_all(db: Path) -> list[dict]:
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    out = []
    for r in conn.execute("SELECT * FROM firms"):
        d = dict(r)
        sc, why = score(d)
        out.append({"id": d["id"], "name": d["name"], "score": round(sc, 2),
                    "bucket": bucket(sc), "why": why, "website": d["website"]})
    conn.close()
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=Path("data/vc_engine.db"))
    ap.add_argument("--sample", type=int, default=0)
    a = ap.parse_args()
    res = classify_all(a.db)
    from collections import Counter
    print(Counter(r["bucket"] for r in res))
    import random
    random.seed(1)
    for b in ("likely_vc", "review", "unlikely"):
        pool = [r for r in res if r["bucket"] == b]
        for r in random.sample(pool, min(a.sample, len(pool))):
            print(b, "|", r["name"], "|", r["score"], r["why"])


SITE_POS = re.compile(r"\b(venture capital|venture fund|early[- ]stage|seed (fund|stage|investor)|"
                      r"pre-seed|startups?|founders?|portfolio companies|series [ab]\b|vc firm|"
                      r"deep ?tech)\b", re.I)
SITE_NEG = re.compile(r"\b(wealth management|financial planning|retirement|financial advis[oe]r|"
                      r"your (family|financial)|retirees|tax planning|estate planning|"
                      r"private equity firm|buyout|infrastructure)\b", re.I)


def site_signal(text: str) -> tuple[float, list[str]]:
    """Second stage, no LLM: keyword evidence from title/description/homepage text.
    Positive terms count up to 3 hits, negative terms up to 2, so one long page can't dominate."""
    pos = min(len(SITE_POS.findall(text)), 3)
    neg = min(len(SITE_NEG.findall(text)), 2)
    return pos * 0.8 - neg * 1.5, [f"site+{pos}", f"site-{neg}"]
