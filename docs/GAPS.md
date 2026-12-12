# Known gaps after v0 and what v1 of the sweep should do

1. **Deal / redevelopment status unchecked** for all but one site. Many large retired plants since 2002 are likely demolished, sold, or reused (e.g. new gas units, converter stations, data-center projects). Next: news + SEC + county permit check for every grade-B site >= 100 MW.
2. **Nameplate is not load capacity.** Retired generator MW measures injection history. Deliverable load needs utility large-load studies. Next: PSC filings, ISO deactivation/reliability studies, queue POI entries at the same substation.
3. **Industrial MW unknown.** GHGRP gives location and a closure signal, not MW. Next: utility rate cases, PSC contracts, air permits (furnace / potline sizes); paper records (see below).
4. **GHGRP closure signal is noisy.** A facility can stop reporting by dropping below the threshold. Next: cross-check with WARN, ECHO active flags, press.
5. **Grid layers stale.** HIFLD substations copy is from 2018; no transformer ratings. Next: OSM substations via per-state Geofabrik extracts (US file is 11.5 GB), DataLumos 2025 snapshot.
6. **Ownership** = EIA operator only; no parcel or registry match yet. Next: county parcels for top sites, Secretary of State lookups.
7. **Steel and auto coverage thin.** GHGRP misses facilities below threshold and pre-2010 closures. Next: GEM steel tracker (CC BY 4.0, needs form download), USGS Minerals Yearbook, WARN.
8. **Intermittent proxy is crude.** Low capacity factor can mean poor resource, outages or curtailment. Next: ERCOT/SPP node prices and dispatch data, CAISO daily curtailment, LBNL WEP tool.
9. **County FIPS not derived** (county names come from sources). Next: TIGER point-in-polygon.
10. **Pre-2002 retirements absent** (EIA-860M retired tab starts 2002).

## Paper-record gaps (candidates for funded digitization)
- Special industrial power contracts and tariffs for smelters/steel mills (state PSC records centers): contract MW, expiry, assignability.
- Substation one-line diagrams and transformer nameplates at retired plants (utilities, former owners): turns nameplate proxy into measured capacity.
- Air permit paper files for pre-2000 industrial sites (state environmental agencies): furnace and potline sizes -> MW estimates.
- County deed and assessor records for top candidate sites not online: ownership chain, acreage, easements.
- Pre-EDGAR annual reports and local newspapers: closure dates and context for pre-2002 closures.
