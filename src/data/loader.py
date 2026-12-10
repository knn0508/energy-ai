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
SPECIFIC_KEYS = ["day_type", "hour_type", ENERGY, TEMP, OCCUPANCY]


def _alias_hit(key: str, h: str) -> int:
    return max((len(a) for a in _NORM_ALIASES[key] if a in h), default=0)


def map_columns(headers: list) -> dict[str, int]:
    """Map alias keys -> column index. Each column claimed once, keys resolved in order.

    Within one key, the column whose matching alias is longest wins (more specific). For the
    specific keys, a column that ALSO matches another specific key's aliases is "ambiguous"
    (e.g. 'Aktiv işçi sayı' matches energy via 'aktiv' and occupancy via 'işçi') and is only
    used when no unambiguous candidate exists.
    """
    norm = [normalize_label(h) if h is not None and not _is_blank(h) else "" for h in headers]
    claimed: set[int] = set()
    mapping: dict[str, int] = {}
    for key in ALIAS_RESOLUTION_ORDER:
        cands = [(i, _alias_hit(key, h)) for i, h in enumerate(norm) if i not in claimed and h]
        cands = [(i, n) for i, n in cands if n > 0]
        if not cands:
            continue
        if key in SPECIFIC_KEYS:
            clean = [(i, n) for i, n in cands
                     if not any(_alias_hit(k, norm[i]) for k in SPECIFIC_KEYS if k != key)]
            cands = clean or cands
        best = max(cands, key=lambda t: t[1])[0]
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


def _find_header(grid: pd.DataFrame) -> tuple[int, dict[str, int], float, list[str]]:
    """Best header row. A two-row header (row + following text-only row, e.g. units) is used only
    when it maps strictly more than either of the two rows alone."""
    n = min(HEADER_SCAN_ROWS, len(grid))
    single = []
    for r in range(n):
        labels = ["" if _is_blank(v) else str(v) for v in grid.iloc[r]]
        m = map_columns(labels)
        single.append((r, m, float(_header_score(m)), labels))
    best = max(single, key=lambda t: t[2], default=(-1, {}, -1.0, []))
    for r in range(n - 1):
        if not _is_text_row(grid.iloc[r + 1]):
            continue
        labels = _header_labels(grid, r)
        m = map_columns(labels)
        sc = float(_header_score(m))
        if sc > max(single[r][2], single[r + 1][2]) and sc > best[2]:
            best = (r + 1, m, sc, labels)  # data starts after the second header row
    if best[0] >= 0 and best is next((t for t in single if t[0] == best[0]), None):
        # single row: still append a units row below it (labels only, mapping unchanged)
        best = (best[0], best[1], best[2], _header_labels(grid, best[0]))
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
    is_dt = s.map(lambda v: isinstance(v, (pd.Timestamp, np.datetime64)) or hasattr(v, "year"))
    if is_dt.all():
        return pd.to_datetime(s)
    if is_dt.mean() > 0.5:  # Excel date cells + a few text cells (totals, notes) -> text becomes NaT
        return pd.to_datetime(s.where(is_dt), errors="coerce")
    txt = s.astype(str).str.strip()
    iso = txt.str.match(r"^\d{4}[-/.]").mean() > 0.5
    has_tz = txt.str.contains(r"(?:[+-]\d{2}:?\d{2}|Z)$", regex=True).mean() > 0.5
    return pd.to_datetime(txt, errors="coerce", dayfirst=not iso, format="mixed", utc=has_tz)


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
_STAFF_LABEL = re.compile(r"^(işçi|isci|əməkdaş|emekdas|staff|employees?|headcount|personnel)\b.*(say|count|number|total)?")
_AREA_LABEL = re.compile(r"(sahə|sahe|\barea\b|floor area)")
_FIRST_NUM = re.compile(r"\d[\d \u00a0]*(?:[.,]\d+)?")


def _first_number(v) -> float | None:
    """First number in a metadata value ('2400 (ştat) / ...' -> 2400); None if absent/odd."""
    if _is_blank(v):
        return None
    if isinstance(v, (int, float, np.integer, np.floating)):
        return float(v) if np.isfinite(v) and v > 0 else None
    m = _FIRST_NUM.search(str(v))
    if not m:
        return None
    txt = m.group().replace("\u00a0", "").replace(" ", "").replace(",", ".")
    try:
        x = float(txt)
    except ValueError:
        return None
    return x if x > 0 else None


