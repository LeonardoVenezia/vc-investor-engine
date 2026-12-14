# Research: técnicas de scraping 2026 para un motor de inversores VC

Fecha: 2026-12-01. Estado: research inicial completo, seed SEC funcionando.

El objetivo: construir una base de inversores VC y mantenerla viva (sana y
creciendo) con costo cercano a cero. Este documento cubre (1) cómo se scrapea
hoy, (2) qué aporta la IA en la "última milla", (3) de dónde sacar datos de
inversores, (4) cuánto cuesta cada enfoque con números medidos, y (5) el marco
legal mínimo.

## 1. Cómo se scrapea hoy: cuatro paradigmas

| Paradigma | Herramientas típicas | Costo medido por 10.000 páginas | Cuándo usarlo |
| --- | --- | --- | --- |
| HTTP + selectores a mano | Scrapy, httpx, Playwright con selectores | ~US$25 (US$0,0026 por extracción exitosa) | Sitios conocidos y estables |
| HTTP/browser + extracción LLM | Playwright + modelo barato (GPT-4o-mini y similares) | ~US$90 (US$0,0092) | Sitios heterogéneos, esquema fijo |
| Híbrido determinista + primitivas IA | Stagehand (`act`/`extract`/`observe`), ScrapeGraphAI | ~US$310 | Flujos con algo de navegación |
| Agente autónomo completo | browser-use, Operator, Computer Use | US$390–2.750 | Exploración abierta; evitar en producción |

Fuente de costos: benchmark de 10.000 páginas reales (Lazada, Shopee, Amazon),
marzo-abril 2026: https://dataresearchtools.com/ai-scraping-cost-benchmark-2026/

Dos datos clave de ese benchmark:

- El mismo benchmark midió el tiempo de ingeniería: selectores a mano llevan
  4-8 h por sitio más 1-2 h/mes de mantenimiento; extracción con LLM, 2-4 h y
  0,5 h/mes; Stagehand/browser-use, menos de 1 h y <15 min/mes. El costo real
  de lo artesanal es el mantenimiento, no el build.
- El crossover: abajo de ~1 millón de páginas/mes, la extracción con LLM gana
  por tiempo de ingeniería aunque pierda en costo unitario. Nuestro volumen
  (miles de sitios de fondos, re-scrapeos parciales) está muy por debajo.

Regla de oro de infraestructura (scraping.club, enero 2025): el 80% de los
sitios se puede scrapear sin navegador; solo el 15-20% tiene anti-bot serio.
Escalar de a escalones ("ladder"): HTTP simple → navegador headless → proxies
datacenter → residenciales → unblockers, subiendo solo cuando hace falta.
Fuentes:
- https://www.scraping.club/p/the-2025-web-scraping-tech-stack
- https://www.scraping.club/p/optimizing-costs-for-web-scraping

## 2. La IA en la "última milla"

La última milla de este proyecto no es navegar: es convertir páginas de fondos
(todas distintas: equipo, tesis, portfolio, contacto) en filas estructuradas.
Ahí la IA ya es barata si se usa bien. Números medidos (no estimados):

- Costo de extracción LLM por 1.000 páginas (8.000 tokens de entrada limpios +
  JSON corto de salida): US$0,46 con GPT-5-nano, US$0,86-0,88 con Gemini
  Flash-Lite / Claude Haiku, US$17,50-35 con modelos frontera.
  Fuente (con tabla por modelo, precios verificados 2026-10-16):
  https://magpiescraper.com/guides/llm-scraping-cost/
- Otro modelo de costos independiente llega a US$1,12-18,48 por 1.000 páginas
  según modelo, y mide los dos multiplicadores que más importan:
  - **limpiar el HTML antes de mandarlo** (sacar scripts, nav, footer:
    markdown "fit") recorta 64-68% del costo. Una página de 236 KB de HTML son
    ~59.000 tokens; el texto útil son ~8.700. Mandar HTML crudo es la forma
    estándar de pagar 7x de más.
  - **cachear el prefijo** (esquema + instrucciones) ahorra otro 18-23%.
  Fuente: https://vynaris.com/blog/web-data-extraction-cost-per-1k-pages-playbook/
- **Cache por hash de contenido**: si la página no cambió, no se re-extrae.
  En re-scrapeos (nuestro caso de mantenimiento) recorta 50-80% del costo de
  LLM. Es la técnica que hace que "quedarse prendido" sea casi gratis.
- **Routing de dos niveles**: extraer todo con el modelo barato y escalar a un
  modelo frontera solo lo que falla la validación (JSON inválido, campos
  requeridos vacíos, baja confianza). ~90% de las páginas sale por el camino
  barato; costo total ~82% menor que todo-frontera.
- **Self-healing**: cuando un sitio cambia de layout, en vez de romperse el
  selector, el sistema re-deriva la extracción con LLM (Stagehand lo hace con
  1-3 llamadas, <US$0,01 por tarea) o regenera el script
  (ScriptCreatorGraph de ScrapeGraphAI genera un scrapy standalone a partir de
  lenguaje natural, eliminando el costo de LLM en lo adelante).
  Fuentes:
  - https://www.llms.blog/posts/agentic-web-scraping-and-headless-browser-automation-in-production-comparing-crawl4ai-browser-use-stagehand-and-scrapegraphai
  - https://www.scrapeless.com/en/blog/self-healing-web-scraper
- Frameworks concretos evaluados: Crawl4AI (open source, async, poda de
  markdown, extracción por esquema Pydantic; ideal para batch de URLs
  conocidas), ScrapeGraphAI (grafos DAG, corre con modelos locales vía Ollama),
  Stagehand (híbrido), browser-use (agente, caro, no para batch).
  Comparativa: https://brightdata.com/blog/ai/crawl4ai-vs-firecrawl y
  https://www.kdnuggets.com/top-7-ai-web-scraping-tools

Conclusión de la última milla: pipeline de dos pisos. Piso 1, determinista y
gratis (selectores + heurísticas por fuente estructurada). Piso 2, LLM barato
con esquema estricto solo para las páginas heterogéneas (equipo/contacto de
cada fondo), con poda de HTML, cache por hash y validación con reintento
escalado. Los agentes autónomos quedan como herramienta de exploración manual,
no de producción.

## 3. Fuentes de datos de inversores VC (de gratis/estructurada a cara/sucia)

1. **SEC IAPD / Form ADV (EE.UU., oficial, gratis, estructurado).** La SEC
   publica cada mes el roster completo de asesores registrados (RIA) y de
   "exempt reporting advisers" (ERA): la mayoría de los fondos VC de EE.UU.
   figura como ERA. Trae nombre, sitio web, oficina, teléfono, cantidad de
   fondos VC/PE y activos brutos. Ya está implementado en este repo
   (`sec_adv.py`): la tirada de diciembre 2026 dio **2.781 firmas que asesoran
   fondos VC, 2.476 con sitio web** (Founders Fund, Y Combinator, Khosla,
   Index…). Caveats detectados: ~528 registros vienen sin país/ciudad (la SEC
   sacó los campos de país de los reportes recientes; se cruza con el mes
   anterior o con IAPD) y algunos "sitios web" apuntan a LinkedIn/Medium en
   vez del dominio propio (lo limpia la última milla).
   Fuente: https://www.sec.gov/data-research/sec-markets-data/information-about-registered-investment-advisers-exempt-reporting-advisers
2. **SEC Form D data sets (EE.UU., oficial, gratis).** Todas las colocaciones
   privadas (rondas) desde 2009, trimestral, en ZIP estructurados: quién levanta,
   monto y personas relacionadas. Sirve para detectar actividad y personas,
   menos para fichas de fondos.
   Fuente: https://www.sec.gov/data-research/sec-markets-data/form-d-data-sets
3. **OpenVC (gratis para navegar, 20.922 inversores al 2026-12-01).** Base con
   filtros por geografía, cheque, etapa, industria, contactos y "reply rate".
   Hay CSV export en el producto; scrapearla a escala choca con sus términos,
   así que queda como referencia/validación cruzada, no como fuente masiva.
   Fuente: https://www.openvc.app/
4. **Signal (NFX), Crunchbase, PitchBook**: datos ricos pero login/paywall y
   anti-bot; existen scrapers de terceros (Apify) con cuotas chicas. No
   conviene como base; a lo sumo enriquecimiento puntual.
5. **Sitios propios de los fondos (long tail).** Cada fondo publica equipo,
   tesis, portfolio y a veces email. Es la fuente más fresca y la que nadie
   mantiene bien: justo el trabajo de la última milla con IA. El seed de la
   SEC ya nos da 2.476 dominios para empezar.
6. **Emails de contacto**: primero la página de contacto del fondo; después
   patrón nombre@dominio + verificación de entregabilidad. Referencias de
   técnicas: https://hunter.io/blog/how-to-find-someones-email-address/ y
   https://prospeo.io/s/how-to-find-email-addresses-for-free
