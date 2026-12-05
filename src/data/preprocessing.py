"""Clean the canonical frame: sort, dedupe, continuous hourly index, short-gap interpolation.

Outliers are NOT clipped — they may be the waste we are looking for.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.contracts import (
    CANON_COLS, ENERGY, IS_IMPUTED, IS_WORK_HOUR, IS_WORKDAY, OCCUPANCY, TEMP, TIMESTAMP,
    WORK_END_HOUR, WORK_START_HOUR,
)

MAX_INTERP_GAP_H = 3


def preprocess(df: pd.DataFrame, max_gap_h: int = MAX_INTERP_GAP_H) -> pd.DataFrame:
    """Return a continuous hourly frame in CANON_COLS.

    - duplicates: numeric values averaged, first flags kept
    - missing hours inserted; gaps <= max_gap_h interpolated (is_imputed=True), longer gaps left NaN
      in energy (rows still present, is_imputed=True) so downstream never trains on invented data
    """
    d = df.dropna(subset=[TIMESTAMP]).copy()
    d[TIMESTAMP] = pd.to_datetime(d[TIMESTAMP]).dt.floor("h")
    d = d.sort_values(TIMESTAMP, kind="stable")
    num = [ENERGY, TEMP, OCCUPANCY]
    agg = {c: "mean" for c in num} | {IS_WORKDAY: "first", IS_WORK_HOUR: "first", IS_IMPUTED: "max"}
    d = d.groupby(TIMESTAMP, sort=True).agg(agg)

    full = pd.date_range(d.index.min(), d.index.max(), freq="h", name=TIMESTAMP)
    inserted = ~full.isin(d.index)
    d = d.reindex(full)

    imputed = pd.Series(inserted, index=full)
    for c in num:
        if d[c].isna().all():
            continue
        was_na = d[c].isna()
        run_id = (~was_na).cumsum()
        run_len = was_na.groupby(run_id).transform("sum")
        filled = d[c].interpolate(method="time", limit_area="inside")
        d[c] = filled.where(~was_na | (run_len <= max_gap_h))
        imputed |= was_na & d[c].notna()
    # temperature/occupancy: also fill longer gaps so features exist (energy stays NaN)
    for c in (TEMP, OCCUPANCY):
        if not d[c].isna().all():
            was_na = d[c].isna()
            d[c] = d[c].interpolate(method="time", limit_area="inside").ffill().bfill()
            imputed |= was_na
    imputed |= d[ENERGY].isna()

    # flags for inserted rows: carry day flag from same calendar day, else Mon–Fri
    day = full.normalize()
    wd = d[IS_WORKDAY].astype("boolean").groupby(day).transform("first")
    d[IS_WORKDAY] = wd.fillna(pd.Series(full.day_of_week < 5, index=full)).astype(bool)
    hour = full.hour
    default_wh = pd.Series(d[IS_WORKDAY].to_numpy() & (hour >= WORK_START_HOUR) & (hour < WORK_END_HOUR),
                           index=full)
    d[IS_WORK_HOUR] = d[IS_WORK_HOUR].astype("boolean").fillna(default_wh).astype(bool)
    d[IS_IMPUTED] = (d[IS_IMPUTED].fillna(False).astype(bool) | imputed).astype(bool)
    out = d.reset_index()[CANON_COLS]
    out.attrs = dict(df.attrs)
    return out
