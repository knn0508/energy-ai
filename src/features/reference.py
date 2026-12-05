"""Contamination-guard references (ANALYSIS ONLY — never model features).

A baseline model fitted on the same year that contains a recurring waste learns that waste as
"normal". These helpers give anomaly/ml an independent physical reference: the building's own
low-quantile consumption among *similar hours* (same day type, same hour, similar temperature).
They use the target over the whole period by design (a reference, not a forecast feature).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src import contracts as C

DEFAULT_TEMP_BIN_C = 3.0
REF_KEY_COLS = ["temp_bin", "day_type_key", "ref_key"]
# Fallback chain from most specific to most general similar-hour group.
REF_LEVELS = ["ref_key", "ref_key_hour", "ref_key_daypart", "day_type_key", "all"]


def add_reference_keys(df: pd.DataFrame, bin_width: float = DEFAULT_TEMP_BIN_C) -> pd.DataFrame:
    """Add temp_bin (lower bin edge, °C), day_type_key ('wd'/'nw') and ref_key strings.

    Expects calendar columns from build_features (hour, is_workday).
    """
    out = df.copy()
    t = out[C.TEMP].astype(float)
    out["temp_bin"] = (np.floor(t / bin_width) * bin_width).astype("Int64")
    out["day_type_key"] = np.where(out[C.IS_WORKDAY].astype(bool), "wd", "nw")
    out["ref_key"] = (out["day_type_key"] + "|" + out["hour"].astype(int).map("{:02d}".format)
                      + "|" + out["temp_bin"].astype(str))
    return out


def reference_profile(feat: pd.DataFrame, q: float = 0.10, min_group: int = 5,
                      exclude_imputed: bool = True) -> pd.DataFrame:
    """Per-row similar-hour reference of energy_kwh.

    Returns a frame aligned to `feat.index` with:
      ref_kwh   — q-quantile of energy in the row's similar-hour group
      ref_n     — number of valid hours in that group
      ref_level — which group was used (see REF_LEVELS); falls back to a coarser group when the
                  specific one has fewer than `min_group` valid hours.
    Rows with NaN energy (and imputed rows, by default) are excluded from the statistics but
    still receive a reference.
    """
    if "ref_key" not in feat:
        feat = add_reference_keys(feat)
    e = feat[C.ENERGY].astype(float)
    valid = e.notna()
    if exclude_imputed and C.IS_IMPUTED in feat:
        valid &= ~feat[C.IS_IMPUTED].astype(bool)
    dt = feat["day_type_key"]
    keys = {
        "ref_key": feat["ref_key"],
        "ref_key_hour": dt + "|" + feat["hour"].astype(int).astype(str),
        "ref_key_daypart": dt + "|" + feat["day_part"].astype(str),
        "day_type_key": dt,
        "all": pd.Series("all", index=feat.index),
    }
    ref = pd.Series(np.nan, index=feat.index)
    n = pd.Series(0, index=feat.index, dtype=int)
    level = pd.Series(pd.NA, index=feat.index, dtype=object)
    todo = pd.Series(True, index=feat.index)
    for name in REF_LEVELS:
        k = keys[name]
        grp_q = e[valid].groupby(k[valid]).quantile(q)
        grp_n = e[valid].groupby(k[valid]).size()
        row_n = k.map(grp_n).fillna(0).astype(int)
        ok = todo & (row_n >= min_group if name != "all" else row_n > 0)
        ref[ok] = k[ok].map(grp_q)
        n[ok] = row_n[ok]
        level[ok] = name
        todo &= ~ok
    return pd.DataFrame({"ref_kwh": ref, "ref_n": n, "ref_level": level})


def reference_baseload(feat: pd.DataFrame, q: float = 0.10, min_group: int = 5) -> pd.Series:
    """Low-quantile similar-hour base-load (kWh) for every row."""
    return reference_profile(feat, q=q, min_group=min_group)["ref_kwh"]
