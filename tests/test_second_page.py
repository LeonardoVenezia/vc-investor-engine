"""Cuando la página pedida no trae equipo, se sigue el enlace de equipo del mismo dominio."""
import json

import vc_engine.ai_scrape as ai


class _Res:
    def __init__(self, ok, text, error=None):
        self.ok = ok
        self.pruned_text = text
        self.error = error


HOME = ("Home\n## Our Team <https://firma.test/team>\n## Our Team\nWe back founders.\n"
        "Contacto <https://firma.test/contact>\n" + "relleno de la portada sin personas\n" * 20)
TEAM = ("## Our Team\nAna Ruiz, Partner\nBeto Sosa, Principal\n"
        + "texto de la pagina de equipo\n" * 12)


def test_follows_team_link_when_home_has_nobody(monkeypatch):
    def fake_fetch(url):
        return _Res(True, TEAM) if url.endswith("/team") else _Res(True, HOME)

    def fake_extract(key, url, text, log):
        log.append({"prompt_tokens": 1, "completion_tokens": 1, "text_chars": len(text)})
        if "Ana Ruiz" in text:
            return {"team": [{"name": "Ana Ruiz", "role": "Partner"},
                             {"name": "Beto Sosa", "role": "Principal"}], "emails": []}
        return {"team": [], "emails": []}

    monkeypatch.setattr(ai, "fetch_ladder", fake_fetch)
    monkeypatch.setattr(ai.ex, "extract_page", fake_extract)
    monkeypatch.setattr(ai.ex, "keep_evidenced",
                        lambda team, texts: (team, {"kept": len(team), "dropped_quote_mismatch": 0}))
    monkeypatch.setattr(ai.ex, "find_subpage_links",
                        lambda text, limit=3: ["https://firma.test/team", "https://firma.test/contact"])
    rec = ai._one_firm("k", "https://firma.test/")
    # con la preselección, la página de equipo se extrae directamente: ya no hace falta
    # una segunda llamada al modelo para seguirla
    assert [p["name"] for p in rec["team"]] == ["Ana Ruiz", "Beto Sosa"]
    assert rec["page_url"] == "https://firma.test/team"
    assert rec["second_page"] == ""


def test_does_not_follow_a_link_to_another_domain(monkeypatch):
    monkeypatch.setattr(ai, "fetch_ladder", lambda u: _Res(True, HOME))
    monkeypatch.setattr(ai.ex, "extract_page", lambda k, u, t, l: {"team": [], "emails": []})
    monkeypatch.setattr(ai.ex, "keep_evidenced", lambda team, texts: (team, {"kept": 0}))
    monkeypatch.setattr(ai.ex, "find_subpage_links", lambda text, limit=3: ["https://otro.test/team"])
    rec = ai._one_firm("k", "https://firma.test/")
    assert rec["team"] == [] and rec["second_page"] == ""


def test_merge_team_drops_duplicates():
    a = [{"name": "Ana Ruiz"}, {"name": "Beto Sosa"}]
    b = [{"name": "ana  ruiz"}, {"name": "Carla Diaz"}]
    assert [p["name"] for p in ai._merge_team(a, b)] == ["Ana Ruiz", "Beto Sosa", "Carla Diaz"]


def test_team_link_is_ranked_above_an_irrelevant_one():
    links = ["https://team8.vc/cybersecurity/", "https://team8.vc/team/",
             "https://team8.vc/portfolio/", "https://otro.test/team"]
    ranked = ai._rank_team_links(links, "team8.vc", "https://team8.vc/")
    assert ranked[0] == "https://team8.vc/team/"
    assert all("otro.test" not in l for l in ranked)


def test_about_beats_portfolio_but_loses_to_team():
    links = ["https://f.test/about", "https://f.test/team", "https://f.test/portfolio"]
    ranked = ai._rank_team_links(links, "f.test", "https://f.test/")
    assert ranked == ["https://f.test/team", "https://f.test/about", "https://f.test/portfolio"]


def test_does_not_fire_when_the_first_page_gave_one_person(monkeypatch):
    """La regla es 'cero personas': una sola persona alcanza para no gastar una segunda página."""
    monkeypatch.setattr(ai, "fetch_ladder", lambda u: _Res(True, HOME))
    monkeypatch.setattr(ai.ex, "extract_page",
                        lambda k, u, t, l: {"team": [{"name": "Ana Ruiz"}], "emails": []})
    monkeypatch.setattr(ai.ex, "keep_evidenced", lambda team, texts: (team, {"kept": len(team)}))
    monkeypatch.setattr(ai.ex, "find_subpage_links", lambda text, limit=3: ["https://firma.test/team"])
    rec = ai._one_firm("k", "https://firma.test/")
    assert rec["second_page"] == "" and len(rec["team"]) == 1


def test_extracts_the_team_page_when_the_requested_one_is_a_home(monkeypatch):
    """Elegir la página antes de extraer: una sola llamada al modelo, la de la página de equipo."""
    seen = []

    def fake_fetch(url):
        return _Res(True, TEAM) if url.endswith("/team") else _Res(True, HOME)

    def fake_extract(key, url, text, log):
        seen.append(url)
        log.append({"prompt_tokens": 1, "completion_tokens": 1, "text_chars": len(text)})
        if "Ana Ruiz" in text:
            return {"team": [{"name": "Ana Ruiz", "role": "Partner"}], "emails": []}
        return {"team": [], "emails": []}

    monkeypatch.setattr(ai, "fetch_ladder", fake_fetch)
    monkeypatch.setattr(ai.ex, "extract_page", fake_extract)
    monkeypatch.setattr(ai.ex, "keep_evidenced", lambda team, texts: (team, {"kept": len(team)}))
    monkeypatch.setattr(ai.ex, "find_subpage_links", lambda text, limit=3: ["https://firma.test/team"])
    rec = ai._one_firm("k", "https://firma.test/")
    assert seen == ["https://firma.test/team"]
    assert rec["page_url"] == "https://firma.test/team"
    assert rec["second_page"] == ""


def test_empty_extraction_never_starts_second_pass(monkeypatch):
    fetches, extracts = [], []
    monkeypatch.setattr(ai, 'fetch_ladder', lambda u: (fetches.append(u), _Res(True, TEAM))[1])
    monkeypatch.setattr(ai.ex, 'extract_page', lambda k,u,t,l: (extracts.append(u), {'team':[]})[1])
    url = 'https://firma.test/team'
    rec = ai._one_firm('mock', url)
    assert not rec['team'] and not rec['second_page']
    assert fetches == extracts == [url]
