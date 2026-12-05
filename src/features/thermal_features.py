"""Weather features: degree-hours, past-only temperature lags/rolling means, day-so-far stats."""
from __future__ import annotations

import pandas as pd

from src import contracts as C
from src.features.lag_features import lag, past_rolling_mean


def add_thermal_features(df: pd.DataFrame, base_temp: float = C.BASE_TEMP_C) -> pd.DataFrame:
    out = df.copy()
    ts = pd.to_datetime(out[C.TIMESTAMP])
    t = out[C.TEMP].astype(float)
    out["cdh"] = (t - base_temp).clip(lower=0)
    out["hdh"] = (base_temp - t).clip(lower=0)
    for k in (1, 2, 3):
        out[f"temp_lag{k}"] = lag(t, ts, k)
    out["temp_roll3"] = past_rolling_mean(t, ts, 3)
    out["temp_roll24"] = past_rolling_mean(t, ts, 24)
    # Day-so-far statistics: hours 00:00..t of the same calendar day (current hour included,
    # never later hours).
    g = t.groupby(ts.dt.normalize().to_numpy())
    out["temp_day_mean_sofar"] = g.transform(lambda s: s.expanding().mean())
    out["temp_day_max_sofar"] = g.cummax()
    return out
