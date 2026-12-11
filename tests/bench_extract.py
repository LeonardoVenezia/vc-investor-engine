"""Offline bench for EXTRACTION quality: the deterministic baseline vs the labelled truth.

It measures people (names and roles) and emails found in the pruned text of labelled
fixtures, reporting precision and recall separately, plus false positives on pages that
contain portfolio company names but no team.

The LLM path is not run here (no credential, no charge allowed). When a model run is
authorised, the same fixtures and the same scoring tell us if it beats this floor.

    PYTHONPATH=src python3 tests/bench_extract.py
"""
import json
import unicodedata
from pathlib import Path

from vc_engine.heuristic_extract import extract
from vc_engine.prune import prune_html

FIX = Path(__file__).parent / "fixtures" / "extract"


def norm(s: str | None) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    return " ".join(s.lower().replace("’", "'").split()).strip(" .,;:-")


def score(folder: Path) -> None:
    labels = json.loads((folder / "labels.json").read_text())
    tp_name = fp_name = fn_name = tp_role = fn_role = 0
    tp_mail = fp_mail = fn_mail = 0
    for name, spec in sorted(labels.items()):
        html = (folder / name).read_text()
        got = extract(prune_html(html, base_url="https://example.test/"))
        got_names = {norm(p["name"]): norm(p.get("role") or "") for p in got["team"]}
        want = {norm(n): norm(r) for n, r in spec["people"]}
        hits = [n for n in want if n in got_names]
        tp_name += len(hits); fn_name += len(want) - len(hits)
        fp_name += sum(1 for n in got_names if n not in want and n not in {norm(b) for b in spec["not_people"]})
        for n in hits:
            if want[n] and want[n] in got_names[n]:
                tp_role += 1
            elif want[n]:
                fn_role += 1
        for bad in spec["not_people"]:
            if norm(bad) in got_names:
                fp_name += 1
                print(f"   FALSO POSITIVO: {bad} (no es del equipo)")
        got_mail = {m.lower() for m in got["emails"]}
        want_mail = {m.lower() for m in spec["emails"]}
        tp_mail += len(got_mail & want_mail)
        fp_mail += len(got_mail - want_mail)
        fn_mail += len(want_mail - got_mail)
        print(f"{name:30s} personas {len(hits)}/{len(want)}  emails {len(got_mail & want_mail)}/{len(want_mail)}"
              f"  sobran: {sorted(set(got_names) - set(want))}")

    def pr(tp, fp, fn):
        p = tp / (tp + fp) * 100 if tp + fp else 100.0
        r = tp / (tp + fn) * 100 if tp + fn else 100.0
        return f"precisión {p:.0f}%  recall {r:.0f}%  (tp={tp} fp={fp} fn={fn})"

    print("\nPERSONAS (nombre)  ", pr(tp_name, fp_name, fn_name))
    print("ROLES              ", f"{tp_role} correctos, {fn_role} no coinciden")
    print("EMAILS             ", pr(tp_mail, fp_mail, fn_mail))


def main() -> None:
    print("== BANCO ==")
    score(FIX)
    for extra in ("heldout", "heldout2"):
        if (FIX / extra / "labels.json").exists():
            print(f"\n== RESERVADOS ({extra}) ==")
            score(FIX / extra)


if __name__ == "__main__":
    main()
