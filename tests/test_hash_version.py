"""A representation change must not look like a site change."""
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from vc_engine import maintain
from vc_engine.fetch import FetchResult
from vc_engine.prune import PRUNE_VERSION, content_hash, prune_html

BODY = ("<p>We are a venture capital firm investing in founder-led companies from seed to "
        "Series B, with deep sector focus and a long history of backing technical teams.</p>") * 4
PAGE = f"<html><body><main><h1>Acme</h1><p>Ana Ruiz, Partner</p>{BODY}</main></body></html>"
PAGE_CHANGED = f"<html><body><main><h1>Acme</h1><p>Ana Ruiz, Partner</p><p>Luis Paz, Analyst</p>{BODY}</main></body></html>"


def fresh_db() -> sqlite3.Connection:
    conn = sqlite3.connect(Path(tempfile.mkdtemp()) / "t.db")
    conn.row_factory = sqlite3.Row
    maintain.ensure(conn)
    return conn


def seed(conn, hash_value, version):
    conn.execute("INSERT INTO pages (url, firm_id, tier, content_hash, hash_version, next_due_at, status) "
                 "VALUES (?,?,?,?,?,?,?)",
                 ("https://acme.test/", 1, "B", hash_value, version, "2000-01-01T00:00:00+00:00", "ok"))
    conn.commit()


def stub(text: str):
    def fetcher(url: str) -> FetchResult:
        pruned = prune_html(text, base_url=url)
        return FetchResult(url=url, ok=True, status=200, final_url=url, raw_chars=len(text),
                           pruned_chars=len(pruned), pruned_text=pruned,
                           hash=content_hash(pruned))
    return fetcher


class HashVersionTest(unittest.TestCase):
    def test_same_html_gives_the_same_hash(self):
        a = content_hash(prune_html(PAGE, base_url="https://acme.test/"))
        b = content_hash(prune_html(PAGE, base_url="https://acme.test/"))
        self.assertEqual(a, b)

    def test_real_content_change_gives_a_different_hash(self):
        a = content_hash(prune_html(PAGE, base_url="https://acme.test/"))
        b = content_hash(prune_html(PAGE_CHANGED, base_url="https://acme.test/"))
        self.assertNotEqual(a, b)

    def test_version_bump_rebaselines_without_a_change_event(self):
        conn = fresh_db()
        seed(conn, "hash-from-the-old-representation", PRUNE_VERSION - 1)
        stats = maintain.run(conn, limit=5, now="2026-12-12T00:00:00+00:00", fetcher=stub(PAGE))
        kinds = [r[0] for r in conn.execute("SELECT kind FROM change_events")]
        self.assertEqual(kinds, ["rebaselined"])
        self.assertEqual(stats["changed"], 0)
        self.assertEqual(stats["rebaselined"], 1)

    def test_same_version_with_new_content_is_a_real_change(self):
        conn = fresh_db()
        seed(conn, content_hash(prune_html(PAGE, base_url="https://acme.test/")), PRUNE_VERSION)
        stats = maintain.run(conn, limit=5, now="2026-12-12T00:00:00+00:00", fetcher=stub(PAGE_CHANGED))
        kinds = [r[0] for r in conn.execute("SELECT kind FROM change_events")]
        self.assertIn("changed", kinds)
        self.assertEqual(stats["changed"], 1)

    def test_identical_page_under_the_same_version_is_unchanged(self):
        conn = fresh_db()
        seed(conn, content_hash(prune_html(PAGE, base_url="https://acme.test/")), PRUNE_VERSION)
        stats = maintain.run(conn, limit=5, now="2026-12-12T00:00:00+00:00", fetcher=stub(PAGE))
        self.assertEqual(stats["unchanged"], 1)
        self.assertEqual(stats["changed"], 0)


if __name__ == "__main__":
    unittest.main()
