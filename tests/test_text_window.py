"""El texto que se le manda al modelo: la cabeza y las ventanas de equipo, nunca menos que antes."""
from vc_engine.extract import select_text


def _page(team_at: int, total: int = 200_000) -> str:
    filler = "relleno de la pagina sin personas\n"
    body = (filler * (total // len(filler) + 1))[:total]
    team = "\n## Our Team\nAna Ruiz, Partner\nBeto Sosa, Principal\nCarla Diaz, Associate\n"
    return body[:team_at] + team + body[team_at:]


def test_short_page_passes_through():
    t = "## Our Team\nAna Ruiz, Partner\n"
    assert select_text(t) == t


def test_team_block_past_the_old_cut_is_included():
    t = _page(150_000)
    out = select_text(t)
    assert "Ana Ruiz" in out and "Beto Sosa" in out


def test_never_sends_less_than_the_old_fixed_cut():
    for at in (1_000, 40_000, 90_000, 150_000, 190_000):
        assert len(select_text(_page(at))) >= 59_000


def test_no_team_heading_still_sends_the_budget():
    t = "x" * 120_000
    out = select_text(t)
    assert len(out) >= 59_000 and out.startswith("x")
