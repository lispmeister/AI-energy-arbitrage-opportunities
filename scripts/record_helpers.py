"""Pure helpers used by the stage-10 record builder."""

import pandas as pd
import math
import re
from datetime import date


def valid_iso_date(value):
    value = str(value).strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return False
    try:
        date.fromisoformat(value)
        return True
    except ValueError:
        return False


def _is_sentinel(value):
    return str(value).strip().lower() in {"", "nan", "none", "null", "unknown", "n/a", "na"}


def validate_site_facts(frame, allowed_fields):
    """Reject malformed manual evidence before it can affect a site record."""
    required = {"site_id", "field", "value", "source_url", "source_title", "source_file",
                "source_date", "reviewed_utc", "confidence", "notes"}
    missing = required - set(frame.columns)
    if missing:
        raise ValueError(f"Curated site facts missing columns: {sorted(missing)}")
    if frame.site_id.map(_is_sentinel).any() or frame.duplicated(["site_id", "field"]).any():
        raise ValueError("Curated site facts require unique, nonblank (site_id, field) keys")
    if not set(frame.field).issubset(set(allowed_fields)):
        raise ValueError(f"Curated site facts contain unsupported fields: {sorted(set(frame.field) - set(allowed_fields))}")
    required_text = ["value", "source_url", "source_title", "source_file", "reviewed_utc", "confidence"]
    for column in required_text:
        if frame[column].map(_is_sentinel).any():
            raise ValueError(f"Curated site facts require nonblank {column}")
    if not frame.reviewed_utc.map(valid_iso_date).all():
        raise ValueError("Curated site facts require ISO reviewed_utc dates")
    dated = frame.source_date.str.strip().ne("")
    if not frame.loc[dated, "source_date"].map(valid_iso_date).all():
        raise ValueError("Curated site facts require ISO source_date values when supplied")
    if not frame.confidence.isin({"A", "B", "C", "D"}).all():
        raise ValueError("Curated site facts require A-D confidence grades")
    numeric = frame.field.isin({"capacity_mw_best", "verified_load_mw", "closure_year", "built_year"})
    for _, row in frame.loc[numeric].iterrows():
        try:
            value = float(row.value)
        except (TypeError, ValueError):
            raise ValueError(f"Curated numeric fact is not numeric: {row.site_id}.{row.field}")
        if not math.isfinite(value):
            raise ValueError(f"Curated numeric fact is not finite: {row.site_id}.{row.field}")


def validate_physical_crosswalk(frame):
    """Validate crosswalk shape and statuses; only reviewed rows may map sites."""
    required = {"site_id", "physical_site_id", "review_status", "source_url", "source_title", "source_date", "reviewed_utc", "notes"}
    missing = required - set(frame.columns)
    if missing:
        raise ValueError(f"Curated crosswalk missing columns: {sorted(missing)}")
    if frame.site_id.map(_is_sentinel).any() or frame.site_id.duplicated().any():
        raise ValueError("Curated crosswalk requires unique, nonblank site IDs")
    statuses = frame.review_status.str.strip().str.lower()
    if not statuses.isin({"reviewed", "pending", "rejected"}).all():
        raise ValueError("Curated crosswalk review_status must be reviewed, pending, or rejected")
    if frame.physical_site_id.map(_is_sentinel).any():
        raise ValueError("Curated crosswalk rows require a physical_site_id")
    reviewed = statuses.eq("reviewed")
    for column in ("source_url", "source_title", "reviewed_utc"):
        if frame.loc[reviewed, column].str.strip().eq("").any():
            raise ValueError(f"Reviewed crosswalk rows require {column}")
    if not frame.loc[reviewed, "reviewed_utc"].map(valid_iso_date).all():
        raise ValueError("Reviewed crosswalk rows require ISO reviewed_utc dates")
    dated = reviewed & frame.source_date.str.strip().ne("")
    if not frame.loc[dated, "source_date"].map(valid_iso_date).all():
        raise ValueError("Reviewed crosswalk rows require ISO source_date values when supplied")
    return frame.loc[reviewed].copy()


def validate_deal_checks(frame, allowed_statuses):
    """Reject malformed deal evidence so bad rows cannot create positive status."""
    required = {"site_id", "deal_status", "reviewed_utc", "source_url", "source_title", "notes"}
    missing = required - set(frame.columns)
    if missing:
        raise ValueError(f"Deal-check evidence missing columns: {sorted(missing)}")
    for column in ("site_id", "deal_status", "reviewed_utc", "source_url", "source_title"):
        if frame[column].map(_is_sentinel).any():
            raise ValueError(f"Deal-check evidence requires nonblank {column}")
    if not frame.reviewed_utc.map(valid_iso_date).all():
        raise ValueError("Deal-check evidence requires ISO reviewed_utc dates")
    if not frame.deal_status.isin(allowed_statuses).all():
        raise ValueError("Deal-check evidence contains unsupported statuses")
    if "source_date" in frame.columns:
        dated = frame.source_date.str.strip().ne("")
        if not frame.loc[dated, "source_date"].map(valid_iso_date).all():
            raise ValueError("Deal-check evidence requires ISO source_date values when supplied")


def exact_capacity_sum(frame, group_columns, capacity_column="mw"):
    """Sum capacities by group, returning unknown if any member capacity is unknown.

    This is stricter than a normal pandas sum: a subtotal is not presented as an
    exact total when a unit has missing or nonnumeric nameplate capacity.
    """
    keys = [group_columns] if isinstance(group_columns, str) else list(group_columns)
    values = valid_capacity(frame[capacity_column])
    groups = frame[keys[0]] if len(keys) == 1 else [frame[k] for k in keys]
    grouped = values.groupby(groups, dropna=False)
    totals = grouped.sum(min_count=1)
    missing = values.isna().groupby(groups, dropna=False).sum()
    return totals.mask(missing.gt(0))


def valid_capacity(values):
    """Parse reported MW while preserving zero and rejecting negative values."""
    parsed = pd.to_numeric(values, errors="coerce")
    return parsed.where(parsed.ge(0))


def threshold_eligibility(values, applicable, threshold=100.0):
    """Return nullable eligibility; an applicable unknown capacity is unknown."""
    values = pd.to_numeric(values, errors="coerce")
    applicable = pd.Series(applicable, index=values.index).fillna(False).astype(bool)
    result = pd.Series(False, index=values.index, dtype="boolean")
    result.loc[applicable & values.isna()] = pd.NA
    known = applicable & values.notna()
    result.loc[known] = values.loc[known].ge(threshold).to_numpy()
    return result


def positive_evidence_signal(values, positive_value):
    """Set True for an evidenced positive state and leave all others unknown."""
    values = pd.Series(values)
    result = pd.Series(pd.NA, index=values.index, dtype="boolean")
    result.loc[values.eq(positive_value)] = True
    return result
