"""Contact channels without email: per-person LinkedIn search deep link, firm contact page.
Builds links only; never fetches LinkedIn. Output goes to data/ (gitignored)."""
import csv, json, sqlite3, sys
from urllib.parse import quote_plus

def li_search(name, firm):
    return "https://www.linkedin.com/search/results/people/?keywords=" + quote_plus(f"{name} {firm}")

def export(db, out):
    c = sqlite3.connect(db)
    firms = {r[0]: r[1:] for r in c.execute("select id,name,website,country from firms")}
    n = 0
    with open(out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["firm_id", "firm", "name", "role", "linkedin", "linkedin_search", "email", "firm_contact_url", "firm_website"])
        for fid, d in c.execute("select firm_id,data_json from extractions where status='done'"):
            j = json.loads(d)
            fname, site, _ = firms.get(fid, ("", "", ""))
            for p in j.get("team") or []:
                nm = (p.get("name") or "").strip()
                if not nm:
                    continue
                li = p.get("linkedin") or ""
                w.writerow([fid, fname, nm, p.get("role") or "", li,
                            "" if li else li_search(nm, fname), p.get("email") or "",
                            j.get("contact_url") or "", site or ""])
                n += 1
    return n

if __name__ == "__main__":
    print(export(sys.argv[1], sys.argv[2]))
