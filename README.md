# vc-investor-engine

Builds and maintains a database of venture capital investors from public
sources, designed to run continuously at near-zero cost.

- First pass: seeds from free structured datasets (SEC Form ADV rosters),
  then enriches each fund from its own website.
- Then it stays on: change detection, staleness-tiered re-crawls, health
  checks and a discovery loop keep the base fresh and growing.
- AI is used where it pays: as the "last mile" that turns heterogeneous fund
  pages (team, thesis, contact) into structured rows, with a cheap model,
  strict schemas, content-hash caching and cost ceilings.

Status: early. Measured performance of the extraction step (no AI, structural rules only):

- **Precision 82 %, recall 66 %** on 10 fresh fund-team pages, extractor output sealed before
  labelling, labels complete (two independent passes, 130 people). The same output scored against the
  first labelling pass alone gives 66 % / 71 %: the number depends on how the labels were taken.
- 95 % confidence interval: precision 73-88 %, recall 58-74 % (10 pages, 130 labelled people).
- Beside that number, its instrument error: **16 points of precision and 5 of recall** is how far the
  metric moves depending on which labelling pass you score against. Differences of a few points
  between versions of the extractor are below that noise.
- ~30-35 % of rows come back with `role: None` + `role_missing: true` (the page doesn't print a title
  for that person). They are real people; filtering by role drops them.

Full path, every measurement and every reverted attempt: `docs/eval-history.md`. Current state and
open defects: `docs/ESTADO.md` (Spanish).

Working today:

- `src/vc_engine/sources/sec_adv.py` — SEC Exempt Reporting Adviser seed.
  The 2026-12 roster yields 2,781 firms advising VC funds (2,476 with
  websites). Run it:

  ```bash
  PYTHONPATH=src python3 -m vc_engine.sources.sec_adv \
      --user-agent "vc-investor-engine you@example.com"
  ```

Docs:

- `docs/research-scraping-2026.md` — research on modern scraping techniques,
  AI last-mile extraction, data sources, measured costs (in Spanish).
- `docs/architecture.md` — layers, data model, maintenance engine, cost model.

Requires Python 3.11+, standard library only (so far).
