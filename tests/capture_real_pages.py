"""Save the pruned text of real pages so eval7 can be labelled and scored offline later.

This is the ONLY step that touches the network, and it refuses to run without --authorized: a
new read of real sites is a collection run, which is paused until the owner approves it. It uses
the same fetcher as the crawler, so robots.txt, the per-host delay and the declared User-Agent
all apply, and a refusal (robots, 429, 403, 5xx) is recorded and never escalated.

It writes text only: tests/fixtures/extract/eval7/pages/<firm_id>.txt plus manifest.json.
It does not touch the database, does not write to scraper-data, and does not extract anything.

    python3 tests/capture_real_pages.py --authorized --urls-file urls.txt [--limit 50]

urls.txt: one "firm_id url" per line (or just a url; the firm_id is then the line number).
"""
import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).parent / "fixtures" / "extract"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--authorized", action="store_true",
                    help="required: confirms the owner approved this read of real pages")
    ap.add_argument("--urls-file", type=Path, required=True)
    ap.add_argument("--limit", type=int, default=50)
    ap.add_argument("--host-delay", type=float, default=2.5)
    ap.add_argument("--set", default="eval7", help="carpeta de set: eval7, eval8, eval9...")
    a = ap.parse_args()
    if not a.authorized:
        print("negado: una lectura nueva de sitios reales es una corrida de recolección y está en "
              "pausa. Volvé a correr con --authorized sólo cuando el dueño lo haya aprobado.")
        return 2

    from vc_engine.fetch import fetch_ladder, set_host_delay

    set_host_delay(a.host_delay)
    OUT = BASE / a.set
    pages = OUT / "pages"
    pages.mkdir(parents=True, exist_ok=True)
    manifest_path = pages / "manifest.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}

    lines = [ln.strip() for ln in a.urls_file.read_text().splitlines() if ln.strip()]
    if len(lines) > a.limit:
        print(f"aviso: {len(lines)} líneas, se usan las primeras {a.limit}")
        lines = lines[: a.limit]
    ok = skipped = 0
    for i, line in enumerate(lines, 1):
        parts = line.split()
        firm_id, url = (parts[0], parts[1]) if len(parts) > 1 else (str(i), parts[0])
        res = fetch_ladder(url)
        if not res.ok or len(res.pruned_text) < 200:
            print(f"  {firm_id} {url}: no usable ({res.error or 'texto muy corto'})")
            skipped += 1
            continue
        text = res.pruned_text
        (pages / f"{firm_id}.txt").write_text(text)
        manifest[firm_id] = {
            "url": url, "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "chars": len(text), "sha256": hashlib.sha256(text.encode()).hexdigest()[:16],
            "fetch_method": getattr(res, "method", None) or "plain",
        }
        ok += 1
        print(f"  {firm_id} {url}: {len(text)} caracteres")
    manifest_path.write_text(json.dumps(manifest, indent=1, ensure_ascii=False))
    print(f"guardadas {ok}, salteadas {skipped}. Etiquetar con tests/label_real_pages.py --init")
    return 0


if __name__ == "__main__":
    sys.exit(main())
