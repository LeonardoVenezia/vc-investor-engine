"""Pitch/X harvest: pure-function tests on synthetic link lists."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vc_engine.pitchlinks import harvest  # noqa: E402

SITE = "https://acme.vc/"


class Harvest(unittest.TestCase):
    def test_pitch_pages_same_host_only(self):
        links = [
            ("https://acme.vc/submit-your-deck", "Submit your deck"),
            ("https://acme.vc/about", "About us"),
            ("https://other.vc/contact", "Contact"),  # other host: ignored
            ("https://acme.vc/", "Home"),  # bare path: ignored
        ]
        pitch, handles = harvest(links, SITE)
        self.assertEqual(pitch, ["https://acme.vc/submit-your-deck"])
        self.assertEqual(handles, [])

    def test_link_text_can_trigger(self):
        pitch, _ = harvest([("https://acme.vc/form", "Pitch us")], SITE)
        self.assertEqual(pitch, ["https://acme.vc/form"])

    def test_x_handles(self):
        links = [
            ("https://x.com/AcmeVC", "X"),
            ("https://twitter.com/acmevc", "Twitter"),
            ("https://x.com/share?url=x", "Share"),  # junk path: ignored
            ("https://x.com/AcmeVC", "dup"),  # dedup
        ]
        _, handles = harvest(links, SITE)
        self.assertEqual(handles, ["AcmeVC", "acmevc"])

    def test_caps_at_three(self):
        links = [(f"https://acme.vc/contact-{i}", "contact") for i in range(6)]
        pitch, _ = harvest(links, SITE)
        self.assertEqual(len(pitch), 3)


if __name__ == "__main__":
    unittest.main()
