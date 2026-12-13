"""Pairing by alternation: only a block that reads name, role, name, role... end to end counts."""
import unittest

from vc_engine.heuristic_extract import extract


def team(text: str) -> list[dict]:
    return extract(text)["team"]


class AlternationTest(unittest.TestCase):
    def test_clean_alternation_is_verified(self):
        block = "\n".join(["## Team"] + [x for n, r in
                          [("Ana Ruiz", "Managing Partner"), ("Beto Salas", "Associate"),
                           ("Caro Diaz", "Principal")] for x in (n, r)])
        people = team(block)
        self.assertEqual([p["name"] for p in people], ["Ana Ruiz", "Beto Salas", "Caro Diaz"])
        self.assertTrue(all(p.get("pairing_basis") == "alternation" for p in people))
        self.assertFalse(any(p.get("pairing_unverified") for p in people))

    def test_two_columns_of_names_then_roles_stays_unverified(self):
        # names first, titles after: the order does not state who holds which title
        block = "\n".join(["## Team", "Ana Ruiz", "Beto Salas", "Caro Diaz",
                           "Managing Partner", "Associate", "Principal",
                           "Dani Sosa", "Analyst"])
        people = team(block)
        self.assertTrue(any(p.get("pairing_unverified") for p in people)
                        or all(p["name"] != "Ana Ruiz" for p in people))

    def test_single_pair_is_not_alternation(self):
        people = team("## Team\nAna Ruiz\nManaging Partner")
        self.assertEqual(people[0]["name"], "Ana Ruiz")
        self.assertNotEqual(people[0].get("pairing_basis"), "alternation")

    def test_stray_line_after_the_run_blocks_it(self):
        block = "## Team\nAna Ruiz\nManaging Partner\nBeto Salas\nAssociate\nSome unrelated line"
        people = team(block)
        self.assertFalse(any(p.get("pairing_basis") == "alternation" for p in people))


if __name__ == "__main__":
    unittest.main()
