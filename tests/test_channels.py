"""Channels export: synthetic firms/people, temp sqlite, no network."""
import csv
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vc_engine.channels import export, li_search  # noqa: E402


class Channels(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "t.db"
        c = sqlite3.connect(self.db)
        c.execute("CREATE TABLE firms (id INTEGER, name TEXT, website TEXT, country TEXT)")
        c.execute("CREATE TABLE extractions (firm_id INTEGER, status TEXT, data_json TEXT)")
        c.execute("INSERT INTO firms VALUES (1, 'Acme Capital', 'https://acme.vc/', 'US')")
        team = [
            {"name": "Jane Doe", "role": "Partner", "linkedin": "https://www.linkedin.com/in/janedoe", "email": "jane@acme.vc"},
            {"name": "John Smith", "role": "Analyst"},
            {"name": "  ", "role": "Ghost"},
        ]
        data = {"team": team, "contact_url": "https://acme.vc/contact"}
        c.execute("INSERT INTO extractions VALUES (1, 'done', ?)", (json.dumps(data),))
        c.execute("INSERT INTO extractions VALUES (2, 'fetch_failed', NULL)")
        c.commit()
        c.close()
        self.out = Path(self.tmp.name) / "out.csv"
        self.n = export(self.db, self.out)
        self.rows = list(csv.reader(self.out.open()))

    def tearDown(self):
        self.tmp.cleanup()

    def test_row_count_skips_blank_names_and_failed_firms(self):
        self.assertEqual(self.n, 2)
        self.assertEqual(len(self.rows), 3)  # header + 2 people

    def test_person_with_linkedin_gets_no_search_link(self):
        jane = self.rows[1]
        self.assertEqual(jane[2], "Jane Doe")
        self.assertEqual(jane[4], "https://www.linkedin.com/in/janedoe")
        self.assertEqual(jane[5], "")
        self.assertEqual(jane[6], "jane@acme.vc")
        self.assertEqual(jane[7], "https://acme.vc/contact")
        self.assertEqual(jane[8], "https://acme.vc/")

    def test_person_without_linkedin_gets_search_link(self):
        john = self.rows[2]
        self.assertEqual(john[4], "")
        self.assertEqual(john[5], li_search("John Smith", "Acme Capital"))
        self.assertIn("John+Smith+Acme+Capital", john[5])


if __name__ == "__main__":
    unittest.main()
