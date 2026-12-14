"""Scrape the base with SubQ as the extractor, saving page by page.

Resumable and incremental: every page that finishes is appended to the JSONL immediately, so a
cut costs at most one page. Skips firm_ids already present in the file. Robots.txt, the per-host
delay and the declared User-Agent come from fetch.py; no credentials are used for the sites.

    python3 -m vc_engine.ai_scrape --api-key-file KEY --out /tmp/ai_scrape.jsonl --minutes 10
"""
import argparse
import concurrent.futures
import json
import socket
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from . import extract as ex
from .fetch import fetch_ladder, set_host_delay

TEAMISH = ("team", "about", "people", "equipo", "nosotros", "leadership", "professionals",
           "who-we-are", "our-team", "partners")


def candidates(db_path: Path, done: set[str], limit: int) -> list[tuple[int, str]]:
    import sqlite3

    def path_of(u: str) -> str:
        try:
            return (urlparse(u).path or "/").lower()
        except ValueError:
            return (u or "").lower()

    db = sqlite3.connect(db_path)
    rows = db.execute(
        """select p.firm_id, p.url, p.tier from pages p
           where p.status='ok' and p.firm_id in (select firm_id from extractions where status='done')"""
    ).fetchall()
    # Se puntúa por el PATH, no por la URL entera: "partners" o "team" dentro del dominio
    # (sofinnovapartners.com, team8.vc) hacían que la home empatara con la página de equipo y
    # ganara por orden. Con el path, la página de equipo gana siempre, y a igualdad gana la más
    # profunda (una subpágina real antes que la portada).
    best: dict[int, tuple[tuple[int, int, str], str]] = {}
    for firm_id, url, tier in rows:
        path = path_of(url)
        score = (2 if path.strip("/") and any(w in path for w in TEAMISH) else 0)
        score += 1 if tier == "A" else 0
        key = (score, len(path), url)
        if firm_id not in best or key > best[firm_id][0]:
            best[firm_id] = (key, url)
    out = [(fid, url) for fid, (_, url) in sorted(best.items()) if str(fid) not in done]
    return out[:limit]


def _json_lines(path: Path) -> list[dict]:
    out: list[dict] = []
    for line in path.read_text().splitlines():
        try:
            out.append(json.loads(line))
        except Exception:
            pass
    return out


def candidates_from_csv(path: Path, done: set[str], limit: int) -> list[tuple[int, str]]:
    """Pending firms from a verified CSV (firm_id,url,...), skipping what the JSONL already has.

    The DB-driven `candidates` only reaches firms the heuristic already extracted; this reads a
    pre-built list so the run can cover every firm with a usable page.
    """
    import csv

    out: list[tuple[int, str]] = []
    with path.open(newline="") as fh:
        for row in csv.DictReader(fh):
            fid = (row.get("firm_id") or "").strip()
            url = (row.get("url") or "").strip()
            if not fid or not url or fid in done:
                continue
            out.append((int(fid), url))
            if len(out) >= limit:
                break
    return out


def _merge_team(first: list[dict], second: list[dict]) -> list[dict]:
    """Une dos listas de personas sin duplicar por nombre normalizado."""
    import unicodedata

    def norm(name: str) -> str:
        s = unicodedata.normalize("NFKD", name or "")
        return " ".join("".join(c for c in s if not unicodedata.combining(c)).lower().split())

    out: list[dict] = []
    seen: set[str] = set()
    for person in list(first) + list(second):
        key = norm(person.get("name") or "")
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(person)
    return out


TEAM_PATH_WORDS = ("team", "people", "leadership", "professionals", "equipo", "nosotros",
                   "who-we-are", "our-team", "investment-team", "partners")
BAD_PATH_WORDS = ("cybersecurity", "portfolio", "news", "blog", "insight", "career", "contact",
                  "privacy", "cookie", "event", "press", "fund-", "strategy")


def _link_score(link: str) -> float:
    """Puntaje de un enlace suelto, sin ordenar la lista."""
    return _score_of(link)


def _seg_words(path: str) -> list[str]:
    """Segmentos del path sin extensión: /team.html cuenta como 'team', /fintech no."""
    return [x.split(".")[0] for x in path.lower().split("/") if x]


