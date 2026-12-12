# AI energy arbitrage opportunities

This repository builds a US lead dataset of retired and retiring generators, industrial facilities with closure signals, and operating wind or solar plants screened by low capacity factor. It supports initial site discovery for potential data-center reuse. It does not establish available land, current ownership, utility territory, interconnection rights, or deliverable load. The business target is to assemble at least 500 MW of powered land, but this dataset is not an acquisition or load-service list.

## Snapshot · 2026-12-12

The current files contain 980 source records. Capacity is populated for 825 records, and 977 have valid coordinates. Three records remain in the table with null map geometry. Confidence counts are A 1, B 396, C 304, and D 279. These counts describe the current screen, not independently measured accuracy.

There are 421 `retired_full` EIA plant IDs. Two have planned additions under the same EIA ID, leaving 419 with no same-ID operating or planned units. That is a generator-ID screen, not a physical-site or availability count. The current review flagged 19 of those 419 within 100 m of another EIA operating or planned ID. Across all 980 records, 41 have such a nearby-ID flag. Distances are coordinate diagnostics and do not establish parcel overlap. One reviewed crosswalk associates two Indian Point EIA IDs with one physical facility. See [the baseline and its limits](docs/BASELINE.md).

The 314-row retired-candidate file and 63-row retirement watchlist are eligibility views based on their respective capacity measures. The watchlist includes 23 records without a known 100 MW scheduled-retirement figure. Curated evidence reviews cover 306 plant IDs, including the original 303 large grade-B review targets, 16 featured bundle members, two featured members below 100 MW, and EIA-882. These are source checks with dated links, not parcel, ownership, or load-service verification. The current bundle files contain 35 single-site and 27 multisite greedy illustrations. Their member reviews require a dated source link and an unresolved or retirement-confirmed status. Consult the separate files and screening rules below. The examples do not represent available power or a bundle recommendation.

All MW values retain a basis. Retired generator nameplate is historical injection capability. Planned-retirement nameplate is scheduled future retirement. Operating nameplate describes generation capacity. The 482 MW Hawesville PSC filing value describes reported transmission capability. None of these is verified data-center load service. The current dataset has no verified load-service MW. Unknown capacity remains blank.

## How to reproduce

Use Python 3.14.6 with the exact dependencies in [`requirements-ci.txt`](requirements-ci.txt), Node 24, and the locked npm dependencies. Large raw files are ignored by git. A fresh setup downloads public source snapshots and validates their digests against the manifest.

```sh
python3.14 -m venv venv
./venv/bin/pip install -r requirements-ci.txt
./venv/bin/python scripts/01_download_eia.py
./venv/bin/python scripts/02_download_ghgrp.py
./venv/bin/python scripts/03_download_hifld.py
# Optional point-to-segment diagnostic
./venv/bin/python scripts/04_verify_lines.py
./venv/bin/python scripts/10_build_sites.py
./venv/bin/python scripts/20_summarize.py
./venv/bin/python scripts/22_validate_baseline.py
./venv/bin/python scripts/30_build_site_data.py
./venv/bin/python scripts/31_validate_release.py
```

The HIFLD portal was retired and the substation layer is an archived 2018 copy. If that snapshot cannot be fetched on a fresh install, obtain the exact archived input or use the repository's reviewed snapshot through the project's approved data handoff. Do not silently substitute a different layer. Each downloader pins known SHA-256 digests from `data/raw/MANIFEST.csv`. Assess publisher changes before deliberately accepting new bytes with `--refresh`. Changed prior files are retained beside the download as `.previous-<digest prefix>`. Rebuild stage 10 after changing a raw source, curated evidence, or its manifest. Then rerun stages 20 and 30. Check `git diff --stat data/processed site/data` and review metric changes.

The four curated input groups under `data/curated/` hold manual field facts, physical-site crosswalks, deal checks, and dated review evidence. Update the curation register when review coverage changes. Source IDs remain stable and are preserved even where a physical-site association has been reviewed. Do not infer parcel control, closure, utility service, or MW from proximity or a reporting gap.

## Data dictionary

