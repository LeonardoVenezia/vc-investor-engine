"""Health snapshot of the base: coverage, staleness queue, failures, integrity.
Read-only; writes a JSON snapshot and a short Markdown report for the daily
"is it healthy" check.

    PYTHONPATH=src python3 -m vc_engine.health --db data/vc_engine.db \
        --json-out data/vc_health.json --md-out data/health-report.md
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def _kv(d: dict) -> str:
    return ", ".join(f"{k} {v}" for k, v in d.items()) or "none"


def _pct(part: int, whole: int) -> str:
    return f"{100.0 * part / whole:.1f}%" if whole else "n/a"


def snapshot(db: Path) -> dict:
    conn = sqlite3.connect(db)
    now = datetime.now(timezone.utc)
    iso = now.isoformat(timespec="seconds")
    d7 = (now + timedelta(days=7)).isoformat(timespec="seconds")
    d30 = (now + timedelta(days=30)).isoformat(timespec="seconds")

    total_firms = conn.execute("SELECT count(*) FROM firms").fetchone()[0]
    by_status = dict(conn.execute("SELECT status, count(*) FROM extractions GROUP BY status"))

    people = team_li = team_email = 0
    with_team = with_email = with_contact = 0
    types: Counter = Counter()
    blank_names = 0
    invalid_emails: list[str] = []
    done = conn.execute("SELECT data_json FROM extractions WHERE status='done'").fetchall()
    for (dj,) in done:
        try:
            d = json.loads(dj) if dj else {}
        except json.JSONDecodeError:
            continue
        team = [m for m in (d.get("team") or []) if isinstance(m, dict)]
        named = [m for m in team if (m.get("name") or "").strip()]
        blank_names += len(team) - len(named)
        people += len(named)
        team_li += sum(1 for m in named if m.get("linkedin"))
        team_email += sum(1 for m in named if m.get("email"))
        if named:
            with_team += 1
        emails = [e for e in (d.get("emails") or []) if isinstance(e, str)]
        if emails:
            with_email += 1
        if d.get("contact_url"):
            with_contact += 1
        types[d.get("investor_type") or "unset"] += 1
        for e in emails:
            if not EMAIL_RE.fullmatch(e.strip()):
                invalid_emails.append(e)

    pitch_firms = conn.execute("SELECT count(DISTINCT firm_id) FROM pitch_emails "
                               "WHERE emails_json != '[]'").fetchone()[0]
    x_firms = conn.execute("SELECT count(*) FROM channels WHERE x_json != '[]'").fetchone()[0]
    pitch_url_firms = conn.execute("SELECT count(*) FROM channels WHERE pitch_json != '[]'").fetchone()[0]

    pages_total = conn.execute("SELECT count(*) FROM pages").fetchone()[0]
    page_status = dict(conn.execute("SELECT status, count(*) FROM pages GROUP BY status"))
    page_tier = dict(conn.execute("SELECT tier, count(*) FROM pages GROUP BY tier"))
    due_now = conn.execute("SELECT count(*) FROM pages WHERE next_due_at <= ? AND status != 'blocked'",
                           (iso,)).fetchone()[0]
    due_7d = conn.execute("SELECT count(*) FROM pages WHERE next_due_at <= ? AND status != 'blocked'",
                          (d7,)).fetchone()[0]
    due_30d = conn.execute("SELECT count(*) FROM pages WHERE next_due_at <= ? AND status != 'blocked'",
                           (d30,)).fetchone()[0]
    never_fetched = conn.execute("SELECT count(*) FROM pages WHERE last_fetched_at IS NULL").fetchone()[0]

    ce_total = conn.execute("SELECT count(*) FROM change_events").fetchone()[0]
    ce_kind = dict(conn.execute("SELECT kind, count(*) FROM change_events GROUP BY kind"))
    ce_7d = conn.execute("SELECT count(*) FROM change_events WHERE at >= ?",
                         ((now - timedelta(days=7)).isoformat(timespec="seconds"),)).fetchone()[0]

    errs: Counter = Counter()
    for (note,) in conn.execute("SELECT note FROM extractions WHERE status='fetch_failed'"):
        note = note or ""
        m = re.search(r"HTTP Error (\d{3})", note)
        if m:
            head = f"HTTP {m.group(1)}"
        elif note.startswith("empty page"):
            head = "empty page (thin/menu-only)"
        elif note.startswith("timeout"):
            head = "timeout"
        else:
            head = note.split(":")[0].strip() or "unknown"
        errs[head] += 1

    orphan_pages = conn.execute("SELECT count(*) FROM pages WHERE firm_id NOT IN (SELECT id FROM firms)").fetchone()[0]
    orphan_ext = conn.execute("SELECT count(*) FROM extractions WHERE firm_id NOT IN (SELECT id FROM firms)").fetchone()[0]
    dup_sites = conn.execute(
        "SELECT count(*) FROM (SELECT lower(rtrim(website,'/')) w, count(*) c FROM firms "
        "WHERE website LIKE 'http%' GROUP BY w HAVING c > 1)").fetchone()[0]
    no_site = conn.execute("SELECT count(*) FROM firms WHERE website IS NULL OR website NOT LIKE 'http%'").fetchone()[0]

    families = {"total": None, "firms_in_shared_site_groups": 0}
    try:
        families["total"] = conn.execute("SELECT count(DISTINCT family_id) FROM firm_families").fetchone()[0]
        families["firms_in_shared_site_groups"] = conn.execute(
            "SELECT count(*) FROM firm_families WHERE family_size > 1").fetchone()[0]
    except sqlite3.OperationalError:
        pass

    done_n = by_status.get("done", 0)
    return {
        "generated_at": iso,
        "firms": {"total": total_firms, "by_status": by_status, "done": done_n,
                  "with_team": with_team, "with_email": with_email,
                  "with_contact_url": with_contact, "with_pitch_url": pitch_url_firms,
                  "with_pitch_email": pitch_firms, "with_x": x_firms,
                  "without_website": no_site},
        "people": {"total": people, "with_linkedin": team_li, "with_email": team_email},
        "investor_types": dict(types.most_common()),
        "pages": {"total": pages_total, "by_status": page_status, "by_tier": page_tier,
                  "due_now": due_now, "due_7d": due_7d, "due_30d": due_30d,
                  "never_fetched": never_fetched},
        "change_events": {"total": ce_total, "last_7d": ce_7d, "by_kind": ce_kind},
        "failures": {"fetch_failed": by_status.get("fetch_failed", 0),
                     "blocked": by_status.get("blocked", 0),
                     "top_errors": errs.most_common(5)},
        "families": families,
        "integrity": {"orphan_pages": orphan_pages, "orphan_extractions": orphan_ext,
                      "duplicate_websites": dup_sites, "invalid_emails": len(invalid_emails),
                      "blank_team_names": blank_names},
    }


def render(s: dict) -> str:
    f, p, pg, it = s["firms"], s["people"], s["pages"], s["integrity"]
    d = f["done"]
    lines = [
        f"# VC investor base - health report ({s['generated_at'][:10]})",
        "",
        f"- Firms in base: **{f['total']}**; extracted: **{d}** "
        f"({_pct(d, f['total'])} of all, {f['by_status'].get('fetch_failed', 0)} fetch-failed, "
        f"{f['by_status'].get('blocked', 0)} robots-blocked).",
        f"- People: **{p['total']}** ({_pct(p['with_linkedin'], p['total'])} with LinkedIn, "
        f"{_pct(p['with_email'], p['total'])} with email).",
        f"- Firms with a published email: **{f['with_email']}** ({_pct(f['with_email'], d)} of extracted); "
        f"pitch email adds {f['with_pitch_email']} firms, pitch URL {f['with_pitch_url']}, X handle {f['with_x']}.",
        f"- Pages tracked: {pg['total']} ({_kv(pg['by_status'])}); due now {pg['due_now']}, "
        f"next 7d {pg['due_7d']}, next 30d {pg['due_30d']}; tiers {_kv(pg['by_tier'])}.",
        f"- Change events: {s['change_events']['total']} total, {s['change_events']['last_7d']} in the last 7 days.",
    ]
    if s["families"]["total"]:
        lines.append(f"- Fund families: **{s['families']['total']}** distinct from {f['total']} registered entities "
                     f"({s['families']['firms_in_shared_site_groups']} entities share a website).")
    lines += [
        "",
        "## Integrity",
        "",
        f"- Orphan pages: {it['orphan_pages']}; orphan extractions: {it['orphan_extractions']}; "
        f"duplicate websites: {it['duplicate_websites']}; invalid emails: {it['invalid_emails']}; "
        f"blank team names: {it['blank_team_names']}; firms without a website: {f['without_website']}.",
        "",
        "## Investor type",
        "",
    ]
    lines += [f"- {k}: {v}" for k, v in s["investor_types"].items()]
    lines += ["", "## Fetch failures (top error classes)", ""]
    lines += [f"- {k}: {v}" for k, v in s["failures"]["top_errors"]] or ["- none"]
    lines += [""]
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=Path("data/vc_engine.db"))
    ap.add_argument("--json-out", type=Path, default=None)
    ap.add_argument("--md-out", type=Path, default=None)
    a = ap.parse_args()
    s = snapshot(a.db)
    if a.json_out:
        a.json_out.write_text(json.dumps(s, indent=2))
    md = render(s)
    if a.md_out:
        a.md_out.write_text(md)
    print(md)


if __name__ == "__main__":
    main()
