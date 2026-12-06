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
