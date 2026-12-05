"""Physical reference baseline — independent of the ML model.

Recurring waste present in most of the year (e.g. lights left on *every* night) cannot be
removed by robust trimming: it IS the majority. This reference uses a LOW quantile of the
building's own consumption among comparable hours (same day type, same day-part / hour,
similar outdoor temperature). Where the ML baseline sits far above this reference, the anomaly
stage should treat the ML baseline as possibly contaminated.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src import contracts as C

REFERENCE = "reference_kwh"


def _workday(df: pd.DataFrame) -> pd.Series:
    if C.IS_WORKDAY in df.columns:
        return df[C.IS_WORKDAY].fillna(False).astype(bool)
    return pd.to_datetime(df[C.TIMESTAMP]).dt.dayofweek < 5


def reference_baseline(feat_df: pd.DataFrame, q: float = 0.20, temp_bin_c: float = 4.0,
                       min_group: int = 30) -> pd.Series:
    """Per-hour reference consumption (kWh) = q-quantile of energy among comparable hours.

    Comparable = same workday flag, same hour of day, temperature within the same `temp_bin_c` bin.
    Falls back to (workday, hour) and then (workday, day-part) when a group has < `min_group` hours.
    Uses the whole period (descriptive statistic, not a forecaster) — it is a cross-check, not a feature.
    """
    ts = pd.to_datetime(feat_df[C.TIMESTAMP])
    e = pd.to_numeric(feat_df[C.ENERGY], errors="coerce")
    wd = _workday(feat_df).astype(int).to_numpy()
    hour = ts.dt.hour.to_numpy()
    dp = ts.dt.hour.map(C.hour_to_day_part).to_numpy()
    tbin = np.floor(pd.to_numeric(feat_df[C.TEMP], errors="coerce").to_numpy() / temp_bin_c)

    result = pd.Series(np.nan, index=feat_df.index, name=REFERENCE)
    levels = [
        pd.DataFrame({"wd": wd, "h": hour, "t": tbin}, index=feat_df.index),
        pd.DataFrame({"wd": wd, "h": hour}, index=feat_df.index),
        pd.DataFrame({"wd": wd, "dp": dp}, index=feat_df.index),
    ]
    for keys in levels:
        todo = result.isna()
        if not todo.any():
            break
        g = e.groupby([keys[c] for c in keys.columns])
        ref = g.transform(lambda s: s.quantile(q) if s.notna().sum() >= min_group else np.nan)
        result[todo] = ref[todo]
    return result
