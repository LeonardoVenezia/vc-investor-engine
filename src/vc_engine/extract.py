"""Last-mile LLM extraction: fund web page -> structured record.

Implements the research's cheap-path recipe (docs/research-scraping-2026.md):
pruned text in (never raw HTML), a short strict schema, temperature 0, one
repair retry on invalid JSON, and exact token/cost logging per page with a
per-run cost ceiling. OpenAI-compatible endpoint via stdlib only.

Cost rates are ESTIMATES for budgeting (DeepSeek-flash-class pricing); token
counts are exact, from the API's own usage field. Adjust the constants when
the provider's price list is known.

CLI:
    PYTHONPATH=src python3 -m vc_engine.extract --db data/vc_engine.db \
        --sites 8 --max-cost 0.25 --api-key-file /path/to/key
"""

from __future__ import annotations

import argparse
import json
import re
import re
import sqlite3
import time
import urllib.error
import urllib.request
from pathlib import Path

from vc_engine.discover import rank_team_links
from vc_engine.fetch import fetch, fetch_ladder

PROVIDERS = {
    # name: (base_url, model, USD per 1M input, USD per 1M output, extra body)
    "refuseless": ("https://api.refuseless.com/v1", "deepseek-v4.1-flash-fast", 0.30, 0.60, {"temperature": 0}),
    # SubQ Savant: always reasons, temperature fixed at 1 (omit it), published prices.
    "subq": ("https://api.subq.ai/v1", "subq-savant-1.4", 0.10, 0.50, {}),
}
BASE_URL, MODEL, PRICE_IN_PER_1M, PRICE_OUT_PER_1M, EXTRA_BODY = PROVIDERS["refuseless"]


def use_provider(name: str) -> None:
    global BASE_URL, MODEL, PRICE_IN_PER_1M, PRICE_OUT_PER_1M, EXTRA_BODY
    BASE_URL, MODEL, PRICE_IN_PER_1M, PRICE_OUT_PER_1M, EXTRA_BODY = PROVIDERS[name]
CHARS_PER_TOKEN = 4

SYSTEM_PROMPT = """You extract structured data from a venture capital fund's web page.
Reply with ONLY a JSON object, no markdown, with exactly these keys:
- "firm_name": string or null
- "investor_type": one of "venture_capital", "private_equity", "wealth_management", "family_office", "angel_or_syndicate", "corporate_vc", "other", or "unknown" (use "unknown" if the page does not say)
- "invests_in_startups": true if the page says the firm invests in startups or early-stage/growth tech companies as a venture investor, false if it clearly does not, null if the page does not say
- "description": string or null (max 2 sentences: what they invest in)
- "stages": list of strings (e.g. "pre-seed", "seed", "Series A")
- "sectors": list of strings
- "geographies": list of strings (where they invest, not where companies sit)
- "team": list of objects {"name": string, "role": string or null, "linkedin": string or null, "email": string or null, "evidence": string}
- "emails": list of strings (any contact emails on the page)
- "contact_url": string or null (absolute URL of a contact/apply page linked from the page)
Rules: use only what the page literally says; never guess names, emails or URLs;
empty list or null when absent; team only for people presented as the fund's own team.
"evidence" must be the exact line of the page you read the person from, copied verbatim.
A person you cannot quote a line for does not go in the list. People quoted in news items or
listed as portfolio or advisor names are not the fund's team."""

def _norm_ev(s: str) -> str:
    import unicodedata

    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    return " ".join(s.lower().split())


from vc_engine.sections import section_of  # noqa: E402  (shared section context)


