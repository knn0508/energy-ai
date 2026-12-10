"""Pure data helpers for the dashboard (no Streamlit imports — unit-testable).

Input is always a `PipelineResult` (DATA_CONTRACTS §7) or its parts; nothing here touches model
or anomaly internals.
"""
from __future__ import annotations

import hashlib
import re
import tempfile
from pathlib import Path

import pandas as pd

from src import contracts as C
from src.pipeline.exporter import export_findings, to_official_table

UPLOAD_SUFFIXES = (".xlsx", ".xlsm", ".xls", ".csv")


def file_digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def newest_version(paths) -> Path | None:
    """The path with the highest `_vN` suffix (numeric, so v10 > v9); unversioned names rank lowest."""
    def key(p: Path):
        m = re.search(r"_v(\d+)$", p.stem, re.IGNORECASE)
        return (int(m.group(1)) if m else 0, p.name)
    return max(paths, key=key, default=None)


def ranked_findings(findings: pd.DataFrame, max_rows: int = C.MAX_FINDINGS) -> pd.DataFrame:
    """Findings in the exact row order of the official table (evidence required, kWh desc, ≤ max_rows)."""
    if findings is None or findings.empty:
        return pd.DataFrame(columns=C.FINDING_FIELDS)
    f = findings[~is_structural(findings)].copy()
    f["excess_kwh"] = pd.to_numeric(f["excess_kwh"], errors="coerce")
    f = f[f["evidence"].fillna("").astype(str).str.strip() != ""]
    f = f.sort_values("excess_kwh", ascending=False, kind="stable").head(min(max_rows, C.MAX_FINDINGS))
    return f.reset_index(drop=True)


def is_structural(findings: pd.DataFrame) -> pd.Series:
    """Rows with confidence 'struktur' (constant offset, not a finding — DATA_CONTRACTS §5).
    Delegates to the pipeline exporter's definition when available (single source of truth)."""
    try:
        from src.pipeline.exporter import is_structural as _pipeline_is_structural
    except ImportError:  # exporter without struktur support yet → same rule from the contract
        _pipeline_is_structural = None
    if _pipeline_is_structural is not None and findings is not None and "confidence" in findings:
        return pd.Series(_pipeline_is_structural(findings), index=findings.index).astype(bool)
    if findings is None or "confidence" not in findings:
        return pd.Series(False, index=getattr(findings, "index", None), dtype=bool)
    return findings["confidence"].fillna("").astype(str).map(C.normalize_label) == C.CONF_STRUCTURAL


def structural_items(findings: pd.DataFrame) -> pd.DataFrame:
    """Structural recommendations, largest kWh first. Never part of the official table or headline savings."""
    if findings is None or findings.empty:
        return pd.DataFrame(columns=C.FINDING_FIELDS)
    f = findings[is_structural(findings)].copy()
    f["excess_kwh"] = pd.to_numeric(f["excess_kwh"], errors="coerce")
    return f.sort_values("excess_kwh", ascending=False, kind="stable").reset_index(drop=True)


def official_table(findings: pd.DataFrame) -> pd.DataFrame:
    """Official export table (exact EXPORT_COLUMNS), same row order as `ranked_findings` (no 'struktur' rows)."""
    return to_official_table(ranked_findings(findings))


def export_bytes(findings: pd.DataFrame, kind: str) -> bytes:
    """Bytes of the official export produced by the pipeline exporter. kind ∈ {'xlsx', 'csv'}.
    The full findings frame is passed: the exporter keeps 'struktur' rows out of the official sheet
    and writes them to 'Detallar' (DATA_CONTRACTS §5)."""
    if kind not in ("xlsx", "csv"):
        raise ValueError(f"unsupported export kind: {kind}")
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / f"findings.{kind}"
        export_findings(findings, out, also_csv=False)
        return out.read_bytes()


def heatmap_matrix(hourly: pd.DataFrame, only_flagged: bool = True) -> pd.DataFrame:
    """date × hour (0–23) matrix of excess kWh. With `only_flagged`, hours not flagged as anomalous
    (energy ≤ q85 band) count as 0, so only real waste stands out. Unmeasured hours stay NaN."""
    h = hourly[[C.TIMESTAMP, C.ENERGY, C.EXCESS] + ([C.ANOMALY_FLAG] if C.ANOMALY_FLAG in hourly else [])].copy()
    ts = pd.to_datetime(h[C.TIMESTAMP])
    val = pd.to_numeric(h[C.EXCESS], errors="coerce").clip(lower=0)
    if only_flagged and C.ANOMALY_FLAG in h:
        val = val.where(h[C.ANOMALY_FLAG].fillna(False).astype(bool), 0.0)
    val = val.where(h[C.ENERGY].notna())
    m = pd.DataFrame({"date": ts.dt.date, "hour": ts.dt.hour, "v": val}) \
        .groupby(["date", "hour"])["v"].sum(min_count=1).unstack("hour")
    return m.reindex(columns=range(24))


