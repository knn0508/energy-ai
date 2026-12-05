"""Past-only, time-aware lag and rolling helpers.

All helpers re-index the series to a regular hourly grid before shifting, so a missing hour in
the input never makes "lag 1" silently point two hours back. Every window ends strictly before
the current hour (shift happens before rolling) -> no leakage.
"""
from __future__ import annotations

import pandas as pd


def _on_hourly_grid(values: pd.Series, ts: pd.Series) -> pd.Series:
    s = pd.Series(values.to_numpy(dtype=float), index=pd.DatetimeIndex(ts))
    if not s.index.is_unique:
        raise ValueError("timestamps must be unique for lag features")
    return s.sort_index().asfreq("h")


def _back(grid: pd.Series, ts: pd.Series) -> pd.Series:
    return pd.Series(grid.reindex(pd.DatetimeIndex(ts)).to_numpy(), index=ts.index)


def lag(values: pd.Series, ts: pd.Series, k: int) -> pd.Series:
    """Value k hours before each timestamp (NaN when that hour is not in the data)."""
    if k < 1:
        raise ValueError("lag k must be >= 1 (past only)")
    return _back(_on_hourly_grid(values, ts).shift(k), ts)


def past_rolling_mean(values: pd.Series, ts: pd.Series, window: int) -> pd.Series:
    """Mean of the `window` hours strictly before t (t itself excluded)."""
    grid = _on_hourly_grid(values, ts).shift(1).rolling(window, min_periods=1).mean()
    return _back(grid, ts)