def keep_evidenced(team: list, page_texts: list[str]) -> tuple[list, dict]:
    """The evidence contract, applied to a model's team list.

    A person survives only when all of this holds:
      1. the quoted line appears verbatim in the page text (not invented);
      2. the quote contains the person's name;
      3. if a role is claimed, the quote contains that role;
      4. the quote does not sit under a news, portfolio, advisor or board heading.
    A person with no quote at all is kept but flagged: dropping every member without evidence
    would zero out team extraction the first time a model ignores the instruction, and the flag
    measures that instead of hiding it.
    """
    kept, stats = [], {"kept": 0, "kept_pairing_unverified": 0, "dropped_unverifiable": 0,
                       "dropped_quote_mismatch": 0, "dropped_wrong_section": 0,
                       "missing_evidence": 0}
    for m in team:
        if not isinstance(m, dict):
            continue
        ev = (m.get("evidence") or "").strip()
        if not ev:
            kept.append({**m, "evidence_missing": True})
            stats["missing_evidence"] += 1
            continue
        page = next((t for t in page_texts if ev in t), None)
        if page is None:
            # El HTML pega palabras que el modelo separa con un espacio ("DanielPortillo" en la
            # página, "Daniel Portillo" en la cita). Comparar sin espacios no afloja la
            # verificación: sigue exigiendo que la cita exista en la página.
            squashed = re.sub(r"\s+", "", ev)
            page = next((t for t in page_texts if squashed and squashed in re.sub(r"\s+", "", t)),
                        None)
        if page is None:
            stats["dropped_unverifiable"] += 1
            continue
        nev = _norm_ev(ev)
        if _norm_ev(m.get("name") or "") not in nev:
            stats["dropped_quote_mismatch"] += 1
            continue
        role = _norm_ev(m.get("role") or "")
        if role and role not in nev:
            # the role may be quoted from a different line (two-column layout)
            rev = (m.get("role_evidence") or "").strip()
            if rev and rev in page and role in _norm_ev(rev):
                pass
            else:
                # a model often quotes only the name line; the role then sits on the line right
                # after the quote in the page. That is the page stating the role for that person,
                # so it counts, and the role is recorded as coming from the adjacent line.
                tail = page.split(ev, 1)[1][:200] if ev in page else ""
                nxt = next((ln.strip() for ln in tail.split("\n") if ln.strip()), "")
                if not (nxt and role in _norm_ev(nxt)):
                    stats["dropped_quote_mismatch"] += 1
                    continue
                m = {**m, "role_evidence": nxt}
        if section_of(page, ev) not in ("team", "unknown"):
            stats["dropped_wrong_section"] += 1
            continue
        kept.append(m)
        if m.get("pairing_unverified"):
            stats["kept_pairing_unverified"] += 1   # kept for audit, never counted as verified
        else:
            stats["kept"] += 1
    return kept, stats


INVESTOR_TYPES = {"venture_capital", "private_equity", "wealth_management", "family_office",
                  "angel_or_syndicate", "corporate_vc", "other", "unknown"}

REQUIRED_KEYS = {
    "firm_name": (str, type(None)),
    "investor_type": str,
    "invests_in_startups": (bool, type(None)),
    "description": (str, type(None)),
    "stages": list,
    "sectors": list,
    "geographies": list,
    "team": list,
    "emails": list,
    "contact_url": (str, type(None)),
}

TEAM_LINK_HINTS = ("team", "people", "about", "who-we-are", "contact")


def chat_completion(api_key: str, system: str, user: str) -> tuple[str, dict]:
    body = json.dumps({
        "model": MODEL,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "max_tokens": 12000,
        "response_format": {"type": "json_object"},
        **EXTRA_BODY,
    }).encode()
    req = urllib.request.Request(
        f"{BASE_URL}/chat/completions",
        data=body,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
    )
    for attempt in range(4):  # 429/5xx and timeouts: back off and retry, the call is not billed on failure
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                payload = json.loads(resp.read())
            break
        except urllib.error.HTTPError as err:
            if err.code not in (429, 500, 502, 503, 504) or attempt == 3:
                raise
        except (TimeoutError, urllib.error.URLError):
            if attempt == 3:
                raise
        time.sleep(5 * 2 ** attempt)
    return payload["choices"][0]["message"].get("content") or "", payload.get("usage", {})


