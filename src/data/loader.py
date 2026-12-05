"""Robust loader: any hourly meter file (xlsx/xls/csv) -> canonical hourly frame (CANON_COLS).

Nothing here is specific to the 2025 file: the header row, sheet, delimiter, encoding and
column names are all detected. Column mapping uses `normalize_label` + `COLUMN_ALIASES`
resolved in `ALIAS_RESOLUTION_ORDER` (each raw column is claimed by at most one key).
"""
from __future__ import annotations

import csv
import io
import re
from pathlib import Path

import numpy as np
import pandas as pd

from src.contracts import (
    ALIAS_RESOLUTION_ORDER, CANON_COLS, COLUMN_ALIASES, ENERGY, IS_IMPUTED, IS_WORK_HOUR,
    IS_WORKDAY, NONWORK_HOUR_VALUES, NONWORKDAY_VALUES, OCCUPANCY, TEMP, TIMESTAMP,
    WORK_END_HOUR, WORK_HOUR_VALUES, WORK_START_HOUR, WORKDAY_VALUES, normalize_label,
)

HEADER_SCAN_ROWS = 40
CSV_DELIMITERS = [",", ";", "\t", "|"]
CSV_ENCODINGS = ["utf-8-sig", "utf-8", "cp1254", "cp1251", "latin-1"]
_NORM_ALIASES = {k: [normalize_label(a) for a in v] for k, v in COLUMN_ALIASES.items()}


# ───────────────────────────── column mapping ─────────────────────────────
def map_columns(headers: list) -> dict[str, int]:
    """Map alias keys -> column index. Each column claimed once, keys resolved in order.

    Within one key, the column whose matching alias is longest wins (more specific).
    """
    norm = [normalize_label(h) if h is not None and not _is_blank(h) else "" for h in headers]
    claimed: set[int] = set()
    mapping: dict[str, int] = {}
    for key in ALIAS_RESOLUTION_ORDER:
        best, best_len = None, 0
        for i, h in enumerate(norm):
            if i in claimed or not h:
                continue
            hit = max((len(a) for a in _NORM_ALIASES[key] if a in h), default=0)
            if hit > best_len:
                best, best_len = i, hit
        if best is not None:
            mapping[key] = best
            claimed.add(best)
    return mapping


def _header_score(mapping: dict[str, int]) -> int:
    has_time = "datetime" in mapping or "date" in mapping
    core = has_time + (ENERGY in mapping) + (TEMP in mapping)
    return core * 10 + len(mapping)


def _is_blank(v) -> bool:
    return v is None or (isinstance(v, float) and np.isnan(v)) or (isinstance(v, str) and not v.strip())


# ───────────────────────────── raw grid reading ─────────────────────────────
def _read_csv_grids(path: Path) -> list[pd.DataFrame]:
    raw = path.read_bytes()
    text = None
    for enc in CSV_ENCODINGS:
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:  # pragma: no cover - latin-1 always decodes
        raise ValueError(f"Cannot decode {path}")
    grids = []
    for d in CSV_DELIMITERS:
        if d not in text:
            continue
        rows = list(csv.reader(io.StringIO(text), delimiter=d))
        width = max((len(r) for r in rows), default=0)
        if width < 2:
            continue
        grids.append(pd.DataFrame([r + [""] * (width - len(r)) for r in rows], dtype=object))
    return grids


def _read_excel_grids(path: Path) -> list[pd.DataFrame]:
    sheets = pd.read_excel(path, sheet_name=None, header=None, dtype=object)
    return [g for g in sheets.values() if g.shape[1] >= 2]


def _find_header(grid: pd.DataFrame) -> tuple[int, dict[str, int], int]:
    best = (-1, {}, -1)
    for r in range(min(HEADER_SCAN_ROWS, len(grid))):
        m = map_columns(list(grid.iloc[r]))
        s = _header_score(m)
        if s > best[2]:
            best = (r, m, s)
    return best


# ───────────────────────────── value parsing ─────────────────────────────
def _to_float(s: pd.Series) -> pd.Series:
    out = pd.to_numeric(s, errors="coerce")
    bad = out.isna() & s.notna()
    if bad.any():
        fixed = (s[bad].astype(str).str.strip().str.replace(" ", "", regex=False)
                 .str.replace(" ", "", regex=False).str.replace(",", ".", regex=False))
        out.loc[bad] = pd.to_numeric(fixed, errors="coerce")
    return out.astype(float)


def _parse_dates(s: pd.Series) -> pd.Series:
    if pd.api.types.is_datetime64_any_dtype(s):
        return pd.to_datetime(s)
    if s.map(lambda v: isinstance(v, (pd.Timestamp, np.datetime64)) or hasattr(v, "year")).all():
        return pd.to_datetime(s)
    txt = s.astype(str).str.strip()
    iso = txt.str.match(r"^\d{4}[-/.]").mean() > 0.5
    return pd.to_datetime(txt, errors="coerce", dayfirst=not iso, format="mixed")


