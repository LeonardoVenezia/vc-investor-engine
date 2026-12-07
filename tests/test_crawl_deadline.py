"""Per-firm hard deadline in the bulk runner (synthetic, no network)."""
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vc_engine.crawl_run import run_with_deadline  # noqa: E402


class Deadline(unittest.TestCase):
    def test_finishes(self):
        self.assertEqual(run_with_deadline(lambda: 7, 2), (True, 7))

    def test_hung_call_is_abandoned(self):
        t0 = time.time()
        ok, _ = run_with_deadline(lambda: time.sleep(30), 0.3)
        self.assertFalse(ok)
        self.assertLess(time.time() - t0, 5)

    def test_exception_propagates(self):
        def boom():
            raise ValueError("x")
        with self.assertRaises(ValueError):
            run_with_deadline(boom, 2)


if __name__ == "__main__":
    unittest.main()
