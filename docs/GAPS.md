# Remaining data and decision gaps

This file tracks work after [Code Review 001](REVIEW-001-RESOLUTION.md). The pipeline fixes make the records and exports more traceable. They do not establish that a site is physically available or can serve a data-center load. Ranking remains paused as described in [the baseline](BASELINE.md).

## Work before ranking

1. **Build the reference set.** Expand the four positive examples and one negative control with independent closure, location, capacity, ownership, deal, and parcel evidence. Record source dates and definitions. Measure results only within the reviewed sample until it is representative enough for a population estimate. Set go/no-go thresholds with the project owner.
2. **Resolve large-site disposition.** Complete dated source review for every grade-B site with at least 100 MW. The current review covers 306 plant IDs, which includes the original 303 large grade-B review targets and 16 featured bundle members, including two below 100 MW and EIA-882. Reviews may find unresolved or retirement-confirmed status. Neither outcome proves available land. Obtain parcel, deed, and current redevelopment checks before treating an asset as controllable.
3. **Collect utility load-service evidence.** For candidate locations, seek current PSC filings, utility large-load studies, ISO deactivation and reliability studies, queue points of interconnection, transmission-owner confirmation, and transformer/substation records. Keep historical generator rights separate from load rights. Do not rank using nameplate MW as deliverable load.
4. **Establish physical site and project relationships.** Review the 100 m nearby-ID flags against parcels, plant footprints, operating units, planned projects, and source coordinates. Keep EIA IDs intact. A reviewed crosswalk associates Indian Point generator IDs with a physical facility, but the wider dataset still lacks parcel-level deduplication. Coordinate proximity alone is not proof of a shared property.
5. **Improve ownership and site-control coverage.** `operator`, `owner_current`, `site_control_status`, `deal_status`, `utility_territory`, and `load_service_status` describe different evidence. Most ownership and control fields are unknown. Use assessor and deed records, corporate registries, utility service maps, and current project evidence with citations and review dates.
6. **Resolve capacity and closure evidence.** GHGRP cessation is a lead signal because reporting can stop below a threshold. Keep `closure_year` blank without closure evidence. Industrial MW remains unknown unless a filing or other primary record supplies it. Do not infer closure, MW, or load from a reporting gap.
7. **Calibrate renewable leads.** A low 2025 capacity factor is not proof of curtailment. Confirm congestion or curtailment with operator dispatch, nodal prices, and ISO data. Check generation and nameplate cohorts before comparing plants.
8. **Improve geographic and grid evidence.** EIA balancing authority may be proxied only where the output records donor, distance, and match outcome. It is not utility territory. HIFLD lines and substations are old or incomplete and have no transformer ratings. Verify active infrastructure with utility or grid-operator records. County values have not been standardized to Census FIPS.
9. **Expand asset coverage.** The current extract is incomplete for pre-2002 retirements, steel and auto sites, mines, constrained gas, and many industrial closures. Add suitable sources with documented license and coverage. Do not treat absence from the extract as proof that no site exists.
10. **Maintain source and artifact controls.** Download only from permitted sources, preserve manifest digests, archive accepted refreshes, and rebuild stage 10 after raw or curated inputs change. Review changed summaries and map outputs before release. HIFLD's retired portal makes its archived input a special reproducibility dependency.

## Interpretation limits

- The 980 rows are source records, not 980 distinct properties. The one reviewed physical-site association does not resolve other potential duplicates.
- The 421 `retired_full` rows are EIA plant IDs. Of these, 419 have no same-ID operating or planned additions. There are 19 100 m flags in that 419-row subset and 41 such flags across the full 980 records. The screen does not prove parcel overlap, energized equipment, or available service.
- The 314 retired candidates and 63-row watchlist use separate measures and can overlap. Twenty-three watchlist rows lack a known 100 MW scheduled-retirement figure. Eligibility is a lead screen.
- Bundle examples are deterministic greedy search outputs after documented review and exclusion rules. They group retired nameplate by broad regional area. They do not establish common utility, load zone, site control, active interconnection, available capacity, or contracted power.
- Confidence grades reflect evidence types in this pipeline. They are not calibrated probabilities of accuracy or investability.
- There is no verified data-center load-service MW in the current snapshot. The 482 MW Hawesville value is reported transmission capability in a filing, and the acquisition report concerns a sale to an affiliate. Neither establishes current site control or load availability.
- Location checks are limited. The 977 mapped rows pass coordinate validity rules, which says nothing about distance to a parcel centroid. Baseline comparisons use three external points with differing meanings and cannot establish general location error.
- Provenance completeness validates lineage structure and exact value matches. It does not validate the underlying source claim.

## Paper-record candidates

Mark affected records with `needs_paper_check` and record what must be retrieved.

- Special industrial power contracts and tariffs for smelters and steel mills, including contracted MW, expiry, and assignability.
- Substation one-line diagrams and transformer nameplates held by utilities or former owners.
- Air-permit files for older industrial sites where furnaces or potline sizes could support a documented estimate.
- Deed books, assessor files, easements, and parcel maps for sites without reliable online records.
- Older annual reports and local archives that may document closure dates and site disposition.