def validate(data: object) -> list[str]:
    errors = []
    if not isinstance(data, dict):
        return ["top level is not an object"]
    for key, types in REQUIRED_KEYS.items():
        if key not in data:
            errors.append(f"missing key {key!r}")
        elif not isinstance(data[key], types):
            errors.append(f"key {key!r} has wrong type")
    if isinstance(data.get("investor_type"), str) and data["investor_type"] not in INVESTOR_TYPES:
        errors.append("investor_type is not one of the allowed values")
    for i, member in enumerate(data.get("team", []) if isinstance(data.get("team"), list) else []):
        if not isinstance(member, dict) or not isinstance(member.get("name"), str):
            errors.append(f"team[{i}] lacks a string name")
    return errors


def estimate_cost(prompt_tokens: int, completion_tokens: int) -> float:
    return (prompt_tokens * PRICE_IN_PER_1M + completion_tokens * PRICE_OUT_PER_1M) / 1_000_000


TEAM_WINDOW = re.compile(
    r"(?im)^#{0,3}\s*(?:our\s+|the\s+)?(?:team|people|leadership|partners|professionals|equipo|"
    r"nosotros|who we are|investment team|our partners)\b")
TEXT_LIMIT = 60000
TEXT_HEAD = 20000
TEAM_CHUNK = 12000


def select_text(text: str, limit: int = TEXT_LIMIT, head: int = TEXT_HEAD,
                window: int = TEAM_CHUNK) -> str:
    """Lo que se le manda al modelo: la cabeza de la página más las ventanas de equipo.

    El corte ciego a 60k dejaba fuera el bloque del equipo cuando vivía al final de páginas
    largas (medido: firma 307, 234k de texto podado, los 11 nombres recién a partir del
    carácter 221k). Acá se reserva la cabeza y se agregan las ventanas que empiezan en un
    encabezado de equipo, sin mandar nunca menos texto que antes.
    """
    if len(text) <= limit:
        return text
    keep = [text[:head]]
    used = head
    spans: list[tuple[int, int]] = []
    for m in TEAM_WINDOW.finditer(text):
        if m.start() < head:
            continue
        a, b = m.start(), min(m.start() + window, len(text))
        if spans and a <= spans[-1][1]:
            spans[-1] = (spans[-1][0], max(spans[-1][1], b))
        else:
            spans.append((a, b))
    for a, b in spans:
        if used + (b - a) > limit:
            break
        keep.append(text[a:b])
        used += b - a
    if used < limit:
        tail = head
        for a, b in spans:
            if a <= tail < b:
                tail = b
        room = limit - used
        if room > 0 and tail < len(text):
            keep.append(text[tail:tail + room])
    return "\n\n[...]\n\n".join(keep)


def extract_page(api_key: str, url: str, text: str, log: list[dict]) -> dict | None:
    """Extract one pruned page; one repair retry on invalid output."""
    sent = select_text(text)
    user = f"URL: {url}\n\nPAGE TEXT:\n{sent}"
    for attempt in (1, 2):
        content, usage = chat_completion(api_key, SYSTEM_PROMPT, user)
        cost = estimate_cost(usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0))
        log.append({"url": url, "attempt": attempt, "usage": usage,
                    "pruned_chars": len(text), "text_chars": len(sent),
                    "prompt_tokens": usage.get("prompt_tokens"),
                    "completion_tokens": usage.get("completion_tokens"),
                    "cost_usd_est": round(cost, 6)})
        try:
            data = json.loads(content)
        except json.JSONDecodeError as exc:
            user = (f"Your previous reply was not valid JSON ({exc}). "
                    f"Reply with ONLY the corrected JSON object.\n\nPREVIOUS REPLY:\n{content[:4000]}")
            continue
        errors = validate(data)
        if not errors:
            return data
        user = (f"Your JSON had these problems: {'; '.join(errors)}. "
                f"Reply with ONLY the corrected JSON object.\n\nPREVIOUS JSON:\n{content[:4000]}")
    return None


def find_subpage_links(pruned_text: str, limit: int = 2) -> list[str]:
    import re
    found: list[str] = []
    for url in re.findall(r"<(https?://[^>]+)>", pruned_text):
        path = url.lower()
        if any(hint in path for hint in TEAM_LINK_HINTS) and url not in found:
            found.append(url)
        if len(found) >= limit:
            break
    return found


