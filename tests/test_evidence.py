"""The evidence contract: a person the model cannot quote from the page is not a person."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from vc_engine.extract import keep_evidenced

PAGE = "Our Team\nAna Ruiz, General Partner\nLuis Paz, Analyst\n"


class EvidenceTest(unittest.TestCase):
    def test_quoted_person_is_kept(self):
        kept, stats = keep_evidenced(
            [{"name": "Ana Ruiz", "role": "General Partner", "evidence": "Ana Ruiz, General Partner"}], [PAGE])
        self.assertEqual([m["name"] for m in kept], ["Ana Ruiz"])
        self.assertEqual(stats["kept"], 1)

    def test_invented_evidence_is_dropped(self):
        kept, stats = keep_evidenced(
            [{"name": "Ghost Person", "role": "Partner", "evidence": "Ghost Person, Partner"}], [PAGE])
        self.assertEqual(kept, [])
        self.assertEqual(stats["dropped_unverifiable"], 1)

    def test_missing_evidence_is_flagged_not_dropped(self):
        kept, stats = keep_evidenced([{"name": "Luis Paz", "role": "Analyst"}], [PAGE])
        self.assertEqual(len(kept), 1)
        self.assertTrue(kept[0]["evidence_missing"])
        self.assertEqual(stats["missing_evidence"], 1)

    def test_mixed_list_keeps_only_what_the_page_supports(self):
        team = [
            {"name": "Ana Ruiz", "role": "General Partner", "evidence": "Ana Ruiz, General Partner"},
            {"name": "Ghost Person", "role": "Partner", "evidence": "Ghost Person, Partner"},
            {"name": "Luis Paz", "role": "Analyst"},
        ]
        kept, stats = keep_evidenced(team, [PAGE])
        self.assertEqual(sorted(m["name"] for m in kept), ["Ana Ruiz", "Luis Paz"])
        self.assertEqual(stats, {"kept": 1, "kept_pairing_unverified": 0, "dropped_unverifiable": 1,
                                 "dropped_quote_mismatch": 0, "dropped_wrong_section": 0,
                                 "missing_evidence": 1})


if __name__ == "__main__":
    unittest.main()


NEWS_PAGE = "Team\nAna Ruiz, General Partner\nNews\nAna Ruiz, General Partner at Acme Robotics\n"
BOARD_PAGE = "Investment Team\nDana Whitmore, Partner\nBoard of Advisors\nRobert Klein, Advisor\n"


class EvidenceSupportsClaimTest(unittest.TestCase):
    def test_quote_must_contain_the_name(self):
        kept, stats = keep_evidenced(
            [{"name": "Someone Else", "role": "Partner", "evidence": "Ana Ruiz, General Partner"}], [PAGE])
        self.assertEqual(kept, [])
        self.assertEqual(stats["dropped_quote_mismatch"], 1)

    def test_quote_must_contain_the_role(self):
        kept, stats = keep_evidenced(
            [{"name": "Ana Ruiz", "role": "Managing Director", "evidence": "Ana Ruiz, General Partner"}], [PAGE])
        self.assertEqual(kept, [])
        self.assertEqual(stats["dropped_quote_mismatch"], 1)

    def test_quote_from_a_news_section_is_rejected(self):
        kept, stats = keep_evidenced(
            [{"name": "Ana Ruiz", "role": "General Partner",
              "evidence": "Ana Ruiz, General Partner at Acme Robotics"}], [NEWS_PAGE])
        self.assertEqual(kept, [])
        self.assertEqual(stats["dropped_wrong_section"], 1)

    def test_board_section_is_rejected(self):
        kept, stats = keep_evidenced(
            [{"name": "Robert Klein", "role": "Advisor", "evidence": "Robert Klein, Advisor"}], [BOARD_PAGE])
        self.assertEqual(kept, [])
        self.assertEqual(stats["dropped_wrong_section"], 1)

    def test_team_section_person_survives(self):
        kept, _ = keep_evidenced(
            [{"name": "Dana Whitmore", "role": "Partner", "evidence": "Dana Whitmore, Partner"}], [BOARD_PAGE])
        self.assertEqual([m["name"] for m in kept], ["Dana Whitmore"])
