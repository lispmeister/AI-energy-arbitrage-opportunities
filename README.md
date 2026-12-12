# Stranded energy sites: initial market sweep (v0)

Low-resolution sweep of US sites with stranded or under-used power that could host AI compute.
Business question: can we buy or bundle **500 MW+ of powered land**, and where?
Method: see "Stranded energy sites: data collection and baseline methodology (v1)" (Grok Bot Page); this repo implements the v0 sweep of it.

## Rerun
```bash
python3 -m venv venv && ./venv/bin/pip install pandas openpyxl xlrd scipy requests
cd scripts
../venv/bin/python 01_download_eia.py      # EIA-860 2025, EIA-860M Oct 2026, EIA-923 2025
../venv/bin/python 02_download_ghgrp.py    # EPA GHGRP 2010-2023 facility summary
../venv/bin/python 03_download_hifld.py    # HIFLD copies via ArcGIS REST, paged at ~1 request/s
../venv/bin/python 10_build_sites.py       # -> data/processed/sites.csv, sites.geojson, provenance.csv
../venv/bin/python 20_summarize.py         # -> data/processed/summary/*
```
Large raw files are git-ignored; `data/raw/MANIFEST.csv` lists URL, retrieval time (UTC), bytes and sha256 for every download.

## Sources used in v0
| Source | Used for | License |
|---|---|---|
| EIA-860M (Oct 2026) Operating / Retired / Planned tabs | retired (since 2002) and planned-retirement thermal generators, coordinates, county, BA, operator, years | US federal data |
| EIA-860 2025 plant file | grid voltage (kV), transmission owner | US federal data |
| EIA-923 2025 | 2025 net generation -> capacity factor for wind/solar curtailment proxy | US federal data |
| EPA GHGRP 2010-2023 summary | heavy-industry facilities (NAICS filter); closure signal = stopped reporting before 2023 | US federal data |
| USGS Mineral Commodity Summaries 2026 (aluminum) | Hawesville KY and New Madrid MO listed as temporarily shut | US federal data |
| Kentucky PSC case 2026-00115 via ENR (2026-08-25) | Hawesville 482 MW transmission capability; acquired by TeraWulf 2026-02-02 | public record / press |
| HIFLD transmission lines (services2.arcgis.com/LYMgRMwHfrWWEg3s) | nearest line, max kV within 2 km | US government works |
| HIFLD substations, 2018 copy (services.arcgis.com/XG15cJAlne2vxtgt) | nearest substation, max kV within 5 km (stale: last edited 2018-05) | US government works |

Not used in v0 (see docs/GAPS.md): OpenStreetMap (11.5 GB US extract download was too slow for this pass), GEM steel tracker (download behind a form), USGS Minerals Yearbook plant tables, EPA FRS/ECHO, ISO queues and node prices, parcels and registries.

## Outputs (`data/processed/`)
- `sites.csv`, `sites.geojson`: one row per candidate site.
- `provenance.csv`: per-field provenance (site_id, field, value, source, source file, retrieved, confidence).
- `summary/`: counts and MW by asset type, state, ISO/RTO, grade, status; `top_candidates_100mw.csv`; `bundles_500mw.csv`; `zone_totals_retired_full.csv`; `stats.json`.

## Key fields
`status`: retired_full (all thermal units retired, no operating generation left at the plant), retired_partial (some units retired, plant still operating), retiring_planned (units with planned retirement 2026-2030), closure_signal_stopped_reporting (GHGRP), idled_per_usgs, acquired_in_redevelopment, operating_low_cf_proxy (wind/solar in bottom quartile of 2025 capacity factor in its ISO).
`capacity_mw_best`: for plants, retired (or retiring) **generator nameplate**: a proxy for transmission capability, NOT deliverable load. Blank for industrial sites (no MW in bulk sources). `capacity_basis` says which.
`confidence` (A-D, methodology v1 adapted): A = MW from a regulator filing; B = EIA location corroborated by HIFLD substation within 2 km or line within 1 km, plant fully retired; C = single source, partly operating, or retirement only planned; D = closure or curtailment inferred indirectly, MW unknown.
`iso_rto` / `ba_code`: from EIA. For industrial sites, proxy = BA of nearest EIA plant within 40 km (`ba_is_proxy`).
`repower_signal`: new generators planned at the same EIA plant (site likely being reused).
`deal_status`: not checked except Hawesville. **Many retired sites are already redeveloped or sold.**

## Headline (v0, 2026-12-12)
980 candidate sites (825 with MW). Grades: A 1 site / 482 MW; B 398 / 171,099 MW; C 302 / 134,014 MW; D 279 (124 with MW) / 23,595 MW.
Firm pool: 419 fully retired thermal plants, no operating units, no repower planned, ~175 GW retired nameplate; 119 single sites >= 500 MW; 312 >= 100 MW.
500 MW bundles of 50-300 MW sites within 150 km exist in PJM, MISO, SPP, ISO-NE and the Duke Energy Florida BA.
Caveat: nameplate is not deliverable load, and deal/redevelopment status is unchecked (see docs/GAPS.md).
