"""Unverified people stay auditable but never count as verified team in the export."""
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from vc_engine.master_export import build_rows

SCHEMA = """
CREATE TABLE firms (id INTEGER PRIMARY KEY, name TEXT, website TEXT, city TEXT, region TEXT, country TEXT);
CREATE TABLE extractions (firm_id INTEGER, status TEXT, data_json TEXT);
CREATE TABLE pitch_emails (firm_id INTEGER, emails_json TEXT);
CREATE TABLE channels (firm_id INTEGER, pitch_json TEXT, x_json TEXT);
"""


def make_db(rows: dict[int, dict]) -> Path:
    tmp = Path(tempfile.mkdtemp()) / "t.db"
    conn = sqlite3.connect(tmp)
    conn.executescript(SCHEMA)
    for fid, data in rows.items():
        conn.execute("INSERT INTO firms VALUES (?,?,?,?,?,?)", (fid, f"Firm {fid}", "https://x.test/", "", "", ""))
        conn.execute("INSERT INTO extractions VALUES (?,?,?)", (fid, "done", json.dumps(data)))
    conn.commit()
    conn.close()
    return tmp


class ExportEvidenceTest(unittest.TestCase):
    def test_quoted_people_count_as_verified_and_the_rest_do_not(self):
        db = make_db({1: {"team": [
            {"name": "Ana Ruiz", "role": "Partner", "evidence": "Ana Ruiz, Partner"},
            {"name": "Luis Paz", "role": "Analyst"},
        ], "emails": []}})
        row = build_rows(db)[0]
        self.assertEqual(row["n_team"], 2)
        self.assertEqual(row["n_team_verified"], 1)
        self.assertEqual(row["n_team_unverified"], 1)
        self.assertEqual(row["evidence_scheme"], "quote")

    def test_legacy_rows_are_labelled_and_never_verified(self):
        db = make_db({2: {"team": [{"name": "Old Person", "role": "Partner"}], "emails": []}})
        row = build_rows(db)[0]
        self.assertEqual(row["n_team"], 1)
        self.assertEqual(row["n_team_verified"], 0)
        self.assertEqual(row["n_team_unverified"], 1)
        self.assertEqual(row["evidence_scheme"], "legacy")

    def test_person_flagged_missing_evidence_is_not_verified(self):
        db = make_db({3: {"team": [{"name": "Ana Ruiz", "role": "Partner", "evidence_missing": True}],
                          "emails": []}})
        row = build_rows(db)[0]
        self.assertEqual(row["n_team_verified"], 0)
        self.assertEqual(row["n_team_unverified"], 1)


if __name__ == "__main__":
    unittest.main()
