"""Offline bench for EXTRACTION quality, split into a dev set and a frozen eval set.

WHAT IT COUNTS, exactly: for each synthetic HTML fixture, the people (name, and role where the
label has one) and the emails the extractor produces, compared to the label. Precision and
recall are reported per field, plus the false positives broken down by the kind of trap the
page carries (portfolio/news mentions, advisor sections, headings, no-team pages).

WHAT IT DOES NOT COUNT: real pages, and the LLM path. This is a small synthetic set: the
numbers are a baseline on that set, not an estimate of real-world accuracy.

Layout
  tests/fixtures/extract/dev/       cases used while iterating (dev/iterN were burned that way)
  tests/fixtures/extract/eval/      frozen evaluation set, scored only when a change is proposed

No network, no credentials, no cost.     PYTHONPATH=src python3 tests/bench_extract.py
"""
import json
import unicodedata
from pathlib import Path

from vc_engine.heuristic_extract import extract
from vc_engine.prune import prune_html

BASE = Path(__file__).parent / "fixtures" / "extract"


def norm(s: str | None) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    return " ".join(s.lower().replace("’", "'").split()).strip(" .,;:-")


def score(folder: Path, verbose: bool) -> dict:
    labels = json.loads((folder / "labels.json").read_text())
    t = {"name_tp": 0, "name_fp": 0, "name_fn": 0, "role_ok": 0, "role_miss": 0,
         "mail_tp": 0, "mail_fp": 0, "mail_fn": 0, "people": 0, "evidenced": 0}
    fp_by_kind: dict[str, int] = {}
    for name, spec in sorted(labels.items()):
        page_text = prune_html((folder / name).read_text(), base_url="https://example.test/")
        got = extract(page_text)
        t["people"] += len(got["team"])
        t["evidenced"] += sum(1 for p in got["team"] if (p.get("evidence") or "") in page_text)
        got_names = {norm(p["name"]): norm(p.get("role") or "") for p in got["team"]}
        want = {norm(n): norm(r) for n, r in spec["people"]}
        hits = [n for n in want if n in got_names]
        t["name_tp"] += len(hits)
        t["name_fn"] += len(want) - len(hits)
        for n in hits:
            if want[n]:
                if want[n] in got_names[n]:
                    t["role_ok"] += 1
                else:
                    t["role_miss"] += 1
        extra = {n for n in got_names if n not in want}
        t["name_fp"] += len(extra)
        if extra:
            fp_by_kind[spec.get("negative_kind", "unknown")] = fp_by_kind.get(spec.get("negative_kind", "unknown"), 0) + len(extra)
        got_mail = {m.lower() for m in got["emails"]}
        want_mail = {m.lower() for m in spec["emails"]}
        t["mail_tp"] += len(got_mail & want_mail)
        t["mail_fp"] += len(got_mail - want_mail)
        t["mail_fn"] += len(want_mail - got_mail)
        if verbose:
            print(f"   {name:30s} personas {len(hits)}/{len(want)}  emails {len(got_mail & want_mail)}/{len(want_mail)}"
                  + (f"  sobran: {sorted(extra)}" if extra else ""))
    t["fp_by_kind"] = fp_by_kind
    return t


def pr(tp, fp, fn):
    p = tp / (tp + fp) * 100 if tp + fp else 100.0
    r = tp / (tp + fn) * 100 if tp + fn else 100.0
    return f"precisión {p:3.0f}%  recall {r:3.0f}%   (tp={tp} fp={fp} fn={fn})"


def report(title: str, t: dict) -> None:
    print(f"\n== {title} ==")
    print("  nombres ", pr(t["name_tp"], t["name_fp"], t["name_fn"]))
    print(f"  roles    {t['role_ok']} correctos, {t['role_miss']} no coinciden")
    print("  emails  ", pr(t["mail_tp"], t["mail_fp"], t["mail_fn"]))
    print(f"  evidencia: {t['evidenced']}/{t['people']} personas con su línea de origen verificada en el texto")
    if t["fp_by_kind"]:
        print("  falsos positivos por tipo de trampa:", t["fp_by_kind"])


def main() -> None:
    print("Conjunto sintético chico: línea base sobre este banco, no estimación del mundo real.")
    report("DEV (usado para corregir)", score(BASE / "dev", verbose=True))
    report("EVAL (congelado, se puntúa al proponer un cambio)", score(BASE / "eval", verbose=True))


if __name__ == "__main__":
    main()
