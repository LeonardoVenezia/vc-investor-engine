"""Scrape the base with SubQ as the extractor, saving page by page.

Resumable and incremental: every page that finishes is appended to the JSONL immediately, so a
cut costs at most one page. Skips firm_ids already present in the file. Robots.txt, the per-host
delay and the declared User-Agent come from fetch.py; no credentials are used for the sites.

    python3 -m vc_engine.ai_scrape --api-key-file KEY --out /tmp/ai_scrape.jsonl --minutes 10
"""
import argparse
import concurrent.futures
import json
import time
from datetime import datetime, timezone
from pathlib import Path

from . import extract as ex
from .fetch import fetch_ladder, set_host_delay

TEAMISH = ("team", "about", "people", "equipo", "nosotros", "leadership", "professionals",
           "who-we-are", "our-team", "partners")


def candidates(db_path: Path, done: set[str], limit: int) -> list[tuple[int, str]]:
    import sqlite3

    db = sqlite3.connect(db_path)
    rows = db.execute(
        """select p.firm_id, p.url, p.tier from pages p
           where p.status='ok' and p.firm_id in (select firm_id from extractions where status='done')"""
    ).fetchall()
    best: dict[int, tuple[int, str]] = {}
    for firm_id, url, tier in rows:
        score = (2 if any(w in url.lower() for w in TEAMISH) else 0) + (1 if tier == "A" else 0)
        if firm_id not in best or score > best[firm_id][0]:
            best[firm_id] = (score, url)
    out = [(fid, url) for fid, (_, url) in sorted(best.items()) if str(fid) not in done]
    return out[:limit]


def _one_firm(key: str, url: str) -> dict | None:
    """Fetch one page and extract it. Runs in a thread so a slow host can be abandoned."""
    res = fetch_ladder(url)
    if not res.ok or len(res.pruned_text) < 200:
        return {"status": "fetch_failed", "error": (res.error or "short text"),
                "at": datetime.now(timezone.utc).isoformat()}
    log: list[dict] = []
    data = ex.extract_page(key, url, res.pruned_text, log) or {}
    team, stats = ex.keep_evidenced(data.get("team") or [], [res.pruned_text])
    return {"status": "done", "firm_name": data.get("firm_name"), "team": team,
            "emails": data.get("emails") or [], "stats": stats,
            "prompt_tokens": sum(e.get("prompt_tokens") or 0 for e in log),
            "completion_tokens": sum(e.get("completion_tokens") or 0 for e in log),
            "at": datetime.now(timezone.utc).isoformat()}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=Path("data/vc_engine.db"))
    ap.add_argument("--api-key-file", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=Path("/tmp/ai_scrape.jsonl"))
    ap.add_argument("--minutes", type=float, default=10.0)
    ap.add_argument("--limit", type=int, default=100000)
    ap.add_argument("--host-delay", type=float, default=2.0)
    ap.add_argument("--per-firm-seconds", type=float, default=35.0)
    a = ap.parse_args()

    key = a.api_key_file.read_text().strip()
    ex.use_provider("subq")
    set_host_delay(a.host_delay)
    done = set()
    if a.out.exists():
        for line in a.out.read_text().splitlines():
            try:
                done.add(str(json.loads(line)["firm_id"]))
            except Exception:
                pass
    todo = candidates(a.db, done, a.limit)
    print(f"pendientes {len(todo)}; ya hechos {len(done)}; tope {a.minutes} min", flush=True)
    started = time.time()
    ok = failed = 0
    for firm_id, url in todo:
        if (time.time() - started) / 60 > a.minutes:
            print("tope de tiempo alcanzado; corto limpio", flush=True)
            break
        # one slow host must not eat the whole window: cap fetch+extract per firm and move on
        pool = concurrent.futures.ThreadPoolExecutor(max_workers=1)
        fut = pool.submit(_one_firm, key, url)
        try:
            rec = fut.result(timeout=a.per_firm_seconds)
        except concurrent.futures.TimeoutError:
            rec = {"status": "fetch_timeout", "error": f"excedio {a.per_firm_seconds}s",
                   "at": datetime.now(timezone.utc).isoformat()}
        pool.shutdown(wait=False)          # a hung worker is abandoned, never awaited
        rec["firm_id"] = firm_id
        rec["url"] = url
        ok += rec["status"] == "done"
        failed += rec["status"] != "done"
        with a.out.open("a") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print(f"  {firm_id} {rec['status']} personas={len(rec.get('team') or [])} "
              f"tokens={rec.get('prompt_tokens', 0) + rec.get('completion_tokens', 0)}", flush=True)
        continue
        if not res.ok or len(res.pruned_text) < 200:
            failed += 1
            rec = {"firm_id": firm_id, "url": url, "status": "fetch_failed",
                   "error": (res.error or "short text"), "at": datetime.now(timezone.utc).isoformat()}
        else:
            log: list[dict] = []
            data = ex.extract_page(key, url, res.pruned_text, log) or {}
            team, stats = ex.keep_evidenced(data.get("team") or [], [res.pruned_text])
            rec = {"firm_id": firm_id, "url": url, "status": "done",
                   "firm_name": data.get("firm_name"), "team": team,
                   "emails": data.get("emails") or [], "stats": stats,
                   "prompt_tokens": sum(e.get("prompt_tokens") or 0 for e in log),
                   "completion_tokens": sum(e.get("completion_tokens") or 0 for e in log),
                   "at": datetime.now(timezone.utc).isoformat()}
            ok += 1
        with a.out.open("a") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print(f"  {firm_id} {rec['status']} personas={len(rec.get('team') or [])} "
              f"tokens={rec.get('prompt_tokens', 0) + rec.get('completion_tokens', 0)}", flush=True)
    print(f"listo: {ok} páginas guardadas, {failed} fallidas, {len(done) + ok + failed} en total",
          flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