The complete field-level evidence is in [`data/processed/provenance.csv`](data/processed/provenance.csv). Each populated output value has its source, source file, retrieval date, confidence, derivation rule, and input references. The release validator checks exact value matches and completeness. This is lineage coverage, not a guarantee that a source is accurate or that a facility is still available.

| Fields | Meaning and cautions |
|---|---|
| `site_id`, `eia_plant_id`, `ghgrp_id`, `frs_id` | Source-system identifiers. Separate EIA IDs can refer to one property. See `physical_site_id` and the curated crosswalk. |
| `status`, `closure_year`, `last_unit_retirement_year`, `ghgrp_last_year`, planned retirement years | Distinguish EIA unit activity, evidence-backed closure, and the last GHGRP reporting year. A reporting stop is only a closure signal. Unknown dates remain blank. |
| `capacity_mw_best`, `capacity_basis`, `retired_mw`, `operating_mw_remaining`, `retiring_mw_2026_2030`, `planned_new_mw_same_plant` | Separate capacity measures in MW. `verified_load_mw` is populated only when evidence explicitly supports load service. No conversion from generator rights to load rights is implied. |
| `confidence`, `mw_confidence`, `confidence_reason` | A is a primary filing value. B is a fully retired EIA plant with HIFLD grid proximity under the implemented rule. C is a partly operating or planned retirement record, or a single-source record. D is an indirect industrial closure or low-output renewable lead. Grade describes evidence strength for this screen, not commercial quality. |
| `lat`, `lon`, `geo_coordinates_valid`, grid distances and feature IDs | Source coordinates and deterministic geometry measurements. HIFLD feature status and vintage matter. Nearby equipment does not prove energized service, transformer capacity, or interconnection rights. |
| `ba_code`, `iso_rto`, `ba_is_proxy`, `ba_proxy_*` | EIA balancing authority or an explicitly recorded eligible proxy with donor and distance. Proxy geography is not utility territory or a confirmed load zone. |
| `owner_current`, `operator`, `deal_status`, `site_control_status`, `utility_territory`, `load_service_status` | Different evidence dimensions. Operator is not land owner. Blank, `not_checked`, and `unresolved` are not positive findings. |
| `nearby_other_eia_*`, `physical_site_id` | Cross-ID proximity flags and reviewed physical associations. The 100 m flag prompts review and does not prove a shared parcel. |
| `retired_eligible`, `watchlist_eligible`, `needs_paper_check` | Explicit screen outputs and unresolved paper-record indicator. These are not acquisition decisions. |

## Build and inspect the map

Stage 30 copies validated processed artifacts into `site/data/`. Serve the static site from the project root so project-relative assets resolve:

```sh
./venv/bin/python scripts/30_build_site_data.py
python3 -m http.server 8000 --directory site
```

Open `http://localhost:8000`. State outlines are a checked-in, pinned artifact. Their source and exact regeneration recipe are in [`docs/state-outlines.md`](docs/state-outlines.md). From `scripts/boundaries`, `npm ci && npm run generate` recreates them.

## Checks and Pages release

Run the Python suite with `./venv/bin/python -m unittest discover -s tests -p 'test_*.py'`. Install the pinned Node dependencies with `npm ci`, install Chromium with `npx playwright install chromium`, then run `npm run test:browser`. The Pages workflow also checks JavaScript syntax, rebuilds summaries and site data in a clean staging directory, compares committed artifacts, and runs browser checks.

A manual workflow run stages a validated artifact. A release operator must inspect it and manually dispatch with `publish: true` on `main`. The protected `github-pages` environment controls deployment. Configure required reviewers there before enabling the release. No remote deployment is claimed by this repository documentation.

## Current gaps and ranking gate

The current reference set is a convenience sample, not a gold set. It cannot provide population precision, recall, or general location accuracy. The three external point comparisons use different point definitions. See [baseline methodology and limits](docs/BASELINE.md). Ranking remains on hold until the reference set, duplicate physical-site handling, provenance, MW and ownership coverage, deal review, and utility load-service evidence meet a project-approved go/no-go standard. The actionable work and remaining limits are in [docs/GAPS.md](docs/GAPS.md). The historical findings and disposition are in [docs/REVIEW-001-RESOLUTION.md](docs/REVIEW-001-RESOLUTION.md).