def _parse_metadata(grid: pd.DataFrame, hrow: int) -> dict:
    """Read staff count / floor area from the label→value cells above the header row.

    Returns only what could be parsed (keys 'staff' int, 'area_m2' float); never guesses.
    """
    meta: dict = {}
    for i in range(min(hrow, len(grid))):
        cells = list(grid.iloc[i])
        for j, c in enumerate(cells):
            if _is_blank(c) or not isinstance(c, str):
                continue
            lab = normalize_label(c)
            kind = "staff" if _STAFF_LABEL.match(lab) else "area_m2" if _AREA_LABEL.search(lab) else None
            if kind is None or kind in meta:
                continue
            val = next((_first_number(v) for v in cells[j + 1:] if not _is_blank(v)), None)
            if val is not None:
                meta[kind] = int(round(val)) if kind == "staff" else val
    return meta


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
    grid, hrow, mapping, _, headers = max(scored, key=lambda t: t[3])
    notes: list[str] = []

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
    if hrow + 1 < len(grid) and _is_text_row(grid.iloc[hrow + 1]):
        notes.append(f"second header row used: {[str(v) for v in grid.iloc[hrow + 1] if not _is_blank(v)]}")

    body = grid.iloc[hrow + 1:].reset_index(drop=True)
    col = lambda key: body.iloc[:, mapping[key]]  # noqa: E731

    # timestamp
    if "datetime" in mapping:
        ts = _parse_dates(col("datetime"))
    else:
        dates = col("date")
        if "hour" in mapping:  # date carries the day, hour column the time
            hours = _parse_hours(col("hour"))
            # vertically merged / blank date cells under the first hour of a day -> carry forward
            if dates.map(_is_blank).any() and hours.notna().any():
                blank = dates.map(_is_blank) & hours.notna()
                if blank.any():
                    dates = dates.where(~blank).ffill()
                    notes.append(f"{int(blank.sum())} blank date cells filled from the row above (merged cells)")
            ts = _parse_dates(dates).dt.normalize() + pd.to_timedelta(hours, unit="h")
        else:  # the date column itself holds date+time (or the data is daily)
            ts = _parse_dates(dates)
    ts = _to_naive_local(pd.to_datetime(ts, errors="coerce")).astype("datetime64[ns]")

    unit_factor, is_power, unit_note = _energy_unit(headers[mapping[ENERGY]])
    if unit_note:
        notes.append(unit_note)
    out = pd.DataFrame({
        TIMESTAMP: ts,
        ENERGY: _to_float(col(ENERGY)) * unit_factor,
        TEMP: _to_float(col(TEMP)),
        OCCUPANCY: _to_float(col(OCCUPANCY)) if OCCUPANCY in mapping else np.nan,
        "_day_type": _map_flag(col("day_type"), WORKDAY_VALUES, NONWORKDAY_VALUES) if "day_type" in mapping else pd.NA,
        "_hour_type": _map_flag(col("hour_type"), WORK_HOUR_VALUES, NONWORK_HOUR_VALUES) if "hour_type" in mapping else pd.NA,
    })

    # drop junk rows (totals, unit rows, blank lines): no timestamp, or no energy and no temp
    junk = out[TIMESTAMP].isna() | (out[ENERGY].isna() & out[TEMP].isna())
    if junk.any():
        notes.append(f"{int(junk.sum())} non-data rows dropped (totals/units/blank)")
    out = out.loc[~junk].sort_values(TIMESTAMP, kind="stable").reset_index(drop=True)
    if out.empty:
        raise ValueError(f"No data rows parsed below header row #{hrow}: {headers}")

    out, cum_note = _decumulate(out, headers[mapping[ENERGY]])
    if cum_note:
        notes.append(cum_note)
    out, rs_note = _to_hourly(out, is_power)
    if rs_note:
        notes.append(rs_note)

    hour = out[TIMESTAMP].dt.hour
    default_wd = pd.Series(out[TIMESTAMP].dt.day_of_week < 5, index=out.index)
    out[IS_WORKDAY] = out["_day_type"].astype("boolean").fillna(default_wd).astype(bool)
    default_wh = out[IS_WORKDAY] & (hour >= WORK_START_HOUR) & (hour < WORK_END_HOUR)
    out[IS_WORK_HOUR] = out["_hour_type"].astype("boolean").fillna(default_wh).astype(bool)
    if IS_IMPUTED not in out:
        out[IS_IMPUTED] = False
    res = out[CANON_COLS].reset_index(drop=True)
    res.attrs["load_notes"] = notes
    res.attrs["source_columns"] = {k: headers[i] for k, i in mapping.items()}
    res.attrs["metadata"] = _parse_metadata(grid, hrow)
    return res


# ───────────────────────────── shape helpers ─────────────────────────────
def _is_text_row(row: pd.Series) -> bool:
    """A non-data row: has some text cells and no numeric / date-like cells (e.g. a units row)."""
    vals = [v for v in row if not _is_blank(v)]
    if not vals:
        return False
    for v in vals:
        if isinstance(v, (int, float, np.integer, np.floating)) or hasattr(v, "year") or hasattr(v, "hour"):
            return False
        t = str(v).strip()
        if re.fullmatch(r"[-+]?\d+([.,]\d+)?", t) or re.match(r"^\d{1,4}[-./:]\d", t):
            return False
    return True


