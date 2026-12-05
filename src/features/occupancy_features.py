"""Occupancy features, robust to a missing / all-NaN occupancy column."""
from __future__ import annotations

import numpy as np
import pandas as pd

from src import contracts as C

# Above this headcount the building counts as "occupied" (duty/security staff in the 2025 file
# is 2–6 people). Default = 2 % of staff, configurable.
DEFAULT_OCCUPIED_SHARE = 0.02


def add_occupancy_features(df: pd.DataFrame, staff: int = C.STAFF,
                           occupied_min: float | None = None) -> pd.DataFrame:
    out = df.copy()
    if C.OCCUPANCY not in out:
        out[C.OCCUPANCY] = np.nan
    occ = pd.to_numeric(out[C.OCCUPANCY], errors="coerce").astype(float)
    out[C.OCCUPANCY] = occ
    thr = staff * DEFAULT_OCCUPIED_SHARE if occupied_min is None else occupied_min

    out["occupancy_missing"] = occ.isna()
    out["occ_ratio"] = occ / staff
    # Fallback when headcount is unknown: assume occupied exactly in official work hours.
    out["occupied"] = np.where(occ.isna(), out[C.IS_WORK_HOUR].astype(bool), occ > thr).astype(bool)

    # ANALYSIS ONLY (uses the target) — never a model feature.
    e = out[C.ENERGY].astype(float) if C.ENERGY in out else pd.Series(np.nan, index=out.index)
    out["kwh_per_person"] = np.where(occ > 0, e / occ.where(occ > 0), np.nan)
    return out
