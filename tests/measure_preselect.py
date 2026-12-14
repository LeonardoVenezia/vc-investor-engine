"""Cuántas de las firmas 'sólo portada' quedan rescatadas por la preselección (sin modelo).

Baja la portada de cada firma pendiente sin página de equipo, corre el ordenador de enlaces y
cuenta en cuántas aparece un enlace de equipo que se pueda extraer en lugar de la portada.
"""
import argparse
import csv
from pathlib import Path
from urllib.parse import urlparse

from vc_engine import extract as ex
from vc_engine.ai_scrape import _is_team_url, _link_score, _rank_team_links
from vc_engine.fetch import fetch_ladder, set_host_delay


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", type=Path, required=True)
    ap.add_argument("--limit", type=int, default=30)
    a = ap.parse_args()
    set_host_delay(1.5)
    rows = [r for r in csv.DictReader(a.csv.open()) if not _is_team_url(r["url"])]
    print(f"firmas sin página de equipo: {len(rows)}; se muestrean {a.limit}")
    rescued = dead = total = 0
    for r in rows[: a.limit]:
        res = fetch_ladder(r["url"])
        if not res.ok or len(res.pruned_text) < 200:
            dead += 1
            continue
        total += 1
        host = urlparse(r["url"]).netloc.lower()
        ranked = _rank_team_links(ex.find_subpage_links(res.pruned_text, limit=1000), host, r["url"])
        if ranked and _link_score(ranked[0]) > 0:
            rescued += 1
    print(f"legibles {total} | con enlace de equipo {rescued} ({rescued/max(total,1):.0%}) | "
          f"portadas caídas o vacías {dead}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
