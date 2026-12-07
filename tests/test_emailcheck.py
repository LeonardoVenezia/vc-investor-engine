"""Pure-function tests for email candidate generation (synthetic names, no network)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vc_engine.emailcheck import local_part, split_name  # noqa: E402


class Names(unittest.TestCase):
    def test_split(self):
        self.assertEqual(split_name("Ana María Pérez"), ("ana", "perez"))
        self.assertEqual(split_name("Jane Q. Doe, CFA"), ("jane", "doe"))
        self.assertIsNone(split_name("Cher"))

    def test_patterns(self):
        self.assertEqual(local_part("first.last", "jane", "doe"), "jane.doe")
        self.assertEqual(local_part("flast", "jane", "doe"), "jdoe")
        self.assertEqual(local_part("lastf", "jane", "doe"), "doej")


if __name__ == "__main__":
    unittest.main()
