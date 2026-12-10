"""Data-quality checks on the canonical hourly frame. Reports only; never modifies data."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from src.contracts import ENERGY, IS_WORKDAY, OCCUPANCY, TEMP, TIMESTAMP

TEMP_MIN_C, TEMP_MAX_C = -30.0, 50.0
SPIKE_Z = 6.0  # robust z (MAD) above which an hourly value is reported as an extreme spike


@dataclass
class ValidationReport:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    stats: dict = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.errors

    def to_markdown(self) -> str:
        lines = ["## Errors", *([f"- {e}" for e in self.errors] or ["- none"]),
                 "", "## Warnings", *([f"- {w}" for w in self.warnings] or ["- none"]),
                 "", "## Stats", "| key | value |", "|---|---|",
                 *[f"| {k} | {v} |" for k, v in self.stats.items()]]
        return "\n".join(lines)


def _fmt_ts(ts) -> str:
    return pd.Timestamp(ts).strftime("%Y-%m-%d %H:%M")


def validate(df: pd.DataFrame, staff: int | None = None) -> ValidationReport:
    """Validate a canonical frame.

    Staff headcount for the occupancy check: a loaded file (has `df.attrs["metadata"]`) is
    judged only by the count parsed from its own metadata block; the `staff` argument applies
    only to hand-built frames. If the count is unknown the check is skipped (no default).
    """
    r = ValidationReport()
    n = len(df)
    r.stats["rows"] = n
    if n == 0:
        r.errors.append("empty dataset")
        return r
    for note in df.attrs.get("load_notes", []):
        r.warnings.append(f"loader: {note}")
    if df.attrs.get("source_columns"):
        r.stats["source_columns"] = "; ".join(f"{k}←{v}" for k, v in df.attrs["source_columns"].items())
    meta = df.attrs.get("metadata")
    if meta is not None:
        staff = meta.get("staff")
    meta = meta or {}
    for k, v in meta.items():
        r.stats[f"meta_{k}"] = v
    ts = df[TIMESTAMP]
    e = df[ENERGY]
    r.stats["period_start"] = _fmt_ts(ts.min())
    r.stats["period_end"] = _fmt_ts(ts.max())

    # timestamps
    nat = int(ts.isna().sum())
    if nat:
        r.errors.append(f"{nat} rows with unparseable timestamp")
    dup = ts[ts.duplicated(keep=False)].dropna()
    r.stats["duplicate_timestamps"] = int(ts.duplicated().sum())
    if len(dup):
        r.warnings.append(f"{ts.duplicated().sum()} duplicate timestamps "
                          f"(e.g. {', '.join(_fmt_ts(t) for t in dup.unique()[:3])}) — likely DST/merge artefact")
    if not ts.dropna().is_monotonic_increasing:
        r.warnings.append("timestamps not sorted")
    u = pd.Series(ts.dropna().sort_values().unique())
    steps = u.diff().dropna()
    off_grid = int((u.dt.minute != 0).sum() + (u.dt.second != 0).sum())
    if off_grid:
        r.warnings.append(f"{off_grid} timestamps not on the full hour")
    expected = int((u.max() - u.min()) / pd.Timedelta("1h")) + 1 if len(u) else 0
    missing = expected - len(u)
    r.stats["expected_hours"] = expected
    r.stats["missing_hours"] = missing
    if missing > 0:
        gaps = steps[steps > pd.Timedelta("1h")]
        r.warnings.append(f"{missing} missing hours in {len(gaps)} gap(s); largest "
                          f"{gaps.max() / pd.Timedelta('1h') - 1:.0f} h after {_fmt_ts(u[gaps.idxmax() - 1])}")
    sub = steps[steps < pd.Timedelta("1h")]
    if len(sub):
        r.warnings.append(f"{len(sub)} sub-hourly steps — data may not be hourly")
    # DST: Azerbaijan has no DST since 2016; a missing 1 h + duplicate 1 h in spring/autumn hints at it
    if missing and len(dup):
        r.warnings.append("both gaps and duplicates present — check for DST shift in source system")

    # energy
    for name, s in ((ENERGY, e), (TEMP, df[TEMP])):
        k = int(s.isna().sum())
        r.stats[f"{name}_missing"] = k
        if k:
            r.warnings.append(f"{k} missing {name} values")
    neg = int((e < 0).sum())
    zero = int((e == 0).sum())
    r.stats["energy_negative"], r.stats["energy_zero"] = neg, zero
    if neg:
        r.errors.append(f"{neg} negative energy values")
    if zero:
        r.warnings.append(f"{zero} zero energy hours (meter outage?)")
    # spikes vs the same (hour, day-type) group so the work-hour plateau is not flagged
    grp = [ts.dt.hour, df[IS_WORKDAY]]
    med = e.groupby(grp).transform("median")
    mad = (e - med).abs().groupby(grp).transform("median") * 1.4826
    z = (e - med) / mad.where(mad > 0)
    spikes = int((z > SPIKE_Z).sum())
    r.stats["energy_extreme_spikes"] = spikes
    if spikes:
        r.warnings.append(f"{spikes} extreme energy spikes (robust z>{SPIKE_Z} vs same hour/day-type); "
                          "kept — may be waste")
    # flat-lined meter (same value ≥ 6 h)
    runs = (e != e.shift()).cumsum()
    longest = int(e.groupby(runs).size().max())
    r.stats["energy_longest_constant_run_h"] = longest
    if longest >= 6:
        r.warnings.append(f"energy constant for {longest} consecutive hours (stuck meter?)")
    r.stats["energy_total_kwh"] = round(float(e.sum()), 2)
    r.stats["energy_mean_kwh"] = round(float(e.mean()), 2)

    # temperature
    t = df[TEMP]
    bad_t = int(((t < TEMP_MIN_C) | (t > TEMP_MAX_C)).sum())
    if bad_t:
        r.warnings.append(f"{bad_t} implausible temperatures outside [{TEMP_MIN_C}, {TEMP_MAX_C}] °C")
    jumps = int((t.diff().abs() > 10).sum())
    if jumps:
        r.warnings.append(f"{jumps} hour-to-hour temperature jumps > 10 °C")
    r.stats["temp_min"], r.stats["temp_max"] = float(t.min()), float(t.max())

    # occupancy
    occ = df[OCCUPANCY]
    if occ.isna().all():
        r.warnings.append("occupancy column absent — occupancy features unavailable")
    else:
        r.stats["occupancy_max"] = float(occ.max())
        over = int((occ > staff).sum()) if staff else 0
        if not staff:
            r.stats["staff_check"] = "skipped (staff count not found in file metadata)"
        if over:
            r.warnings.append(f"{over} hours with occupancy > staff ({staff})")
        if (occ < 0).any():
            r.errors.append(f"{int((occ < 0).sum())} negative occupancy values")

    # calendar
    days = df.dropna(subset=[TIMESTAMP]).groupby(ts.dt.normalize())[IS_WORKDAY].first()
    r.stats["workdays"] = int(days.sum())
    r.stats["non_workdays"] = int((~days).sum())
    dow = pd.Series(days.index.day_of_week, index=days.index)
    r.stats["weekday_holidays"] = int(((dow < 5) & ~days).sum())
    r.stats["weekend_workdays"] = int(((dow >= 5) & days).sum())
    inconsistent = df.groupby(ts.dt.normalize())[IS_WORKDAY].nunique()
    if (inconsistent > 1).any():
        r.warnings.append(f"{int((inconsistent > 1).sum())} days with mixed workday flags")
    return r
