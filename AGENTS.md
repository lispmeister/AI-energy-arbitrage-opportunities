# AGENTS.md: guidance for AI coding agents and collaborators

Read this before changing anything in this repository. Project background is in [README.md](README.md), and gaps are in [docs/GAPS.md](docs/GAPS.md).

## What the project is

We are building a dataset and pipeline that finds **stranded or abandoned energy sites in the US** that could be repurposed to host AI data centers (training and inference). The business target is to **buy or bundle at least 500 MW of "powered land"**.

Candidate assets include:
- retired or retiring coal, gas and oil plants, and closed nuclear sites;
- closed aluminum smelters, steel mills, pulp and paper mills, chemical plants, refineries, cement plants, and auto or other heavy manufacturing plants;
- constrained or flared gas;
- curtailed or congested wind and solar, including merchant renewables seeking an offtaker.

The **v1 methodology** prefers sites that:
- are still grid-connected, with an energized substation or transmission tie;
- have an existing PPA or industrial power contract that could be assumed or replaced;
- have a utility or grid operator that would want the load or base load back.

Workloads are programmable and flexible, so **intermittent sources are fully in scope**. Co-located battery storage is an optional firming add-on at intermittent sites, used when the PPA structure pays for it over time.

## Briefing steps (the overall plan)

1. **Collect the site list.** Identify stranded sites, with location (lat/long), MW capacity, age, ownership, county and state. *This is the current stage.*
2. **Rank.** Rank sites by socio-economic factors, county and state regulation, climate, labor availability, utility PPA terms, and similar factors.
3. **Acquire and prepare.** Make sites "ready to go": PPA in place, power infrastructure checked and serviced, ready to build on.
4. **Bundle and sell.** Bundle prepared sites and sell them into the data center buildout market.

(In the briefing these are steps 1–6. Steps 5 and 6 repeat the acquisition and sales intent in the same terms.)

## Iterative plan of attack

The project is iterative. Get the **data gathering criteria and methodology right first**, then collect, then validate.

1. **Methodology first.** The methodology (v1) defines the asset taxonomy and priorities, the site schema with per-field provenance, source inventories, MW estimation methods, and baseline criteria. Change it deliberately and record why.
2. **Initial sweep (v0, done).** A low-resolution view from bulk data: 980 sites. See the README for the grade breakdown.
3. **Baseline and gold set.** Build a hand-verified reference set of well-known closed or retired sites, then measure recall and precision of the pipeline against it.
4. **Go/no-go before ranking.** Methodology v1 proposes recall, precision, location accuracy, MW and ownership coverage, duplicate rate, provenance completeness and deal-status checks. Do not start step-2 ranking on a dataset that fails these checks.
5. **Next iteration:**
   - check sale and redevelopment status for every **grade B site of 100 MW or more**;
   - collect **utility load-service evidence** (PSC filings, ISO deactivation and reliability studies, queue points of interconnection);
   - close the gaps in `docs/GAPS.md`;
   - keep marking records that depend on **undigitized paper records** (`needs_paper_check`), such as special industrial power contracts, substation one-line diagrams, old air permits, county deed books and local newspaper archives. Archive digitization may be funded.

## Asset-type priorities

From the v1 methodology. These priorities are judgment calls and should be calibrated against the gold set.

- **P1:** retired or retiring coal plants; closed aluminum smelters; steel mills; congested wind; curtailed solar.
- **P2:** retired gas and oil plants; closed nuclear sites; pulp and paper; auto and heavy manufacturing (if 50 MW or more is verified); former crypto mines; military and DOE sites; gas fields with constrained takeaway or flaring; merchant renewables; queued projects (as a lead source).
- **P3:** chemical and chlor-alkali; refineries; cement; legacy data centers; closed mines; hydro that lost its offtaker; run-of-river hydro with spill.

## Working rules

1. **Never fabricate values.** If a source doesn't give a value, leave it blank and reflect that in the confidence grade. Do not fill gaps with guesses. Label estimates as estimates and record the method in `capacity_basis`.
2. **Provenance on every field.** Keep `data/processed/provenance.csv` complete: site, field, value, source, source file, retrieval date, confidence.
3. **A–D confidence.** Apply the grades as defined in the README, and explain the grade in `confidence_reason`.
4. **Respect licenses and terms of service.** Prefer bulk downloads and official APIs. Obey robots.txt and site terms. Do not bypass logins or bot checks. Do not use the public Overpass server for bulk work; use Geofabrik extracts. Check ODbL share-alike duties before mixing OSM into derived data. Store facts and links from press, not article text.
5. **Rate-limit crawlers.** Default to about one request per second per domain, back off on 429 responses, and cache results.
6. **Raw data stays reproducible.** Large raw downloads are git-ignored. Every download goes in `data/raw/MANIFEST.csv` with URL, retrieval time (UTC), bytes, sha256 and license.
7. **Version everything with git.** Make small commits with clear messages. Never rewrite published history.
8. **Never push, add remotes or handle credentials** unless the owner explicitly asks. Do not commit secrets, tokens or personal data.
9. **Size limits.** Do not commit files over 50 MB. GitHub rejects files over 100 MB.
10. **Durable folders.** Do not use folders named `dist`, `build`, `out`, `target`, `coverage`, or dot-cache directories for anything durable.
11. **Keep generator rights and load rights separate.** A retired plant's interconnection rights do not automatically let a data center draw load.

## Repository conventions

- Scripts live in `scripts/` and are numbered by stage: `01`–`09` download, `10`–`19` build, `20`–`29` summarize. Shared helpers are in `scripts/common.py`.
- Paths are resolved from the repository root via `common.ROOT`, so scripts run from any directory.
- Raw data goes in `data/raw/`, intermediate data in `data/interim/`, and outputs in `data/processed/`.
- Outputs are CSV and GeoJSON. Summaries go in `data/processed/summary/`.
- Site IDs are stable: `EIA-<plant id>` (with a fuel suffix for renewables) and `GHGRP-<facility id>`.

## How to run

```bash
python3 -m venv venv && ./venv/bin/pip install pandas openpyxl xlrd scipy requests
cd scripts
../venv/bin/python 01_download_eia.py
../venv/bin/python 02_download_ghgrp.py
../venv/bin/python 03_download_hifld.py
../venv/bin/python 10_build_sites.py
../venv/bin/python 20_summarize.py
```

After a rerun, check `git diff --stat data/processed` and explain any changes in the commit message.

## Pages

- [Methodology v1](https://cursor.com/canvas/store-481dea81-64d9-4c54-830c-c056e4ed3004/996d52ca-13fe-4417-a2d7-770601fa65c8)
- [Initial market sweep v0](https://cursor.com/canvas/store-481dea81-64d9-4c54-830c-c056e4ed3004/5e3d1646-f4c0-4426-bd91-f98d5f30d4a7)