def _parse_hours(s: pd.Series) -> pd.Series:
    """Hour-of-day (float hours) from '08:00' strings, time objects, ints, Excel fractions."""
    def one(v):
        if _is_blank(v):
            return np.nan
        if hasattr(v, "hour") and hasattr(v, "minute"):
            return v.hour + v.minute / 60
        if isinstance(v, pd.Timedelta):
            return v.total_seconds() / 3600
        if isinstance(v, (int, float, np.integer, np.floating)):
            v = float(v)
            return v * 24 if 0 <= v < 1 and v != 0 else v
        t = str(v).strip()
        m = re.match(r"^(\d{1,2})(?:[:.h](\d{2}))?", t)
        if not m:
            return np.nan
        return int(m.group(1)) + (int(m.group(2)) / 60 if m.group(2) else 0)

    h = s.map(one).astype(float)
    # 1..24 convention (hour-ending) -> 0..23
    if h.notna().any() and h.min() >= 1 and h.max() == 24:
        h = h - 1
    return h


def _map_flag(s: pd.Series, true_vals: set, false_vals: set) -> pd.Series:
    """Categorical -> True/False/NA by exact equality after normalize_label."""
    t = {normalize_label(v) for v in true_vals}
    f = {normalize_label(v) for v in false_vals}

    def one(v):
        if _is_blank(v):
            return pd.NA
        n = normalize_label(v)
        if n.endswith(".0"):
            n = n[:-2]
        return True if n in t else False if n in f else pd.NA
    return s.map(one).astype("boolean")


# ───────────────────────────── public API ─────────────────────────────
def load_dataset(path) -> pd.DataFrame:
    """Load a meter file into the canonical hourly frame (CANON_COLS), sorted by timestamp.

    Raises ValueError listing unmapped required columns and the columns seen.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(path)
    ext = path.suffix.lower()
    if ext in (".xlsx", ".xlsm", ".xls"):
        grids = _read_excel_grids(path)
    elif ext in (".csv", ".txt", ".tsv"):
        grids = _read_csv_grids(path)
    else:
        raise ValueError(f"Unsupported file type '{ext}' (expected .xlsx/.xls/.csv)")
    if not grids:
        raise ValueError(f"No tabular data found in {path}")

    scored = [(g, *_find_header(g)) for g in grids]
    grid, hrow, mapping, _ = max(scored, key=lambda t: t[3])
    headers = [str(h) for h in grid.iloc[hrow]] if hrow >= 0 else []

    missing = []
    if "datetime" not in mapping and "date" not in mapping:
        missing.append("timestamp (datetime, or date [+ hour])")
    if ENERGY not in mapping:
        missing.append(ENERGY)
    if TEMP not in mapping:
        missing.append(TEMP)
    if missing:
        raise ValueError(
            f"Cannot map required column(s): {missing}. Best header row #{hrow} "
            f"had columns: {headers}. Mapped so far: "
            f"{ {k: headers[i] for k, i in mapping.items()} }"
        )

    body = grid.iloc[hrow + 1:].reset_index(drop=True)
    col = lambda key: body.iloc[:, mapping[key]]  # noqa: E731

    # timestamp
    if "datetime" in mapping:
        ts = _parse_dates(col("datetime"))
    else:
        ts = _parse_dates(col("date"))
        if "hour" in mapping:  # date carries the day, hour column the time
            ts = ts.dt.normalize() + pd.to_timedelta(_parse_hours(col("hour")), unit="h")
        # else: the date column itself holds date+time (or the data is daily)
    ts = pd.to_datetime(ts).astype("datetime64[ns]").dt.floor("h")

    out = pd.DataFrame({
        TIMESTAMP: ts,
        ENERGY: _to_float(col(ENERGY)),
        TEMP: _to_float(col(TEMP)),
        OCCUPANCY: _to_float(col(OCCUPANCY)) if OCCUPANCY in mapping else np.nan,
    })
    hour = out[TIMESTAMP].dt.hour

    default_wd = out[TIMESTAMP].dt.day_of_week < 5
    if "day_type" in mapping:
        wd = _map_flag(col("day_type"), WORKDAY_VALUES, NONWORKDAY_VALUES)
        out[IS_WORKDAY] = wd.fillna(default_wd).astype(bool)
    else:
        out[IS_WORKDAY] = default_wd.astype(bool)

    default_wh = out[IS_WORKDAY] & (hour >= WORK_START_HOUR) & (hour < WORK_END_HOUR)
    if "hour_type" in mapping:
        wh = _map_flag(col("hour_type"), WORK_HOUR_VALUES, NONWORK_HOUR_VALUES)
        out[IS_WORK_HOUR] = wh.fillna(default_wh).astype(bool)
    else:
        out[IS_WORK_HOUR] = default_wh.astype(bool)
    out[IS_IMPUTED] = False

    # drop trailing junk rows (totals, blank lines): no timestamp or no energy and no temp
    junk = out[TIMESTAMP].isna() | (out[ENERGY].isna() & out[TEMP].isna())
    out = out.loc[~junk]
    if out.empty:
        raise ValueError(f"No data rows parsed below header row #{hrow}: {headers}")
    return out.sort_values(TIMESTAMP, kind="stable").reset_index(drop=True)[CANON_COLS]
