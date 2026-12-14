"""Valida el ordenador de enlaces sin llamar al modelo.

Para cada firma que en la base tiene portada y página de equipo guardadas, baja SÓLO la portada,
corre el ordenador sobre sus enlaces y compara la elección con la página de equipo conocida.
"""
import argparse
import sqlite3
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlparse

from vc_engine import extract as ex
from vc_engine.ai_scrape import _link_score, _rank_team_links
from vc_engine.fetch import fetch_ladder, set_host_delay

TEAM_SEGS = ("team", "people", "leadership", "professionals", "equipo", "nosotros", "who-we-are")


def seg_words(u: str) -> list[str]:
    return [x.split(".")[0] for x in urlparse(u).path.lower().split("/") if x]


def is_team(u: str) -> bool:
    return any(s in TEAM_SEGS or s.startswith("team-") for s in seg_words(u))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, required=True)
    ap.add_argument("--limit", type=int, default=10)
    a = ap.parse_args()
    set_host_delay(1.5)
    db = sqlite3.connect(a.db)
    pages = defaultdict(list)
    for fid, u in db.execute("select firm_id,url from pages where status='ok'"):
        pages[fid].append(u)

    picks = []
    for fid, urls in pages.items():
        home = next((u for u in urls if not is_team(u)), None)
        team = next((u for u in urls if is_team(u)), None)
        if home and team:
            picks.append((fid, home, team))
    print(f"firmas con portada y equipo en la base: {len(picks)}")
    hits = misses = empty = 0
    for fid, home, team in picks[: a.limit]:
        res = fetch_ladder(home)
        if not res.ok or not res.pruned_text:
            empty += 1
            print(f"  {fid}: no se pudo bajar la portada ({res.error})")
            continue
        ranked = _rank_team_links(ex.find_subpage_links(res.pruned_text, limit=1000),
                                  urlparse(home).netloc.lower(), home)
        choice = ranked[0] if ranked and _link_score(ranked[0]) > 0 else f"https://{urlparse(home).netloc}/team"
        ok = is_team(choice) and seg_words(choice)[-1:] == seg_words(team)[-1:]
        ok = ok or (is_team(choice) and seg_words(choice) and seg_words(choice)[0] == seg_words(team)[0])
        hits += ok
        misses += not ok
        print(f"  {fid}: eligió {choice[:60]} | equipo conocido {team[:60]} | {'bien' if ok else 'mal'}")
    print(f"\naciertos {hits} | errores {misses} | portadas ilegibles {empty}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
