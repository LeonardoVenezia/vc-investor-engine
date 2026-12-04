"""Batch extraction: N fund sites per LLM call (uses the long context window).

Compares against one-site-per-call on the same pruned pages. Each site is
delimited in the prompt; the model returns {"sites": [{"url":..., <schema>}]}.
Per-site grounding check (names/emails must appear in that site's own text)
detects cross-contamination between sites in the same prompt.

    PYTHONPATH=src python3 -m vc_engine.batch_extract --api-key-file KEY \
        --sites 10 --max-cost 0.10
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

from vc_engine import extract as ex
from vc_engine.fetch import fetch

BATCH_SYSTEM = ex.SYSTEM_PROMPT.replace(
    "Reply with ONLY a JSON object, no markdown, with exactly these keys:",
    "You receive several sites, each between '=== SITE <n> <url> ===' markers. "
    'Reply with ONLY a JSON object {"sites": [ ... ]} with one entry per site, in order, '
    'each entry having a "url" key (the site URL given) plus exactly these keys. '
    "Never mix information between sites:",
)


def pick_sites(db: Path, n: int) -> list[str]:
    conn = sqlite3.connect(db)
    rows = conn.execute(
        "SELECT website FROM firms WHERE kind='vc' AND website LIKE 'http%'"
        " AND website NOT LIKE '%linkedin%' AND website NOT LIKE '%medium.com%'"
        " AND website NOT LIKE '%instagram%' AND website NOT LIKE '%facebook%'"
        " AND website NOT LIKE '%twitter%' AND website NOT LIKE '%x.com/%'"
        " AND vc_funds >= 2 AND (pe_funds IS NULL OR pe_funds = 0)"
        " AND gross_assets_usd < 5e9 ORDER BY vc_funds DESC LIMIT ?", (n * 4,)
    ).fetchall()
    conn.close()
    return [r[0].rstrip("/") + "/" for r in rows]


def grounded(data: dict, text: str) -> tuple[int, int, int, int]:
    t = text.lower()
    names = [m.get("name", "") for m in data.get("team", []) if isinstance(m, dict)]
    emails = [e for e in data.get("emails", []) if isinstance(e, str)]
    return (len(names), sum(1 for n in names if n.lower() in t),
            len(emails), sum(1 for e in emails if e.lower() in t))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=Path("data/vc_engine.db"))
    ap.add_argument("--sites", type=int, default=10)
    ap.add_argument("--max-cost", type=float, default=0.10)
    ap.add_argument("--api-key-file", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=Path("data/batch-results.json"))
    args = ap.parse_args()
    ex.use_provider("subq")
    key = args.api_key_file.read_text().strip()

    pages: dict[str, str] = {}
    for url in pick_sites(args.db, args.sites):
        if len(pages) >= args.sites:
            break
        r = fetch(url)
        if r.ok and len(r.pruned_text) > 200:
            pages[url] = r.pruned_text[:15000]  # cap per site so 10 fit comfortably

    # A) one site per call
    single, single_log = {}, []
    for url, text in pages.items():
        single[url] = ex.extract_page(key, url, text, single_log)
    cost_single = sum(e.get("cost_usd_est", 0) for e in single_log)
    if cost_single > args.max_cost:
        print("single-run cost over ceiling; stopping before batch")

    # B) all sites in one call
    blob = "\n\n".join(f"=== SITE {i+1} {u} ===\n{t}" for i, (u, t) in enumerate(pages.items()))
    batch_log: list[dict] = []
    content, usage = ex.chat_completion(key, BATCH_SYSTEM, blob)
    batch_log.append({"prompt_tokens": usage.get("prompt_tokens"),
                      "completion_tokens": usage.get("completion_tokens"),
                      "cost_usd_est": round(ex.estimate_cost(usage.get("prompt_tokens", 0),
                                                              usage.get("completion_tokens", 0)), 6)})
    try:
        batch_sites = json.loads(content).get("sites", [])
    except json.JSONDecodeError:
        batch_sites = []
    by_url = {s.get("url"): s for s in batch_sites if isinstance(s, dict)}

    report = {"n_sites": len(pages), "single": {}, "batch": {}}
    for label, getter in (("single", lambda u: single.get(u)), ("batch", lambda u: by_url.get(u))):
        tot = [0, 0, 0, 0]
        missing = 0
        for u, text in pages.items():
            d = getter(u)
            if not d:
                missing += 1
                continue
            for i, v in enumerate(grounded(d, text)):
                tot[i] += v
        report[label] = {"team": tot[0], "team_grounded": tot[1], "emails": tot[2],
                         "emails_grounded": tot[3], "sites_missing_or_invalid": missing}
    report["single"].update({
        "calls": len(single_log),
        "prompt_tokens": sum(e.get("prompt_tokens") or 0 for e in single_log),
        "completion_tokens": sum(e.get("completion_tokens") or 0 for e in single_log),
        "cost_usd_est": round(cost_single, 6)})
    report["batch"].update({
        "calls": 1, "prompt_tokens": batch_log[0]["prompt_tokens"],
        "completion_tokens": batch_log[0]["completion_tokens"],
        "cost_usd_est": batch_log[0]["cost_usd_est"]})
    # agreement: same team names per site?
    agree = 0
    for u in pages:
        a = {m["name"].lower() for m in (single.get(u) or {}).get("team", []) if isinstance(m, dict) and "name" in m}
        b = {m["name"].lower() for m in (by_url.get(u) or {}).get("team", []) if isinstance(m, dict) and "name" in m}
        agree += int(a == b)
    report["sites_with_identical_team"] = agree
    args.out.write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
