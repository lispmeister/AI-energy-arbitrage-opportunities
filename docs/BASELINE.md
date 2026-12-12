# Reference baseline validation

This is a small, deliberately readable reference set for validating detection before ranking. `data/reference/baseline_sites.csv` contains four independently documented closed facilities (coal, nuclear and aluminum) and one operating facility with a future retirement date as a negative control. Facilities were selected from official NRC, EPA and EIA histories based on recognizable examples across distinct categories, without first checking whether they appeared in this repository's current output. They are a convenience sample, not a random sample.

`data/reference/provenance.csv` records provenance for each evidence-backed reference field. Blank values are unknown, not zero. Source links and retrieval dates are recorded; a blank source date means that the official page did not expose a publication date. MW values are included only when the cited source reports a comparable figure and are not estimates of available load. Independent reference coordinates, named owners, and deal outcomes are not available in this first cut.

## Run

The validator uses only the Python standard library and reads the current processed CSV dynamically:

```sh
python3 scripts/22_validate_baseline.py
python3 -m unittest tests/test_baseline_validation.py
```

It matches exact normalized facility names or declared aliases. A reference is detected as a closed site only when a matching pipeline row has `status=retired_full`. Recall is detected positive facilities divided by positive references. “Reference-sample precision” is detected positive facilities divided by all detected references, including negative controls; it is undefined as an estimate beyond this tiny sample. These small-sample counts are shown as fractions; they should not be read as global precision or recall estimates. Facility-level matching is not equivalent to unique physical-site matching.

The report also prints current matched-row coverage for state, coordinates, capacity, current owner and deal status; duplicate source identifiers; pairs within 100 m; and location error only when independently sourced reference coordinates exist. The 100 m proximity check is a diagnostic only: it neither proves nor refutes a shared parcel. Multi-unit facilities may yield multiple plant rows, as with Indian Point. That is an identifier-versus-physical-site issue, not automatically a duplicate error.

## Current gaps and go/no-go

This baseline is not yet a gold set. It has only one negative control, no independently verified latitudes/longitudes, incomplete MW evidence, no owner-as-of-date evidence and no documented sale/redevelopment checks. It does not assess utility load service, generator rights, energized substations, operating/planned projects at the same parcel, or systematic candidate false positives. Source claims should be rechecked when the baseline is updated. Add non-circular records and independent coordinate, capacity, ownership, deal, and parcel evidence before using these figures to calibrate thresholds.

The output is diagnostic and intentionally sets no arbitrary acceptance thresholds. Ranking remains a no-go until the project builds a broader reviewed reference set, resolves duplicate physical sites, fills required provenance and deal-status checks, measures location and capacity error on independently sourced observations, and documents a project-approved go/no-go standard. Missing data must remain visible rather than being imputed.
