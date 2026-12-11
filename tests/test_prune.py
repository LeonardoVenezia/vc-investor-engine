"""Tests for the pruning layer. Fixtures are synthetic (repo rule: code, docs
and synthetic data only).

Written as unittest.TestCase on purpose: `python3 -m unittest discover` is the runner this
repo documents, and pytest-style module functions were silently not being run at all.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from vc_engine.prune import content_hash, prune_html

SAMPLE = """
<html><head><title>Acme Capital</title>
<script>tracker.beacon('x'); var secret = 'ignore me';</script>
<style>.nav { color: red }</style></head>
<body>
<nav class="main-nav"><a href="/home">Home</a><a href="/blog">Blog</a></nav>
<main>
<h1>Our Team</h1>
<p>We invest in <b>early stage</b> companies.</p>
<ul><li>Jane Doe, Partner</li><li>John Smith, Principal</li></ul>
<a href="https://www.linkedin.com/in/janedoe-example">Jane on LinkedIn</a>
<a href="/contact">Contact us</a>
</main>
<footer class="site-footer"><p>Copyright 2026</p></footer>
</body></html>
"""

VOID_TAG_SAMPLE = """
<html><body>
<header class="site-header"><img src="/logo.png" alt="logo"><br>
  <a href="/">Acme</a></header>
<main><h1>Our Team</h1>
<p>Jane Doe, Managing Partner.</p>
<p>John Smith, Principal.</p></main>
<footer><p>Copyright 2026</p></footer>
</body></html>
"""

WRAPPER_SAMPLE = """
<html><body>
<div class="page-header-wrapper"><div class="menu-canvas">
  <h1>Acme Capital</h1>
  <p>We back early stage founders in Latin America.</p>
  <h2>Our Team</h2>
  <p>Jane Doe, Managing Partner.</p>
</div></div>
</body></html>
"""


class PruneTest(unittest.TestCase):
    def test_drops_scripts_styles_nav_footer(self):
        text = prune_html(SAMPLE, base_url="https://acme-capital.example/")
        self.assertNotIn("tracker.beacon", text)
        self.assertNotIn("color: red", text)
        self.assertNotIn("Blog", text)  # nav skipped by class
        self.assertNotIn("Copyright", text)  # footer skipped by class

    def test_keeps_content_and_links(self):
        text = prune_html(SAMPLE, base_url="https://acme-capital.example/")
        self.assertIn("Our Team", text)
        self.assertIn("Jane Doe, Partner", text)
        self.assertIn("John Smith, Principal", text)
        self.assertIn("Jane on LinkedIn <https://www.linkedin.com/in/janedoe-example>", text)
        self.assertIn("Contact us <https://acme-capital.example/contact>", text)

    def test_hash_is_stable_and_sensitive(self):
        t1 = prune_html(SAMPLE)
        t2 = prune_html(SAMPLE)
        self.assertEqual(content_hash(t1), content_hash(t2))
        self.assertNotEqual(content_hash(t1), content_hash(t1 + "x"))

    def test_void_tags_inside_skipped_block_do_not_swallow_the_page(self):
        """Regression: an <img>/<br> in a skipped header used to leave the skip counter stuck,
        so everything after the header (the team) was dropped."""
        text = prune_html(VOID_TAG_SAMPLE)
        self.assertIn("Our Team", text)
        self.assertIn("Jane Doe, Managing Partner.", text)
        self.assertIn("John Smith, Principal.", text)
        self.assertNotIn("Copyright", text)

    def test_unclosed_void_tags_do_not_shift_block_boundaries(self):
        text = prune_html("<div>first<br>second<img src='x.png'>third</div><p>after</p>")
        for word in ("first", "second", "third", "after"):
            self.assertIn(word, text)

    def test_wrapper_class_block_is_kept_because_it_is_the_content(self):
        """A wrapper div whose class contains 'menu'/'header' used to hide the whole page.
        Now the block is buffered and kept when it is a large share of the page."""
        text = prune_html(WRAPPER_SAMPLE)
        self.assertIn("Jane Doe, Managing Partner.", text)
        self.assertIn("early stage founders", text)

    def test_small_class_matched_block_is_still_dropped(self):
        html = ("<html><body><div class='site-header'><a href='/'>Home</a><a href='/x'>About</a></div>"
                "<main><p>" + "Real content about the fund and its team. " * 20 + "</p></main></body></html>")
        text = prune_html(html)
        self.assertIn("Real content about the fund", text)
        self.assertNotIn("About", text)


if __name__ == "__main__":
    unittest.main()
