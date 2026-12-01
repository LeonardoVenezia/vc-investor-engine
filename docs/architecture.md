# Architecture: vc-investor-engine

Goal: a database of VC investors that (a) builds itself from public sources,
(b) stays running: keeps records fresh, removes dead ones, expands when new
funds appear, and (c) does all of that for a few dollars a month.

Design principles, from the research (docs/research-scraping-2026.md):

1. **Structured sources first, scraping second.** Free official datasets
   (SEC ADV/ERA, Form D) seed thousands of firms at zero cost and zero risk.
   Scraping is only for what no dataset gives you: partners, thesis, emails.
2. **A fetch ladder, climbed lazily.** Plain HTTP → headless browser →
   datacenter proxy → residential proxy. Every step up costs money, so a page
   only escalates when the cheaper step failed.
3. **LLM as the last mile, never the highway.** Extraction from heterogeneous
   fund pages uses a cheap model with a strict schema, after deterministic
   HTML pruning, with content-hash caching so unchanged pages are never
   re-extracted. Frontier models only on validation failure.
4. **Every run books its own cost.** Token counts and USD estimates are logged
   per page; a run aborts when its projection crosses the configured ceiling.

## Layers

```
sources/          one adapter per source; each yields normalized firm records
  sec_adv.py        SEC ERA/RIA rosters        [DONE]
  sec_formd.py      Form D quarterly sets      [planned]
  directories.py    national VC associations   [planned]
fetch/            the ladder: http -> headless -> proxies, per-page policy
extract/          pruning + schema-first LLM extraction + validation + routing
resolve/          entity resolution & dedup across sources (name, domain)
enrich/           fund-site crawl: team, thesis, contact; email finding
maintain/         scheduler: staleness tiers, change detection, expansion loop
db.py             storage (SQLite now; Postgres-compatible schema)
```

## Data model

`firms` (one row per firm per source, merged by `resolve`): identity fields,
contact fields, fund counts, `first_seen_at` / `last_seen_at`, `raw_json` of
the source record. `ingest_log` per run. Planned: `people` (partners, with
role, email, linkedin URL as data), `sightings` (per-source evidence with
timestamps, so a field's provenance and age are always answerable), and
`change_events` (what changed between runs).

## The maintenance engine (the "quedarse prendido" part)

- **Staleness tiers.** Tier A (active, high-value funds): re-check monthly.
  Tier B: quarterly. Tier C (dormant/no website): twice a year.
- **Change detection.** Per page: content hash of the pruned markdown. Hash
  unchanged → skip extraction entirely (this is what makes maintenance cheap:
  50-80% of LLM cost avoided on re-runs). Hash changed → re-extract, diff
  against the stored record, write a `change_events` row.
- **Health checks.** Dead domain or repeated fetch failure → mark candidate
  for review, never auto-delete (a parked domain is not a dead fund; a missing
  SEC re-filing combined with a dead site is stronger evidence).
- **Expansion loop.** New ERA/RIA rows each month, Form D quarterly diff,
  and links found on portfolio/team pages of known funds (fund-of-funds,
  co-investors) feed a discovery queue.
- **Budget guardrails.** Per-run cost ceiling with pre-flight projection;
  monthly budget cap; per-source circuit breakers (N consecutive failures →
  pause that source, not the engine).

## Cost targets

First build (~2.500 fund sites): US$10-50 total. Maintenance: ~US$0-13/month.
See the research doc for the measured benchmarks behind these numbers.

## Legal/ToS posture

Public pages only, no login scraping, robots.txt respected, declared
User-Agent where a source requires one (SEC), business-contact data only with
source + date, opt-out honored. Details in the research doc, section 5.
