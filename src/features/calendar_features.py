"""Calendar features. Uses only the timestamp and the day/hour type flags (known in advance)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from src import contracts as C


def add_calendar_features(df: pd.DataFrame, work_start: int = C.WORK_START_HOUR,
                          work_end: int = C.WORK_END_HOUR) -> pd.DataFrame:
    out = df.copy()
    ts = pd.to_datetime(out[C.TIMESTAMP])
    out["hour"] = ts.dt.hour.astype(int)
    out["dow"] = ts.dt.day_of_week.astype(int)
    out["month"] = ts.dt.month.astype(int)
    out["is_weekend"] = out["dow"] >= 5

    if C.IS_WORKDAY not in out or out[C.IS_WORKDAY].isna().all():
        out[C.IS_WORKDAY] = ~out["is_weekend"]
    out[C.IS_WORKDAY] = out[C.IS_WORKDAY].fillna(~out["is_weekend"]).astype(bool)
    in_hours = (out["hour"] >= work_start) & (out["hour"] < work_end)
    if C.IS_WORK_HOUR not in out or out[C.IS_WORK_HOUR].isna().all():
        out[C.IS_WORK_HOUR] = out[C.IS_WORKDAY] & in_hours
    out[C.IS_WORK_HOUR] = out[C.IS_WORK_HOUR].fillna(out[C.IS_WORKDAY] & in_hours).astype(bool)

    # Holiday falling on Mon–Fri (building should behave like a weekend).
    out["is_holiday_weekday"] = (~out[C.IS_WORKDAY]) & (out["dow"] < 5)

    # Hours since work start on working days; NaN on non-working days (tree models handle NaN).
    out["hours_since_work_start"] = np.where(out[C.IS_WORKDAY], out["hour"] - work_start, np.nan)

    # Was the previous calendar day a working day? (Monday / post-holiday warm-up effect.)
    day = ts.dt.normalize()
    day_flag = out.groupby(day)[C.IS_WORKDAY].first()
    prev = day_flag.reindex(day_flag.index - pd.Timedelta(days=1)).to_numpy()
    prev_map = pd.Series(prev, index=day_flag.index)
    # Unknown previous day (first day of data): fall back to weekday rule.
    fallback = pd.Series((day_flag.index - pd.Timedelta(days=1)).day_of_week < 5, index=day_flag.index)
    prev_map = prev_map.where(prev_map.notna(), fallback).astype(bool)
    out["prev_day_workday"] = day.map(prev_map).to_numpy().astype(bool)

    hour_part = out["hour"].map(C.hour_to_day_part)
    dp = np.where(out[C.IS_WORKDAY], hour_part, C.DP_NONWORKDAY)
    out["day_part"] = pd.Categorical(dp, categories=C.DAY_PARTS)
    return out
