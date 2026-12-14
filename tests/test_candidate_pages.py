"""La selección de página por firma: la página de equipo gana aunque el dominio diga "team"."""
import sqlite3

from vc_engine.ai_scrape import candidates


def _db(path, rows):
    db = sqlite3.connect(path)
    db.execute("create table pages (firm_id int, url text, tier text, status text)")
    db.execute("create table extractions (firm_id int, status text)")
    db.executemany("insert into pages values (?,?,?,?)", [(f, u, t, "ok") for f, u, t in rows])
    db.executemany("insert into extractions values (?,?)", [(f, "done") for f in {r[0] for r in rows}])
    db.commit()
    db.close()


def test_team_page_beats_home_even_when_domain_says_team(tmp_path):
    p = tmp_path / "db.sqlite"
    _db(p, [(8, "https://team8.vc/", "A"), (8, "https://team8.vc/team/", "A"),
            (229, "https://sofinnovapartners.com/", "A"),
            (229, "https://sofinnovapartners.com/team", "A")])
    got = dict(candidates(p, set(), 10))
    assert got[8] == "https://team8.vc/team/"
    assert got[229] == "https://sofinnovapartners.com/team"


def test_home_is_used_when_there_is_no_team_page(tmp_path):
    p = tmp_path / "db.sqlite"
    _db(p, [(65, "https://foundationcapital.com/", "A")])
    assert dict(candidates(p, set(), 10))[65] == "https://foundationcapital.com/"


def test_done_firms_are_skipped(tmp_path):
    p = tmp_path / "db.sqlite"
    _db(p, [(8, "https://team8.vc/team/", "A")])
    assert candidates(p, {"8"}, 10) == []
