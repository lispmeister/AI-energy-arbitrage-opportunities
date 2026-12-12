# Reference baseline validation

This is a small, deliberately readable reference set for validating detection before ranking. `data/reference/baseline_sites.csv` contains four independently documented closed facilities (coal, nuclear and aluminum) and one operating facility with a future retirement date as a negative control. Facilities were selected from official NRC, EPA and EIA histories based on recognizable examples across distinct categories, without first checking whether they appeared in this repository's current output. They are a convenience sample, not a random sample.

`data/reference/provenance.csv` records provenance for each populated evidence field and is checked by the validator for value and source-date consistency. `source_date` is the publication/adoption date when available; retrieval date is separately recorded as 2026-12-12. Blank source dates mean the page did not identify a publication date. Blank values are unknown, not zero. MW is included only when the cited source reports a figure and is not an estimate of available load. Reference owner and deal outcomes are not established in this first cut.

## Run

The validator uses only the Python standard library and reads the current processed CSV dynamically:

```sh
python3 scripts/22_validate_baseline.py
python3 -m unittest tests/test_baseline_validation.py
```

It matches exact normalized facility names or declared aliases. A reference is detected as a closed site only when a matching pipeline row has `status=retired_full`. Recall is detected positive facilities divided by positive references. “Reference-sample precision” is detected positive facilities divided by all detected references, including negative controls; it is undefined as an estimate beyond this tiny sample. These small-sample counts are shown as fractions; they should not be read as global precision or recall estimates. Facility-level matching is not equivalent to unique physical-site matching.

The report also prints current matched-row coverage for state, coordinates, capacity, current owner and deal status; duplicate source identifiers; pairs within 100 m; and point-to-point separation when independently sourced reference coordinates exist. The distance is the nearest matching pipeline row for each reference. Point meanings differ, so the script intentionally does not average them into an accuracy score. The 100 m proximity check is a diagnostic only: it neither proves nor refutes a shared parcel. Multi-unit facilities may yield multiple plant rows, as with Indian Point. That is an identifier-versus-physical-site issue, not automatically a duplicate error. Pipeline deal-status counts retain `not_checked` and `unresolved` as separate values; neither is treated as an outcome.

## Independent location checks

Three matched references have coordinate checks from sources outside the EIA production coordinates:

- **Navajo Generating Station:** EPA's [2015 permit application](https://downloads.regulations.gov/EPA-R09-OAR-2016-0026-0007/attachment_1.pdf#page=2) gives 36.903135, -111.390242 for the facility location. The current pipeline point is about **227 m** away. This is the closest-point distance between the EPA-stated facility location and the plant record.
- **Indian Point:** NOAA's [incident record](https://incidentnews.noaa.gov/incident/8929) gives approximate coordinates for an incident at the named power plant (converted from 41°16.23′ N, 73°57.26′ W). The nearest pipeline point is about **137 m** away. NOAA labels these coordinates approximate; they are an incident location, not a surveyed plant centroid.
- **San Onofre:** the California Water Board's [NPDES order](https://www.waterboards.ca.gov/sandiego/board_decisions/adopted_orders/2023/r9_2023_0011_2.pdf#page=1) gives discharge point 002 at 33°20′55.8″ N, 117°34′13.5″ W (converted to decimal degrees). The pipeline plant point is about **2,646 m** away. This is a permitted ocean outfall, not the plant centroid, so it is only a facility-associated point check and should not be read as a plant-coordinate error.

The coordinates and point definitions are stored in the reference CSV with per-field citations. These distances demonstrate why the point definition matters; with only one facility location, one approximate incident location and one outfall, they do not establish location accuracy for the pipeline generally.

## Current gaps and go/no-go

This baseline is not yet a gold set. It has only one negative control, three independently sourced facility-associated points with differing definitions, incomplete MW evidence, no owner-as-of-date evidence and no documented sale/redevelopment outcomes. It does not assess utility load service, generator rights, energized substations, operating/planned projects at the same parcel, or systematic candidate false positives. Source claims should be rechecked when the baseline is updated. Add non-circular records and independent coordinate, capacity, ownership, deal, and parcel evidence before using these figures to calibrate thresholds.

The output is diagnostic and intentionally sets no arbitrary acceptance thresholds. Ranking remains a no-go until the project builds a broader reviewed reference set, resolves duplicate physical sites, fills required provenance and deal-status checks, measures location and capacity error on independently sourced observations, and documents a project-approved go/no-go standard. Missing data must remain visible rather than being imputed.
