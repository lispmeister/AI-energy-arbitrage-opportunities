# Code review 001 — Stranded energy site pipeline and GitHub Pages

**Reviewed December 12, 2026** · [Repository](README.md) at `6cc8c2a` · [Public explorer](https://lispmeister.github.io/AI-energy-arbitrage-opportunities/)

**Keep v0 in collection and validation before ranking sites for acquisition.** The 980 records are useful research leads. The pipeline counts source identifiers as physical sites, misses upcoming retirements and presents inferred dates as closures. The five 500 MW bundles illustrate historical nameplate totals. All 16 members still need sale, redevelopment and utility load-service checks.

The static site is a good fit for this dataset. Relative asset paths, locally hosted libraries and downloadable CSV and GeoJSON files make it straightforward to inspect and reproduce the release. All 14 public files checked matched the repository. The most important fixes concern the meaning of the underlying records and how the page communicates uncertainty.

[Data collection](#data-collection-and-interpretation) · [Grid calculations and bundles](#grid-calculations-bundling-and-reproducibility) · [GitHub Pages](#github-pages-and-the-browser) · [Implementation order](#verification-and-release-sequence) · [Supporting records](#supporting-records)

## Data collection and interpretation

### 1. High — different plant IDs can occupy the same property

[Plant aggregation](scripts/10_build_sites.py#L55) · [Retirement test](scripts/10_build_sites.py#L83) · [Retired pool](scripts/20_summarize.py#L47) · [Headline](site/assets/app.js#L90)

Operating and planned capacity are looked up only by the retired plant ID. The page then describes 419 records as having “nothing left on site.” I compared their coordinates with the October 2026 EIA-860M Operating and Planned sheets. **19 retired records have another operating or planned plant ID within 100 m**, including **11 of the 119 at or above 500 MW**, representing 8,473.5 MW of retired nameplate. Of the 419, three lacked coordinates. Examples include the following.

| Retired record | Other EIA record | Reported coordinates |
|---|---|---|
| L V Sutton Steam, EIA-2713, 762.9 MW | L V Sutton Combined Cycle, EIA-58697, 851 MW operating | Identical |
| Wabash River, EIA-1010, 868.3 MW | Wabash Valley Power IGCC, EIA-57842, 192 MW operating | Identical |
| Meramec, EIA-2104, 1,041 MW | Castle Bluff Energy Center, EIA-67576, 648 MW planned | Identical |

Retired records can also double-count a location. [Indian Point 2](data/processed/sites.csv#L324) and [Indian Point 3](data/processed/sites.csv#L571) both qualify as 500 MW singles, about 10 m apart. The [NRC describes the shared Indian Point Energy Center](https://www.nrc.gov/facilities-safety/facility-finder/decommissioning/power-reactor/indian-point-unit-1).

**Recommendation.** Preserve source IDs. Add a reviewed physical-site crosswalk, flag nearby operating or planned projects across all IDs, and check parcel and interconnection evidence before merging or excluding records. Count distinct confirmed sites separately. Until then, label the 419 as retired plant IDs with no operating or planned units under the same ID.

[The proximity check found 20 matches across 19 retired records](#nearby-operating-and-planned-plants). I chose 100 m for a diagnostic screen using great-circle distance and the first coordinate per plant ID. Shared coordinates warrant investigation and do not establish parcel identity or available service.

### 2. High — a previous retirement hides future retirements from the watchlist

[Status selection](scripts/10_build_sites.py#L80) · [CSV selection](scripts/20_summarize.py#L16) · [Table selection](site/assets/app.js#L352) · [Table description](site/index.html#L119)

Once 50 MW have retired, any remaining generation makes a plant `retired_partial`. Both versions of the shortlist exclude it regardless of future retirements. **23 plants with 14,603.7 MW scheduled to retire in 2026–2030** are missing from the stated 100 MW watchlist. For 14 of those, the scheduled MW equal all recorded remaining MW. [Lake Catherine](data/processed/sites.csv#L23) has 199.5 MW retired and 552.5 MW still operating, all scheduled to retire. The popup emphasizes 2013.

**Recommendation.** Track past retirements, planned retirements and remaining operation independently. Publish separate retired and watchlist views. Apply the 100 MW cutoff to the applicable measure, show first and last planned years, and export the same eligibility flags to the browser. Keep future MW out of retired totals. [See the 23 omitted records](#planned-retirements-missing-from-the-watchlist). The existing `planned_retirement_year` is the earliest planned year.

### 3. High — the dataset presents a reporting gap as a closure date

[Industrial inference](scripts/10_build_sites.py#L136) · [Field assignment](scripts/10_build_sites.py#L148) · [Popup](site/assets/app.js#L221)

All 154 stopped-reporting records have `closure_year = ghgrp_last_year + 1`. The [Ashland coke plant example](data/processed/sites.csv#L702) gets 2012 from a 2011 last report. The popup says “Closed” for this estimate and for 231 partly operating plants whose dates refer to retired units. The status caveat does not fix a date consumed directly from the CSV.

**Recommendation.** Leave actual closure blank pending evidence. Preserve last reporting year and, if useful, a separately named first missing year. Show “Most recent unit retirement” for past unit events, “Last EPA report” for reporting stops and a separate planned date. Require a traceable closure source for a confirmed closure.

### 4. High — the 329 GW headline mixes different capacity measures

[Total](scripts/20_summarize.py#L60) · [Hero](site/assets/app.js#L88) · [Map](site/assets/app.js#L246) · [Chart labels](site/assets/app.js#L305) · [Disclaimer](site/index.html#L45)

| What the code adds | Records | MW |
|---|---:|---:|
| Retired nameplate, including partial retirements | 652 | 274,759.0 |
| Planned retirement nameplate | 48 | 30,354.1 |
| Operating wind and solar nameplate | 124 | 23,594.9 |
| Transmission capability at an acquired smelter | 1 | 482.0 |
| Unknown capacity | 155 | Unknown |

The arithmetic reproduces 329,190 MW. The page calls it nameplate and describes it as retired generation. The 175,004 MW subset is also a historical measure. Neither calculation proves a utility will serve a load. An Idaho-only filter shows 0.0 GW even though the only matching record has no MW value.

**Recommendation.** Put the number of records and coverage first. Split MW by basis throughout the hero, chart axes, totals and downloads, with a separate field for evidenced load service. Use a missing-aware sum, show “MW unknown” if none are known and include an unknown band in the size chart. Describe renewables as low-output leads. Preserve acquired examples as references outside an availability subtotal.

### 5. High — geography drops 89 records and overstates the meaning of a zone

[Proxy join](scripts/10_build_sites.py#L240) · [Summaries](scripts/20_summarize.py#L9) · [Zone key](scripts/20_summarize.py#L17) · [Zone totals](scripts/20_summarize.py#L55)

The nearest-neighbor tree includes plants with missing balancing authorities. A plant can match itself. The proxy flag records an attempt even if no value is found. Of 86 flagged rows with empty codes, **81 have a plant with a nonblank code within 40 km** in the same source. The provenance file contains 84 literal `nan` codes, including [Beluga](data/processed/provenance.csv#L238).

The [ISO summary](data/processed/summary/by_iso_rto.csv) totals 891 records. Grouping omits 89 missing keys carrying 17,259.7 MW. The [retired zone totals](data/processed/summary/zone_totals_retired_full.csv) cover 346 of 419, omitting 73 records with 17,026.6 MW. The web chart retains an Unmapped category.

**Recommendation.** Index only valid source codes and coordinates. Store donor ID, distance and match outcome. Apply proxies only to explicitly eligible records. Include an Unmapped group in every summary and keep unknown or proxy-only geography out of confirmed bundles. An ISO-wide match plus a 150 km radius establishes a regional example. A common utility or actual load zone needs separate evidence.

### 6. High — the published per-field provenance claim fails a coverage test

[Source registry](scripts/10_build_sites.py#L19) · [Renewable mapping](scripts/10_build_sites.py#L196) · [Provenance writer](scripts/10_build_sites.py#L291) · [Method claim](site/index.html#L151)

I counted 32,316 nonblank cells after trimming whitespace and excluding the primary key. **20,174 (62.4%)** have a matching value and populated source, source file, retrieval date and confidence. This includes derived fields in the denominator. Coverage is a structural check only. It cannot certify source accuracy. All 124 renewable rows lack entries for status, asset type, grid voltage, operating MW and planned MW. Capacity factor depends on both 923 generation and 860M capacity, but the provenance lists only 923.

The [four Hawesville entries](data/processed/provenance.csv#L16449) lack source files and retrieval dates. The [Big Rivers filing](https://psc.ky.gov/pscscf/2026%20cases/2026-00115/20260414_Big%20Rivers%20Electric%20Corporation%20Contract%20Filing.pdf#page=1) supports the 482 MW figure. [Century’s SEC disclosure](https://www.sec.gov/Archives/edgar/data/949157/000162828026032094/R11.htm) describes the sale to an affiliate. The committed [USGS row](data/processed/provenance.csv#L17418) also lacks its date despite a manifest entry.

**Recommendation.** Generate values and provenance from the same field definitions. Give derived fields a rule version and input references. Key manual evidence by stable ID, retain primary URLs and page references, and separate build time from source dates. Validate coverage and exact values before publishing. Offer a field-level evidence download alongside the current site-level source names.

## Grid calculations, bundling and reproducibility

### 7. High — line distances use vertices, so grade decisions can be wrong

[Vertex extraction](scripts/10_build_sites.py#L215) · [Distance and voltage queries](scripts/10_build_sites.py#L234) · [Grades](scripts/10_build_sites.py#L252)

A long transmission segment can run straight through a site with no vertex nearby. A test line centered on Gadsden produced 4.61 km and no voltage within 2 km. I also compared the 977 mappable records with the same 74,553 downloaded lines using point-to-segment distance in a local metric approximation. **35 cross the 1 km threshold, 22 would gain grid corroboration and two fully retired sites would move from C to B** under the current proximity rule. [Sabrooke](data/processed/sites.csv#L131) goes from 1.14 to about 0.25 km and [Gaylord Container Antioch](data/processed/sites.csv#L609) from 1.16 to about 0.94 km. The maximum voltage within 2 km increases or becomes known for 42 records.

**Recommendation.** Use a spatial index to shortlist segments, calculate point-to-line distances in a suitable metric projection and grade before rounding. Keep feature IDs, dates and reported status. The input also includes inactive, proposed and unknown-status lines. Separate geographic corroboration from evidence of energized infrastructure.

The comparison flagged 163 records with a distance reduction over 100 m, a crossing of the 1 km threshold or an increase in known maximum voltage. The two potential grade changes involve HIFLD lines 156855 and 302007, respectively. I scaled longitude by the cosine of site latitude and used a 6,371 km sphere. Estimates use the repository’s simplified geometry and all statuses. Verify borderline cases using full geometry before changing production grades. The source and query parameters are in the [raw manifest](data/raw/MANIFEST.csv#L7) and [HIFLD downloader](scripts/03_download_hifld.py#L6).

### 8. High — bundle selection needs stable rules and a deal-status check

[Zone and anchor selection](scripts/20_summarize.py#L26) · [Export](scripts/20_summarize.py#L47) · [Bundle cards](site/assets/app.js#L256)

The five small-site cards reproduced. The separate “any size” export sorts only by member count and takes 30. All 30 published rows are singles. Rebuilding with the same input changed 29 selections. The anchor need not be selected. [Row 21](data/processed/summary/bundles_500mw.csv#L21) lists Muskingum River as the anchor of a one-member W H Sammis bundle with a 137 km spread. An input with no feasible bundle raised `KeyError: 'n_sites'`. The UI also tries to fit bounds around an empty bundle list.

None of the 16 featured members has a checked deal status. [Detroit’s land transaction report](https://detroitmi.gov/sites/detroitmi.localhost/files/2019-11/Micheal%20Kelly%20and%20FCA%20Project.pdf#page=5) documents a Conner Creek land swap for the FCA project. This is a reason for parcel review. Excluding [Conners Creek](data/processed/sites.csv#L240) as a sensitivity test leaves **411.4 MW** of the displayed MISO group’s 686.8 MW. Other MISO combinations may still clear the threshold.

**Recommendation.** Separate singles from multisite results. Require an anchor member or explicitly define an external search center. Export the anchor ID and radius, sort with explicit tie-breakers ending in stable IDs and return a typed empty result. Label the search as illustrative and greedy. Review all 16 featured members first, including Central Energy Plant and Pawtucket Power Associates, which fall below 100 MW. Then finish the checks for all 303 grade B records at or above 100 MW. Track site control, utility territory, load-service evidence and redevelopment separately. No bundle should imply contracted power.

### 9. Medium — identical input files can yield different grid values

[Nearest features](scripts/10_build_sites.py#L227) · [Unpinned environment](README.md#L102)

With all input hashes matching, 44 nearest-line voltages and one substation name differed. For every voltage difference the old and new values were among exactly tied nearest vertices within numerical tolerance. The substation names came from two features with identical coordinates. Fifteen changed voltages appear in the top-candidates download.

**Recommendation.** Collect ties explicitly, distinguish ambiguous voltage from unknown voltage, and use stable feature IDs for any displayed representative. Pin the tested environment and add explicit secondary keys to summary sorts. Compare keyed data in tests and test output ordering separately.

### 10. Medium — interrupted or incomplete downloads can be accepted as complete

[File cache](scripts/common.py#L36) · [ArcGIS paging](scripts/common.py#L50) · [Manifest replacement](scripts/common.py#L20)

I reproduced three failure paths using mocked responses. An interrupted transfer left a seven-byte file that the next call reused. A short page with `exceededTransferLimit=true` stopped pagination. A later HTTP 200 response carrying an ArcGIS error led to a successful manifest entry for a partial layer. The current snapshot matched all checksums. These are risks for later refreshes.

**Recommendation.** Write to a temporary file, validate schema, archive integrity, counts, distinct IDs and expected digest, then atomically replace the cache and manifest. Check error payloads, follow the service’s paging contract, reconcile a count or ID listing, and retry transient failures with bounded backoff and `Retry-After`. Record query parameters and keep snapshots when publishers replace files. See [Esri’s feature-service query reference](https://developers.arcgis.com/rest/services-reference/enterprise/query-feature-service-layer/).

### 11. Medium — unknown inputs can change eligibility

[Capacity parsing](scripts/10_build_sites.py#L51) · [Renewable cohort](scripts/10_build_sites.py#L167) · [Repower flag and dates](scripts/10_build_sites.py#L274)

A missing or nonnumeric nameplate becomes zero, allowing an operating generator to disappear from the retirement test. A missing planned-capacity field also becomes a negative repower signal. I found no missing nameplate in this 860M workbook. The renewable calculation combines full-plant 2025 generation with a subset of October 2026 operating units commissioned by 2024. The sets can diverge after additions, retirements or uprates.

**Recommendation.** Use unit presence to determine operating status, validate capacities explicitly and keep unknown separate from confirmed absence. Align renewable generation and capacity to the same calendar year and units. Test a midyear expansion and a plant with unknown capacity. Distinguish the build date from source retrieval. Clean placeholder values such as the 25 space-only EIA voltages before creating JSON.

## GitHub Pages and the browser

### 12. High — the map reports records it cannot locate

[GeoJSON writer](scripts/10_build_sites.py#L309) · [Marker rendering](site/assets/app.js#L206) · [Filter count](site/assets/app.js#L246) · [Pin action](site/assets/app.js#L393)

The initial count is 980 but there are 977 point features and markers. The three missing locations carry 788.2 MW. [AES Greystone](site/data/top_candidates_100mw.csv#L327) and [Geismar Plant](site/data/top_candidates_100mw.csv#L350) have nonfunctional map pins. Only latitude is checked, so a future latitude-only row can emit invalid JSON or break map rendering. The default 1,440 px view contained 970 marker centers. After I located Mystic and then selected Hawaii, all four matches remained offscreen. With Idaho selected, opening a MISO card displayed Michigan markers while the counter and charts still described Idaho. Reset kept the bundle overlay.

**Recommendation.** Share a finite, in-range coordinate predicate across exports, hero, map and table. Preserve unmappable records using null geometry or explicitly label the mapped subset. Report matches, mapped rows and missing locations separately. Disable unavailable pins with a reason. Fit selected states, provide context outside the contiguous US and make bundle focus an explicit view with a clear reset.

### 13. Medium — mobile clipping hides the evidence users need

[Popup setup](site/assets/app.js#L212) · [Mobile dimensions](site/assets/style.css#L134) · [Navigation](site/assets/style.css#L18)

At 390 × 844, the Mystic popup measured 637 px inside a 520 px map. The explanation and sources were clipped. At 320 px the popup was 705 px high, the nav links had zero layout width and the document was 348 px wide. To reproduce, open the first pin in the top-candidates table at a 390 px viewport and try to reach the source links in the popup.

**Recommendation.** Use a scrollable, height-constrained popup or a mobile detail panel. Collapse the navigation into a labeled menu. Test the longest names in both themes and verify that the source links are reachable without manipulating the map.

### 14. Medium — keyboard users lack an equivalent exploration path

[Filter controls](site/index.html#L55) · [Chart canvases](site/index.html#L107) · [Chip state](site/assets/app.js#L145) · [Sortable table](site/assets/app.js#L354)

Canvas markers cannot be tabbed through, and the table offers only 354 top candidates. Sorting is click-only. Chip state is conveyed through CSS, the state selector lacks an associated label and the chart data has no text equivalent.

**Recommendation.** Provide a filter-linked results list for all records with accessible details. Use buttons inside sortable headers with `aria-sort` on the active header, `aria-pressed` for chips, labels for controls, and a live count. Offer chart data tables, honor reduced motion across the page, and test keyboard traversal.

### 15. Medium — stale artifacts can go live without detection

[Example workflow](docs/pages.yml.example#L8) · [Build metadata](scripts/30_build_site_data.py#L77) · [Hardcoded counts](site/index.html#L7) · [Bundle copy](site/assets/app.js#L257) · [Startup](site/assets/app.js#L56)

The public site responded and matched the checkout. This revision contains only a manual workflow example, so the actual publishing configuration cannot be inferred. The example uploads existing files without checking their relationship to processed inputs. The site builder mixes the latest CSV with previously saved summaries. The HTML metadata and filter label hardcode counts. The bundle introduction hardcodes the number of single sites, the number of zones and a claim about which sites sell first. A simulated 404 for the outline file left even the hero metrics, bundles and table blank.

**Recommendation.** Run a read-only build and validation job against the committed snapshot. Recompute summary and site artifacts in a clean directory, verify copy hashes and counts, render narrative counts from data and record separate input and build revisions. Generate a new artifact only after passing tests. Keep deployment permissions in a dedicated protected job. The current [GitHub Pages workflow guide](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages) illustrates this split. Keep manual release control if desired. Load optional assets independently, preserve the table and downloads on map failure, and add error/retry states.

## Verification and release sequence

1. **Correct evidence semantics first.** Test co-located IDs, overlapping retirement periods, missing MW, reporting stops and field provenance. Require one documented meaning per displayed value.
2. **Reconcile the calculations.** Test a segment crossing, tie cases, missing authorities, a zero-bundle input, repeated builds and stable candidate IDs. Require every summary to reconcile to its stated population before rounding.
3. **Check the release.** Run project-subpath browser tests at 320, 390 and desktop widths with keyboard actions, unavailable coordinates, isolated states, bundle focus, downloads and failed optional requests. Check in source versions and record how the state outlines were generated.
4. **Validate before ranking.** Establish the hand-verified reference set and measure recall, precision, location accuracy, duplicates, ownership and deal status. Keep evidence of utility load service separate from historical generator rights.

## Verification scope and limits

I reran the three public-data downloads and stages 10, 20 and 30 in temporary copies. All six fetched data files plus the committed USGS PDF matched their SHA-256 values. Python 3.14.6, pandas 3.1.2, NumPy 2.5.5 and SciPy 1.18.1 reproduced the 980 IDs, the aggregate figures, the top-table membership and all five displayed bundles. A second summary run with pandas 2.2.3 also exposed selection drift. I excluded the intentionally variable build time and the missing Git metadata in the temporary copy from data comparisons.

I compared 14 public HTML, asset, data and download files byte-for-byte and exercised the matching local files in Chromium 151 under the project path. Source checks included the Kentucky filing, Detroit land transaction and Indian Point documentation. This was a code and data-quality review. Parcel control, load feasibility, other browsers, GitHub repository settings and the complete deal history remain unverified. The review left the pipeline, datasets, settings and deployment unchanged.

## Supporting records

### Nearby operating and planned plants

The [October 2026 EIA-860M workbook](data/raw/MANIFEST.csv#L3) supplied both sets of plant coordinates. The table shows every match within the 100 m review radius. Distances are estimates based on the reported coordinates. Chalk Point Steam matched two other IDs and counts once toward the 19 flagged retired plants.

| Retired plant | State | Retired MW | Nearby plant | Sheet | Nearby MW | Distance (m) |
|---|---|---:|---|---|---:|---:|
| Meramec (EIA-2104) | MO | 1041.0 | Castle Bluff Energy Center (EIA-67576) | Planned | 648.0 | 0.0 |
| Michoud (EIA-1409) | LA | 959.2 | New Orleans Power (EIA-60928) | Operating | 131.6 | 0.0 |
| Wabash River (EIA-1010) | IN | 868.3 | Wabash Valley Power IGCC (EIA-57842) | Operating | 192.0 | 0.0 |
| Inland Empire Energy Center (EIA-55853) | CA | 819.0 | Menifee Power Bank (EIA-66494) | Operating | 680.0 | 58.5 |
| Salem Harbor (EIA-1626) | MA | 805.1 | Salem Harbor Power Development LP (EIA-60903) | Operating | 798.2 | 86.2 |
| L V Sutton Steam (EIA-2713) | NC | 762.9 | L V Sutton Combined Cycle (EIA-58697) | Operating | 851.0 | 0.0 |
| Chalk Point Steam (EIA-65285) | MD | 728.0 | Chalk Point Power (EIA-1571) | Operating | 1825.0 | 0.0 |
| Chalk Point Steam (EIA-65285) | MD | 728.0 | NRG Chalk Point CT (EIA-61890) | Operating | 94.0 | 0.0 |
| Pirkey (EIA-7902) | TX | 721.0 | Hallsville (EIA-68417) | Planned | 450.0 | 0.0 |
| F J Gannon (EIA-646) | FL | 617.0 | H L Culbreath Bayside Power Station (EIA-7873) | Operating | 2293.7 | 4.6 |
| Dickerson (EIA-65284) | MD | 588.0 | Dickerson Power (EIA-1572) | Operating | 326.0 | 0.0 |
| Montrose (EIA-2080) | MO | 564.0 | Beavertail Solar (EIA-68917) | Planned | 400.0 | 73.7 |
| Delta (MS) (EIA-2051) | MS | 225.0 | Delta Solar Plant (EIA-68028) | Planned | 80.0 | 77.1 |
| Kearny (EIA-303) | CA | 161.5 | Kearny North Energy Storage (EIA-64612) | Operating | 10.0 | 81.3 |
| Sutherland (EIA-1077) | IA | 156.6 | Marshalltown (EIA-1068) | Operating | 189.0 | 7.5 |
| Westport (EIA-1560) | MD | 121.5 | Wheelabrator Baltimore Refuse (EIA-10629) | Operating | 64.5 | 9.5 |
| ACE Cogeneration Facility (EIA-10002) | CA | 108.0 | Argus Cogen Plant (EIA-10684) | Operating | 62.5 | 89.5 |
| Magnolia (EIA-375) | CA | 87.6 | Magnolia Power Project (EIA-56046) | Operating | 387.6 | 66.5 |
| Huron (EIA-3344) | SD | 57.9 | Bob Glanzer Generating Station (EIA-65295) | Operating | 69.0 | 0.0 |
| Mojave Cogen (EIA-10850) | CA | 57.1 | US Borax (EIA-50115) | Operating | 48.2 | 96.8 |

### Planned retirements missing from the watchlist

These [site records](data/processed/sites.csv) have `status = retired_partial` and at least 100 MW scheduled for retirement during 2026–2030. All are absent from the [published shortlist](site/data/top_candidates_100mw.csv). The year refers to the first planned retirement. The final column shows planned additions under the same EIA plant ID.

| Plant | State | Operating MW | Scheduled retirement MW | First year | Planned additions MW |
|---|---|---:|---:|---:|---:|
| Sherburne County (EIA-6090) | MN | 1704.0 | 1704.0 | 2026 | 0.0 |
| Baldwin Energy Complex (EIA-889) | IL | 1259.6 | 1259.6 | 2027 | 0.0 |
| Comanche (CO) (EIA-470) | CO | 1252.8 | 1252.8 | 2026 | 0.0 |
| AES Alamitos LLC (EIA-315) | CA | 1115.0 | 1115.0 | 2026 | 0.0 |
| Little Gypsy (EIA-1402) | LA | 1002.9 | 1002.9 | 2029 | 0.0 |
| R M Schahfer (EIA-6085) | IN | 1105.0 | 847.0 | 2026 | 448.3 |
| Eddystone Generating Station (EIA-3161) | PA | 861.6 | 782.0 | 2026 | 0.0 |
| Herbert A Wagner (EIA-1554) | MD | 773.7 | 773.7 | 2029 | 0.0 |
| Johnsonville (EIA-3406) | TN | 1676.0 | 680.0 | 2028 | 0.0 |
| South Oak Creek (EIA-4041) | WI | 641.6 | 641.6 | 2027 | 1181.5 |
| Newton (EIA-6017) | IL | 617.4 | 617.4 | 2027 | 0.0 |
| Lake Catherine (EIA-170) | AR | 552.5 | 552.5 | 2027 | 0.0 |
| Michigan City (EIA-997) | IN | 540.0 | 540.0 | 2028 | 0.0 |
| Clinch River (EIA-3775) | VA | 475.0 | 475.0 | 2030 | 0.0 |
| Waterford 1 & 2 (EIA-8056) | LA | 486.5 | 445.5 | 2028 | 0.0 |
| Cherokee (EIA-469) | CO | 1006.4 | 380.8 | 2028 | 0.0 |
| Blue Lake (EIA-8027) | MN | 362.0 | 332.6 | 2029 | 0.0 |
| Scattergood (EIA-404) | CA | 876.0 | 326.4 | 2029 | 0.0 |
| AES Huntington Beach LLC (EIA-335) | CA | 218.0 | 218.0 | 2026 | 0.0 |
| Cunningham (EIA-2454) | NM | 444.2 | 190.4 | 2027 | 0.0 |
| Plant X (EIA-3485) | TX | 190.4 | 190.4 | 2027 | 0.0 |
| Bayboro (EIA-627) | FL | 170.1 | 170.1 | 2026 | 0.0 |
| Weleetka (EIA-2966) | OK | 110.0 | 106.0 | 2030 | 0.0 |
