"""Offline bench for the PRUNING step only (not extraction accuracy).

What it counts, exactly: for each synthetic HTML fixture, whether the text the pruning layer
hands to the extractor still contains the labelled content ("contenido recuperado") and
whether boilerplate labelled as noise leaked into it ("ruido"). It says nothing about whether
an LLM then extracts team/emails correctly.

Two rules are scored side by side:
  vieja - the 10 Dec rule: aggressive pass; if it leaves < THIN_PRUNE_CHARS, use the
          unfiltered text. Class-matched blocks were always dropped.
  nueva - the 11 Dec rule: class-matched blocks are buffered and kept when they are a real
          share of the page, and the fallback triggers on a ratio of the unfiltered text
          instead of a fixed character count.

tests/fixtures/prune/        - the bench set (used while iterating)
tests/fixtures/prune/heldout - reserved; scored only to judge a proposed change

No network, no credentials, no cost.     PYTHONPATH=src python3 tests/bench_prune.py
"""
import json
from pathlib import Path

from vc_engine.prune import THIN_PRUNE_CHARS, prune_html

FIX = Path(__file__).parent / "fixtures" / "prune"
BASE = "https://example.test/"


def vieja(html: str) -> str:
    text = prune_html(html, base_url=BASE, keep_ratio=0.0, min_block_share=1e9, block_signals=False)
    if len(text) < THIN_PRUNE_CHARS:
        alt = prune_html(html, base_url=BASE, drop_boilerplate=False)
        if len(alt) > len(text):
            text = alt
    return text


def nueva(html: str) -> str:
    return prune_html(html, base_url=BASE)


def nueva_sin_ratio(html: str) -> str:
    """Block logic only: no whole-page fallback to the unfiltered text."""
    return prune_html(html, base_url=BASE, keep_ratio=0.0)


def chars(folder: Path, rule) -> tuple[int, int]:
    """(chars handed to the model, chars of raw HTML) across the folder: a cost proxy."""
    labels = json.loads((folder / "labels.json").read_text())
    out = raw = 0
    for name in labels:
        html = (folder / name).read_text()
        out += len(rule(html))
        raw += len(html)
    return out, raw


def score(folder: Path, rule) -> tuple[int, int, int, int]:
    labels = json.loads((folder / "labels.json").read_text())
    hit = need = leak = forbid = 0
    for name, spec in sorted(labels.items()):
        text = rule((folder / name).read_text())
        h = sum(1 for s in spec["must_have"] if s in text)
        l = sum(1 for s in spec["must_not"] if s in text)
        hit += h; need += len(spec["must_have"]); leak += l; forbid += len(spec["must_not"])
        print(f"  {name:34s} contenido {h}/{len(spec['must_have'])}   ruido {l}/{len(spec['must_not'])}")
    return hit, need, leak, forbid


def main() -> None:
    for title, folder in (("BANCO", FIX), ("RESERVADOS (heldout)", FIX / "heldout")):
        print(f"\n== {title} ==")
        for label, rule in (("vieja", vieja), ("nueva", nueva), ("nueva sin ratio", nueva_sin_ratio)):
            print(f"-- regla {label} --")
            h, n, l, m = score(folder, rule)
            c, raw = chars(folder, rule)
            print(f"   contenido {h}/{n} = {h/n*100:.0f}%   ruido {l}/{m}"
                  f"   texto entregado {c} chars de {raw} de HTML ({c/raw*100:.0f}%)")


if __name__ == "__main__":
    main()
