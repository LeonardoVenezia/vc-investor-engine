"""Score the real-VC classifier against data/ground_truth.csv (local, gitignored).
Columns: firm_id, name, is_vc (1/0), evidence. 'likely_vc' and 'review' count
as predicted-VC at the chosen threshold."""
import argparse, csv
from pathlib import Path
from vc_engine.classify import classify_all, site_signal

ap = argparse.ArgumentParser()
ap.add_argument("--db", type=Path, default=Path("data/vc_engine.db"))
ap.add_argument("--truth", type=Path, default=Path("data/ground_truth.csv"))
ap.add_argument("--threshold", type=float, default=2.5)
ap.add_argument("--site-text", type=Path, default=None, help="JSON {firm_id: homepage text}")
a = ap.parse_args()
import json
texts = json.loads(a.site_text.read_text()) if a.site_text else {}
pred = {r["id"]: r for r in classify_all(a.db)}
tp = fp = fn = tn = 0
for row in csv.DictReader(a.truth.open()):
    p = pred[int(row["firm_id"])]
    sc = p["score"] + (site_signal(texts[row["firm_id"]])[0] if row["firm_id"] in texts else 0)
    yes = sc >= a.threshold
    t = row["is_vc"] == "1"
    tp += yes and t; fp += yes and not t; fn += (not yes) and t; tn += (not yes) and not t
    if yes != t:
        print("MISS" if t else "FALSE+", row["name"], p["score"], p["why"])
prec = tp / (tp + fp) if tp + fp else 0
rec = tp / (tp + fn) if tp + fn else 0
print(f"threshold={a.threshold} tp={tp} fp={fp} fn={fn} tn={tn} precision={prec:.2f} recall={rec:.2f}")
