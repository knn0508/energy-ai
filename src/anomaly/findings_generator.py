"""≤ 25 findings rows in FINDING_FIELDS (owner: anomaly).

kWh rule (DATA_CONTRACTS §4): a finding's kWh = SIGNED Σ(actual − reference) over the finding's
valid hours (never Σ clipped excess_kwh). Rows are ranked by kWh.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src import contracts as C
from src.anomaly.anomaly_detector import detect_segments, valid_mask
from src.anomaly.categorizer import categorize
from src.anomaly.domain_rules import make_config
from src.anomaly.event_aggregator import Event, aggregate, allday_days, dedupe, merge_all_day

_UNIT = {C.DP_WORK: "iş günü", C.DP_NIGHT: "gecə", C.DP_EARLY: "səhər", C.DP_EVENING: "axşam",
         C.DP_NONWORKDAY: "qeyri-iş günü", C.DP_ALLDAY: "gün"}


def _similar_day_excess(h: pd.DataFrame) -> pd.Series | None:
    """Per-workday work-hour excess vs similar-temperature workdays (cross-check only)."""
    try:
        from src.features import similar_day_reference
        d = similar_day_reference(h)
        return d.set_index(pd.to_datetime(d["date"]))["excess_kwh"]
    except Exception:  # noqa: BLE001 — optional evidence, never fatal
        return None


def _event_hours(h: pd.DataFrame, ev: Event) -> pd.DataFrame:
    base_col = "rule_base" if ev.source == "rule" else C.BASELINE
    sub = h[h["seg"].isin(ev.segs)]
    ok = valid_mask(sub, base_col)
    return sub[ok].assign(_ref=sub[base_col], _r=sub[C.ENERGY] - sub[base_col])


def _evidence(ev: Event, hrs: pd.DataFrame, dp: str, occ_ref: float | None,
              sim: pd.Series | None) -> tuple[str, int, int, int | None]:
    n_hours = len(hrs)
    n_days = int(hrs["date"].nunique())
    act, base = hrs[C.ENERGY].mean(), hrs["_ref"].mean()
    # 'Sübut (qısa)' must stay short (~250 chars): key numbers only
    parts = [(f"Orta yük {act:.0f} vs gözlənilən {base:.0f} kVt·saat/saat ({(act - base) / base:+.0%})"
              if base > 0 else f"Orta yük {act:.0f} kVt·saat/saat")]
    parts.append(f"{n_days} {_UNIT.get(dp, 'gün')}, {n_hours} saat")
    peak_hour = None
    by_hour = hrs.groupby(hrs[C.TIMESTAMP].dt.hour)["_r"].mean()
    if len(by_hour) > 1 and dp != C.DP_NONWORKDAY:
        peak_hour = int(by_hour.idxmax())
    if C.OCCUPANCY in hrs and hrs[C.OCCUPANCY].notna().any():
        occ = hrs[C.OCCUPANCY].mean()
        if occ_ref is not None and abs(occ - occ_ref) <= 0.1 * max(occ_ref, 1.0):
            parts.append(f"insan sayı normal ({occ:.0f}, adi {occ_ref:.0f})")
        else:
            parts.append(f"insan sayı {occ:.0f}" + (f" (adi {occ_ref:.0f})" if occ_ref is not None else ""))
    if peak_hour is not None:
        parts.append(f"ən çox artım {peak_hour:02d}:00-da")
    if ev.source == "rule":
        parts.append("baza: ±7 gün iş günü gecələrinin medianı")
        if ev.structural:
            parts = ["Daimi rejim fərqi (hadisə deyil, struktur tövsiyə): " + parts[0][0].lower() + parts[0][1:]] \
                + parts[1:] + ["başlanğıc/bitmə anı yoxdur"]
    elif sim is not None and dp == C.DP_WORK:
        days = hrs["date"].unique()
        s = sim.reindex(pd.to_datetime(days)).dropna()
        if len(s):
            parts.append(f"yoxlama (oxşar temperaturlu günlər): {s.sum():+.0f} kVt·saat")
    return "; ".join(parts), n_hours, n_days, peak_hour


def _occupancy_state(hrs: pd.DataFrame) -> str:
    if C.OCCUPANCY not in hrs or not hrs[C.OCCUPANCY].notna().any():
        return "unknown"
    # share of DAYS with busy hours: people come in the daytime only, so an hour share would call a
    # busy day off "mostly empty"
    share = float(hrs.groupby("date")["occ_busy"].any().mean())
    if share == 0:
        return "normal"
    if share < 0.5:
        return "mixed"
    return "adjusted" if hrs["occ_adjusted"].any() else "busy"


def _nights_elevated(hrs: pd.DataFrame, cfg: dict) -> bool:
    """True when the event's night hours themselves are above their reference."""
    night = hrs[hrs[C.TIMESTAMP].dt.hour.map(C.hour_to_day_part) == C.DP_NIGHT]
    if night.empty:
        return False
    excess = float(night["_r"].mean())
    return excess > 0 and excess >= cfg["min_rel_hi"] * float(night["_ref"].mean())


