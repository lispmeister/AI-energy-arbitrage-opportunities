# AI energy arbitrage opportunities: stranded energy sites for AI data centers

This project finds **stranded or abandoned energy sites in the US**: retired power plants, closed smelters, steel mills and other heavy industry, gas that can't reach a market, and wind or solar that gets curtailed. The plan is to acquire them, prepare them (power purchase agreement in place, power infrastructure checked and serviced), and bundle and sell them as ready-to-build "powered land" for AI training and inference data centers. The business target is **at least 500 MW**, as single sites of 100 MW or more, or as bundles of smaller sites in the same utility or ISO zone.

## Current status: v0 sweep (2026-12-12)

The v0 sweep is a low-resolution view of the market built from public bulk data. It found **980 candidate sites, 825 of them with a MW figure**.

| Confidence grade | Sites | Sites with MW | MW | Meaning in v0 |
|---|---|---|---|---|
| A | 1 | 1 | 482 | MW from a regulator filing (Hawesville, KY smelter; already acquired) |
| B | 398 | 398 | 171,099 | Fully retired plant; EIA location corroborated by HIFLD grid features nearby |
| C | 302 | 302 | 134,014 | Partly retired plant, retirement only planned, or no grid corroboration |
| D | 279 | 124 | 23,595 | Industrial closure inferred from EPA reporting stop (no MW), or low-output wind/solar |

