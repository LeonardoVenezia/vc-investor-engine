import unittest
from vc_engine.discover import harvest_links, rank_team_links

HTML = """<html><body><header><nav>
<a href="/portfolio">Portfolio</a><a href="/people">People</a><a href="/blog/team-offsite">Blog</a>
<a href="HTTPS://Example.COM/about">About</a><a href="https://other.com/team">Team</a>
<a href="mailto:a@b.c">mail</a></nav></header><p>hello</p></body></html>"""


class DiscoverTest(unittest.TestCase):
    def test_nav_links_are_harvested_and_ranked(self):
        links = harvest_links(HTML, "https://example.com/")
        self.assertIn(("https://example.com/people", "People"), links)
        top = rank_team_links(links, "https://www.example.com/")
        self.assertEqual(top[0], "https://example.com/people")
        self.assertIn("https://example.com/about", top)
        self.assertNotIn("https://other.com/team", top)       # other host
        self.assertFalse(any("blog" in u for u in top))        # blog excluded

    def test_single_page_site_has_no_team_link(self):
        self.assertEqual(rank_team_links([("https://x.com/", "Home")], "https://x.com/"), [])


if __name__ == "__main__":
    unittest.main()


class RobotsTest(unittest.TestCase):
    def _serve(self, status, body=b"", redirect_to=None):
        import http.server, threading
        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self_):
                if self_.path == "/robots.txt" and redirect_to:
                    self_.send_response(308); self_.send_header("Location", redirect_to); self_.end_headers(); return
                self_.send_response(status); self_.end_headers(); self_.wfile.write(body)
            def log_message(self_, *a): pass
        srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        return srv.server_port

    def test_empty_disallow_allows(self):
        from vc_engine.fetch import _load_robots
        port = self._serve(200, b"User-agent: *\nDisallow:\n")
        self.assertTrue(_load_robots(f"HTTP://127.0.0.1:{port}/", "bot").can_fetch("bot", f"http://127.0.0.1:{port}/"))

    def test_disallow_root_blocks(self):
        from vc_engine.fetch import _load_robots
        port = self._serve(200, b"User-agent: *\nDisallow: /\n")
        self.assertFalse(_load_robots(f"http://127.0.0.1:{port}/", "bot").can_fetch("bot", f"http://127.0.0.1:{port}/"))

    def test_403_blocks_404_allows_308_followed(self):
        from vc_engine.fetch import _load_robots
        p403, p404 = self._serve(403), self._serve(404)
        self.assertFalse(_load_robots(f"http://127.0.0.1:{p403}/", "bot").can_fetch("bot", f"http://127.0.0.1:{p403}/"))
        self.assertTrue(_load_robots(f"http://127.0.0.1:{p404}/", "bot").can_fetch("bot", f"http://127.0.0.1:{p404}/"))
        target = self._serve(200, b"User-agent: *\nDisallow:\n")
        p308 = self._serve(200, redirect_to=f"http://127.0.0.1:{target}/robots.txt")
        self.assertTrue(_load_robots(f"http://127.0.0.1:{p308}/", "bot").can_fetch("bot", f"http://127.0.0.1:{p308}/"))
        # and the redirect target's rules are really applied, not skipped
        t2 = self._serve(200, b"User-agent: *\nDisallow: /\n")
        p2 = self._serve(200, redirect_to=f"http://127.0.0.1:{t2}/robots.txt")
        self.assertFalse(_load_robots(f"http://127.0.0.1:{p2}/", "bot").can_fetch("bot", f"http://127.0.0.1:{p2}/"))