def _score_of(link: str) -> float:
    segs = _seg_words(urlparse(link).path)
    s = 0.0
    if any(seg in TEAM_PATH_WORDS or any(seg.startswith(w + "-") for w in TEAM_PATH_WORDS)
           for seg in segs):
        s += 3
    elif "about" in segs:
        s += 1
    if any(w in urlparse(link).path.lower() for w in BAD_PATH_WORDS):
        s -= 5
    return s


def _rank_team_links(links: list[str], host: str, base_url: str) -> list[str]:
    """Ordena los enlaces por probabilidad de ser la página del equipo.

    Sin ordenar, el primero que aparece en el texto puede ser cualquier cosa: en team8.vc el
    seguidor tomó /cybersecurity/ y gastó 13.158 tokens para recuperar 1 de 31 personas.
    """
    def score(link: str) -> float:
        path = urlparse(link).path.lower()
        segs = _seg_words(path)
        # por segmento, no por subcadena: "team8-launches..." o el dominio team8.vc no son
        # la página del equipo, y con substring el ordenador elegía /fintech/ o una nota.
        s = 0.0
        if any(seg in TEAM_PATH_WORDS or any(seg.startswith(w + "-") for w in TEAM_PATH_WORDS)
               for seg in segs):
            s += 3
        elif "about" in path:
            s += 1
        if any(w in path for w in BAD_PATH_WORDS):
            s -= 5
        if link.rstrip("/") == base_url.rstrip("/"):
            s -= 10
        return s - len(path) / 200.0

    return sorted([l for l in links if urlparse(l).netloc.lower() == host], key=score, reverse=True)


def _is_team_url(u: str) -> bool:
    return any(sg in TEAM_PATH_WORDS or any(sg.startswith(w + "-") for w in TEAM_PATH_WORDS)
               for sg in _seg_words(urlparse(u).path))


def _one_firm(key: str, url: str) -> dict | None:
    """Fetch one page and extract it. Runs in a thread so a slow host can be abandoned."""
    res = fetch_ladder(url)
    if not res.ok or len(res.pruned_text) < 200:
        return {"status": "fetch_failed", "error": (res.error or "short text"),
                "at": datetime.now(timezone.utc).isoformat()}
    # Elegir la página ANTES de extraer: si la pedida no es de equipo y la portada enlaza una,
    # se extrae esa. Misma cantidad de llamadas al modelo, cero tokens extra, y evita el 68% de
    # vacías que dejan las portadas. Medido: el orden de enlaces acierta 20 de 25 (80%).
    page_url, page_text = url, res.pruned_text
    if not _is_team_url(url):
        host = urlparse(url).netloc.lower()
        ranked = _rank_team_links(ex.find_subpage_links(res.pruned_text, limit=1000), host, url)
        if ranked and _link_score(ranked[0]) > 0:
            res_team = fetch_ladder(ranked[0])
            if res_team.ok and len(res_team.pruned_text) >= 200:
                page_url, page_text = ranked[0], res_team.pruned_text
                res = res_team
    log: list[dict] = []
    data = ex.extract_page(key, page_url, page_text, log) or {}
    team, stats = ex.keep_evidenced(data.get("team") or [], [page_text])
    # La portada de medio sitio no tiene al equipo, pero sí el enlace a la página donde está.
    # Si la página no dio gente, se sigue ese enlace una sola vez, del mismo dominio.
    second_url = ""
    # Una sola segunda página, y sólo si la primera no dio NINGUNA persona: si dio aunque sea una,
    # no se dispara. Cada disparo cuesta 4.700 a 11.600 tokens, contra 2.315 sin disparo.
    if not team:
        host = urlparse(url).netloc.lower()
        # se rankea sobre TODOS los enlaces del texto: con los primeros 10 en orden de aparición,
        # /team/ de team8.vc quedaba afuera y se seguía /fintech/
        ranked = _rank_team_links(ex.find_subpage_links(res.pruned_text, limit=1000), host, url)
        if ranked and _link_score(ranked[0]) > 0:
            candidates = [ranked[0]]                 # el mejor enlace del texto
        else:
            # la portada no enlaza su propia página de equipo (team8.vc no lo hace): se prueba
            # una sola ruta convencional, nunca dos intentos
            candidates = [f"https://{host}/team"]
        for link in candidates[:1]:
            if urlparse(link).netloc.lower() != host or link.rstrip("/") == url.rstrip("/"):
                continue
            res2 = fetch_ladder(link)
            if not res2.ok or len(res2.pruned_text) < 200:
                continue
            log2: list[dict] = []
            data2 = ex.extract_page(key, link, res2.pruned_text, log2) or {}
            team2, stats2 = ex.keep_evidenced(data2.get("team") or [], [res2.pruned_text])
            log += log2
            for k, v in stats2.items():
                stats[k] = stats.get(k, 0) + v
            if team2:
                team = _merge_team(team, team2)
                second_url = link
                res = res2
                break
    return {"status": "done", "firm_name": data.get("firm_name"), "team": team,
            "page_url": page_url if page_url != url else "",
            "second_page": second_url,
            "emails": data.get("emails") or [], "stats": stats,
            "pruned_chars": len(res.pruned_text),
            "text_chars": max((e.get("text_chars") or 0) for e in log) if log else 0,
            "_pruned_text": res.pruned_text,
            "prompt_tokens": sum(e.get("prompt_tokens") or 0 for e in log),
            "completion_tokens": sum(e.get("completion_tokens") or 0 for e in log),
            "at": datetime.now(timezone.utc).isoformat()}


