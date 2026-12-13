"""Build and check the eval7 labels for the real pages saved by capture_real_pages.py.

Labels are written by a person, not by this script: --init writes a skeleton with empty lists and
labelled=false for every saved page, and --check refuses to call the set ready while any case is
still unlabelled or while a case has no `attribution` block.

    python3 tests/label_real_pages.py --init
    python3 tests/label_real_pages.py --check
"""
import argparse
import json
import sys
from pathlib import Path

BASE = Path(__file__).parent / "fixtures" / "extract" / "eval7"
SET = None   # --set eval8 / eval9 cambia la carpeta
LABELS = BASE / "labels.json"
PAGES = BASE / "pages"


def init() -> int:
    manifest = {}
    mp = PAGES / "manifest.json"
    if mp.exists():
        manifest = json.loads(mp.read_text())
    labels = json.loads(LABELS.read_text()) if LABELS.read_text().strip() else {}
    added = 0
    for page in sorted(PAGES.glob("*.txt")):
        key = page.name
        if key in labels:
            continue
        labels[key] = {
            "firm_id": page.stem,
            "url": manifest.get(page.stem, {}).get("url"),
            "people": [],            # [["Nombre Apellido", "Cargo"], ...] del equipo del fondo
            "emails": [],
            "attribution": {"fund": [], "other": []},   # other = portfolio/testimonios/clientes
            "labelled": False,
        }
        added += 1
    LABELS.write_text(json.dumps(labels, indent=1, ensure_ascii=False, sort_keys=True))
    print(f"esqueleto: {added} casos nuevos, {len(labels)} en total. Completar a mano y poner labelled=true.")
    return 0


def check() -> int:
    labels = json.loads(LABELS.read_text()) if LABELS.read_text().strip() else {}
    if not labels:
        print("eval7 vacío: no hay páginas guardadas todavía, así que no hay nada que puntuar.")
        return 1
    bad = []
    for key, spec in labels.items():
        if not spec.get("labelled"):
            bad.append((key, "labelled=false"))
        if "attribution" not in spec:
            bad.append((key, "sin bloque attribution"))
        if not spec.get("people") and not spec.get("attribution", {}).get("other"):
            bad.append((key, "sin personas ni negativos: ¿la página tenía equipo?"))
        for p in spec.get("people") or []:
            if not isinstance(p, list) or len(p) != 2:
                bad.append((key, f"persona con forma inválida: {p!r}"))
    if bad:
        for key, why in bad:
            print(f"  pendiente {key}: {why}")
        print(f"{len(bad)} problema(s): el set no está listo para puntuar.")
        return 1
    print(f"{len(labels)} casos etiquetados y completos: listo para una sola lectura.")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default=None, help="carpeta del set: eval7, eval8, eval9")
    ap.add_argument("--init", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    if a.set:
        g = globals()
        g["BASE"] = Path(__file__).parent / "fixtures" / "extract" / a.set
        g["LABELS"] = g["BASE"] / "labels.json"
        g["PAGES"] = g["BASE"] / "pages"
    sys.exit(init() if a.init else check())
