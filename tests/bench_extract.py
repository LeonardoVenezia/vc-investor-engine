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
import argparse
import json
import sys
import unicodedata
from pathlib import Path

from vc_engine.heuristic_extract import extract
from vc_engine.prune import prune_html

BASE = Path(__file__).parent / "fixtures" / "extract"


def norm(s: str | None) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    return " ".join(s.lower().replace("’", "'").split()).strip(" .,;:-")


def page_text(folder: Path, name: str) -> str:
    """Fixtures are synthetic .html (pruned here) or saved real pages .txt (already pruned)."""
    path = folder / name
    if not path.exists():
        path = folder / "pages" / name      # eval7: páginas reales guardadas en pages/
    raw = path.read_text()
    return raw if name.endswith(".txt") else prune_html(raw, base_url="https://example.test/")


def score(folder: Path, verbose: bool) -> dict:
    labels = json.loads((folder / "labels.json").read_text())
    t = {"name_tp": 0, "name_fp": 0, "name_fn": 0, "role_ok": 0, "role_miss": 0,
         "mail_tp": 0, "mail_fp": 0, "mail_fn": 0, "people": 0, "evidenced": 0,
         "pairing_unverified": 0, "pairing_alternation": 0, "attr_other_leaked": 0}
    fp_by_kind: dict[str, int] = {}
    for name, spec in sorted(labels.items()):
        text = page_text(folder, name)
        got = extract(text)
        t["people"] += len(got["team"])
        t["evidenced"] += sum(1 for p in got["team"] if (p.get("evidence") or "") in text)
        # People whose role was inferred from column order are reported separately: two
        # quotes prove both texts exist, not that the role belongs to that person.
        verified_team = [p for p in got["team"] if not p.get("pairing_unverified")]
        unverified = [p for p in got["team"] if p.get("pairing_unverified")]
        t["pairing_unverified"] += len(unverified)
        t["pairing_alternation"] += sum(1 for p in verified_team if p.get("pairing_basis") == "alternation")
        got_names = {norm(p["name"]): norm(p.get("role") or "") for p in verified_team}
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
        other = {norm(x) for x in spec.get("attribution", {}).get("other", [])}
        t["attr_other_leaked"] = t.get("attr_other_leaked", 0) + len(extra & other)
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
    print(f"  emparejamiento por columnas (no verificado): {t['pairing_unverified']} personas")
    print(f"  emparejamiento verificado por alternancia nombre/cargo: {t['pairing_alternation']} personas")
    print(f"  atribución: {t.get('attr_other_leaked', 0)} personas de otras empresas atribuidas al fondo")
    if t["fp_by_kind"]:
        print("  falsos positivos por tipo de trampa:", t["fp_by_kind"])


def model_run(api_key_file: Path, folder: Path, provider: str) -> None:
    """Score the LLM path on the same fixtures. Costs money, so it only runs on request."""
    from vc_engine import extract as ex

    ex.use_provider(provider)
    key = api_key_file.read_text().strip()
    labels = json.loads((folder / "labels.json").read_text())
    log: list[dict] = []
    t = {"name_tp": 0, "name_fp": 0, "name_fn": 0, "role_ok": 0, "role_miss": 0,
         "mail_tp": 0, "mail_fp": 0, "mail_fn": 0, "people": 0, "evidenced": 0,
         "pairing_unverified": 0, "attr_other_leaked": 0}
    for name, spec in sorted(labels.items()):
        text = page_text(folder, name)
        data = ex.extract_page(key, name, text, log) or {}
        team, stats = ex.keep_evidenced(data.get("team", []), [text])
        got_names = {norm(p["name"]): norm(p.get("role") or "") for p in team}
        want = {norm(n): norm(r) for n, r in spec["people"]}
        hits = [n for n in want if n in got_names]
        t["name_tp"] += len(hits); t["name_fn"] += len(want) - len(hits)
        t["name_fp"] += sum(1 for n in got_names if n not in want)
        for n in hits:
            if want[n] and want[n] in got_names[n]:
                t["role_ok"] += 1
            elif want[n]:
                t["role_miss"] += 1
        got_mail = {m.lower() for m in (data.get("emails") or [])}
        want_mail = {m.lower() for m in spec["emails"]}
        t["mail_tp"] += len(got_mail & want_mail)
        t["mail_fp"] += len(got_mail - want_mail)
        t["mail_fn"] += len(want_mail - got_mail)
        t["people"] += len(team)
        t["evidenced"] += sum(1 for p in team if (p.get("evidence") or "") in text)
        print(f"   {name:30s} personas {len(hits)}/{len(want)}  evidencia {stats}")
    report(f"MODELO ({provider}) sobre {folder.name}", t)
    booked = sum(e.get("cost_usd_est", 0) for e in log)
    print(f"  costo de esta corrida: US${booked:.4f} por {len(labels)} páginas")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", action="store_true", help="puntúa el camino con IA (gasta: requiere key)")
    ap.add_argument("--api-key-file", type=Path)
    ap.add_argument("--provider", default="subq")
    ap.add_argument("--folder", default="eval2", help="conjunto a puntuar con el modelo")
    a = ap.parse_args()
    print("Conjunto sintético chico: línea base sobre este banco, no estimación del mundo real.")
    report("DEV (usado para corregir)", score(BASE / "dev", verbose=True))
    report("EVAL (congelado, se puntúa al proponer un cambio)", score(BASE / "eval", verbose=True))
    for extra in ("eval2", "eval3", "eval4", "eval5", "eval6", "eval7", "eval8", "eval9"):
        folder = BASE / extra
        if not (folder / "labels.json").exists():
            continue
        if not json.loads((folder / "labels.json").read_text()):
            print(f"\n== RESERVADO {extra} == sin casos todavía: páginas reales pendientes de "
                  "lectura autorizada y etiquetado (ver su README). No se puntúa.")
            continue
        report(f"RESERVADO {extra}", score(folder, verbose=True))
    if a.model:
        if not a.api_key_file:
            print("\n--model necesita --api-key-file: no se ejecuta nada sin credencial explícita.")
            sys.exit(2)
        model_run(a.api_key_file, BASE / a.folder, a.provider)


if __name__ == "__main__":
    main()