def build_events(pred_df: pd.DataFrame, cfg: dict) -> tuple[pd.DataFrame, pd.DataFrame, list[Event]]:
    h, seg = detect_segments(pred_df, cfg)
    total = float(h[C.ENERGY].sum(skipna=True))
    mean_load = float(h[C.ENERGY].mean(skipna=True)) if len(h) else 0.0
    allday, used = allday_days(seg, cfg, total, mean_load)
    rest = seg[~seg["seg"].isin(used)] if used else seg   # same segment ids for model and rule rows
    events = dedupe(merge_all_day(aggregate(rest, cfg, total, mean_load), cfg, seg) + allday)
    return h, seg, sorted(events, key=lambda e: -e.kwh)


def generate_findings(pred_df: pd.DataFrame, max_rows: int = C.MAX_FINDINGS, config: dict | None = None,
                      thresholds: dict | None = None,
                      tariff_azn_per_kwh: float | None = None) -> pd.DataFrame:
    """Findings table (FINDING_FIELDS), ≤ max_rows rows, ranked by excess_kwh (descending)."""
    cfg = make_config(config, thresholds)
    max_rows = min(int(max_rows), C.MAX_FINDINGS)
    empty = pd.DataFrame(columns=C.FINDING_FIELDS)
    if pred_df is None or len(pred_df) == 0 or max_rows <= 0:
        return empty
    h, seg, events = build_events(pred_df, cfg)
    if not events:
        return empty

    # typical occupancy per day part on non-elevated segments (for evidence)
    occ_ref: dict[str, float] = {}
    if C.OCCUPANCY in h and not seg.empty:
        normal = seg[(seg["source"] == "model") & ~seg["lo"]]
        for dp, g in normal.groupby("day_part"):
            v = g["occ_mean"].median()
            if pd.notna(v):
                occ_ref[dp] = float(v)
    sim = _similar_day_excess(h) if any(e.day_part == C.DP_WORK for e in events) else None

    model_segs = {s for e in events if e.source != "rule" for s in e.segs}
    rows = []
    for ev in events:
        hrs = _event_hours(h, ev)
        if ev.structural:
            hrs = hrs[~hrs["seg"].isin(model_segs)]
        if hrs.empty:
            continue
        kwh = float(hrs["_r"].sum())
        if kwh <= 0:
            continue
        dp_hint = ev.day_part if len(set(ev.parts)) <= 1 else C.DP_ALLDAY
        evidence, n_hours, n_days, peak = _evidence(ev, hrs, dp_hint, occ_ref.get(dp_hint), sim)
        # daily-mean outdoor temperature of the event's dates (all 24 h) decides the HVAC regime
        temp = float(h.loc[h["date"].isin(hrs["date"].unique()), C.TEMP].mean()) if C.TEMP in h else float("nan")
        nights = _nights_elevated(hrs, cfg)
        if dp_hint == C.DP_ALLDAY and not nights:
            evidence += "; gecə saatları normal səviyyədə"
        cat = categorize(ev, temp, peak, cfg, _occupancy_state(hrs), nights)
        rows.append({
            "start_time": hrs[C.TIMESTAMP].min(),
            "end_time": hrs[C.TIMESTAMP].max() + pd.Timedelta(minutes=59),
            "day_part": cat["day_part"], "category": cat["category"],
            "excess_kwh": round(kwh, 0), "probable_cause": cat["probable_cause"],
            "evidence": evidence, "n_hours": n_hours, "n_days": n_days,
            "estimated_savings_azn": round(kwh * tariff_azn_per_kwh, 1) if tariff_azn_per_kwh else np.nan,
            "recommendation": cat["recommendation"], "confidence": cat["confidence"],
        })
    if not rows:
        return empty
    out = pd.DataFrame(rows, columns=C.FINDING_FIELDS)
    out = out.sort_values(["excess_kwh", "start_time"], ascending=[False, True], kind="stable")
    # max_rows caps the official (non-struktur) rows; structural rows ride along (DATA_CONTRACTS §5)
    struct = out["confidence"] == C.CONF_STRUCTURAL
    keep = struct | (struct.eq(False).cumsum() <= max_rows)
    return out[keep].reset_index(drop=True)
