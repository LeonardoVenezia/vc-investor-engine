"""Email hygiene: placeholders out, brand variants kept and flagged, free mail flagged."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from vc_engine.emails import clean_emails, domain_mismatch, is_free_mail


class EmailTest(unittest.TestCase):
    def test_placeholders_and_images_are_dropped(self):
        self.assertEqual(clean_emails(["name@domain.com", "company@domain.com", "hero@2x.png"]), [])

    def test_valid_addresses_survive_and_dedupe(self):
        self.assertEqual(clean_emails(["Ana@Fund.com", "ana@fund.com", "team@fund.com"]),
                         ["ana@fund.com", "team@fund.com"])

    def test_brand_variant_is_kept_but_flagged(self):
        self.assertEqual(clean_emails(["hello@stereocap.vc"]), ["hello@stereocap.vc"])
        self.assertTrue(domain_mismatch("hello@stereocap.vc", "https://stcap.com"))
        self.assertFalse(domain_mismatch("info@stcap.com", "https://stcap.com"))

    def test_free_mail_is_flagged(self):
        self.assertTrue(is_free_mail("someone@gmail.com"))
        self.assertFalse(is_free_mail("someone@fund.vc"))


if __name__ == "__main__":
    unittest.main()
