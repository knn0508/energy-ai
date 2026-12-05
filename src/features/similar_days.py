"""Day-level contamination guard: each workday vs the median of similar *other* workdays.

Rationale: a baseline model fitted on the same period learns a multi-week waste block as normal.
Comparing a workday with workdays of similar daily mean temperature taken from *other* parts of
the period (any month, days near the target excluded) gives a reference that a single
contaminated block cannot dominate, because the median ignores a minority of bad days.

Uses the target over the whole period -> ANALYSIS / DETECTION ONLY, never a model feature.
The reference is a median (not a low quantile), so `excess_kwh` here is a usable kWh estimate.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src import contracts as C

DAY_COLS = ["date", "work_kwh", "work_hours", "kwh_per_work_hour", "temp_mean", "clean",
            "ref_kwh", "ratio", "excess_kwh", "ref_n", "ref_method"]


def _daily_table(feat: pd.DataFrame, exclude_imputed: bool) -> pd.DataFrame:
    ts = pd.to_datetime(feat[C.TIMESTAMP])
    date = ts.dt.normalize()
    e = feat[C.ENERGY].astype(float)
    bad = e.isna()
    if exclude_imputed and C.IS_IMPUTED in feat:
        bad |= feat[C.IS_IMPUTED].astype(bool)
    wh = feat[C.IS_WORK_HOUR].astype(bool) & feat[C.IS_WORKDAY].astype(bool)
    g = pd.DataFrame({"date": date, "wh": wh, "e": e.where(wh & ~bad), "bad_wh": wh & bad,
                      "t": feat[C.TEMP].astype(float), "wd": feat[C.IS_WORKDAY].astype(bool)})
    day = g.groupby("date").agg(
        is_workday=("wd", "first"), work_hours=("wh", "sum"), work_kwh=("e", "sum"),
        valid_hours=("e", "count"), bad_hours=("bad_wh", "sum"), temp_mean=("t", "mean"),
        n_hours=("t", "size"))
    day = day[day["is_workday"] & (day["work_hours"] > 0)].copy()
    day["kwh_per_work_hour"] = day["work_kwh"] / day["valid_hours"].replace(0, np.nan)
    # clean = complete day with every work hour measured (not imputed)
    day["clean"] = (day["bad_hours"] == 0) & (day["n_hours"] == 24)
    return day.reset_index()


def similar_day_reference(feat: pd.DataFrame, k: int = 10, temp_tol: float = 1.5,
                          exclude_window_days: int = 14, min_ref: int = 3,
                          exclude_imputed: bool = True) -> pd.DataFrame:
    """One row per workday: work-hour kWh vs median of the K most similar clean workdays.

    Candidates: clean workdays (all work hours measured) whose daily mean temperature is within
    `temp_tol` °C, at least `exclude_window_days` days away from the target (so the target's own
    waste block does not serve as its reference). The K closest in temperature are kept.
    If fewer than `min_ref` candidates qualify, the K nearest-in-temperature days outside the
    window are used instead (`ref_method = "nearest"`).

    `ref_kwh` = median kWh per work hour of the reference days × the target's work hours, so
    days with a different number of work hours stay comparable. `ratio = work_kwh / ref_kwh`
    is only filled for clean target days (partial days would understate it).

    Limitation: the median is robust only while waste days are a minority of the similar-temperature
    days. If one waste block covers most days of a temperature regime (e.g. the only hot weeks),
    the reference for clean days in that regime is inflated (ratio < 1). Treat ratio < 1 blocks
    as a hint that a matching block elsewhere is the waste, not as savings.
    """
    day = _daily_table(feat, exclude_imputed)
    if day.empty:
        return pd.DataFrame(columns=DAY_COLS)
    dates = day["date"].to_numpy()
    temps = day["temp_mean"].to_numpy()
    rate = day["kwh_per_work_hour"].to_numpy()
    clean = day["clean"].to_numpy()

    gap_days = np.abs((dates[:, None] - dates[None, :]) / np.timedelta64(1, "D"))
    dtemp = np.abs(temps[:, None] - temps[None, :])
    allowed = clean[None, :] & (gap_days >= max(exclude_window_days, 1)) & np.isfinite(dtemp)

    ref_rate = np.full(len(day), np.nan)
    ref_n = np.zeros(len(day), dtype=int)
    method = np.full(len(day), None, dtype=object)
    for i in range(len(day)):
        cand = np.flatnonzero(allowed[i])
        if cand.size == 0:
            continue
        within = cand[dtemp[i, cand] <= temp_tol]
        use, m = (within, "similar_temp") if within.size >= min_ref else (cand, "nearest")
        use = use[np.argsort(dtemp[i, use], kind="stable")[:k]]
        ref_rate[i] = np.median(rate[use])
        ref_n[i] = use.size
        method[i] = m

    day["ref_kwh"] = ref_rate * day["work_hours"].to_numpy()
    day["ratio"] = np.where(clean, day["work_kwh"] / day["ref_kwh"], np.nan)
    day["excess_kwh"] = np.where(clean, day["work_kwh"] - day["ref_kwh"], np.nan)
    day["ref_n"] = ref_n
    day["ref_method"] = method
    return day[DAY_COLS].reset_index(drop=True)