7. **LinkedIn**: los perfiles públicos son scrapeables en EE.UU. según hiQ
   (ver abajo), pero exige login en la práctica y riesgo de cuenta; evitar.
   Los perfiles de LinkedIn que figuran en las páginas de equipo de los fondos
   se guardan como dato, sin scrapear LinkedIn.

Para fuera de EE.UU. (LatAm/España importan para el proyecto hermano y para el
mercado hispano): no hay equivalente único de la SEC; el plan es asociaciones
nacionales (ARCAP, ASEA, etc.), directorios públicos y los propios sitios, con
el mismo pipeline de última milla.

## 4. Modelo de costos para este motor

Objetivo: primera tirada de ~2.500 sitios de fondos + mantenimiento continuo.

| Componente | Primera tirada | Mantenimiento mensual |
| --- | --- | --- |
| Fetch (HTTP en VPS chica o runner gratis; sin proxies al inicio) | ~US$0-5 | ~US$0-5 |
| Extracción LLM (modelo barato, HTML podado, 2-3 páginas por fondo: equipo, tesis, contacto) | ~7.500 páginas × ~US$0,001 = **~US$5-10** | solo páginas cambiadas por hash: **~US$0-2** |
| Escalado a modelo frontera (~10-15% de páginas difíciles) | ~US$5-15 | ~US$0-1 |
| Proxies (ladder: empezar sin; datacenter si aparece rate-limit) | US$0-20 | ~US$0-5 |
| **Total estimado** | **~US$10-50** | **~US$0-13/mes** |

