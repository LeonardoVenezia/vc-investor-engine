"""Pitch email mining: pure-function tests, synthetic text and links."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vc_engine.pitchmine import clean, mine_text  # noqa: E402


class Mine(unittest.TestCase):
    def test_text_and_mailto(self):
        text = "Pitch us at apply@acme.vc or write to INFO@ACME.VC. Bad: noreply@acme.vc"
        links = [("mailto:deals@acme.vc?subject=Pitch", "email us"), ("https://x.com/acme", "x")]
        self.assertEqual(mine_text(text, links), ["apply@acme.vc", "deals@acme.vc", "info@acme.vc"])

    def test_junk_filtered(self):
        emails = clean(["apply@acme.vc", "noreply@acme.vc", "x@example.com",
                        "logo@2x.png", "user@sentry.io", "ok@fund.co"])
        self.assertEqual(emails, ["apply@acme.vc", "ok@fund.co"])

    def test_dedup_and_order(self):
        self.assertEqual(mine_text("b@b.co a@a.co b@b.co", []), ["a@a.co", "b@b.co"])


if __name__ == "__main__":
    unittest.main()
