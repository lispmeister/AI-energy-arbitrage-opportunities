"""Pure helpers used by the stage-10 record builder."""

import pandas as pd


def exact_capacity_sum(frame, group_columns, capacity_column="mw"):
    """Sum capacities by group, returning unknown if any member capacity is unknown.

    This is stricter than a normal pandas sum: a subtotal is not presented as an
    exact total when a unit has missing or nonnumeric nameplate capacity.
    """
    keys = [group_columns] if isinstance(group_columns, str) else list(group_columns)
    values = pd.to_numeric(frame[capacity_column], errors="coerce")
    groups = frame[keys[0]] if len(keys) == 1 else [frame[k] for k in keys]
    grouped = values.groupby(groups, dropna=False)
    totals = grouped.sum(min_count=1)
    missing = values.isna().groupby(groups, dropna=False).sum()
    return totals.mask(missing.gt(0))
