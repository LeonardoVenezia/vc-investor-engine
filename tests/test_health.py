"""Health snapshot: synthetic sqlite with known numbers."""
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vc_engine.health import render, snapshot  # noqa: E402
from vc_engine.maintain import ensure  # noqa: E402


class Health(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "t.db"
        c = sqlite3.connect(self.db)
        ensure(c)
        c.execute("CREATE TABLE firms (id INTEGER, website TEXT)")
        c.execute("CREATE TABLE extractions (firm_id INTEGER, status TEXT, data_json TEXT, note TEXT)")
        c.execute("CREATE TABLE channels (firm_id INTEGER, pitch_json TEXT, x_json TEXT, at TEXT)")
        c.execute("CREATE TABLE pitch_emails (firm_id INTEGER, url TEXT, emails_json TEXT, at TEXT)")
        c.executemany("INSERT INTO firms VALUES (?,?)",
                      [(1, "https://a.vc/"), (2, "https://A.vc"), (3, None)])
        d1 = {"team": [{"name": "Jane", "linkedin": "https://li/j", "email": "j@a.vc"}, {"name": ""}],
              "emails": ["info@a.vc", "not-an-email"], "contact_url": "https://a.vc/apply",
              "investor_type": "venture_capital"}
        c.execute("INSERT INTO extractions VALUES (1, 'done', ?, NULL)", (json.dumps(d1),))
        c.execute("INSERT INTO extractions VALUES (2, 'fetch_failed', NULL, 'URLError: down')")
        c.execute("INSERT INTO channels VALUES (1, '[\"https://a.vc/apply\"]', '[\"AcmeVC\"]', 't')")
        c.execute("INSERT INTO pitch_emails VALUES (1, 'https://a.vc/apply', '[\"pitch@a.vc\"]', 't')")
        c.commit()
        c.close()

    def tearDown(self):
        self.tmp.cleanup()

    def test_counts(self):
        s = snapshot(self.db)
        self.assertEqual(s["firms"]["total"], 3)
        self.assertEqual(s["firms"]["done"], 1)
        self.assertEqual(s["people"]["total"], 1)  # blank name excluded
        self.assertEqual(s["people"]["with_linkedin"], 1)
        self.assertEqual(s["firms"]["with_email"], 1)
        self.assertEqual(s["firms"]["with_pitch_email"], 1)
        self.assertEqual(s["integrity"]["invalid_emails"], 1)
        self.assertEqual(s["integrity"]["blank_team_names"], 1)
        self.assertEqual(s["integrity"]["duplicate_websites"], 1)
        self.assertEqual(s["failures"]["top_errors"][0], ("URLError", 1))

    def test_render_mentions_coverage(self):
        md = render(snapshot(self.db))
        self.assertIn("Firms in base: **3**", md)
        self.assertIn("Integrity", md)


if __name__ == "__main__":
    unittest.main()
