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
