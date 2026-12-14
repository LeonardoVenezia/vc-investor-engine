"""Orden viejo vs orden nuevo sobre las mismas portadas, sin llamar al modelo."""
import argparse
import sqlite3
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlparse

from vc_engine import extract as ex
from vc_engine.ai_scrape import _link_score, _rank_team_links
from vc_engine.fetch import fetch_ladder, set_host_delay

TEAM_SEGS = ("team", "people", "leadership", "professionals", "equipo", "nosotros", "who-we-are")


def seg_words(u):
    return [x.split(".")[0] for x in urlparse(u).path.lower().split("/") if x]


def is_team(u):
    return any(s in TEAM_SEGS or s.startswith("team-") for s in seg_words(u))


def old_pick(text, host):
    """El orden viejo: primer enlace del texto que contenga una pista, sin ordenar."""
    for link in ex.find_subpage_links(text, limit=10):
        if urlparse(link).netloc.lower() == host:
            return link
    return ""


def new_pick(text, host, home):
    ranked = _rank_team_links(ex.find_subpage_links(text, limit=1000), host, home)
    if ranked and _link_score(ranked[0]) > 0:
        return ranked[0]
    return f"https://{host}/team"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, required=True)
    ap.add_argument("--limit", type=int, default=20)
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
    old_ok = new_ok = n = 0
    for fid, home, team in picks[: a.limit]:
        res = fetch_ladder(home)
        if not res.ok or not res.pruned_text:
            continue
        host = urlparse(home).netloc.lower()
        o, nw = old_pick(res.pruned_text, host), new_pick(res.pruned_text, host, home)
        o_ok = is_team(o) and bool(set(seg_words(o)) & set(seg_words(team)))
        n_ok = is_team(nw) and bool(set(seg_words(nw)) & set(seg_words(team)))
        n += 1
        old_ok += o_ok
        new_ok += n_ok
        print(f"  {fid}: viejo {'bien' if o_ok else 'mal'} ({o.split('/')[-1][:28] or '—'}) | "
              f"nuevo {'bien' if n_ok else 'mal'} ({nw.split('/')[-1][:28] or '—'}) | equipo {team.split('/')[-1][:28]}")
    print(f"\npáginas comparadas {n} | aciertos orden viejo {old_ok} | aciertos orden nuevo {new_ok}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
