"""Fund family grouping: normalization and canonical choice, synthetic rows."""
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vc_engine.dedupe import build, group, norm_name, norm_site  # noqa: E402
from vc_engine.maintain import ensure  # noqa: E402


class Norm(unittest.TestCase):
    def test_site_variants_collapse(self):
        for u in ("https://www.Acme.vc/", "http://acme.vc", "https://acme.vc/about?x=1"):
            pass
        self.assertEqual(norm_site("https://www.Acme.vc/"), "acme.vc")
        self.assertEqual(norm_site("http://acme.vc"), "acme.vc")
        self.assertEqual(norm_site("https://acme.vc/?utm=1"), "acme.vc")
        self.assertEqual(norm_site("https://acme.vc/about"), "acme.vc/about")
        self.assertIsNone(norm_site("linkedin.com/company/x"))
        self.assertIsNone(norm_site(None))

    def test_name_strips_legal_forms_not_business_words(self):
        self.assertEqual(norm_name("Acme Capital Management, LLC"), "acme capital")
        self.assertEqual(norm_name("Acme Capital LLC"), "acme capital")
        self.assertNotEqual(norm_name("Acme Ventures LLC"), norm_name("Acme Capital LLC"))


class Families(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        db = Path(self.tmp.name) / "t.db"
        c = sqlite3.connect(db)
        ensure(c)
        c.execute("CREATE TABLE firms (id INTEGER, name TEXT, website TEXT)")
        c.execute("CREATE TABLE extractions (firm_id INTEGER, status TEXT, data_json TEXT)")
        c.executemany("INSERT INTO firms VALUES (?,?,?)", [
            (1, "PITANGO A LLC", "http://www.pitango.com"),
            (2, "PITANGO B LLC", "https://pitango.com/"),
            (3, "SOLO VC", "https://solo.vc"),
        ])
        rich = {"team": [{"name": "A"}, {"name": "B"}], "emails": ["x@p.com"]}
        c.execute("INSERT INTO extractions VALUES (2, 'done', ?)", (json.dumps(rich),))
        c.commit()
        self.conn = c

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_canonical_is_the_richest_firm(self):
        rows = {f: (fam, size) for f, fam, size in build(self.conn)}
        self.assertEqual(rows[1], (2, 2))  # firm 2 has the team, so it is canonical
        self.assertEqual(rows[2], (2, 2))
        self.assertEqual(rows[3], (3, 1))  # singleton maps to itself

    def test_group_only_shared_sites(self):
        g = group(self.conn)
        self.assertEqual(len(g), 1)
        self.assertEqual(sorted(next(iter(g.values()))), [1, 2])


if __name__ == "__main__":
    unittest.main()
