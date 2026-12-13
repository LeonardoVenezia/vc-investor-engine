"""Reglas nacidas de páginas reales: nombre y cargo en bloques distintos, nombre+cargo+link en
una línea, etiqueta de sitio pegada al nombre, y encabezado vacío que no corta la sección."""
import unittest

from vc_engine.heuristic_extract import extract


def names(text: str) -> list[tuple[str, str | None]]:
    return [(p["name"], p.get("role")) for p in extract(text)["team"]]


class RealLayoutsTest(unittest.TestCase):
    def test_name_and_role_in_separate_blocks(self):
        # cada elemento en su propio bloque, como en las páginas reales
        text = "## Team\n\n## Seán Sebastian\n\nPartner\n\nsean@x.com\n\n## Ned Renzi\n\nPartner"
        self.assertIn(("Seán Sebastian", "Partner"), names(text))
        self.assertIn(("Ned Renzi", "Partner"), names(text))

    def test_name_role_and_link_on_one_line(self):
        text = ("## Our Team\n\nMonika Adamowicz Head of People <https://x.vc/team/monika>\n\n"
                "Frank Balas Senior Investment Director <https://x.vc/team/frank>")
        got = names(text)
        self.assertIn(("Monika Adamowicz", "Head of People"), got)
        self.assertIn(("Frank Balas", "Senior Investment Director"), got)

    def test_site_label_glued_to_name_and_role(self):
        text = "## Team\n\nLinkedInAshok RampalliChief of Staff / Analyst <https://x.vc/team/ashok>"
        self.assertIn(("Ashok Rampalli", "Chief of Staff / Analyst"), names(text))

    def test_empty_heading_does_not_end_the_section(self):
        text = "## Team\n\n##\n\nAna Ruiz\n\nPartner\n\n##\n\nBeto Salas\n\nAssociate"
        got = names(text)
        self.assertIn(("Ana Ruiz", "Partner"), got)
        self.assertIn(("Beto Salas", "Associate"), got)

    def test_portfolio_heading_still_ends_the_section(self):
        text = ("## Team\n\nAna Ruiz\n\nPartner\n\n## Portfolio Companies\n\n"
                "Marta Gomez\n\nCEO")
        got = [n for n, _ in names(text)]
        self.assertIn("Ana Ruiz", got)
        self.assertNotIn("Marta Gomez", got)


if __name__ == "__main__":
    unittest.main()