def _run_parallel(a, key: str, todo: list[tuple[int, str]], spent: int) -> int:
    """Tandas de `workers` firmas: se esperan todas, nunca se abandona un hilo.

    Abandonar hilos colgados fue lo que saturó la salida a internet del entorno (8 de 9 timeouts).
    Acá cada pedido está acotado por socket.setdefaulttimeout y la tanda entera se espera.
    """
    socket.setdefaulttimeout(a.per_firm_seconds)
    started = time.time()
    ok = failed = 0
    size = max(1, a.workers)
    for i in range(0, len(todo), size):
        if a.max_tokens and spent >= a.max_tokens:
            print(f"tope de tokens alcanzado ({spent}); corto limpio", flush=True)
            break
        if (time.time() - started) / 60 > a.minutes:
            print("tope de tiempo alcanzado; corto limpio", flush=True)
            break
        batch = todo[i:i + size]
        with concurrent.futures.ThreadPoolExecutor(max_workers=size) as pool:
            futures = {pool.submit(_one_firm, key, url): (fid, url) for fid, url in batch}
            for fut in concurrent.futures.as_completed(futures):
                fid, url = futures[fut]
                try:
                    rec = fut.result() or {"status": "fetch_failed", "error": "sin resultado"}
                except Exception as exc:                   # noqa: BLE001
                    rec = {"status": "fetch_failed", "error": f"{type(exc).__name__}: {exc}"}
                rec["firm_id"] = fid
                rec["url"] = url
                text = rec.pop("_pruned_text", None)
                if a.save_text_dir is not None and text is not None:
                    a.save_text_dir.mkdir(parents=True, exist_ok=True)
                    (a.save_text_dir / f"{fid}.txt").write_text(text, encoding="utf-8")
                ok += rec["status"] == "done"
                failed += rec["status"] != "done"
                with a.out.open("a") as fh:
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                spent += (rec.get("prompt_tokens") or 0) + (rec.get("completion_tokens") or 0)
                print(f"  {fid} {rec['status']} personas={len(rec.get('team') or [])} "
                      f"tokens={rec.get('prompt_tokens', 0) + rec.get('completion_tokens', 0)} "
                      f"acumulado={spent}", flush=True)
    print(f"listo: {ok} páginas guardadas, {failed} fallidas", flush=True)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=Path("data/vc_engine.db"))
    ap.add_argument("--api-key-file", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=Path("/tmp/ai_scrape.jsonl"))
    ap.add_argument("--minutes", type=float, default=10.0)
    ap.add_argument("--limit", type=int, default=100000)
    ap.add_argument("--host-delay", type=float, default=2.0)
    ap.add_argument("--per-firm-seconds", type=float, default=35.0)
    ap.add_argument("--max-tokens", type=int, default=0,
                    help="corta limpio cuando el archivo de salida supera este total de tokens "
                         "(0 = sin tope); el lote es reanudable, así que se retoma después")
    ap.add_argument("--workers", type=int, default=1,
                    help="firmas en paralelo; cada pedido queda acotado por socket.setdefaulttimeout "
                         "y nunca se abandona un hilo (abandonarlos fue lo que saturaba la salida)")
    ap.add_argument("--sequential", action="store_true",
                    help="una firma por vez, sin hilos: un host colgado no deja hilos abandonados "
                         "que saturen la salida a internet")
    ap.add_argument("--save-text-dir", type=Path, default=None,
                    help="guarda el texto podado de cada firma (para poder verificar sin recolectar de nuevo)")
    ap.add_argument("--firms-csv", type=Path, default=None,
                    help="lista verificada de firmas pendientes (firm_id,url); reemplaza la selección desde la base")
    a = ap.parse_args()

    key = a.api_key_file.read_text().strip()
    ex.use_provider("subq")
    set_host_delay(a.host_delay)
    done = set()
    if a.out.exists():
        for line in a.out.read_text().splitlines():
            try:
                done.add(str(json.loads(line)["firm_id"]))
            except Exception:
                pass
    spent = sum((r.get("prompt_tokens") or 0) + (r.get("completion_tokens") or 0)
                for r in (_json_lines(a.out) if a.out.exists() else []))
    todo = (candidates_from_csv(a.firms_csv, done, a.limit) if a.firms_csv
            else candidates(a.db, done, a.limit))
    print(f"pendientes {len(todo)}; ya hechos {len(done)}; tope {a.minutes} min", flush=True)
    started = time.time()
    ok = failed = 0
    if a.workers > 1:
        return _run_parallel(a, key, todo, spent)

    for firm_id, url in todo:
        if a.max_tokens and spent >= a.max_tokens:
            print(f"tope de tokens alcanzado ({spent} >= {a.max_tokens}); corto limpio", flush=True)
            break
        if (time.time() - started) / 60 > a.minutes:
            print("tope de tiempo alcanzado; corto limpio", flush=True)
            break
        if a.sequential:
            # a socket timeout bounds every single request, so nothing hangs and nothing is left
            # dangling; the per-firm cap is a second net around the whole fetch+extract
            socket.setdefaulttimeout(a.per_firm_seconds)
            started_firm = time.time()
            try:
                rec = _one_firm(key, url) or {"status": "fetch_failed", "error": "sin resultado"}
            except Exception as exc:                       # noqa: BLE001 - una firma no corta el lote
                rec = {"status": "fetch_failed", "error": f"{type(exc).__name__}: {exc}"}
            if (time.time() - started_firm) > a.per_firm_seconds * 2:
                rec["slow_seconds"] = round(time.time() - started_firm, 1)
        else:
            # one slow host must not eat the whole window: cap fetch+extract per firm and move on
            pool = concurrent.futures.ThreadPoolExecutor(max_workers=1)
            fut = pool.submit(_one_firm, key, url)
            try:
                rec = fut.result(timeout=a.per_firm_seconds)
            except concurrent.futures.TimeoutError:
                rec = {"status": "fetch_timeout", "error": f"excedio {a.per_firm_seconds}s",
                       "at": datetime.now(timezone.utc).isoformat()}
            pool.shutdown(wait=False)          # a hung worker is abandoned, never awaited
        rec["firm_id"] = firm_id
        rec["url"] = url
        text = rec.pop("_pruned_text", None)
        if a.save_text_dir is not None and text is not None:
            a.save_text_dir.mkdir(parents=True, exist_ok=True)
            (a.save_text_dir / f"{firm_id}.txt").write_text(text, encoding="utf-8")
        ok += rec["status"] == "done"
        failed += rec["status"] != "done"
        with a.out.open("a") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        spent += (rec.get("prompt_tokens") or 0) + (rec.get("completion_tokens") or 0)
        print(f"  {firm_id} {rec['status']} personas={len(rec.get('team') or [])} "
              f"tokens={rec.get('prompt_tokens', 0) + rec.get('completion_tokens', 0)} "
              f"acumulado={spent}", flush=True)
    print(f"listo: {ok} páginas guardadas, {failed} fallidas, {len(done) + ok + failed} en total",
          flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
