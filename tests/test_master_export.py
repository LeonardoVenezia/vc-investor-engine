"""Master export: synthetic sqlite, no network."""
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vc_engine.master_export import build_rows  # noqa: E402


class Master(unittest.TestCase):
    def test_join_everything(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "t.db"
            c = sqlite3.connect(db)
            c.execute("CREATE TABLE firms (id INTEGER, name TEXT, website TEXT, city TEXT, region TEXT, country TEXT)")
            c.execute("CREATE TABLE extractions (firm_id INTEGER, status TEXT, data_json TEXT)")
            c.execute("CREATE TABLE channels (firm_id INTEGER, pitch_json TEXT, x_json TEXT, at TEXT)")
            c.execute("CREATE TABLE pitch_emails (firm_id INTEGER, url TEXT, emails_json TEXT, at TEXT)")
            c.execute("INSERT INTO firms VALUES (1, 'Acme Capital', 'https://acme.vc/', 'BA', 'BA', 'AR')")
            data = {"investor_type": "venture_capital", "invests_in_startups": True,
                    "description": "Seed fund.", "stages": ["seed"], "sectors": ["ai"],
                    "geographies": ["latam"], "contact_url": "https://acme.vc/apply",
                    "emails": ["info@acme.vc"],
                    "team": [{"name": "Jane Doe", "linkedin": "https://li/jd", "email": "jane@acme.vc"},
                             {"name": "Jon Roe"}]}
            c.execute("INSERT INTO extractions VALUES (1, 'done', ?)", (json.dumps(data),))
            c.execute("INSERT INTO channels VALUES (1, '[\"https://acme.vc/apply\"]', '[\"AcmeVC\"]', 't')")
            c.execute("INSERT INTO pitch_emails VALUES (1, 'https://acme.vc/apply', '[\"pitch@acme.vc\"]', 't')")
            c.execute("INSERT INTO extractions VALUES (2, 'fetch_failed', NULL)")
            c.commit(); c.close()
            rows = build_rows(db)
            self.assertEqual(len(rows), 1)
            r = rows[0]
            self.assertEqual(r["investor_type"], "venture_capital")
            self.assertEqual((r["n_team"], r["n_team_linkedin"], r["n_team_email"]), (2, 1, 1))
            self.assertEqual(r["emails_all"], "info@acme.vc; pitch@acme.vc")
            self.assertEqual(r["pitch_urls"], "https://acme.vc/apply")
            self.assertEqual(r["x_handles"], "AcmeVC")


if __name__ == "__main__":
    unittest.main()
