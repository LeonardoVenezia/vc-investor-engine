"""Does the extraction call's investor_type / invests_in_startups match the hand-labelled
ground truth (data/ground_truth.csv, local)? One homepage per firm, one LLM call each."""
import argparse, csv, json, sqlite3
from pathlib import Path
from vc_engine import extract as ex
from vc_engine.fetch import fetch

ap = argparse.ArgumentParser()
ap.add_argument("--db", type=Path, default=Path("data/vc_engine.db"))
ap.add_argument("--truth", type=Path, default=Path("data/ground_truth.csv"))
ap.add_argument("--provider", default="subq")
ap.add_argument("--api-key-file", type=Path, required=True)
ap.add_argument("--max-cost", type=float, default=0.05)
ap.add_argument("--out", type=Path, default=Path("data/eval_extract_class.json"))
a = ap.parse_args()
ex.use_provider(a.provider)
key = a.api_key_file.read_text().strip()
conn = sqlite3.connect(a.db)
log: list[dict] = []
rows, tp, fp, fn, tn, unk = [], 0, 0, 0, 0, 0
# Resumable: every finished firm is appended to a .jsonl next to --out, so a network error
# (SubQ calls occasionally time out) never throws away paid results.
cache_path = a.out.with_suffix(".jsonl")
cache = {}
if cache_path.exists():
    for line in cache_path.read_text().splitlines():
        x = json.loads(line); cache[x["firm_id"]] = x
for r in csv.DictReader(a.truth.open()):
    if r["firm_id"] in cache:
        c = cache[r["firm_id"]]
        c["name"] = r["name"]; rows.append(c)
        continue
    if sum(e.get("cost_usd_est", 0) for e in log) > a.max_cost:
        print("cost ceiling hit"); break
    site = conn.execute("SELECT website FROM firms WHERE id=?", (r["firm_id"],)).fetchone()[0]
    f = fetch(site)
    if not f.ok or len(f.pruned_text) < 200:
        rows.append({"name": r["name"], "skipped": f.error or "short page"}); continue
    try:
        d = ex.extract_page(key, site, f.pruned_text[:15000], log)
    except Exception as exc:  # timeouts etc.: record, keep going
        rows.append({"name": r["name"], "skipped": f"{type(exc).__name__}"}); continue
    if not d:
        rows.append({"name": r["name"], "skipped": "invalid output"}); continue
    pred, truth = d["invests_in_startups"], r["is_vc"] == "1"
    rows.append({"firm_id": r["firm_id"], "name": r["name"], "truth": truth, "type": d["investor_type"],
                 "startups": pred})
    with cache_path.open("a") as fh:
        fh.write(json.dumps(rows[-1]) + "\n")
    if pred is None: unk += 1
    elif pred and truth: tp += 1
    elif pred and not truth: fp += 1; print("FALSE+", r["name"], d["investor_type"])
    elif truth: fn += 1; print("MISS", r["name"], d["investor_type"])
    else: tn += 1
# Decision rule actually used downstream: investor_type == "venture_capital".
ev = [x for x in rows if "skipped" not in x]
t_tp = sum(1 for x in ev if x["type"] == "venture_capital" and x["truth"])
t_fp = sum(1 for x in ev if x["type"] == "venture_capital" and not x["truth"])
t_fn = sum(1 for x in ev if x["type"] != "venture_capital" and x["truth"])
t_tn = sum(1 for x in ev if x["type"] != "venture_capital" and not x["truth"])
print(f"rule investor_type==venture_capital: tp={t_tp} fp={t_fp} fn={t_fn} tn={t_tn}")
cost = sum(e.get("cost_usd_est", 0) for e in log)
res = {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "unknown": unk,
       "calls": len(log), "cost_usd_est": round(cost, 5),
       "skipped": [x["name"] for x in rows if "skipped" in x]}
a.out.write_text(json.dumps({"summary": res, "rows": rows}, indent=1))
print(json.dumps(res))
