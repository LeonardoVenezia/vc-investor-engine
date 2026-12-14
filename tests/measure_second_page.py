"""Mide, en firmas que hoy quedan vacías, cuántos nombres del heurístico se recuperan.

Uso: PYTHONPATH=src python3 tests/measure_second_page.py --db RUTA --api-key-file RUTA \
        --jsonl /tmp/ai_scrape.jsonl --out /tmp/second_page_eval.jsonl --limit 10
Reanudable: saltea las firmas ya presentes en --out.
"""
import argparse
import json
import sqlite3
import unicodedata
from pathlib import Path

from vc_engine import extract as ex
from vc_engine.ai_scrape import _one_firm
from vc_engine.fetch import set_host_delay


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    return " ".join("".join(c for c in s if not unicodedata.combining(c)).lower().split())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, required=True)
    ap.add_argument("--api-key-file", type=Path, required=True)
    ap.add_argument("--jsonl", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--limit", type=int, default=10)
    a = ap.parse_args()

    set_host_delay(2.0)
    ex.use_provider("subq")
    key = a.api_key_file.read_text().strip()
    db = sqlite3.connect(a.db)
    rows = [json.loads(line) for line in a.jsonl.read_text().splitlines()]
    done = {r["firm_id"] for r in rows if r["status"] == "done"}
    legacy: dict[int, list[str]] = {}
    for fid, dj in db.execute("select firm_id,data_json from extractions where status='done'"):
        d = json.loads(dj or "{}")
        legacy[fid] = [p.get("name") for p in (d.get("team") or []) if p.get("name")]

    # firmas vacías donde el heurístico tenía gente Y no hay página de equipo guardada:
    # los casos de verdad "sólo portada", que son los que el seguidor tiene que resolver
    from urllib.parse import urlparse

    def teamish(u: str) -> bool:
        segs = [x for x in urlparse(u).path.lower().split("/") if x]
        return any(sg in ("team", "people", "leadership", "about", "equipo", "nosotros",
                          "professionals", "who-we-are") or sg.startswith("team-") for sg in segs)

    have_team = {fid for (fid,) in db.execute("select distinct firm_id from pages where status='ok'")}
    ok_pages: dict[int, list[str]] = {}
    for fid, u in db.execute("select firm_id,url from pages where status='ok'"):
        ok_pages.setdefault(fid, []).append(u)
    targets = [(r["firm_id"], r["url"]) for r in rows
               if r["status"] == "done" and not (r.get("team") or []) and legacy.get(r["firm_id"])
               and not any(teamish(u) for u in ok_pages.get(r["firm_id"], []))]
    already = set()
    if a.out.exists():
        already = {json.loads(line)["firm_id"] for line in a.out.read_text().splitlines() if line.strip()}
    targets = [(f, u) for f, u in targets if f not in already][: a.limit]
    print(f"a medir {len(targets)} firmas", flush=True)
    for fid, url in targets:
        try:
            rec = _one_firm(key, url) or {"status": "fetch_failed"}
        except Exception as exc:                      # noqa: BLE001 - una firma no corta la medición
            rec = {"status": "fetch_failed", "error": f"{type(exc).__name__}: {exc}"}
        names = legacy.get(fid) or []
        got = [p["name"] for p in (rec.get("team") or [])]
        low = norm(" ".join(got))
        recovered = sum(1 for n in names if norm(n) in low)
        out = {"firm_id": fid, "url": url, "status": rec.get("status"),
               "second_page": rec.get("second_page", ""), "legacy": len(names),
               "recovered": recovered, "got": len(got),
               "tokens": (rec.get("prompt_tokens") or 0) + (rec.get("completion_tokens") or 0)}
        with a.out.open("a") as fh:
            fh.write(json.dumps(out, ensure_ascii=False) + "\n")
        print(f"  {fid}: legado {len(names)} | recuperados {recovered} | "
              f"segunda página {'sí' if out['second_page'] else 'no'} | tokens {out['tokens']}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