Palancas que sostienen ese número: cache por hash de contenido (lo cambiado se
re-extrae, lo demás no), poda de HTML antes del LLM, modelo barato con escalado
por validación, Batch API (50% off en Gemini) para lo no urgente, y empezar el
proxy ladder en US$0. Tope de gasto por corrida configurable (patrón de "cost
ceiling" de magpie: proyectar antes de ejecutar y abortar si supera el tope).

## 5. Marco legal mínimo (no es asesoría legal)

- EE.UU.: hiQ v. LinkedIn (9º Circuito) dejó que scrapear datos públicos sin
  login no viola la CFAA; el riesgo residual es contractual (aceptar ToS) y de
  copyright sobre contenido creativo (los hechos — nombre, cargo, email — no
  son copyrighteables).
  Fuente: https://blog.apify.com/hiq-v-linkedin/ y
  https://www.whitecase.com/insight-our-thinking/web-scraping-website-terms-and-cfaa-hiqs-preliminary-injunction-affirmed-again
- Respetar robots.txt y rate limits (además de prudente, reduce baneos).
- Datos personales de contacto (GDPR en UE): guardar solo datos de contacto
  de negocios publicados por el propio fondo, con fuente y fecha, y honrar
  bajas. Nada de datos sensibles.
- SEC: pide User-Agent declarado (nombre + email); el módulo ya lo exige.

## 6. Decisiones que ya tomé (reversibles)

- Lenguaje Python, stdlib-first; dependencias solo donde pagan (Playwright,
  crawl4ai o poda propia, un SDK de LLM).
- SQLite como store inicial (archivo único, cero infra); el esquema ya separa
  `source`/`source_id` para sumar fuentes y `first_seen_at`/`last_seen_at` para
  detección de bajas. Migrable a Postgres/Neon si crece.
- Seed 1 = SEC ERA (hecho). Próximos: RIA registrados (mismo módulo, flag),
  Form D para actividad, enriquecimiento por sitio de fondo con LLM.

Fuentes completas citadas a lo largo del documento; los números de costo son de
benchmarks públicos 2026, no medidos por nosotros todavía — el primer pipeline
real va a registrar su propio costo por página para validar el modelo.

## 7. Primer prototipo de extraccion LLM (3/12, medido)

Modelo deepseek-v4.1-flash-fast via Refuseless, 4 sitios / 6 paginas podadas:
5.653 tokens de entrada, 2.598 de salida, ~US$0,0033 en total (~US$0,0005 por
pagina, con precios estimados; los tokens son exactos). 0 reintentos por JSON
invalido. Hallazgos: (a) el costo esta por debajo de la estimacion de US$0,001;
(b) 14 de 18 candidatos fallaron por robots.txt (redes sociales y varios sitios
corporativos), lo que es correcto pero obliga a filtrar dominios sociales y a
priorizar sitios de VC reales; (c) ordenar por activos trae PE/fondos de
fondos grandes, poco representativos; (d) solo Index Ventures devolvio equipo
(4 personas): hace falta navegar a /team y a paginas de detalle, y filtrar por
tipo de firma antes de gastar tokens. Proximo: seleccion de muestra por
vc_funds y sin PE, y evaluacion contra una verdad de terreno chica.

## 8. Comparacion de proveedores (4/12, misma muestra)

6 sitios VC (>=2 fondos VC, sin PE), 12 paginas podadas, mismos prompts.
Refuseless deepseek-v4.1-flash-fast: 20.932 tokens in / 5.019 out, ~US$0,0093
(US$0,00077 por pagina). SubQ Savant 1.4 (razona siempre, temp fija): 20.692 in
/ 10.150 out, ~US$0,0071 (US$0,00060 por pagina) con precios publicados. Mismas
54 personas y mismos 3 emails en ambos; todos aparecen literalmente en las
paginas (precision de grounding 100%, mide alucinacion, no recall). Diferencia
unica: SubQ dejo "stages" vacio en un sitio. SubQ emite el doble de tokens de
salida (razonamiento) pero es mas barato por precio unitario. Empate practico;
la muestra es chica y sin verdad de terreno de recall.

## 9. Batch of 10 sites per call (SubQ, 4 Dec)

Test: same 10 pruned homepages (15k char cap each), single-site calls vs one batch call (`src/vc_engine/batch_extract.py`).

| | single (10 calls) | batch (1 call) |
|---|---|---|
| prompt tokens | 18,684 | 16,529 |
| completion tokens | 10,291 | 10,008 |
| est. cost | US$0.00701 | US$0.00666 |
| team members (grounded) | 32 (32) | 31 (31) |
| emails (grounded) | 5 (5) | 5 (5) |

9 of 10 sites gave an identical team. Saving is about 5%: only the repeated system prompt is saved, and output (reasoning) tokens dominate. Grounding stayed 100%, no cross-site mixing detected. Batching is worth it mainly for fewer calls and less latency, not cost.

## 10. Filtering real VCs (5 Dec)

SEC data says "advises a VC fund", which also catches wealth managers, PE shops and family offices with one side fund. `classify.py` scores firms with free signals (VC share of private funds, name words, PE-vs-VC, own website) and a second stage from homepage keywords (`site_signal`). `eval_classify.py` scores it against a small hand-labelled set (24 firms, labelled from each firm's own homepage title/description; the CSV stays local, it is gitignored).

| threshold | SEC signals only | + homepage keywords |
|---|---|---|
| 2.5 | precision 1.00, recall 0.50 | precision 1.00, recall 0.67 |
| 2.0 | 0.88 / 0.58 | 0.80 / 0.67 |
| 1.5/1.2 | 0.77 / 0.83 | 0.77 / 0.83 |

Reading: structure alone misses real VCs that also run PE-like vehicles (Morgenthaler, Constructor Capital, TF Capital) and lets through wealth managers with a 50% VC share. Keywords help a little. n=24 is too small to tune on, so thresholds stay untuned. Decision: let the extraction call itself return `investor_type` and `invests_in_startups` (the page text already is in the prompt, so it costs a few output tokens), and use this score only to order the crawl queue. Next: add those fields, discover /team pages, grow the labelled set to ~100.

## 11. Classification inside the extraction call (6 Dec)

The extraction schema now has `investor_type` (venture_capital / private_equity / wealth_management / family_office / angel_or_syndicate / corporate_vc / other / unknown) and `invests_in_startups` (true/false/null). `eval_extract_class.py` scores it on the same hand-labelled firms (SubQ, one homepage per firm, 15k chars cap).

Of 24 labelled firms, 18 were scored: 1 skipped by robots.txt (correctly), 5 pages too short (JavaScript-rendered or thin; they need the headless-browser rung). Decision rule `investor_type == venture_capital`:

| | result |
|---|---|
| true positives | 9 |
| false positives | 0 |
| false negatives | 1 (Morgenthaler: page says VC and PE, model answered "unknown") |
| true negatives | 8 (PE, wealth managers, other) |

Precision 1.00, recall 0.90 on 18 firms, against 1.00 / 0.67 for the keyword score on the same firms. `invests_in_startups` alone is worse (2 false positives, many nulls): do not use it as the filter, keep it as a hint. Cost: 18 calls, about US$0.019 (SubQ, includes reasoning tokens), ~US$0.001 per firm. The SEC-structure score is kept only to order the crawl queue. Caveat: n=18, labels by one person from the same homepages the model reads.

## 12. Team-page discovery and the browser rung (6 Dec, afternoon)

Two findings from testing on the 11 labelled VC homepages:

1. **The pruner was hiding the menu links.** `prune.py` drops nav/header/footer to save tokens, so `/people` or `/team` links never reached `find_subpage_links`. `discover.py` now harvests links from the raw HTML before pruning and ranks them (strong path/anchor words team/people/leadership, weak about/contact, same host only, blog/news/portfolio excluded). `fetch()` returns them in `extra["links"]`; `extract.run_prototype` uses them.
2. **"Thin page" is not always "needs JavaScript".** Five sites gave under 60 characters after pruning. Rendering them in headless Chrome (new `fetch_rendered`/`fetch_ladder`, escalates only when plain text is under 400 characters, still robots-aware) returned the same HTML size: the homepages really are mostly a menu and an image, and the team is on a sub-page (e.g. finestructure.vc/people, now discovered). So the browser rung stays as a fallback but is not what fixes them.

Result on 10 fetchable labelled VC sites: a team page was found for 5 (NTV, Constructor Capital, TF Capital, Link Ventures via /about, Fine Structure via /people), none for 5. Single-page sites (Character, Zone 2) carry the team on the homepage, with personal LinkedIn links; that is handled by extracting from the homepage. Not solved: Dreamers (only /contact found), Human Element, Morgenthaler and Blue Moon (almost no links in the HTML we get). Hand-labelled "correct team URL" is not built yet, so this is discovery coverage, not accuracy. Tests: `tests/test_discover.py` (synthetic HTML).

## 13. Maintenance loop: change detection and health (7 Dec)

`maintain.py` implements the tiers, change detection and health checks from `architecture.md`, with no LLM and no cost. Tables `pages` (hash, fetch method, due date, fail count, status) and `change_events`. Tiers A/B/C re-check every 30/90/180 days. Unchanged hash means no extraction. Changed pages get `needs_extraction=1`.

Things the first real runs taught (12 likely-VC sites, then a second pass 90 days later by simulated clock):
- **Robots refusals** (3 of 12 sites) are recorded as `blocked`, not as failures, and never retried.
- **A 429 is not a reason to open a browser.** The first version escalated plain-fetch failures to headless Chrome, which on one site "worked" around a rate limit. That is routing around a request to slow down, so the ladder now escalates only when the plain fetch succeeded but came back thin. Failures retry the next day, and 3 in a row flag `review`. Never auto-delete.
- **Hashes from different fetch methods are not comparable.** The same page fetched plain vs rendered produced a "change". Pages now store the method; a switch writes `rebaselined`, not `changed`.
- **An "ok" fetch with under 50 characters** counts as a failure (parked or blocked page), not as content.
- Run breaker: 5 consecutive failures stop the run, not the engine.

Second pass result: 7 unchanged (no extraction would run), 0 false changes, 2 failures (one 429, one dead DNS), 3 blocked. Tests: `tests/test_maintain.py` (9 tests total pass, synthetic data only).

## 14. Extraction classification on the 101 labelled firms (7 Dec)

Rule: a firm is a VC when the extraction returns `investor_type == venture_capital`. 94 of the 101 firms had a usable page; 7 were skipped (fetch failed or blocked). Result on those 94: tp 56, fp 1, fn 10, tn 27. Precision 0.98, recall 0.85. The SEC-structure score alone (section 11 thresholds) gave 0.95 / 0.75 at 2.5 and 0.83 / 0.91 at 1.5, so the page-level rule is better on precision and the SEC score stays only as a crawl-order hint. Most false negatives are firms where the model answers "unknown" or "other" for mixed VC/PE shops. Caveat: labels come from one person (me) reading the same homepages. Cost of this eval: about US$0.07.

## 15. First big run (7 Dec)

Scope: 2,043 candidate firms from SEC ADV (buckets likely_vc and review, with a website). 8 workers, SubQ Savant, ceiling US$5.

| status | firms |
|---|---|
| done | 1,549 |
| fetch_failed | 418 |
| blocked (robots.txt) | 74 |
| not finished (hung fetch, killed) | 2 |

- Spend: about US$1.93 total, roughly US$0.0012 per extracted firm. Well under the ceiling.
- investor_type among done: venture_capital 1,113, other 64, private_equity 53, wealth_management 17, family_office 7, angel_or_syndicate 5, corporate_vc 4, unset 286 (rows extracted before the field was added to the schema; re-extract on the next maintenance pass).
- 1,007 firms have at least one team member (11,746 people in total); 332 have a public email.
- Bugs found and fixed during the run: robots.txt wrongly blocked about a third of sites (stdlib reader treats an unparsed file as disallow-all and failed on 308 and uppercase schemes); 308 redirects were not followed; SubQ returned 429 above about 8 parallel workers (now 8 workers plus retry with backoff); about 16% of homepages were thin and now fall back to team/about pages; Chrome memory thrash fixed with a 2-instance semaphore.
- Operational: a fetch can hang forever on a few sites. Next change: a hard per-firm timeout in crawl_run.
- Data lives only in the local data/ directory (gitignored; the repo is public). Exports: data/vc_firms_export.csv, data/vc_team_export.csv.

## 16. Per-firm hard timeout (7 Dec, afternoon)

The big run ended with 2 firms whose fetch never returned, so the process never finished. `crawl_run` now runs each firm in a daemon thread with `--firm-timeout` (default 240 s). A firm that exceeds it is recorded as `fetch_failed` ("timeout after Ns") and the worker moves on. The hung thread cannot be killed, but it no longer holds the run. 15 tests pass (3 new, synthetic).

## 17. Email discovery pilot: SMTP probing is not possible from the sandbox (7 Dec)

`vc_engine/emailcheck.py` generates candidate addresses per person (first, first.last, flast, ...), finds a domain's pattern and checks mailboxes with an SMTP `RCPT TO` (no mail is ever sent, no DATA). It works as designed in tests (synthetic names), but the sandbox cannot use it: outbound port 25 accepts the TCP connection and then never returns an SMTP banner (tested against Google MX hosts and Mimecast; all `unreachable`). Most cloud providers block outbound 25 by default (AWS, Hetzner, DigitalOcean). Options: a paid verification API (about US$12-129 per 10,000 checks) or a host that allows port 25. Published emails in our crawl only reveal a domain pattern for 33 firms, so patterns must be discovered by probing.

## 18. Contact channels export (7 Dec, evening)

`vc_engine/channels.py` exports one row per team person: their LinkedIn URL when the crawl found one, otherwise a LinkedIn people-search deep link built from name + firm (never fetched, just a link), plus the firm's contact/apply page and website. Output: `data/vc_contact_channels.csv` (gitignored, private data repo only). First export: 11,746 people at 1,007 firms; 1,256 with a direct LinkedIn URL, 10,490 with a search link, 337 firms with a contact URL. Of the 93 published personal emails, the domain pattern is first@ in 56 cases, first-initial+last in 9, first.last in 6, other in 22 — too few firms to infer patterns reliably, which is why per-person channels matter.

## 19. investor_type backfill during the SubQ free window (8 Dec)

SubQ Snap/Savant showed price "Free" in the live docs (promo reported until 13 Dec, cutoff unverified; account has no billing API, balance lives in the console only). `vc_engine/reextract.py` re-extracted the 286 firms whose extraction predated the investor_type field plus the 2 firms hung in the big run. Safety rules: never replace a good row with a failure (today's fetch error keeps the old row), and an honestly undetectable type is stored as "unknown" so the field distinguishes "checked, page does not say" from "old schema". Result: 287 re-extracted, both hung firms done, zero candidates without a row. Final distribution among 1,551 done firms: venture_capital 1,144, unknown 241, other 75, private_equity 57, wealth_management 17, family_office 7, angel_or_syndicate 5, corporate_vc 4, and 1 null (neoteny.com answers HTTP 429; its old row is intact for a later pass). Billed: US$0 (free window); estimated list-price value about US$0.17. 20 tests pass (3 new for channels).

## 20. Pitch pages and X handles, full pass (8 Dec, afternoon)

`vc_engine/pitchlinks.py` harvested pitch/apply/contact links and X (Twitter) handles from every done firm's homepage links — no LLM, no spend, robots-respecting. Pattern restricted to strong signals (submit/pitch/apply/application/deck/get-funded/contact) after the sample showed "founders" caught event pages. Full pass: 1,538 of 1,551 done firms scanned (13 fetch failures, retriable next pass). 641 firms have a pitch/contact link (742 URLs), 509 firms have an X handle (578 distinct). Rows live in the `channels` table; export `data/vc_pitch_links.csv` (gitignored; private data repo). 24 tests pass.

## 21. Mining pitch pages for published emails (9 Dec)

`vc_engine/pitchmine.py` mined the 742 pitch/apply/contact URLs from section 20 for published emails: regex over pruned text plus mailto: links, junk filtered (noreply, example, sentry, image filenames), no LLM, no spend. Result: 725 pages mined (17 fetch failures), 274 firms have at least one pitch email, 365 distinct addresses, of which 294 were not already captured by the LLM extraction on homepages/team pages. Table `pitch_emails` (firm_id, url, emails); export `data/vc_pitch_emails.csv` (private data repo). Retries: the 13 pitchlinks fetch failures failed again (persistent, dead/blocking sites); firm 1099 (neoteny.com) still answers HTTP 429 to our UA — left for a browser-based pass. vc_engine.db is now backed up in the private data repo. 27 tests pass.

## 22. Master per-firm export (9 Dec, afternoon)

`vc_engine/master_export.py` joins everything we hold about a firm into one row: identity and location (SEC ADV), investor_type and invests_in_startups, description/stages/sectors/geographies, team counts (with LinkedIn, with email), emails merged from the LLM crawl and the pitch-page mining (provenance kept in separate columns), contact/pitch URLs and X handles. Output: `data/vc_master_export.csv` (gitignored; private data repo only). First export: 1,551 firms, 534 with at least one email. Spot-checked against source tables. 28 tests pass.

## 23. Scheduling the queue and a health report (10 Dec)

Two operational gaps closed before the base could honestly be called "maintained":

- `vc_engine/retier.py` assigns a staleness tier from firm value (team, emails, contact/pitch links, investor_type) and re-schedules every page from its own last fetch. Until now `crawl_run` stamped `next_due_at = now` on every page, so the whole base was queued at once and the first maintenance run would have re-crawled 2,301 pages. After retiering: 0 due now, tiers A 1,349 / B 610 / C 342, with tier A (30 days) holding the firms that actually change.
- `vc_engine/health.py` writes a JSON snapshot plus a Markdown report: coverage, people, investor types, page queue and tiers, change events, failure classes and integrity checks (orphan rows, duplicate websites, invalid emails, blank names). This is the daily "is it healthy" artifact.

Change detection was proved end to end on a throwaway copy of the database with the clock moved 31 days: 18 pages checked, 15 unchanged, 1 changed (`interplay.vc/about`), 2 failed (delphi.io serves a 31-character page), events recorded and the changed page queued for extraction. 39 tests pass.

## 24. Fund families: one website, several SEC entities (10 Dec)

SEC ADV registers one row per legal entity, so a fund family appears several times: Pitango has 6 entities, Headline 6, IVP 5, 500 Startups 5. `vc_engine/dedupe.py` groups firms by normalized website (scheme, www., case, query and trailing slash ignored) and maps each to a canonical firm — the one with the most extracted people, then emails, then the oldest id. Nothing is deleted. Result: 3,315 entities → 3,161 families; among the 1,551 extracted firms, 1,551 rows → 1,446 families (75 families have more than one extracted entity). Name similarity is emitted as a 51-pair review list (`data/vc_name_candidates.csv`) and never applied automatically. The master export gained `family_id`, `family_size` and `is_canonical`.

## 25. Why 302 firms "fetch" but yield nothing, and a long-tail sweep (10 Dec)

The health report showed 302 of the 418 fetch failures were `empty page`, not dead sites. Investigated:

- Plain HTTP and headless Chrome return the same thing: `dfj.com` prunes to "Venture Capital" (15 chars). The DOM is a wall of logo images linking out, not a JavaScript shell, so the render fallback is not the missing piece.
- Measured 20 such firms: 16 have outbound links to other hosts, but almost all point at portfolio companies (orthogonal.vc -> earnest.com, deepgram.com; highcape.com -> elutia.com) or junk (carta, typeform, lu.ma). Only a few are the firm's real site (dfj.com -> dfjgrowth.com, draper.vc, threshold.vc; brightventures.io -> thebrightgroup.io). Following outbound links automatically would mostly import portfolio companies as if they were the fund, so it was rejected as unsafe. These firms' public content is simply not text on their homepage.
- Decision: leave them as `fetch_failed`, do not build a heuristic that guesses. A future browser-screenshot + vision pass is the honest way to recover them, and it is not worth the cost today.

Separately, the classifier analysis showed 122 firms with a real website that had never been crawled because they scored `unlikely`. `crawl_run --buckets` was added and the sweep run: 116 firms processed (6 still pending, 3 answered HTTP 429). Result: 76 new `done` rows, 38 with a team, 17 with a published email, and 13 that are genuine startup investors the classifier had demoted (venture_capital 8, family_office 3, angel_or_syndicate 2) — the rest confirmed as PE, wealth management or other, which is also useful: the label now comes from the page, not from a name heuristic. Estimated spend US$0.074 at list price; billed US$0 during the SubQ free window.

Also fixed: `merge()` dropped "unknown" when no page stated an investor type, leaving nulls that looked like the old schema. It now records "unknown", and 26 existing rows were backfilled. Base after the session: 1,627 firms extracted (49.1%), 12,558 people, 551 firms with a published email, 2,414 pages scheduled across tiers A 1,380 / B 656 / C 378.

## 26. Can a search engine recover the missing domains? (10 Dec, measured)

The 723 firms with no crawlable website are the biggest coverage gap. Measured whether a plain web search recovers their site, on a reproducible sample of 50 (seed 7, `random.sample` over the 723), with strict acceptance:

1. one query per firm: `"<legal name>" venture capital fund site`, top 8 results;
2. drop aggregators and social platforms (LinkedIn, Crunchbase, PitchBook, Bloomberg, SEC, RocketReach, ...);
3. keep candidates whose domain contains a distinctive token of the firm name;
4. fetch the page and accept only if it names the firm AND talks about investing (invest/portfolio/fund/venture/capital/equity/partners).

Result: **27 of 50 accepted (54%)**, at **124 calls** (50 searches + 74 fetches, about 2.5 calls and 1.1 s per firm). After checking every accepted domain against the base, **22 are genuinely new**; 5 belong to fund families already crawled (Headline, Pearl Energy, DCVC, Gilde, Basis Set), which the family map can attach instead of re-crawling. Precision is good but not perfect: 1 clear false positive (CASTELLAN in Louisville resolved to a "biblical stewardship" wealth adviser of the same name) and 2 unverified name matches (Valley Capital Management -> valleycapital.vc, True Equity Management -> trueequityinvestments.com). Homonyms are the failure mode, exactly as expected for common fund names.

Projected over the 723: about 320 new firm sites, roughly 15 minutes of calls. Whether to run it is a product decision, not a technical one.

### Full run over the 723 (10 Dec, later)

Same method, no relaxation. Result: **388 of 723 resolved (53.7%)** in **1,792 calls** (about 2.5 calls per firm, 18 minutes). Of the 388, **366 are domains not previously in the base**; the other 22 point at sites we already crawl, so those firms are attached to the existing family instead of re-crawled. Every recovered URL is written to `firms.website` with a `website_overrides` row (old value kept, `source='search'`) so the change is reversible per firm.

Homonyms: reviewed all 12 domains claimed by more than one firm (all sister entities: Gaingels/Gaingels 10X, Newfund x2, Creandum V/Fund Manager, Toba Fund I/II, ...), the 18 cases where the page does not contain the firm's longest distinctive token (16 are abbreviations: Epsilon Health -> epsilonhi.com, Jibe -> jibevc.com, Fannin -> fannininnovation.com), and a random sample of 20. **3 suspected homonyms out of 388 (~0.8%)**: Aspect Acquisition -> aspectinvestors.com, Spire Atlas Studio -> spireventures.io, and Northpoint Investment Management -> northpointvc.com. Well under the 15% stop threshold. Crawl and extraction of the 366 new sites is the next step.

## 27. Crawling the 366 recovered domains (10 Dec, SubQ)

Ran the 366 search-recovered sites through `crawl_run --provider subq`. Result: 365 of 366
processed, 217 extracted (`done`), 207 with real data (95 % of the ones that extracted):

| what we got | firms |
|---|---|
| team with at least one named person | 150 |
| at least one email | 55 |
| thesis (description, sectors or stages) | 204 |
| any of the three | 207 (57 % of the 366) |
| substantive: team >= 2 or email | 158 |
| people added to the base | 1,751 |

Base after the batch: 1,844 firms extracted, 606 with at least one email.
Cost: US$0.240 at list price (~US$0.0011 per extraction), billed 0 inside the free window.

The other 149 are not "empty pages": 76 were **HTTP 429 from the sites themselves**, 58 were
dead/empty/SSL/DNS, 17 are `robots.txt` refusals (a decision, not a backlog), 1 hung.
The 429 list with its reason is in the private repo (`2026-12-10/vc_retry_429.csv`).

**Root cause of the 429s, and the fix.** We caused them: at 16 workers the per-host delay in
`fetch.py` was a check-then-set on a shared dict, so two workers could read the same stale
timestamp and fire at the same host together. The gate is now atomic (`_host_slot`, one lock
around the check-and-reserve), the delay is configurable (`set_host_delay`, `crawl_run
--delay-per-domain`), and `tests/test_fetch_delay.py` covers both the spacing and the
no-wait-across-hosts case. The retry pass runs at 8 workers with `--delay-per-domain 4`.

### Retry of the 429 batch (10 Dec, 16:40)

The 76 firms that hit 429 in the morning pass were re-run at 8 workers with
`--delay-per-domain 4`, after making the per-host gate atomic. Result:

| | firms |
|---|---|
| re-run | 77 (76 from the 429 list + the one that had hung) |
| extracted (`done`) | 75 |
| with a team | 54 |
| with an email | 8 |
| with any real data | 71 |
| people added | 731 |
| still 429 | 1 |

So 75 of 76 self-inflicted 429s were pure rate limiting: the sites were fine, we were
too fast. Base after the retry: 1,919 firms extracted (57.9 % of 3,315), 15,040 people,
614 with at least one email, 1,170 with a team of two or more.
Per-firm outcome of the batch: `2026-12-10/vc_retry_429_outcome.csv` in the private repo.

## 28. Change detection verified against live sites (10 Dec)

The "keep it healthy" half of the engine had unit tests but had never run against real
pages. Ran `maintain --limit 15` over the earliest-due pages (tier A pages come due
2027-01-06, so the run was forced with `--now`):

- 15 checked: 1 changed (`interplay.vc/about`), 12 unchanged, 2 failed (delphiventures.io
  serves an empty page now, so its pages are marked failing rather than silently dropped).
- `change_events` records the change with the old and new hash; the failing pages keep
  `fail_count` and get rescheduled, not deleted.
- The future clock was used only to make pages due; `last_fetched_at` and the event
  timestamps were reset to the real run time afterwards so the tier reschedule stays honest
  (`retier` then reported 0 tier changes).

So the loop that detects a fund's team page changing works end to end. Nothing is due again
before 2027-01-06, which is the intended cadence for a base crawled today.

## 29. Pruning bench and the block-level rule (11 Dec)

`tests/bench_prune.py` scores the pruning step alone, offline, against synthetic HTML fixtures
with labels: content that must survive ("contenido recuperado") and boilerplate that must not
leak ("ruido"). It says nothing about whether the LLM then extracts correctly; that is a
different bench, still missing. Two fixtures live in `tests/fixtures/prune/heldout/` and are
never scored while iterating, only to judge a proposed change.

Rule before (10 Dec): drop any block whose class matches nav/menu/header/sidebar..., and if the
filtered text came out under 300 characters, use the unfiltered text instead.

Rule now:
- a class-matched block is buffered, not dropped, and kept when it is >= 10 % of the page text
  or when it carries a content signal (a team/about/contact heading, an email, or a
  `Name Surname, Role` line);
- the whole-page rescue by character count is gone. It was the reason short pages leaked their
  entire nav and footer, and the block logic now covers what it was rescuing.

| set | rule | contenido | ruido |
|---|---|---|---|
| bench (10 fixtures) | vieja | 13/14 | 7/12 |
| bench (10 fixtures) | nueva | 14/14 | 0/12 |
| heldout (2, unseen) | vieja | 3/3 | 1/2 |
| heldout (2, unseen) | nueva | 3/3 | 0/2 |

The case that motivated it: a team block inside `<aside class="sidebar-team">` on an otherwise
long page used to be dropped (no rescue, the page was not "almost empty"). Now the block is
kept because it carries a team heading and a `Name, Role` line, while the nav strip of the same
page stays out.

## 30. Extraction bench and the deterministic floor (11 Dec)

`tests/bench_extract.py` scores extraction on 8 labelled HTML fixtures: which people (name and
role) and which emails should come out of each page, plus pages that carry portfolio company
names and news mentions that must NOT become team members. Precision and recall are reported
separately. Everything runs offline: no network, no credential, no charge.

The floor is `src/vc_engine/heuristic_extract.py`, a pattern extractor with no model at all:

| field | precision | recall |
|---|---|---|
| people (name) | 86 % (12 tp, 2 fp) | 100 % |
| role matches the label | 11 of 11 | - |
| emails | 100 % (7 tp, 0 fp) | 100 % |

The two false positives are the interesting part, and they are why the bench exists: on a page
whose news section says "Maria Lopez, CEO of Acme Robotics" and "David Chen, Founder of
Bluepeak Health", the pattern extractor cannot tell a portfolio founder quoted in the news from
the fund's own team. Both get in. No regex fixes that without context, which is the argument for
the model step, and now there is a number to beat instead of an opinion.

What this bench does NOT measure: the LLM path itself. It cannot run while extraction runs are
paused (credential and spend), so the model side of the comparison is the next thing to score
when a run is authorised, with the same fixtures and the same scoring.

### What the floor does and does not generalise to (11 Dec, same day)

The deterministic extractor scores 100 % precision and 100 % recall on the bench set. That
number is not trustworthy on its own: the first reserved set (`heldout/`) found two real gaps,
a Spanish role ("Director de Inversiones") being mistaken for another company, and the
role-first shape ("Partner: Ana Gil"). Both were fixed, but that set is burned as a fair test.

A second, untouched set (`heldout2/`) then gave: names precision 100 %, recall 75 % (misses
"J. R. Whitfield", initials with periods), roles 3/3, emails 100 %. That is the honest number
for the pattern extractor today, and the next gap to close.

## 31. Extraction baseline on a frozen synthetic set (11 Dec)

The extraction bench is now split so the numbers mean something:
`tests/fixtures/extract/dev/` holds the cases used while iterating (`dev/iter1..iter4` were
burned that way), and `tests/fixtures/extract/eval/` is a frozen set of 10 fixtures with
format variety and traps: table grid, prose without roles, board-of-advisors section,
obfuscated email, bullets, duplicate mentions, a page with no team at all, portfolio and news
mentions, Spanish titles, and roles outside the vocabulary. `eval2/` exists and is untouched.

Baseline of the no-AI extractor, scored once on the frozen set:

| field | precision | recall |
|---|---|---|
| people (name) | 100 % (9 tp, 0 fp) | 60 % (6 fn) |
| role matches the label | 9 of 9 | - |
| emails | 100 % (3 tp, 0 fp) | 75 % (1 fn) |

No trap produced a false positive; every loss is a miss. The misses, by pattern limitation:

1. **Roles outside the vocabulary** (3 of 6 misses): "Entrepreneur in Residence", "Head of
   Platform", "Talent Lead". A word list will always lag the titles funds invent.
2. **Name and role in separate table cells** (1 miss): the pair never appears on one line.
3. **Names only in prose** (2 misses): "led by Marta Quiroga and supported by Ben Ashford".
   Recovering these means deciding which nouns are people, which is also where false
   positives would come from.
4. **Obfuscated email** (1 email miss): "nora [at] pinewood [dot] vc".

Items 1 to 3 are the concrete case for a model step, and item 3 is the one where the model
also has to be held to a precision bar, because it is the shape that invites invented names.
Item 4 is a small deterministic fix and does not need a model.

### First change measured against the frozen set (11 Dec)

Obfuscated emails ("nora [at] pinewood [dot] vc") are a deterministic fix, not a model job.
After adding the rule, the frozen eval set went from emails precision 100 % / recall 75 % to
**precision 100 % / recall 100 %** (4 tp, 0 fp), and the dev set stayed at 100 %/100 %. The
name recall on that same set did not move (60 %), as expected: the three remaining causes are
the ones that need context, not another regex.

## 32. Table structure, and the evidence rule (11 Dec)

**Table structure kept.** The pruner used to flatten a `<table>` into one line per cell, so a
person and their title were only paired by luck of adjacency. A row now comes out as one line
("Ines Duarte | Partner | Climate"), the extractor reads the cells, and the pairing is
structural. A header row ("Name | Title | Focus") is not a person and is not taken as one: the
dev fixture `e9_row_three_cells.html` checks both, and no false positive appears.

**Evidence rule, for prose and for titles the vocabulary does not know.** Every extracted person
carries `evidence`: the exact source line they were read from. Consumers drop any person whose
evidence string is not found verbatim in the page text, and `heuristic_extract.extract` applies
that filter to its own output so the contract is enforced in one place. For the model path the
rule is the same: the model must return the source line per person, and anything it cannot
quote is discarded. The practical effect on prose is deliberate: a name mentioned in running
text with no title and no profile link is *not* extracted today (2 misses on the frozen set),
because the alternative is inventing people. Prose extraction is exactly the case where a model
has to earn its place, and the evidence rule is how it will be held to it.

Frozen-set progression of the no-AI extractor, all measured on the same 10 fixtures:

| change | names (P/R) | emails (P/R) | evidence |
|---|---|---|---|
| baseline | 100 % / 60 % | 100 % / 75 % | n/a |
| obfuscated emails | 100 % / 60 % | 100 % / 100 % | n/a |
| word-boundary roles + external-title fix + vocabulary | 100 % / 87 % | 100 % / 100 % | n/a |
| table rows + evidence field | 100 % / 87 % | 100 % / 100 % | 13/13 |

`eval2/` (5 fixtures) stays untouched for the final comparison against the model.

## 33. The evidence contract, applied to the model path (11 Dec)

The quote has to do four things, not one (`extract.keep_evidenced`):

1. appear verbatim in the page text (an invented quote is dropped);
2. contain the person's name;
3. contain the role being claimed, when one is claimed;
4. not sit under a news, press, portfolio, advisor or board heading.

Each rejection reason is counted separately (`dropped_unverifiable`, `dropped_quote_mismatch`,
`dropped_wrong_section`), so a model that starts inventing quotes shows up as a number rather
than as quietly cleaner data. A person returned with no quote at all is kept and flagged
`evidence_missing`, because dropping them all would zero out team extraction the first time a
model ignores the instruction.

The production prompt now asks for `evidence` on every team member, and `crawl_run` applies the
filter with the fetched page texts. The rule also caught its own over-strictness during
development: when a name and its role sit on two lines, the quote has to cover both, otherwise a
legitimate person is rejected for a role that is in fact on the page.

Denominator for the frozen set, so the recall number cannot be misread: **15 people expected**
across the 10 fixtures, **13 recovered (87 %)**, 0 false positives. The 2 misses are both in
`v2_prose_only.html`, names in running text with no title and no profile link, which is the case
reserved for the model.

### Ready to compare, not yet run (11 Dec)

`tests/bench_extract.py --model --api-key-file KEY --folder eval2` scores the model path on the
same fixtures with the same scoring and the same evidence filter. It refuses to run without an
explicit key file, so nothing can spend by accident. Cost per run is printed from the same
per-page estimate the crawler uses (US$0,0011 a page at list price).

Adopting the evidence contract on the data we already hold means re-extracting, because the old
rows carry no quote: 2.181 pages (~US$2,40 at list price) or only the 1.458 pages that produced
a team (~US$1,60). Free while the provider's published prices stay at zero, but it is a real
decision, not a cleanup.

## 34. Verified vs auditable in the export (11 Dec)

The master export now separates three things per firm:

- `n_team`: everyone the row holds, kept for audit;
- `n_team_verified`: people whose quote was checked against the page text;
- `n_team_unverified`: everyone else, which today is everybody;
- `evidence_scheme`: `quote` for rows produced under the contract, `legacy` for rows extracted
  before it existed.

State of the current base, measured: 2.181 rows, **all `legacy`**, 16.981 people auditable and
**0 verified**, 1.372 firms with two or more people that are not yet confirmed. That is the
honest number: the base is auditable, not verified, and the export says so per row instead of
blending the two. `tests/test_export_evidence.py` covers the split, including the case where a
model returns a person with no quote.

### Two different kinds of "not verified" (for the next status)

These must never be reported as one number:

1. **No quote saved** (`evidence_scheme = legacy`). The row predates the evidence contract, so
   there is nothing to check the contact against. We do not know whether the person is right;
   we know nobody looked. Today: all 2.181 rows.
2. **A quote that does not back the claim** (`dropped_quote_mismatch` in `keep_evidenced`, or a
   person kept only because no quote was returned, `evidence_missing`). Here something was
   checked and failed, which is a different and much more serious signal. Today: zero, because
   no row has been produced under the contract yet.

A wrong contact is a third category again: the quote supports the name and role, but the person
is not the fund's team (a portfolio founder in a news item is the classic case, and the section
check is what catches it). Keeping the three apart is the point of counting them separately.

## 35. Three shapes that broke the pairing, and the cost side (11 Dec, tarde)

Three realistic fixtures were added to the dev set, and two of them failed:

1. **Two-column layout** (names stacked in one column, roles in the other). HTML order puts all
   names first and then all roles, so adjacency attached the *first* role to the *last* name:
   "Peter Nagy, Managing Partner" when that title belonged to Anna Kovacs, and Anna was dropped
   entirely. A wrong pairing is worse than a miss: it looks fine in a CSV. Fixed by detecting a
   run of k names followed by a run of k roles and pairing them in order, with the role quoted
   from its own line (`role_evidence`), which the evidence contract now accepts.
2. **Abbreviations** ("Dana Levi, MD", "Ori Ben-Ami, GP", "Yael Shore, EIR"): 0 of 3 before,
   3 of 3 after adding them to the vocabulary.
3. **A 40-person roster**: 40 of 40, no duplicates, no drift. This one never was a problem.

Dev set now: 59 people, 100 % precision, 100 % recall, 58 of 58 roles, 59 of 59 with verified
evidence. Frozen eval unchanged at 13 of 15 names (87 %), 0 false positives.

**Cost proxy, same fixtures:** the pruner now hands the model 5.544 characters instead of 5.776
(68 % of the raw HTML instead of 71 %) while keeping one more labelled item and leaking no
boilerplate. On the held-out fixtures: 2.580 instead of 2.962 characters. Better and cheaper,
which is the only direction that matters when the model is paid by the token.

## 36. Column pairing is not proof (11 Dec, corrección)

Order-based pairing was tested against four adversarial cases and it does not hold up:

| case | result |
|---|---|
| two equal columns, roles shuffled | pairs Ana Ruiz with "Associate" and Beto Salas with "Managing Partner"; the correct pairing is indistinguishable from it |
| 3 names, 2 roles | used to pair the tail by luck (Elena Paz with "Partner"); now abstains and blocks the adjacent roles |
| a heading between the columns | abstains |
| two unrelated adjacent lists (portfolio founders, then roles being hired) | abstains |

The lesson is the one worth writing down: two quotes prove that both texts exist, not that the
role belongs to that person. So the rule changed:

- a column pair is kept but marked `pairing_unverified`, and it is never counted as verified
  team, in the bench or in the export;
- when the name run and the role run do not match in length, the whole run is blocked, so the
  adjacency fallback cannot pair a name with a role from the other column.

Dev set after the change: 57 of 59 verified people found (97 % recall), 100 % precision, 4 people
flagged as column-paired and unverified. Frozen eval unchanged: 13 of 15 (87 %), 0 false
positives. Evidence: 61 of 61.

**Correction on cost.** The character counts in section 35 are a size proxy, not a measured
token saving: they show how much text reaches the model, and nothing about tokens, caching or
billing. Calling it "cheaper" was wrong until the provider run measures it.

## 37. Same-block pairing: the fix the objection actually asked for (11 Dec)

Two quotes prove both texts exist, not that they belong together. So the pruner now keeps
**visual block boundaries** (a container closing emits a block separator), and the extractor
pairs a name with a role only when both sit in the same block.

| case | before | now |
|---|---|---|
| name in `<h3>`, role in the next `<p>`, same `<div>` | paired (verified) | paired (verified) |
| two equal columns, roles in the other column | paired by order, wrong | **abstains** |
| two equal columns, roles shuffled | paired by order, wrong | **abstains** |
| 3 names, 2 roles | paired the tail by luck | abstains |
| heading between the columns | abstains | abstains |
| two unrelated adjacent lists | paired | abstains |

Dev set: 100 % precision, 97 % recall (57 of 59), 0 unverified pairings, 57 of 57 with verified
evidence. Frozen eval unchanged at 13 of 15 (87 %), 0 false positives. The two misses are the
two-column page, where the extractor now says nothing instead of guessing.

**Tried and reverted:** emitting name-only people for column layouts. The firm's own name in the
`<h1>` is name-shaped, so precision fell to 81 % on dev and 72 % on the frozen set. Making that
safe needs a team-section signal for name-only blocks, which is the next piece of work, not
something to ship because it raises recall.

The pruned text format changed (block separators), so page content hashes will change on the next
pass; no data was regenerated or uploaded for this.

## 38. Hash version, and generic blocks (11 Dec, cierre)

**A representation change must not look like a site change.** `PRUNE_VERSION` now tags the pruned
text format, the `pages` table carries `hash_version`, and `maintain` re-baselines a page whose
stored hash belongs to another version instead of emitting a "changed" event. Five tests cover it
(`tests/test_hash_version.py`): same HTML twice gives the same hash; a real content change gives a
different one; a version bump re-baselines with no change event; same version plus new content is
a real change; an identical page under the same version is unchanged. No data was migrated.

**A generic block is not a person card.** When a name and a role are adjacent inside a block
larger than 6 lines (a page section, not a card), the pair is kept but marked
`pairing_unverified`, because sharing a container says nothing about ownership. The new fixture
`e18_big_generic_block.html` (6 people inside one `div.content`) produces 6 people, all flagged.

Dev set: 100 % precision, 88 % recall counted strictly (59 of 67; the 8 misses are 2 on the
two-column page, which abstains, and 6 inside the big generic block, which are kept but flagged),
65 of 65 with evidence, 6 people flagged as unverified pairing. Frozen eval: 13 of 15 (87 %), 0 false positives; its two misses are
`v2_prose_only.html`, Marta Quiroga and Ben Ashford, both names in running text. The two-column
page is in the dev set, not in eval, and the earlier note that mixed them up was wrong.

## 39. Section context, and people with no title (12 Dec)

The extractor now tracks which heading a block sits under (`src/vc_engine/sections.py`, shared
with the evidence filter). That answers the question the column tests left open: a name with no
title is a person only when it sits under a team-like heading, and never when the heading says
portfolio, news, board, advisors, jobs or careers.

- **Name-only people.** Under a team heading, a name whose title the page never states is now
  reported as a person with `role: null` and `role_missing: true`. No role is invented for them.
  The firm's own name is excluded (`ventures`, `capital`, `partners`, `fund`, `management`...),
  which was the reason the earlier attempt leaked the `<h1>` into the team.
- **Column layouts.** Two names with no roles at all now yield two people with no titles instead
  of nothing. Three names with two roles still abstains on roles, but the three names are
  reported.
- **Section headings.** A heading can be its own block or the first line of the block it
  introduces; both are handled.

Dev set: names precision 100 %, recall 92 % (68 of 74), 58 roles correct with 2 mismatches
(the two-column page, where the title is genuinely unknown), 74 of 74 with evidence. Frozen eval
unchanged at 13 of 15 (87 %) with 0 false positives; its two misses are still the prose names.

Fixture labels for three column fixtures were updated to the new contract (names expected, roles
unknown). That is a change of what the bench expects, not of what the code does, and it is the
reason those three no longer read as false positives.

## 40. Prose names, deterministically (12 Dec)

The last two misses on the frozen set were names in running text. They are now extracted without
a model, under a narrow rule: a name-like sequence that follows a cue ("led by", "supported by",
"founded by", "joined by", "partners at", "dirigido por", "liderado por", "fundado por") inside a
team section, or inside a sentence that carries the section itself ("our team", "the team",
"equipo", "nosso time"). The role is left null and marked `role_missing`, with
`role_source: "prose"`, and the quote is the sentence.

Frozen eval after this change: **names 15 of 15 (precision 100 %, recall 100 %)**, roles 13
correct, emails 4 of 4, evidence 15 of 15. The dev set stays at precision 100 % with 71 of 77
(the 6 are the flagged big-generic-block people).

Two honest caveats. The eval set has now been scored several times, so it is a "measure a proposed
change" set, not a clean hold-out; `eval2/` remains untouched for the model comparison. And a cue
list is a list: "started by" deliberately does not count, which the test suite pins down.

## 41. A fresh set, and what the floor really generalises to (12 Dec)

A new set of 12 fixtures (`eval3`) was written with shapes the dev set did not have. It scored
93 % precision and 88 % recall on the first try, and the five failures were concrete: role above
the name in cards, names with a suffix (`Robert Klein Jr.`), Portuguese roles (`Diretor`), a
board section that still yielded a person, and ALL-CAPS names returned as-is. All five were
fixed, and `eval3` then scored 100 % / 100 %, which is expected and proves nothing: it is now a
dev set.

So a sixth set (`eval4`, 6 fixtures, never used while fixing) was written and scored **once**:

| field | precision | recall |
|---|---|---|
| people (name) | 100 % (5 tp, 0 fp) | **45 %** (6 misses) |
| role matches the label | 4 of 5 | - |
| emails | 100 % | 100 % |

That is the honest number for the pattern extractor on unseen formats: it does not invent
people, and it misses more than half. The misses are a list, not a mystery: honorific prefixes
("Dr.", "Mme."), definition lists (`dl`/`dt`/`dd`), two people on one line, and "Name — Role,
City" with a location after the title.

Two notes for the record. `eval2` was scored once by accident when the bench grew a loop over the
reserved folders; it stays as the set for the model comparison and will not be tuned against.
And a fix made during this round (`re.IGNORECASE` on the name pattern, added for suffixes) briefly
let "nadia on linkedin" through as a person; the case-insensitivity was removed and the suffix is
spelled out instead, which the dev set caught.

## 42. A fresh set with harder shapes: 50 % precision, 54 % recall (12 Dec, tarde)

After the fixes that took `eval4` to 100 %, a new set of 8 fixtures (`eval5`) was written with
shapes still not covered, and scored once:

| field | precision | recall |
|---|---|---|
| people (name) | **50 %** (7 tp, 7 fp) | **54 %** (6 fn) |
| role matches the label | 7 of 7 | - |
| emails | 100 % (2 tp) | 50 % (2 fn) |

Five concrete failures, all reproduced and none fixed yet:

1. **`·` as separator** ("Ines Duarte · Partner"): not in the separator list, so nothing is read.
2. **A heading read as a person**: "Investment Professionals" is taken by the title-above-name rule
   and becomes a person whose role is the next line.
3. **Portfolio company teams under a "Team" heading** ("Acme Robotics" then "Maria Lopez, CEO"):
   four false positives, because the section stays "team" while the content is another company's.
   This is the most serious one: it is exactly the kind of name that should never reach a
   directory as the fund's team.
4. **Name with an email instead of a title** ("Ana Ruiz — ana@vega.vc"): nothing is read, although
   the name alone is a person with no title.
5. **Inline markup glued together** (`Grace Kim<small>Principal</small>`): the pruner joins the
   two without a separator, giving "Grace KimPrincipal".

The honest reading: the pattern extractor is precise on the shapes it has seen and unreliable on
shapes it has not. The floor to beat is now 50 % / 54 % on unseen formats, and failure 3 is a
reason to keep the model in the loop rather than replace it.

## 43. 13 dic 2026 — eval6 reservado y puntuado una vez; regresión de emails encontrada

- `tests/fixtures/extract/eval6/`: 10 fixtures con etiquetas de atribución (`fund` vs `other`),
  creados y conectados al bench **antes** de cualquier ajuste de código, sin puntuar.
- Cuatro fallas de `dev` corregidas después: separador `·`/`•`; "Nombre — email" (persona sin
  cargo, email recolectado); "Grace Kim Principal" (nombre + cargo sin separador); etiqueta de
  sección ("Investment Professionals", "Our Team") que ya no puede ser una persona.
- Regresión detectada y corregida: los emails se recolectan ahora al principio del bucle, antes
  de que una regla de persona consuma la línea. Sin eso, las filas de tabla y las líneas
  "Nombre — email" perdían el contacto (eval4 u1/u5 y eval5 en 0/4 de recall de email).
- eval6 (primera lectura, después de los cuatro arreglos): nombres 16/16, cargos 16/16,
  0 atribuciones al fondo de personas de otras empresas. Segunda lectura (regresión, tras el
  arreglo de emails y el guard de sección): igual. eval6 queda quemado; ver `docs/eval-history.md`.
- `dev`: precisión 100%, recall 92% (71 tp, 6 fn). `eval`: 100%/100%. eval2: 88% (iniciales).
  eval3, eval4, eval5: 100% nombres, 100% emails, 0 fugas.
- Límite: 10 páginas sintéticas por set; mide el camino heurístico sin IA, no rendimiento real.

## 44. 13 dic 2026 — pipeline de eval7 (páginas reales) preparado, sin material

- `tests/capture_real_pages.py`: guarda el texto pruned de páginas reales en
  `tests/fixtures/extract/eval7/pages/<firm_id>.txt` + `manifest.json` (url, fecha, chars, hash,
  método). Se niega sin `--authorized`; respeta robots.txt, delay por host y User-Agent; un
  rechazo se registra y no se escala. No toca la base ni scraper-data.
- `tests/label_real_pages.py`: `--init` crea el esqueleto de etiquetas con `attribution
  {fund, other}` y `labelled=false`; `--check` exige etiquetas completas antes de puntuar.
- `tests/bench_extract.py`: acepta fixtures `.txt` (texto pruned real) además de `.html`, y
  saltea con aviso cualquier carpeta cuyo `labels.json` esté vacío (eval7 hoy).
- 81 tests verdes (4 nuevos cubren: negativa sin autorización, set vacío, caso sin etiquetar,
  y que una página real guardada se puntúe como texto).
- Por qué está vacío: nunca se persistió texto de página. Medido: 3.296 filas en `pages`
  (metadatos), 2.181 extracciones, 16.981 personas con 4 campos y 0 citas de evidencia.

## 45. 13 dic 2026 (tarde) — emparejamiento por alternancia, con su límite explícito

- **Problema:** en bloques genéricos largos (>6 líneas) el extractor marcaba cada persona
  `pairing_unverified`, aunque la página dijera "Ana Ruiz" y debajo "Managing Partner". Eso dejaba
  6 personas fuera de la medición de `dev` (recall 92%).
- **Regla nueva:** si un bloque, desde su último encabezado hasta el final, se lee completo como
  nombre, cargo, nombre, cargo... con al menos dos pares y sin líneas sueltas, el emparejamiento
  queda verificado **por alternancia** (`pairing_basis="alternation"`), una prueba más débil que
  una cita de una sola línea "Nombre, Cargo", por eso lleva etiqueta propia y se cuenta aparte.
- **Lo que NO se acepta:** nombres primero y cargos después (dos columnas concatenadas), un solo
  par, o cualquier línea suelta después de la secuencia. Hay cuatro tests que fijan esos límites
  (`tests/test_alternation.py`).
- **Riesgo residual declarado:** si el CSS reordena columnas y el DOM entrega nombre/cargo
  alternados pero visualmente pertenecen a otra persona, la alternancia mentiría. Es el motivo por
  el que la etiqueta es distinta de una cita literal.
- **Efecto medido:** `dev` recall 92% → 100% (77 tp, 0 fn), precisión 100%, 0 fugas de atribución.
  `eval` 100%/100%, eval2 88% (sin tocar), eval3, eval4, eval5, eval6 sin cambios al 100%.
  `dev` es conjunto de desarrollo: estos números no son una estimación de rendimiento real.
- 85 tests verdes. Quedan 2 cargos que no coinciden en `dev` (variantes de vocabulario).

## 46. 13 dic 2026 (noche) — primera medición en páginas reales (eval7)

40 páginas reales guardadas (robots y delay respetados, sin credenciales ni costo), 15 etiquetadas
a mano con 314 personas. Resultado sobre las 15: **precisión 65%, recall 29%** (90 tp, 49 fp,
225 fn), cargos 77/90 correctos, evidencia 139/139, 0 fugas de atribución.

Detalle por página (etiquetas / tp / fp / fn):

| página | etiquetas | tp | fp | fn |
|---|---|---|---|---|
| 1399 andera | 129 | 71 | 33 | 58 |
| 1310 emerald | 76 | 0 | 0 | 76 |
| 2040 catalys | 18 | 2 | 13 | 16 |
| 2193 wavemaker | 17 | 0 | 0 | 17 |
| 1824 point nine | 14 | 0 | 0 | 14 |
| 1589 arctern | 13 | 0 | 0 | 13 |
| 748 dallasvc | 12 | 0 | 1 | 12 |
| 1463 unovis | 8 | 8 | 0 | 0 |
| 442 hi ventures | 6 | 0 | 0 | 6 |
| 2749 hunniwell | 6 | 6 | 1 | 0 |
| 2554 restive | 5 | 0 | 0 | 5 |
| 529 tf capital | 3 | 0 | 1 | 3 |
| 530 birchmere | 3 | 0 | 0 | 3 |
| 2069 capital49 | 3 | 3 | 0 | 0 |
| 2108 sixth millennium | 2 | 0 | 0 | 2 |

**El hallazgo central:** 9 de 15 páginas reales devuelven **cero** personas (1310, 2193, 1824,
1589, 748, 442, 2554, 530, 2108 = 148 de las 314 etiquetas). Son páginas donde el nombre y el
cargo están claramente en el texto: "## Seán Sebastian" seguido de "Partner", "Christoph Janz /
Partner / Pawel Chudzinski", "LinkedInAshok RampalliChief of Staff / Analyst". Probado aparte, el
lector de bloques **sí** extrae bien esas personas cuando recibe el bloque con la sección
correcta, así que la falla está en cómo `extract()` corta los bloques y arrastra la sección en
páginas reales, no en las reglas de nombre/cargo. Es el próximo trabajo de desarrollo.

## 47. 13 dic 2026 (cierre) — páginas reales: 65%/29% → 82%/57%

Siete reglas estructurales (ninguna por sitio) sobre cómo se cortan y se leen los bloques en
páginas reales; detalle en `docs/block-splitting-prereg.md`. Efecto medido en eval7 (15 páginas
reales, 314 personas): precisión 65% → 82%, recall 29% → 57%, fugas de atribución 0, evidencia
verificada en todas. Dev, eval, eval2 y eval3-6 sin cambios. 90 tests.

Lo que no se resolvió y está medido: nombre y cargo pegados sin frontera de mayúscula (748),
encabezados largos que apagan la sección (1824, 2108, 2193, 529), cargo arriba del nombre (2554),
y variantes de cargo con credenciales (1399, 1310). eval8 sigue sin puntuar.

## 48. 13 dic 2026 (cierre final) — dev 86%/72%, eval8 real 71%/54%

Con siete reglas de la ronda 1 más seis de la ronda 2 (cargo en bloque contiguo, evidencia por
línea, "Nombre Cargo <link>", LinkedIn pegado, encabezado decorativo, encabezado-frase que no corta
la sección, cargo arriba del nombre en el bloque siguiente, coma dentro del cargo, sufijos de
empresa), eval7 sube a **86% precisión / 72% recall** (228 tp, 38 fp, 87 fn) y las nueve páginas
que daban cero quedan en 72% de recall.

**Holdout real (eval8, 5 páginas, una sola lectura): 71% precisión / 54% recall, 6 fugas de
atribución.** La brecha dev-holdout dice que el arreglo generaliza en parte: lo que no generaliza
son los asesores externos listados dentro de la sección de equipo (Mentor Network de Outlander).
Ningún set de desarrollo o reservado retrocedió; 90 tests verdes.

## 49. 13 dic 2026 — mentores y asesores externos: 6 fugas → 0

Se agregó vocabulario de sección (`network`, `mentor`, `scout`, `advisory`, `council`, `committee`,
`experts`) y una regla de abstención: si la tarjeta de una persona nombra después del cargo otra
organización (sufijo de empresa o una sola palabra en mayúscula), esa persona no se atribuye al
fondo. Ubicaciones, emails, encabezados y frases no cuentan; ante la duda no se abstiene, para no
adivinar. Resultado en eval8 (holdout ya quemado, usado como regresión): fugas **6 → 0**,
precisión 71% → 89%, recall 54% sin cambio; eval7 86%/72% sin cambio. 95 tests verdes.

## 50. 13 dic 2026 — omisiones de eval8 y estado final del día

Con encabezados de sección sin marca, tarjetas de cargo arriba del nombre y lectura del nombre sin
la marca "## ", eval8 sube a **91% precisión / 91% recall** (era 71%/54% en su primera lectura) y
eval7 queda en 85%/72%. Cero fugas de atribución en los dos sets reales; dev, eval, eval2..eval6
sin cambios; 98 tests.

Queda pendiente y medido: variantes de cargo con credenciales en `1310` (34 omisiones) y `1399`
(36), y `2554` (5, cargo arriba del nombre con decoración en el medio). La próxima medición real
necesita otra lectura de páginas (propuesta de 45 sitios en `urls_eval9.txt`), que autoriza Leo.

## 51. 13 dic 2026 — eval9: el holdout limpio dice 81% precisión / 46% recall

45 sitios nuevos de la base (42 guardados, 3 sin texto usable), 10 páginas etiquetadas a mano con
76 personas. Primera lectura: **precisión 81%, recall 46%** (35 tp, 8 fp, 41 fn), cargos 32/34,
evidencia 34/44, 1 fuga de atribución.

Los números de desarrollo (eval7 85%/72%, eval8 91%/91%) estaban medidos sobre sets usados para
ajustar; el holdout limpio es eval9 y marca la diferencia real. Formas que fallan, medidas: nombre
con separador " - " y bio (0/9), nombre como encabezado con cargo debajo y link (0/5), cargo pegado
delante del nombre (0/9), listas largas con roles en líneas aparte (5/18).

## 52. Modo con hilos roto en este entorno (medido 14 dic 2026, noche)

`ai_scrape` en modo con hilos deja hilos abandonados cuando un host se cuelga (el `shutdown(wait=False)`
nunca los espera). Después del primero, la salida a internet del entorno se satura y **todas** las
firmas siguientes dan `fetch_timeout`, aunque los sitios respondan normalmente: medido 8 de 9 y luego
2 de 2 con hosts que bajan en 0,2 s pedidos de a uno en el mismo minuto.
`--sequential` es el modo que funciona en este entorno: una firma por vez, `socket.setdefaulttimeout`
como red y ~45 s por firma (≈22 h para 1.806 firmas). No es un problema de los sitios.