def waste_by(findings: pd.DataFrame, col: str, value: str = "excess_kwh") -> pd.Series:
    """Σ positive finding `value` (kWh or 'estimated_savings_azn') grouped by `col` ('category' or
    'day_part'), largest first (day parts in the official order)."""
    if findings is None or findings.empty or col not in findings or value not in findings:
        return pd.Series(dtype=float)
    v = pd.to_numeric(findings[value], errors="coerce").clip(lower=0)
    s = v.groupby(findings[col].fillna("—").astype(str)).sum(min_count=1).dropna()
    if col == "day_part":
        order = [d for d in C.DAY_PARTS if d in s.index] + [d for d in s.index if d not in C.DAY_PARTS]
        return s.reindex(order)
    return s.sort_values(ascending=False)


def finding_window(finding: pd.Series | dict, pad_frac: float = 0.25,
                   min_pad: pd.Timedelta = pd.Timedelta(hours=12)) -> tuple[pd.Timestamp, pd.Timestamp]:
    """Zoom range for a finding: its [start, end] padded on both sides."""
    start, end = pd.Timestamp(finding["start_time"]), pd.Timestamp(finding["end_time"])
    pad = max((end - start) * pad_frac, min_pad)
    return start - pad, end + pad


def flagged_hours(hourly: pd.DataFrame) -> pd.DataFrame:
    """Rows flagged as anomalous (energy > q85 band), for highlighting on the time series."""
    if C.ANOMALY_FLAG not in hourly:
        return hourly.iloc[0:0]
    return hourly[hourly[C.ANOMALY_FLAG].fillna(False).astype(bool)]


def fmt_num(x, digits: int = 0) -> str:
    """Azerbaijani-style number: space thousands separator, comma decimals; '—' for missing."""
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return "—"
    s = f"{float(x):,.{digits}f}"
    return s.replace(",", " ").replace(".", ",")


def merged_warnings(pipeline_warnings, validation_warnings) -> list[str]:
    """Pipeline + validation warnings without duplicates. The pipeline may already carry
    validation/loader notes with a 'data:' prefix; those are not repeated."""
    out: list[str] = []
    seen: set[str] = set()
    for w in list(pipeline_warnings or []) + list(validation_warnings or []):
        key = str(w).removeprefix("data:").strip()
        if key and key not in seen:
            seen.add(key)
            out.append(str(w))
    return out


def _hour_day_parts(hourly: pd.DataFrame) -> pd.Series:
    """Day part of every hourly row: the pipeline's own `day_part` column when present,
    else derived from the hour and workday flag (non-working days → 'qeyri-iş günü')."""
    if "day_part" in hourly:
        return hourly["day_part"].astype(str)
    ts = pd.to_datetime(hourly[C.TIMESTAMP])
    work = hourly[C.IS_WORKDAY].astype(bool) if C.IS_WORKDAY in hourly else pd.Series(ts.dt.dayofweek < 5,
                                                                                         index=hourly.index)
    dp = ts.dt.hour.map(C.hour_to_day_part)
    return dp.where(work, C.DP_NONWORKDAY)


def finding_hours_mask(hourly: pd.DataFrame, finding: pd.Series | dict) -> pd.Series:
    """Hours a finding actually covers: inside [start_time, end_time] AND in its day part
    ('bütün gün' = every hour of the window). A recurring finding spanning months therefore
    marks only its nights / non-working days, not the whole window."""
    ts = pd.to_datetime(hourly[C.TIMESTAMP])
    m = (ts >= pd.Timestamp(finding["start_time"])) & (ts <= pd.Timestamp(finding["end_time"]))
    dp = str(finding["day_part"])
    if dp != C.DP_ALLDAY:
        m &= _hour_day_parts(hourly) == dp
    return m


def findings_hours_mask(hourly: pd.DataFrame, findings: pd.DataFrame) -> pd.Series:
    m = pd.Series(False, index=hourly.index)
    if findings is not None:
        for _, f in findings.iterrows():
            m |= finding_hours_mask(hourly, f)
    return m
