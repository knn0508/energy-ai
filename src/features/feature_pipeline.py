"""build_features(): the single feature entry point for training and inference (DATA_CONTRACTS §3)."""
from __future__ import annotations

import pandas as pd

from src import contracts as C
from src.features.calendar_features import add_calendar_features
from src.features.occupancy_features import add_occupancy_features
from src.features.reference import REF_KEY_COLS, add_reference_keys
from src.features.thermal_features import add_thermal_features

# Model features, in a fixed order. Never contains the target or anything derived from it.
FEATURE_COLS: list[str] = [
    "hour", "dow", "month", "is_weekend", C.IS_WORKDAY, C.IS_WORK_HOUR,
    "is_holiday_weekday", "hours_since_work_start", "prev_day_workday", "day_part",
    "cdh", "hdh", "temp_c", "temp_lag1", "temp_lag2", "temp_lag3", "temp_roll3", "temp_roll24",
    "temp_day_mean_sofar", "temp_day_max_sofar",
    C.OCCUPANCY, "occ_ratio", "occupied", "occupancy_missing",
]
# Not model features: kwh_per_person uses the target; reference keys are grouping keys for
# src.features.reference.reference_profile (contamination guard).
ANALYSIS_ONLY_COLS: list[str] = ["kwh_per_person"] + REF_KEY_COLS


def build_features(df: pd.DataFrame, base_temp: float = C.BASE_TEMP_C, staff: int = C.STAFF,
                   occupied_min: float | None = None) -> tuple[pd.DataFrame, list[str]]:
    """Canonical hourly frame -> (feature frame, model feature names).

    Rows keep the input order/index. Works for any period length, any year, and with occupancy
    absent or all-NaN. `day_part` is a pandas Categorical with fixed categories C.DAY_PARTS.
    """
    missing = [c for c in (C.TIMESTAMP, C.TEMP) if c not in df]
    if missing:
        raise ValueError(f"build_features: missing required columns {missing}")
    out = df.copy()
    out[C.TIMESTAMP] = pd.to_datetime(out[C.TIMESTAMP])
    out = add_calendar_features(out)
    out = add_thermal_features(out, base_temp=base_temp)
    out = add_occupancy_features(out, staff=staff, occupied_min=occupied_min)
    out = add_reference_keys(out)
    assert C.ENERGY not in FEATURE_COLS
    # Stable column order: input columns, missing canonical columns, then all derived columns.
    for c in C.CANON_COLS:
        if c not in out:
            out[c] = False if c == C.IS_IMPUTED else pd.NA
    lead = list(df.columns) + [c for c in C.CANON_COLS if c not in df.columns]
    derived = [c for c in FEATURE_COLS + ANALYSIS_ONLY_COLS if c not in lead]
    return out[lead + derived], list(FEATURE_COLS)
