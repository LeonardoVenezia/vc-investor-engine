import sqlite3
import unittest
from vc_engine.fetch import FetchResult
from vc_engine.maintain import ensure, run, seed_pages

T0, T1, T2 = "2026-12-07T00:00:00+00:00", "2026-12-08T00:00:00+00:00", "2027-04-01T00:00:00+00:00"


def mk():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.execute("CREATE TABLE firms (id INTEGER PRIMARY KEY, website TEXT)")
    c.execute("INSERT INTO firms VALUES (1,'https://a.example'),(2,'https://b.example')")
    ensure(c)
    seed_pages(c, [1, 2], T0)
    return c


def ok(h):
    return lambda url: FetchResult(url=url, ok=True, hash=h, pruned_text="x" * 80, pruned_chars=80)


class MaintainTest(unittest.TestCase):
    def test_new_then_unchanged_then_changed(self):
        c = mk()
        self.assertEqual(run(c, 10, T0, ok("h1"))["new"], 2)
        self.assertEqual(run(c, 10, T1, ok("h1"))["checked"], 0)       # not due yet (tier B = 90 days)
        s = run(c, 10, T2, ok("h1"))
        self.assertEqual((s["unchanged"], s["changed"]), (2, 0))
        s = run(c, 10, "2027-09-01T00:00:00+00:00", ok("h2"))
        self.assertEqual(s["changed"], 2)
        self.assertEqual(c.execute("SELECT count(*) FROM pages WHERE needs_extraction=1").fetchone()[0], 2)

    def test_failures_flag_review_never_delete(self):
        c = mk()
        bad = lambda url: FetchResult(url=url, ok=False, error="boom")
        for i in range(3):
            run(c, 10, f"2026-12-{10+i}T00:00:00+00:00", bad)
        self.assertEqual(c.execute("SELECT count(*) FROM pages WHERE status='review'").fetchone()[0], 2)
        self.assertEqual(c.execute("SELECT count(*) FROM pages").fetchone()[0], 2)

    def test_robots_block_is_not_a_failure(self):
        c = mk()
        blk = lambda url: FetchResult(url=url, ok=False, error="disallowed by robots.txt")
        s = run(c, 10, T0, blk)
        self.assertEqual((s["blocked"], s["failed"]), (2, 0))

    def _breaker_db(self, n):
        c = sqlite3.connect(":memory:"); c.row_factory = sqlite3.Row
        c.execute("CREATE TABLE firms (id INTEGER PRIMARY KEY, website TEXT)")
        for i in range(1, n + 1):
            c.execute("INSERT INTO firms VALUES (?,?)", (i, f"https://s{i}.example"))
        ensure(c); seed_pages(c, list(range(1, n + 1)), T0)
        return c

    def test_run_breaker_by_proportion(self):
        # Todo falla: con 12 páginas, al llegar a 10 revisadas (100% de fallos) corta.
        c = self._breaker_db(12)
        s = run(c, 20, T0, lambda url: FetchResult(url=url, ok=False, error="down"))
        self.assertTrue(s["stopped_by_breaker"])
        self.assertEqual(s["checked"], 10)

    def test_five_dead_sites_do_not_stop_a_ninety_page_run(self):
        # Cinco sitios muertos seguidos entre muchos buenos no cortan la corrida.
        c = self._breaker_db(30)
        seen = {"n": 0}
        def fetch(url):
            seen["n"] += 1
            if seen["n"] % 6 == 0:  # 5 sitios muertos repartidos entre 30: 17% de fallos
                return FetchResult(url=url, ok=False, error="down")
            return FetchResult(url=url, ok=True, hash=f"h{seen['n']}", pruned_text="x" * 80, pruned_chars=80)
        s = run(c, 30, T0, fetch)
        self.assertFalse(s["stopped_by_breaker"])
        self.assertEqual(s["checked"], 30)
        self.assertEqual(s["failed"], 5)

    def test_method_switch_rebaselines_not_changed(self):
        c = mk()
        plain = lambda url: FetchResult(url=url, ok=True, hash="p", pruned_text="x" * 80, pruned_chars=80)
        rend = lambda url: FetchResult(url=url, ok=True, hash="r", pruned_text="x" * 80, pruned_chars=80,
                                       extra={"rendered": True})
        run(c, 10, T0, plain)
        s = run(c, 10, T2, rend)
        self.assertEqual((s["changed"], s.get("rebaselined")), (0, 2))

    def test_empty_ok_page_is_a_failure(self):
        c = mk()
        empty = lambda url: FetchResult(url=url, ok=True, hash="e", pruned_text="", pruned_chars=0)
        s = run(c, 10, T0, empty)
        self.assertEqual((s["failed"], s["new"]), (2, 0))

    def test_ladder_does_not_route_around_429(self):
        from unittest import mock
        from vc_engine import fetch as F
        with mock.patch.object(F, "fetch", return_value=FetchResult(url="u", ok=False, error="HTTPError: HTTP Error 429")), \
             mock.patch.object(F, "fetch_rendered") as br:
            r = F.fetch_ladder("https://x.example/")
        self.assertFalse(r.ok)
        br.assert_not_called()


if __name__ == "__main__":
    unittest.main()
