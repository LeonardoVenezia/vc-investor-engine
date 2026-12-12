"""Section context decides whether a name without a title can be a person at all."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from vc_engine.heuristic_extract import extract
from vc_engine.prune import prune_html
from vc_engine.sections import heading_kind, section_of

TEAM_GRID = """<html><body><main><h1>Two Rivers</h1>
<p>We back founders from seed to Series B with a long-term view.</p>
<h2>Team</h2><div class="row"><div><p>Anna Kovacs</p><p>Peter Nagy</p></div></div>
</main></body></html>"""

PORTFOLIO_LIST = """<html><body><main><h1>Two Rivers</h1>
<p>We back founders from seed to Series B with a long-term view.</p>
<h2>Portfolio founders</h2><p>Hugo Marin</p><p>Iris Cole</p></main></body></html>"""


class SectionTest(unittest.TestCase):
    def test_heading_kind(self):
        self.assertEqual(heading_kind("Team"), "team")
        self.assertEqual(heading_kind("Nosso time"), "team")
        self.assertEqual(heading_kind("Portfolio"), "portfolio")
        self.assertIsNone(heading_kind("Ana Ruiz"))
        self.assertIsNone(heading_kind("We invest in founder-led companies from seed to Series B"))

    def test_section_of_a_quote(self):
        text = "Team\nAna Ruiz, Partner\nNews\nAna Ruiz, Partner at Acme Robotics"
        self.assertEqual(section_of(text, "Ana Ruiz, Partner"), "team")
        self.assertEqual(section_of(text, "Ana Ruiz, Partner at Acme Robotics"), "news")

    def test_names_under_a_team_heading_are_people_without_a_title(self):
        team = extract(prune_html(TEAM_GRID, base_url="https://x.test/"))["team"]
        names = {p["name"] for p in team}
        self.assertEqual(names, {"Anna Kovacs", "Peter Nagy"})
        self.assertTrue(all(p["role"] is None and p.get("role_missing") for p in team))

    def test_names_under_a_portfolio_heading_are_not_people(self):
        team = extract(prune_html(PORTFOLIO_LIST, base_url="https://x.test/"))["team"]
        self.assertEqual(team, [])

    def test_the_firm_name_is_not_a_person(self):
        html = TEAM_GRID.replace("<h2>Team</h2>", "<h2>Team</h2><p>Northline Ventures</p>")
        names = {p["name"] for p in extract(prune_html(html, base_url="https://x.test/"))["team"]}
        self.assertNotIn("Northline Ventures", names)


if __name__ == "__main__":
    unittest.main()


PROSE = """<html><body><main><h1>Harbor West</h1>
<p>We back technical founders building durable companies.</p>
<p>Our team is led by Marta Quiroga and supported by Ben Ashford, who joined in 2019.</p>
<p>Portfolio companies include Lumen Health and Orbit Freight.</p></main></body></html>"""


class ProseTest(unittest.TestCase):
    def test_names_after_a_team_cue_are_people_without_a_title(self):
        team = extract(prune_html(PROSE, base_url="https://x.test/"))["team"]
        names = {p["name"] for p in team}
        self.assertEqual(names, {"Marta Quiroga", "Ben Ashford"})
        self.assertTrue(all(p.get("role_source") == "prose" for p in team))

    def test_portfolio_companies_are_not_people(self):
        team = extract(prune_html(PROSE, base_url="https://x.test/"))["team"]
        self.assertNotIn("Lumen Health", {p["name"] for p in team})

    def test_a_prose_line_without_a_team_cue_yields_nobody(self):
        html = PROSE.replace("Our team is led by", "The firm was started by")
        self.assertEqual(extract(prune_html(html, base_url="https://x.test/"))["team"], [])
