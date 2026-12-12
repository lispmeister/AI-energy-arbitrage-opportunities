# AI energy arbitrage opportunities

This repository builds a US lead dataset of retired and retiring generators, industrial facilities with closure signals, and operating wind or solar plants screened by low capacity factor. It supports initial site discovery for potential data-center reuse. Land availability, current ownership, utility territory, interconnection rights, and deliverable load require separate evidence. The business target is to assemble at least 500 MW of powered land.

## Snapshot · 2026-12-12

The current files contain 980 source records. Capacity is populated for 825 records, and 977 have valid coordinates. Three records remain in the table with null map geometry. Confidence counts are A 1, B 396, C 304, and D 279. These counts describe the current screen, not independently measured accuracy.

There are 421 `retired_full` EIA plant IDs. Two have planned additions under the same EIA ID, leaving 419 with no same-ID operating or planned units. These figures count generator IDs. They do not measure distinct properties or availability. The current review flagged 19 of those 419 within 100 m of another EIA operating or planned ID. Across all 980 records, 41 have such a nearby-ID flag. The distances screen coordinate proximity. Parcel overlap requires separate evidence. One reviewed crosswalk associates two Indian Point EIA IDs with one physical facility. See [the baseline and its limits](docs/BASELINE.md).

The 314-row retired-candidate file contains `retired_full` IDs with at least 100 MW of retired capacity. It includes 312 IDs with no same-ID planned units and two with planned additions under that ID. Bundling excludes both positive and unknown same-ID repower signals. The 63-row retirement watchlist contains records with at least 100 MW scheduled for retirement during 2026–2030. The 23 IDs omitted from the earlier shortlist had also recorded prior unit retirements. Together they carry 14,603.7 MW of scheduled retirement capacity.

Curated evidence reviews cover 306 plant IDs. The set includes all 303 large grade-B review targets, all 16 featured bundle members (two below 100 MW), and EIA-882, with overlap between groups. These are dated source screens. Parcel, ownership, and load-service verification remain separate work. The current bundle files contain 35 single-site and 27 multisite greedy illustrations. Member reviews require a dated source link and an unresolved or retirement-confirmed status. Consult the separate files and screening rules below. The examples do not indicate available power or recommend an acquisition.

All MW values retain a basis. Retired generator nameplate describes historical injection capability. Planned-retirement nameplate describes scheduled future retirement. Operating nameplate describes generation capacity. The 482 MW Hawesville PSC filing value describes reported transmission capability. The dataset has no verified data-center load-service MW. Unknown capacity remains blank.

## How to reproduce

Use Python 3.14.6 with the exact dependencies in [`requirements-ci.txt`](requirements-ci.txt), Node 24, and the locked npm dependencies. Large raw files are ignored by git. A fresh setup downloads public source snapshots and validates their digests against the manifest.

```sh
python3.14 -m venv venv
./venv/bin/pip install -r requirements-ci.txt
./venv/bin/python scripts/01_download_eia.py
./venv/bin/python scripts/02_download_ghgrp.py
./venv/bin/python scripts/03_download_hifld.py
./venv/bin/python scripts/10_build_sites.py
# Optional check of selected unsimplified HIFLD lines after stage 10
./venv/bin/python scripts/04_verify_lines.py
./venv/bin/python scripts/20_summarize.py
./venv/bin/python scripts/22_validate_baseline.py
./venv/bin/python scripts/30_build_site_data.py
./venv/bin/python scripts/31_validate_release.py
```

The HIFLD portal was retired and the substation layer is an archived 2018 copy. Stage 03 downloads both layers from surviving ArcGIS services and checks the pinned SHA-256 digest. If a service is unavailable, obtain the exact archived input through the project data handoff before running stage 10. The pipeline has no automatic fallback to a different layer. Assess publisher changes before deliberately accepting new bytes with `--refresh`. Changed prior files are retained beside the download as `.previous-<digest prefix>`. Rebuild stage 10 after changing a raw source, curated evidence, or its manifest. Then rerun stages 20 and 30. Check `git diff --stat data/processed site/data` and review metric changes.

The four curated input groups under `data/curated/` hold manual field facts, physical-site crosswalks, deal checks, and dated review evidence. Update the curation register when review coverage changes. Source IDs remain stable and are preserved even where a physical-site association has been reviewed. Do not infer parcel control, closure, utility service, or MW from proximity or a reporting gap.

## Sources and license notes

| Source | Use | License or terms |
|---|---|---|
| EIA-860M October 2026 | Generator status, capacity, coordinates, balancing authority, and retirement years | US federal government data |
| EIA-860 and EIA-923 2025 | Grid voltage, transmission owner, and annual generation | US federal government data |
| EPA GHGRP 2010–2023 summary | Industrial facility identifiers, emissions, and reporting history | US federal government data |
| USGS Mineral Commodity Summaries 2026 aluminum chapter | Two temporarily idled aluminum smelter leads | US federal government data |
| HIFLD transmission and substation layers | Geographic grid context. Substation copy last updated in 2018 | US government works |
| PSC, SEC, utility, and local government records | Cited facts about capacity, disposition, and projects | Follow each source's terms. Store factual claims and links rather than article text |