- **Firm pool:** 419 thermal plants that are fully retired, have no operating generation left on site, and have no new units planned. They total about 175 GW of *retired generator nameplate*. **119 are single sites of 500 MW or more**, and 312 are 100 MW or more.
- **Bundles:** bundles of 50–300 MW sites within 150 km in the same zone reach 500 MW in PJM, MISO, SPP, ISO-NE and the Duke Energy Florida area.
- **Caveat:** nameplate MW is not deliverable load, and sale or redevelopment status was checked for one site only. Treat the totals as an upper bound. See [Known limitations](#known-limitations).

Pages:
- [Methodology v1: data collection and baseline plan](https://cursor.com/canvas/store-481dea81-64d9-4c54-830c-c056e4ed3004/996d52ca-13fe-4417-a2d7-770601fa65c8)
- [Initial market sweep v0](https://cursor.com/canvas/store-481dea81-64d9-4c54-830c-c056e4ed3004/5e3d1646-f4c0-4426-bd91-f98d5f30d4a7)

Working rules for collaborators and AI coding agents are in [AGENTS.md](AGENTS.md). Gaps and next steps are in [docs/GAPS.md](docs/GAPS.md).

## Repository layout

```
AGENTS.md                 objectives, plan of attack, working rules
README.md                 this file
docs/GAPS.md              known gaps, next-iteration work, paper-record digitization candidates
scripts/
  common.py               download helpers; writes data/raw/MANIFEST.csv (URL, retrieval time UTC, bytes, sha256, license)
  01_download_eia.py      EIA-860 2025, EIA-860M Oct 2026, EIA-923 2025
  02_download_ghgrp.py    EPA GHGRP 2010-2023 facility summary
  03_download_hifld.py    HIFLD transmission lines and substation copies via ArcGIS REST (paged, ~1 request/s)
  10_build_sites.py       builds the v0 site dataset, grid joins, grades, provenance
  20_summarize.py         summary stats, top candidates, 500 MW bundle search
  30_build_site_data.py   slims data/processed into site/data/ for the static site
site/                     static GitHub Pages site (index.html, assets/, vendor/, data/)
data/
  raw/MANIFEST.csv        one row per download
  raw/usgs_mcs2026_aluminum.pdf   USGS Mineral Commodity Summaries 2026, aluminum chapter
  raw/...                 other raw downloads (git-ignored; re-created by scripts 01-03)
  processed/
    sites.csv             one row per candidate site
    sites.geojson         same sites as GeoJSON points
    provenance.csv        per-field provenance (site_id, field, value, source, source file, retrieved, confidence)
    stage10_snapshot.json hashed stage-10 code, curated inputs, raw manifest and outputs
    summary/              by_*.csv breakdowns, top_candidates_100mw.csv, bundles_500mw.csv,
                          zone_totals_retired_full.csv, stats.json
```

## Data sources and licenses

| Source | Used for in v0 | Access | License |
|---|---|---|---|
| EIA-860M, Oct 2026 (Operating / Retired / Planned) | Retired (since 2002) and planned-retirement thermal generators: capacity, coordinates, county, state, balancing authority, operator, years | XLSX download | US federal government data |
| EIA-860, 2025 plant file | Grid voltage (kV), transmission owner | ZIP download | US federal government data |
| EIA-923, 2025 | Net generation, used for the wind/solar capacity-factor proxy | ZIP download | US federal government data |
| EPA GHGRP 2010–2023 summary | Heavy-industry facilities by NAICS; closure signal = stopped reporting before 2023 | ZIP download | US federal government data |
| USGS Mineral Commodity Summaries 2026 (aluminum) | Hawesville KY and New Madrid MO listed as temporarily shut | PDF | US federal government data |
| Kentucky PSC case 2026-00115 (via ENR, 2026-08-25) | Hawesville: 482 MW transmission capability; acquired by TeraWulf 2026-02-02 | Public record / press | Public record; facts cited |
| HIFLD transmission lines (ArcGIS service `services2.arcgis.com/LYMgRMwHfrWWEg3s`) | Nearest line and max kV within 2 km | ArcGIS REST, paged | US government works |
| HIFLD substations, 2018 copy (ArcGIS service `services.arcgis.com/XG15cJAlne2vxtgt`) | Nearest substation and max kV within 5 km (data last edited May 2018) | ArcGIS REST, paged | US government works |

The HIFLD Open portal was shut down in August 2025. We use surviving copies of its layers.

Not used yet, with licenses noted where known: OpenStreetMap / Geofabrik extracts (ODbL), Global Energy Monitor steel tracker (CC BY 4.0), LBNL Queued Up (CC BY 4.0 per a secondary source), ISO queue and price data (ISO terms), EPA FRS/ECHO, USGS Minerals Yearbook, parcels and business registries (terms vary).

## Schema

`data/processed/sites.csv` has one row per candidate site. The main columns:

| Group | Columns |
|---|---|
| Identity | `site_id` (prefix `EIA-` plant ID or `GHGRP-` facility ID), `name`, `asset_type`, `status` |
| Confidence | `confidence` (site grade A–D), `mw_confidence`, `confidence_reason`, `needs_paper_check` |
| Capacity | `capacity_mw_best`, `capacity_basis`, `retired_mw`, `operating_mw_remaining`, `retiring_mw_2026_2030`, `planned_new_mw_same_plant`, `repower_signal` |
| Location | `lat`, `lon`, `state`, `county` (from the source, not yet derived from Census boundaries) |
| Grid | `iso_rto`, `ba_code`, `ba_is_proxy`, `grid_voltage_kv_eia`, `tx_owner_eia`, `nearest_sub_km`, `nearest_sub_name`, `nearest_sub_max_kv`, `max_sub_kv_5km`, `nearest_line_km`, `nearest_line_kv`, `max_line_kv_2km`, `grid_corroborated` |
| Ownership and dates | `operator` (last EIA operator), `owner_current`, `built_year`, `closure_year`, `planned_retirement_year`, `deal_status` |
| Intermittent and industrial | `capacity_factor_2025`, `cf_percentile_in_iso`, `peak_ghg_tco2e`, `ghgrp_last_year` |
| Source IDs | `eia_plant_id`, `ghgrp_id`, `frs_id`, `retrieval_date` |

`asset_type` uses the methodology v1 taxonomy numbers: `1_coal_plant`, `2_aluminum_smelter`, `3_steel_mill`, `4_gas_oil_plant`, `5_nuclear_plant`, `6_pulp_paper_mill`, `7_chemical_chlor_alkali`, `8_refinery`, `9_cement_plant`, `10_auto_heavy_mfg`, `18_wind_congested`, `19_solar_curtailed`.

`status` values: `retired_full`, `retired_partial`, `retiring_planned`, `closure_signal_stopped_reporting`, `idled_per_usgs`, `acquired_in_redevelopment`, `operating_low_cf_proxy`.

### Confidence grades

These adapt the methodology v1 A–D scale to what bulk data can support:

- **A**: MW comes from a regulator or other primary filing.
- **B**: Fully retired plant; the EIA location is corroborated by a HIFLD substation within 2 km or a line within 1 km. MW is retired nameplate, a proxy for transmission capability.
- **C**: Single source, plant partly still operating, or retirement only planned.
- **D**: Closure or curtailment inferred indirectly; MW unknown or not a load measure.

Unknown values are left blank. They never mean zero.

## Setup and rerun

Requires Python 3.11 or later.

```bash
git clone <repo-url> && cd <repo>
python3 -m venv venv
./venv/bin/pip install -r requirements-ci.txt

cd scripts
../venv/bin/python 01_download_eia.py      # ~60 MB
../venv/bin/python 02_download_ghgrp.py    # ~30 MB
../venv/bin/python 03_download_hifld.py    # ~55 MB, paged ArcGIS REST
../venv/bin/python 10_build_sites.py       # ~15 s
../venv/bin/python 20_summarize.py
```

The USGS aluminum PDF is committed. The download scripts skip files that already exist and record each download in `data/raw/MANIFEST.csv`. If a publisher changes a URL (EIA file names carry the month and year), update the URL in the script. The HIFLD checksums may change if the services are updated. Stage 10 writes `data/processed/stage10_snapshot.json`, which hashes source scripts, the raw manifest, curated inputs, and its three output files. Rerun stage 10 after any of those inputs change.

## Outputs

- `data/processed/sites.csv`, `data/processed/sites.geojson`: the v0 dataset.
- `data/processed/provenance.csv`: per-field provenance.
- `data/processed/summary/`:
  - counts and MW by asset type, state, ISO/RTO, grade, status and ISO × asset type;
  - `top_candidates_100mw.csv`;
  - `bundles_500mw.csv`;
  - `zone_totals_retired_full.csv`;
  - `stats.json`.

## Static site (GitHub Pages)

`site/` holds a static, no-build website: hero numbers, an interactive map with filters, five charts, the 500 MW bundles, a sortable top-candidates table, method notes and sources. It uses vendored Leaflet and Chart.js (`site/vendor/`) and draws state outlines only, so it loads no third-party map tiles.

Rebuild the data files and preview locally:

```bash
./venv/bin/python scripts/30_build_site_data.py   # data/processed -> site/data/ (JSON, plus CSV/GeoJSON downloads)
cd site && python3 -m http.server 8000            # open http://localhost:8000
```

Rerun `30_build_site_data.py` after `10_build_sites.py` and `20_summarize.py`, and commit the changed files in `site/data/`.

Release checks run on pull requests and pushes through [.github/workflows/pages.yml](.github/workflows/pages.yml). They use the pinned Python dependencies in `requirements-ci.txt`, validate the committed CSV/GeoJSON and exact provenance, verify the stage-10 source/output snapshot, rebuild stages 20 and 30 from that snapshot in a clean temporary directory, and compare the rebuilt files with checked-in summaries and `site/data/`. The browser suite is a separate CI job. Manual runs stage a validated Pages artifact by default. Deployment requires selecting `publish: true`, running on `main`, and passing the protected `github-pages` environment; only that job receives Pages write and OIDC permissions. Configure required reviewers on that environment before enabling it. No workflow has been run to publish or activate Pages.

## Known limitations

1. **Nameplate is not load.** Retired generator MW measures past injection, not the load a utility will deliver today.
2. **Deal status is unchecked.** Only Hawesville is marked as acquired. Many large retired plants are likely demolished, sold or redeveloped.
3. **Industrial MW is missing.** GHGRP gives location and a closure signal, but no MW. A facility can also stop reporting by dropping below the reporting threshold.
4. **Grid layers are stale or incomplete.** The substation copy is from 2018, and there are no transformer ratings. OSM was not loaded in v0.
5. **Ownership is the last EIA operator**, not the current land owner.
6. **ISO/RTO for industrial sites is a proxy**: the balancing area of the nearest EIA plant within 40 km.
7. **Low capacity factor is a weak curtailment proxy** for wind and solar.
8. **Coverage gaps:** EIA's retired list starts in 2002. Steel, auto and gas-field coverage is thin or absent. County FIPS codes are not derived.

Full list with next steps: [docs/GAPS.md](docs/GAPS.md).

## Roadmap

1. **Baseline:** build a hand-verified gold set, measure recall and precision, and apply the go/no-go criteria from methodology v1 before ranking.
2. **Availability:** check sale and redevelopment status for every grade B site of 100 MW or more, using news, SEC filings, county records and satellite imagery.
3. **Load service:** gather utility load-service evidence (PSC filings, ISO deactivation and reliability studies, queue points of interconnection).
4. **Industrial MW:** use rate cases, special contracts, air permits and paper records for steel, aluminum and paper closures.
5. **Grid layers:** refresh with OSM per-state extracts and the 2025 HIFLD archive snapshot.
6. **Intermittent:** replace the capacity-factor proxy with node prices and ISO curtailment data; screen co-located battery storage as a firming add-on.
7. **Later briefing steps:** rank sites (socio-economic, regulatory, climate, labor, PPA terms), then acquisition, preparation and bundling.