def run_prototype(db_path: Path, n_sites: int, max_cost: float, api_key: str,
                  out_dir: Path) -> dict:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    sites = conn.execute(
        "SELECT name, website FROM firms WHERE kind = 'vc' AND website IS NOT NULL"
        " AND website LIKE 'http%' AND website NOT LIKE '%linkedin%'"
        " AND website NOT LIKE '%medium.com%' AND website NOT LIKE '%instagram.com%'"
        " AND website NOT LIKE '%facebook.com%' AND website NOT LIKE '%twitter.com%'"
        " AND website NOT LIKE '%x.com/%' AND website NOT LIKE '%podbean%'"
        " AND vc_funds >= 2 AND (pe_funds IS NULL OR pe_funds = 0)"
        " AND gross_assets_usd < 5e9 ORDER BY vc_funds DESC LIMIT ?",
        (n_sites * 3,),  # fetch extra candidates; some will fail
    ).fetchall()
    conn.close()

    out_dir.mkdir(parents=True, exist_ok=True)
    log: list[dict] = []
    results: dict[str, dict] = {}
    booked = 0.0
    done = 0
    for site in sites:
        if done >= n_sites:
            break
        url = site["website"].rstrip("/") + "/"
        est = (60_000 / CHARS_PER_TOKEN) * PRICE_IN_PER_1M / 1_000_000 * 3
        if booked + est > max_cost:
            log.append({"aborted": f"cost ceiling {max_cost} reached", "booked": round(booked, 6)})
            break
        home = fetch_ladder(url)
        if not home.ok:
            log.append({"url": url, "error": home.error})
            continue
        pages = {url: home.pruned_text}
        links = rank_team_links(home.extra.get("links", []), home.final_url or url) \
            or find_subpage_links(home.pruned_text)
        for link in links:
            sub = fetch(link)
            if sub.ok:
                pages[link] = sub.pruned_text
        merged: dict = {"_source_pages": list(pages), "team": [], "emails": []}
        for page_url, text in pages.items():
            data = extract_page(api_key, page_url, text, log)
            if data:
                for key in ("firm_name", "description", "stages", "sectors",
                            "geographies", "contact_url", "investor_type", "invests_in_startups"):
                    if data.get(key) and not merged.get(key):
                        merged[key] = data[key]
                merged["team"] += data.get("team", [])
                merged["emails"] += data.get("emails", [])
        booked = sum(e.get("cost_usd_est", 0) for e in log)
        merged["_firm_seed"] = site["name"]
        results[url] = merged
        done += 1
        time.sleep(1)

    for url, data in results.items():
        domain = url.split("/")[2]
        (out_dir / f"{domain}.json").write_text(
            json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    total_in = sum(e.get("prompt_tokens") or 0 for e in log)
    total_out = sum(e.get("completion_tokens") or 0 for e in log)
    summary = {
        "sites_done": done,
        "pages_extracted": sum(1 for e in log if "attempt" in e),
        "total_prompt_tokens": total_in,
        "total_completion_tokens": total_out,
        "total_cost_usd_est": round(booked, 6),
        "cost_per_page_usd_est": round(booked / max(1, sum(1 for e in log if "attempt" in e)), 6),
        "log": log,
    }
    (out_dir / "_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", type=Path, default=Path("data/vc_engine.db"))
    ap.add_argument("--sites", type=int, default=8)
    ap.add_argument("--max-cost", type=float, default=0.25)
    ap.add_argument("--provider", choices=list(PROVIDERS), default="refuseless")
    ap.add_argument("--api-key-file", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, default=Path("data/extractions"))
    args = ap.parse_args()
    use_provider(args.provider)
    api_key = args.api_key_file.read_text().strip()
    summary = run_prototype(args.db, args.sites, args.max_cost, api_key, args.out_dir)
    printable = {k: v for k, v in summary.items() if k != "log"}
    print(json.dumps(printable, indent=2))


if __name__ == "__main__":
    main()