def _header_labels(grid: pd.DataFrame, hrow: int) -> list[str]:
    """Header text per column; a following units/sub-header row is appended to each label."""
    if hrow < 0:
        return []
    top = ["" if _is_blank(v) else str(v) for v in grid.iloc[hrow]]
    if hrow + 1 < len(grid) and _is_text_row(grid.iloc[hrow + 1]):
        sub = ["" if _is_blank(v) else str(v) for v in grid.iloc[hrow + 1]]
        top = [f"{a} {b}".strip() for a, b in zip(top, sub)]
    return top


def _energy_unit(label: str) -> tuple[float, bool, str | None]:
    """(factor to kWh, is_power, note) from the energy column label. Default: kWh per interval."""
    n = re.sub(r"[\s·.\-_/()\[\],]", "", normalize_label(label))
    for pat, fac, power, name in [
        (r"mwh|mvtsaat|mvts", 1000.0, False, "MWh"), (r"kwh|kvtsaat|kvts", 1.0, False, "kWh"),
        (r"mw|mvt", 1000.0, True, "MW"), (r"kw|kvt", 1.0, True, "kW"),
        (r"wh|vtsaat", 0.001, False, "Wh"),
    ]:
        if re.search(pat, n):
            note = None if name == "kWh" else f"energy column unit {name} -> converted to kWh" + (
                " (power: hourly mean)" if power else "")
            return fac, power, note
    return 1.0, False, None


CUMULATIVE_HINTS = ["sayğac", "göstərici", "reading", "meter", "cumulative", "register", "counter", "kumulyativ"]


def _decumulate(out: pd.DataFrame, label: str = "") -> tuple[pd.DataFrame, str | None]:
    """Cumulative meter register (monotone counter) -> interval consumption.

    Needs a header hint, or >= 1 week of almost-monotone values (real consumption never is).
    """
    e = out[ENERGY]
    diffs = e.diff().dropna()
    hint = any(normalize_label(h) in normalize_label(label) for h in CUMULATIVE_HINTS)
    if len(diffs) < (24 if hint else 168) or e.isna().mean() > 0.1:
        return out, None
    if (diffs >= 0).mean() > 0.99 and e.iloc[-1] > 50 * max(diffs.median(), 1e-9):
        out = out.copy()
        out[ENERGY] = e.diff().clip(lower=0)
        out = out.iloc[1:].reset_index(drop=True)
        return out, "energy looked like a cumulative meter register -> converted to interval differences"
    return out, None


def _to_hourly(out: pd.DataFrame, is_power: bool) -> tuple[pd.DataFrame, str | None]:
    """Aggregate sub-hourly data to hours: energy SUM (or MEAN for power), temp/occupancy MEAN.

    Hours with missing intervals get the energy sum scaled up and is_imputed=True.
    """
    ts = out[TIMESTAMP]
    steps = ts.drop_duplicates().diff().dropna()
    step = steps.median() if len(steps) else pd.Timedelta("1h")
    off_grid = (ts != ts.dt.floor("h")).mean()
    if step >= pd.Timedelta("1h") and off_grid < 0.5:
        out = out.copy()
        out[TIMESTAMP] = ts.dt.floor("h")
        return out, None
    per_hour = max(1, int(round(pd.Timedelta("1h") / step)))
    key = ts.dt.floor("h").rename(TIMESTAMP)
    g = out.groupby(key, sort=True)
    agg = pd.DataFrame({
        TEMP: g[TEMP].mean(), OCCUPANCY: g[OCCUPANCY].mean(),
        "_day_type": g["_day_type"].first(), "_hour_type": g["_hour_type"].first(),
    })
    n = g[ENERGY].count()
    if is_power:
        agg[ENERGY] = g[ENERGY].mean()
    else:
        agg[ENERGY] = g[ENERGY].sum(min_count=1) * (per_hour / n.clip(lower=1)).where(n < per_hour, 1.0)
    agg[IS_IMPUTED] = (n < per_hour).to_numpy()
    agg = agg.reset_index()
    note = (f"sub-hourly data (step {step}) aggregated to hourly "
            f"{'mean (power)' if is_power else 'sum'}; {int((n < per_hour).sum())} incomplete hours scaled")
    return agg, note


def _to_naive_local(ts: pd.Series, tz: str = "Asia/Baku") -> pd.Series:
    if getattr(ts.dt, "tz", None) is not None:
        return ts.dt.tz_convert(tz).dt.tz_localize(None)
    return ts
