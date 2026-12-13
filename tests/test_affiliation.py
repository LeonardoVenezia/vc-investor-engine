"""Mentores y asesores externos: la tarjeta dice dónde trabaja la persona, no es equipo del fondo."""
import unittest

from vc_engine.heuristic_extract import extract
from vc_engine.sections import heading_kind


def names(text: str) -> list[str]:
    return [p["name"] for p in extract(text)["team"]]


class AffiliationTest(unittest.TestCase):
    def test_mentor_card_with_company_is_dropped(self):
        text = ("## Team\n\n## Deepika Jonnalagadda\n\nJunior Partner\n\n"
                "## Lydia Jett\n\nInvestment Partner\n\nSoftbank\n\n"
                "## Annie Kadavy\n\nManaging Director\n\nRedpoint Ventures")
        got = names(text)
        self.assertIn("Deepika Jonnalagadda", got)
        self.assertNotIn("Lydia Jett", got)
        self.assertNotIn("Annie Kadavy", got)

    def test_location_is_not_an_affiliation(self):
        text = "## Team\n\n## Dan Altschuler\n\nManaging Partner\n\nSan Francisco, CA"
        self.assertIn("Dan Altschuler", names(text))

    def test_email_is_not_an_affiliation(self):
        text = "## Team\n\n## Ana Ruiz\n\nPartner\n\nana@vega.vc"
        self.assertIn("Ana Ruiz", names(text))

    def test_heading_after_a_pair_is_not_an_affiliation(self):
        text = "## Team\n\n## Ana Ruiz\n\nPartner\n\n## Operations\n\nBeto Salas\n\nAnalyst"
        self.assertIn("Ana Ruiz", names(text))

    def test_network_and_mentor_headings_are_not_team(self):
        for heading in ("Our Network", "Mentor Network", "Advisory Council", "Scout Program"):
            self.assertNotEqual(heading_kind(heading), "team", heading)


if __name__ == "__main__":
    unittest.main()


class RoleAboveNameTest(unittest.TestCase):
    """Tarjetas donde el cargo está arriba del nombre, con o sin marca de encabezado."""

    def test_role_heading_over_marked_name(self):
        text = "## Team\n\n## Junior Partner\n\n## Deepika Jonnalagadda"
        self.assertIn("Deepika Jonnalagadda", names(text))

    def test_role_heading_over_marked_name_inside_other_section(self):
        text = ("## Team\n\n## Junior Partner\n\n## Deepika Jonnalagadda\n\n"
                "## OUR VISION\n\nSome prose here about the fund and its mission.\n\n"
                "## Operating Partner\n\n## Casey Perley")
        got = names(text)
        self.assertIn("Deepika Jonnalagadda", got)
        self.assertIn("Casey Perley", got)

    def test_unmarked_team_members_heading(self):
        text = "BioVeda China Fund\n\nTEAM MEMBERS\n\nMaggie Chen\n\nKevin Geng"
        got = names(text)
        self.assertIn("Maggie Chen", got)
        self.assertIn("Kevin Geng", got)