Source URLs, retrieval dates, byte counts, digests, and license notes are recorded in [`data/raw/MANIFEST.csv`](data/raw/MANIFEST.csv). The HIFLD Open portal closed in 2025. Fresh reruns depend on the exact archived snapshot. OpenStreetMap/Geofabrik data (ODbL), Global Energy Monitor datasets (CC BY 4.0), ISO data, parcels, and corporate registries are not inputs to this snapshot. Review source terms before adding them, including ODbL share-alike duties.

Project references: [Methodology v1](https://cursor.com/canvas/store-481dea81-64d9-4c54-830c-c056e4ed3004/996d52ca-13fe-4417-a2d7-770601fa65c8) · [Initial market sweep v0](https://cursor.com/canvas/store-481dea81-64d9-4c54-830c-c056e4ed3004/5e3d1646-f4c0-4426-bd91-f98d5f30d4a7) · [Agent and contributor rules](AGENTS.md).

## Data dictionary

The complete field-level evidence is in [`data/processed/provenance.csv`](data/processed/provenance.csv). Each populated output value has its source, source file, retrieval date, confidence, derivation rule, and input references. The release validator checks exact value matches and completeness. This is lineage coverage, not a guarantee that a source is accurate or that a facility is still available.

| Fields | Meaning and cautions |
|---|---|
| `site_id`, `eia_plant_id`, `ghgrp_id`, `frs_id` | Source-system identifiers. Separate EIA IDs can refer to one property. See `physical_site_id` and the curated crosswalk. |
| `status`, `closure_year`, `last_unit_retirement_year`, `ghgrp_last_year`, planned retirement years | Distinguish EIA unit activity, evidence-backed closure, and the last GHGRP reporting year. A reporting stop is only a closure signal. Unknown dates remain blank. |
| `capacity_mw_best`, `capacity_basis`, `retired_mw`, `operating_mw_remaining`, `retiring_mw_2026_2030`, `planned_new_mw_same_plant` | Separate capacity measures in MW. `verified_load_mw` is populated only when evidence explicitly supports load service. No conversion from generator rights to load rights is implied. |
| `confidence`, `mw_confidence`, `confidence_reason` | A is a primary filing value. B is a fully retired EIA plant with HIFLD grid proximity under the implemented rule. C is a partly operating or planned retirement record, or a single-source record. D is an indirect industrial closure or low-output renewable lead. Grade describes evidence strength for this screen and carries no commercial-quality calibration. |
| `lat`, `lon`, `geo_coordinates_valid`, grid distances and feature IDs | Source coordinates and deterministic geometry measurements. HIFLD feature status and vintage matter. Nearby equipment does not prove energized service, transformer capacity, or interconnection rights. |
| `ba_code`, `iso_rto`, `ba_is_proxy`, `ba_proxy_*` | EIA balancing authority or an explicitly recorded eligible proxy with donor and distance. These fields describe balancing-area geography. Utility territory and load zone require separate evidence. |
| `owner_current`, `operator`, `deal_status`, `site_control_status`, `utility_territory`, `load_service_status` | Separate evidence dimensions. `operator` names a generator operator. `owner_current` refers to current land ownership. Blank, `not_checked`, and `unresolved` indicate missing or incomplete outcomes. |
| `nearby_other_eia_*`, `physical_site_id` | Cross-ID proximity flags and reviewed physical associations. The 100 m flag identifies records for follow-up. Parcel evidence is needed to establish shared property. |
| `retired_eligible`, `watchlist_eligible`, `needs_paper_check` | Explicit screen outputs and unresolved paper-record indicator. Deal and load verification are required before acquisition decisions. |

## Build and inspect the map

Stage 30 copies validated processed artifacts into `site/data/`. Serve the static site from the project root so project-relative assets resolve:

```sh
./venv/bin/python scripts/30_build_site_data.py
python3 -m http.server 8000 --directory site
```

Open `http://localhost:8000`. State outlines are a checked-in, pinned artifact. Their source and exact regeneration recipe are in [`docs/state-outlines.md`](docs/state-outlines.md). From `scripts/boundaries`, `npm ci && npm run generate` recreates them.

## Checks and Pages release

Run the Python suite with `./venv/bin/python -m unittest discover -s tests -p 'test_*.py'`. Install the pinned Node dependencies with `npm ci`, install Chromium with `npx playwright install chromium`, then run `npm run test:browser`. The Pages workflow also checks JavaScript syntax, rebuilds summaries and site data in a clean staging directory, compares committed artifacts, and runs browser checks.

A manual workflow run stages a validated artifact. A release operator must inspect it and manually dispatch with `publish: true` on `main`. The protected `github-pages` environment controls deployment. Configure required reviewers there before enabling the release. The workflow currently runs on pull requests, pushes to `main`, and manual dispatch. It has no scheduled trigger. No remote deployment is claimed by this repository documentation.

## Current gaps and ranking gate

The current reference set is a convenience sample, not a gold set. It cannot provide population precision, recall, or general location accuracy. The three external point comparisons use different point definitions. See [baseline methodology and limits](docs/BASELINE.md). Ranking remains on hold until the reference set, duplicate physical-site handling, provenance, MW and ownership coverage, deal review, and utility load-service evidence meet a project-approved go/no-go standard. The actionable work and remaining limits are in [docs/GAPS.md](docs/GAPS.md). The historical findings and disposition are in [docs/REVIEW-001-RESOLUTION.md](docs/REVIEW-001-RESOLUTION.md).
