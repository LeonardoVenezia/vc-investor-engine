"""Tier assignment and re-scheduling: pure functions + temp sqlite."""
import json
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vc_engine.maintain import ensure  # noqa: E402
from vc_engine.retier import plan, tier_for  # noqa: E402


class Tiers(unittest.TestCase):
    def test_rich_firm_is_a(self):
        d = {"team": [{"name": f"P{i}"} for i in range(5)], "emails": ["a@b.co"],
             "investor_type": "venture_capital"}
        self.assertEqual(tier_for(d, []), "A")

    def test_some_substance_is_b(self):
        self.assertEqual(tier_for({"team": [{"name": "Jane"}]}, []), "B")

    def test_thin_is_c(self):
        self.assertEqual(tier_for({}, []), "C")
        self.assertEqual(tier_for({"team": [{"name": " "}]}, []), "C")

    def test_unknown_type_does_not_earn_a(self):
        d = {"team": [{"name": "Jane"}], "investor_type": "unknown"}
        self.assertEqual(tier_for(d, []), "B")

    def test_plan_reschedules_from_last_fetch(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "t.db"
            conn = sqlite3.connect(db)
            ensure(conn)
            conn.execute("CREATE TABLE firms (id INTEGER, website TEXT)")
            conn.execute("CREATE TABLE extractions (firm_id INTEGER, status TEXT, data_json TEXT)")
            conn.execute("CREATE TABLE channels (firm_id INTEGER, pitch_json TEXT, x_json TEXT, at TEXT)")
            conn.execute("INSERT INTO firms VALUES (1, 'https://a.vc/')")
            conn.execute("INSERT INTO extractions VALUES (1, 'done', ?)",
                         (json.dumps({"team": [{"name": f"P{i}"} for i in range(5)],
                                      "emails": ["x@a.vc"], "investor_type": "venture_capital"}),))
            conn.execute("INSERT INTO pages (url, firm_id, tier, next_due_at, last_fetched_at, status) "
                         "VALUES ('https://a.vc/', 1, 'B', '2026-12-09T00:00:00+00:00', "
                         "'2026-12-09T00:00:00+00:00', 'ok')")
            conn.execute("INSERT INTO pages (url, firm_id, tier, next_due_at, status) "
                         "VALUES ('https://blocked.vc/', 1, 'C', '2026-12-09T00:00:00+00:00', 'blocked')")
            conn.commit()
            rows = plan(conn, datetime(2026, 12, 10, tzinfo=timezone.utc))
            self.assertEqual(len(rows), 1)  # blocked page untouched
            url, old, new, nxt = rows[0]
            self.assertEqual((url, old, new), ("https://a.vc/", "B", "A"))
            self.assertEqual(nxt, "2027-01-08T00:00:00+00:00")  # 30 days after last fetch


if __name__ == "__main__":
    unittest.main()
