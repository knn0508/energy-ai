"""Findings export in the official format (DATA_CONTRACTS §6). Owner: pipeline.

Sheet 1 `Tapıntılar` has exactly `EXPORT_COLUMNS`; sheet `Detallar` carries the extra fields;
rows with confidence == CONF_STRUCTURAL ('struktur', DATA_CONTRACTS §5) are never in the official
sheet/CSV — they are appended to `Detallar` marked as a recommendation (`Növ` column);
sheet `Hourly` (optional) the hourly predictions. CSV is UTF-8 with BOM so Excel shows ə/ş/ı/ğ.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from src import contracts as C

OFFICIAL_SHEET = "Tapıntılar"
DETAIL_SHEET = "Detallar"
HOURLY_SHEET = "Hourly"

DETAIL_COLUMNS = {
    "category": "Kateqoriya",
    "n_hours": "Saat sayı",
    "n_days": "Gün sayı",
    "estimated_savings_azn": "Təxmini dəyər, AZN",
    "recommendation": "Tövsiyə",
    "confidence": "Etibarlılıq",
}


KIND_COLUMN = "Növ"
KIND_FINDING = "tapıntı"
KIND_STRUCTURAL = "tövsiyə (struktur — rəsmi cədvəldə deyil)"


def is_structural(findings: pd.DataFrame) -> pd.Series:
    """Boolean mask of rows whose confidence is CONF_STRUCTURAL (case/space-insensitive)."""
    if findings is None or "confidence" not in findings:
        return pd.Series(False, index=getattr(findings, "index", None), dtype=bool)
    conf = findings["confidence"].astype("string").str.strip().str.lower()
    return conf.eq(C.CONF_STRUCTURAL).fillna(False).astype(bool)


def _fmt_dt(s: pd.Series) -> pd.Series:
    return pd.to_datetime(s).dt.strftime(C.EXPORT_DATETIME_FMT)


def _ranked(findings: pd.DataFrame, max_rows: int | None) -> pd.DataFrame:
    """Validated, evidence-only rows sorted by kWh (desc), optionally capped."""
    missing = [k for k in C.EXPORT_MAP if k not in findings.columns]
    if missing:
        raise ValueError(f"findings are missing required fields: {missing}")
    bad_dp = sorted(set(findings["day_part"].astype(str)) - set(C.DAY_PARTS))
    if bad_dp:
        raise ValueError(f"invalid day_part values {bad_dp}; allowed: {C.DAY_PARTS}")
    f = findings.copy()
    f["excess_kwh"] = pd.to_numeric(f["excess_kwh"], errors="coerce")
    # The official format ignores rows without evidence — never export them.
    f = f[f["evidence"].fillna("").astype(str).str.strip() != ""]
    f = f.sort_values("excess_kwh", ascending=False, kind="stable")
    if max_rows is not None:
        f = f.head(max_rows)
    return f.reset_index(drop=True)


def _official_columns(f: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame({
        "№": np.arange(1, len(f) + 1),
        C.EXPORT_MAP["start_time"]: _fmt_dt(f["start_time"]),
        C.EXPORT_MAP["end_time"]: _fmt_dt(f["end_time"]),
        C.EXPORT_MAP["day_part"]: f["day_part"].astype(str),
        C.EXPORT_MAP["excess_kwh"]: f["excess_kwh"].round(0).astype("Int64"),
        C.EXPORT_MAP["probable_cause"]: f["probable_cause"].astype(str),
        C.EXPORT_MAP["evidence"]: f["evidence"].astype(str),
    })
    return out[C.EXPORT_COLUMNS]


def to_official_table(findings: pd.DataFrame, max_rows: int = C.MAX_FINDINGS) -> pd.DataFrame:
    """Internal findings (FINDING_FIELDS) → official table, ranked by kWh, ≤ max_rows, exact headers.
    Structural rows are excluded."""
    max_rows = min(int(max_rows), C.MAX_FINDINGS)
    if findings is None or findings.empty:
        return pd.DataFrame(columns=C.EXPORT_COLUMNS)
    return _official_columns(_ranked(findings[~is_structural(findings)], max_rows))


def to_detail_table(findings: pd.DataFrame, max_rows: int = C.MAX_FINDINGS) -> pd.DataFrame:
    """Official rows (same order) + structural rows after them, with the extra fields and a `Növ`
    column telling findings from structural recommendations. Structural rows have no `№`."""
    max_rows = min(int(max_rows), C.MAX_FINDINGS)
    if findings is None or findings.empty:
        return pd.DataFrame(columns=[*C.EXPORT_COLUMNS, KIND_COLUMN])
    parts = []
    struct = is_structural(findings)
    for frame, cap, kind in ((findings[~struct], max_rows, KIND_FINDING), (findings[struct], None, KIND_STRUCTURAL)):
        if frame.empty:
            continue
        f = _ranked(frame, cap)
        if f.empty:
            continue
        t = _official_columns(f)
        if kind == KIND_STRUCTURAL:
            t["№"] = pd.NA
        t.insert(1, KIND_COLUMN, kind)
        extra = pd.DataFrame({label: f[k] for k, label in DETAIL_COLUMNS.items() if k in f.columns})
        parts.append(pd.concat([t, extra], axis=1))
    if not parts:
        return pd.DataFrame(columns=[*C.EXPORT_COLUMNS, KIND_COLUMN])
    return pd.concat(parts, ignore_index=True)


def _autosize(ws) -> None:
    for col in ws.columns:
        width = max((len(str(c.value)) for c in col if c.value is not None), default=8)
        ws.column_dimensions[col[0].column_letter].width = min(max(10, width + 2), 80)


def export_findings(findings: pd.DataFrame, output_path, max_rows: int = C.MAX_FINDINGS,
                    hourly: pd.DataFrame | None = None, also_csv: bool = True) -> list[Path]:
    """Write findings to `output_path` (.xlsx or .csv). For .xlsx a sibling .csv is also written
    when `also_csv`. Returns the written paths."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    official = to_official_table(findings, max_rows)
    ext = out.suffix.lower()
    written: list[Path] = []
    if ext == ".csv":
        official.to_csv(out, index=False, encoding="utf-8-sig")
        written.append(out)
        return written
    if ext not in (".xlsx", ".xlsm"):
        raise ValueError(f"Unsupported output type '{ext}' (use .xlsx or .csv)")
    with pd.ExcelWriter(out, engine="openpyxl") as xw:
        official.to_excel(xw, sheet_name=OFFICIAL_SHEET, index=False)
        to_detail_table(findings, max_rows).to_excel(xw, sheet_name=DETAIL_SHEET, index=False)
        if hourly is not None:
            h = hourly.copy()
            for c in h.columns:  # Excel can't store categoricals / tz-aware datetimes
                if isinstance(h[c].dtype, pd.CategoricalDtype):
                    h[c] = h[c].astype(str)
            h.to_excel(xw, sheet_name=HOURLY_SHEET, index=False)
        for ws in xw.book.worksheets:
            if ws.title != HOURLY_SHEET:
                _autosize(ws)
    written.append(out)
    if also_csv:
        csv = out.with_suffix(".csv")
        official.to_csv(csv, index=False, encoding="utf-8-sig")
        written.append(csv)
    return written


def export_hourly_csv(hourly: pd.DataFrame, path) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    hourly.to_csv(p, index=False, encoding="utf-8-sig")
    return p
