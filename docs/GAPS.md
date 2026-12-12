# Remaining data and decision gaps

This file tracks work after [Code Review 001](REVIEW-001-RESOLUTION.md). The pipeline fixes make the records and exports more traceable. Physical availability and data-center load service remain unverified. Ranking remains paused as described in [the baseline](BASELINE.md).

## Work before ranking

1. **Build the reference set.** Expand the four positive examples and one negative control with independent closure, location, capacity, ownership, deal, and parcel evidence. Record source dates and definitions. Measure results only within the reviewed sample until it is representative enough for a population estimate. Set go/no-go thresholds with the project owner.
2. **Resolve large-site disposition.** Initial dated source review now covers 306 unique plant IDs. It includes all 303 grade-B retired candidates of at least 100 MW, all 16 featured bundle members (two below 100 MW), and EIA-882. These groups overlap. Follow up on parcel, deed, and current redevelopment evidence. The 303 priority reviews include outcomes recorded as unresolved, retired confirmed, acquired, redevelopment, or operating. `unresolved` records a completed source screen whose disposition remains unclear. It is allowed in illustrative bundles only alongside other eligibility rules. No review outcome alone establishes available land or load service.
3. **Collect utility load-service evidence.** For candidate locations, seek current PSC filings, utility large-load studies, ISO deactivation and reliability studies, queue points of interconnection, transmission-owner confirmation, and transformer/substation records. Keep historical generator rights separate from load rights. Do not rank using nameplate MW as deliverable load.
4. **Establish physical site and project relationships.** Review the 100 m nearby-ID flags against parcels, plant footprints, operating units, planned projects, and source coordinates. Keep EIA IDs intact. A reviewed crosswalk associates Indian Point generator IDs with a physical facility, but the wider dataset still lacks parcel-level deduplication. Coordinate proximity alone is not proof of a shared property.
5. **Improve ownership and site-control coverage.** `operator`, `owner_current`, `site_control_status`, `deal_status`, `utility_territory`, and `load_service_status` describe different evidence. Most ownership and control fields are unknown. Use assessor and deed records, corporate registries, utility service maps, and current project evidence with citations and review dates.
6. **Resolve capacity and closure evidence.** GHGRP cessation is a lead signal because reporting can stop below a threshold. Keep `closure_year` blank without closure evidence. Industrial MW remains unknown unless a filing or other primary record supplies it. Do not infer closure, MW, or load from a reporting gap.
7. **Calibrate renewable leads.** A low 2025 capacity factor is not proof of curtailment. Confirm congestion or curtailment with operator dispatch, nodal prices, and ISO data. Check generation and nameplate cohorts before comparing plants.
8. **Improve geographic and grid evidence.** EIA balancing authority may be proxied only where the output records donor, distance, and match outcome. It is not utility territory. HIFLD lines and substations are old or incomplete and have no transformer ratings. Verify active infrastructure with utility or grid-operator records. County values have not been standardized to Census FIPS.
9. **Expand asset coverage.** The current extract is incomplete for pre-2002 retirements, steel and auto sites, mines, constrained gas, and many industrial closures. Add suitable sources with documented license and coverage. Do not treat absence from the extract as proof that no site exists.
10. **Maintain source and artifact controls.** Download only from permitted sources, preserve manifest digests, archive accepted refreshes, and rebuild stage 10 after raw or curated inputs change. Review changed summaries and map outputs before release. HIFLD's retired portal makes its archived input a special reproducibility dependency.

## Interpretation limits

- The 980 rows are source records. They do not count distinct properties. The one reviewed physical-site association leaves other potential duplicates unresolved.
- The 421 `retired_full` rows are EIA plant IDs. Two have planned additions under the same ID. The other 419 have no same-ID operating or planned additions. The 314-row retired-candidate file applies the `retired_full` status and 100 MW retired-capacity threshold. It includes 312 IDs with `repower_signal=False` and two with `repower_signal=True`. The 19 100 m nearby-ID flags in the 419-ID group and 41 flags across all 980 records identify coordinate proximity for review. Parcel overlap, energized equipment, and available service require separate evidence.
- The 63-row watchlist contains records with at least 100 MW scheduled for retirement during 2026–2030. All 63 have known scheduled MW at or above the threshold. The 23 IDs omitted from the earlier shortlist each had prior unit retirements. Their scheduled retirement total is 14,603.7 MW. Retired-candidate and watchlist views use separate measures and can overlap.
- Bundle examples are deterministic greedy search outputs after documented review and exclusion rules. Singles contain at least 500 MW of retired nameplate. Multisite examples use 50–300 MW records grouped by broad regional area. The pool excludes positive or unknown same-ID repower signals. A dated review with `unresolved` or `retired_confirmed` status is required, together with the other filters. These examples do not identify a common utility, load zone, site control, active interconnection, available capacity, or contracted power.
- Confidence grades reflect evidence types in this pipeline. No calibration currently expresses them as probabilities of accuracy or investability.
- The current snapshot has no verified data-center load-service MW. The 482 MW Hawesville value is reported transmission capability in a filing. The acquisition report describes a sale to an affiliate. Separate evidence is needed for current site control and load availability.
- Location checks are limited. The 977 mapped rows pass coordinate validity rules, which says nothing about distance to a parcel centroid. Baseline comparisons use three external points with differing meanings and cannot establish general location error.
- Provenance completeness validates lineage structure and exact value matches. Source-claim accuracy still requires review.

## Paper-record candidates

Mark affected records with `needs_paper_check` and record what must be retrieved.

- Special industrial power contracts and tariffs for smelters and steel mills, including contracted MW, expiry, and assignability.
- Substation one-line diagrams and transformer nameplates held by utilities or former owners.
- Air-permit files for older industrial sites where furnaces or potline sizes could support a documented estimate.
- Deed books, assessor files, easements, and parcel maps for sites without reliable online records.
- Older annual reports and local archives that may document closure dates and site disposition.
