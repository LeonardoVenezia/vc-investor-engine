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

Status: early. Working today:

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
