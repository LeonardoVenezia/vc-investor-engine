"""Tests for the pruning layer. Fixtures are synthetic (repo rule: code, docs
and synthetic data only)."""

import sys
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


def test_drops_scripts_styles_nav_footer():
    text = prune_html(SAMPLE, base_url="https://acme-capital.example/")
    assert "tracker.beacon" not in text
    assert "color: red" not in text
    assert "Blog" not in text  # nav skipped by class
    assert "Copyright" not in text  # footer skipped by class


def test_keeps_content_and_links():
    text = prune_html(SAMPLE, base_url="https://acme-capital.example/")
    assert "Our Team" in text
    assert "Jane Doe, Partner" in text
    assert "John Smith, Principal" in text
    assert "Jane on LinkedIn <https://www.linkedin.com/in/janedoe-example>" in text
    assert "Contact us <https://acme-capital.example/contact>" in text


def test_hash_is_stable_and_sensitive():
    t1 = prune_html(SAMPLE)
    t2 = prune_html(SAMPLE)
    assert content_hash(t1) == content_hash(t2)
    assert content_hash(t1) != content_hash(t1 + "x")


if __name__ == "__main__":
    test_drops_scripts_styles_nav_footer()
    test_keeps_content_and_links()
    test_hash_is_stable_and_sensitive()
    print("all prune tests passed")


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


def test_void_tags_inside_skipped_block_do_not_swallow_the_page():
    """Regression: an <img>/<br> in a skipped header used to leave the skip counter stuck,
    so everything after the header (the team) was dropped."""
    text = prune_html(VOID_TAG_SAMPLE)
    assert "Our Team" in text
    assert "Jane Doe, Managing Partner." in text
    assert "John Smith, Principal." in text
    assert "Copyright" not in text


def test_unclosed_void_tags_do_not_shift_block_boundaries():
    text = prune_html("<div>first<br>second<img src='x.png'>third</div><p>after</p>")
    assert "first" in text and "second" in text and "third" in text and "after" in text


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


def test_wrapper_class_can_swallow_the_page_unless_fallback_is_used():
    """A wrapper div whose class contains 'menu'/'header' hides the whole page. The
    aggressive pass is empty; the fallback keeps it. This is what left 367 firms with
    'empty page' even though their HTML was 150k+ chars."""
    aggressive = prune_html(WRAPPER_SAMPLE)
    assert len(aggressive) < 50
    fallback = prune_html(WRAPPER_SAMPLE, drop_boilerplate=False)
    assert "Jane Doe, Managing Partner." in fallback
    assert "early stage founders" in fallback
