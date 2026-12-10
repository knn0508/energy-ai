"""Hour- and segment-level waste scores (owner: anomaly).

Unit of detection = a *segment*: a maximal run of consecutive hours with the same day part
(one workday's 08:00–17:59, one night 23:00–04:59, one weekend/holiday block, …).
Single hourly flags are noise (~15 % of clean hours exceed q85), so nothing is reported per hour.

Two residual sources:
- "model":  energy − baseline_kwh (ml q50 counterfactual) on every day part;
- "rule":   non-working-day energy − median of measured workday-night hours within ±W days
            (both unoccupied; a model fitted on the whole period cannot see a waste that lasts
            all year, a rule with an independent reference can).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import theilslopes

from src import contracts as C

SEGMENT_COLS = ["seg", "day_part", "source", "start", "end", "n_hours", "n_valid", "actual_sum",
                "base_sum", "resid_sum", "resid_mean", "base_mean", "temp_mean", "occ_mean"]


def day_parts(df: pd.DataFrame) -> pd.Series:
    """Official day part per hour: the feature column if present, else from is_workday + hour."""
    if "day_part" in df.columns:
        dp = df["day_part"].astype(str)
        if dp.isin(C.DAY_PARTS).all():
            return dp
    ts = pd.to_datetime(df[C.TIMESTAMP])
    wd = df[C.IS_WORKDAY].astype(bool) if C.IS_WORKDAY in df else ts.dt.day_of_week < 5
    dp = ts.dt.hour.map(C.hour_to_day_part)
    return dp.where(wd, C.DP_NONWORKDAY).astype(str)


def valid_mask(df: pd.DataFrame, base_col: str) -> pd.Series:
    """Hours whose residual may be counted: measured energy, a baseline, not imputed."""
    m = df[C.ENERGY].notna() & df[base_col].notna()
    if C.IS_IMPUTED in df:
        m &= ~df[C.IS_IMPUTED].fillna(False).astype(bool)
    return m


def prepare_hourly(pred_df: pd.DataFrame) -> pd.DataFrame:
    """Sorted hourly frame with `dp`, segment id `seg`, `date` and model residual `resid`."""
    h = pred_df.copy()
    h[C.TIMESTAMP] = pd.to_datetime(h[C.TIMESTAMP])
    h = h.sort_values(C.TIMESTAMP).reset_index(drop=True)
    h["dp"] = day_parts(h).values
    step = h[C.TIMESTAMP].diff() != pd.Timedelta(hours=1)
    h["date"] = h[C.TIMESTAMP].dt.normalize()
    # a long holiday block is one day part but several days: one segment per calendar day there,
    # so a 3-day problem inside a 7-day holiday gets a 3-day window
    new_nw_day = (h["dp"] == C.DP_NONWORKDAY) & (h["date"] != h["date"].shift())
    h["seg"] = ((h["dp"] != h["dp"].shift()) | step | new_nw_day).cumsum() - 1
    ok = valid_mask(h, C.BASELINE)
    h["resid"] = (h[C.ENERGY] - h[C.BASELINE]).where(ok)
    return h


def offhours_rule_baseline(h: pd.DataFrame, window_days: int = 7, min_ref_hours: int = 12,
                           exclude_segs: set | None = None) -> pd.Series:
    """Rule reference for non-working-day hours: median of measured workday-night hours ±window days.

    NaN for other hours or when the window holds fewer than `min_ref_hours` reference hours.
    """
    out = pd.Series(np.nan, index=h.index)
    ok = valid_mask(h.assign(_b=0.0), "_b")
    clean = ~h["seg"].isin(exclude_segs) if exclude_segs else True
    ref = h.loc[ok & clean & (h["dp"] == C.DP_NIGHT), [C.TIMESTAMP, C.ENERGY]]
    nw = h["dp"] == C.DP_NONWORKDAY
    if ref.empty or not nw.any():
        return out
    rt = ref[C.TIMESTAMP].values
    rv = ref[C.ENERGY].to_numpy(float)
    w = np.timedelta64(window_days, "D")
    for d, idx in h[nw].groupby("date").groups.items():
        d64 = np.datetime64(d)
        lo, hi = np.searchsorted(rt, d64 - w), np.searchsorted(rt, d64 + w + np.timedelta64(1, "D"))
        if hi - lo >= min_ref_hours:
            out.loc[idx] = float(np.median(rv[lo:hi]))
    return out


def busy_days_off(h: pd.DataFrame, cfg: dict) -> pd.Series:
    """Non-working-day hours with occupancy far above the file's usual non-working-day level."""
    none = pd.Series(False, index=h.index)
    if C.OCCUPANCY not in h:
        return none
    nw = (h["dp"] == C.DP_NONWORKDAY) & h[C.OCCUPANCY].notna()
    if nw.sum() < 24:
        return none
    occ = h.loc[nw, C.OCCUPANCY].astype(float)
    med = float(occ.median())
    mad = 1.4826 * float((occ - med).abs().median())
    none[nw] = occ > med + max(cfg["occ_high_mad"] * mad, cfg["occ_high_rel"] * max(med, 1.0))
    return none


def occupancy_effect(h: pd.DataFrame, ref: pd.Series, cfg: dict) -> pd.Series:
    """kWh/h that extra people add on 'busy days off' relative to the reference `ref`.

    The kWh slope per extra person (above the usual non-working-day occupancy) is fitted on the
    file's own non-working-day hours (robust Theil–Sen of energy − ref). Returns a series that is
    0 except on busy hours; all zeros when occupancy is missing, rarely high, or has no
    significant positive effect.
    """
    zero = pd.Series(0.0, index=h.index)
    busy = busy_days_off(h, cfg)
    if not cfg.get("occupancy_adjust", True) or busy.sum() < cfg["occ_min_high_hours"]:
        return zero
    nw = (h["dp"] == C.DP_NONWORKDAY) & h[C.OCCUPANCY].notna()
    ok = nw & valid_mask(h.assign(_b=ref), "_b")
    if ok.sum() < 24:
        return zero
    med = float(h.loc[nw, C.OCCUPANCY].median())
    x = (h.loc[ok, C.OCCUPANCY].astype(float) - med).where(busy[ok], 0.0)
    # a slope learned from one or two busy days cannot be told apart from whatever else happened then
    busy_days = h.loc[x.index[x > 0], "date"].nunique()
    if (x > 0).sum() < cfg["occ_min_high_hours"] or busy_days < cfg["occ_min_high_days"]:
        return zero
    r = (h.loc[ok, C.ENERGY] - ref[ok]).to_numpy(float)
    xv = x.to_numpy(float)
    if len(xv) > 3000:   # Theil–Sen is O(n²): thin out the zero-excess hours deterministically
        keep = np.where(xv > 0)[0]
        rest = np.where(xv == 0)[0][:: max(1, int((xv == 0).sum() // 1500))]
        sel = np.sort(np.concatenate([keep, rest]))
        r, xv = r[sel], xv[sel]
    slope, _, lo, _ = theilslopes(r, xv)
    if not (np.isfinite(slope) and lo > 0):
        return zero
    zero[x.index] = slope * x
    return zero


def segment_table(h: pd.DataFrame, base_col: str, source: str,
                  day_parts_only: list[str] | None = None) -> pd.DataFrame:
    """Aggregate hours into segments using residual energy − `base_col` (signed, valid hours only)."""
    ok = valid_mask(h, base_col)
    sub = h if day_parts_only is None else h[h["dp"].isin(day_parts_only)]
    if sub.empty:
        return pd.DataFrame(columns=SEGMENT_COLS)
    okk = ok.loc[sub.index]
    e = sub[C.ENERGY].where(okk)
    b = sub[base_col].where(okk)
    g = pd.DataFrame({
        "seg": sub["seg"], "day_part": sub["dp"], "ts": sub[C.TIMESTAMP], "valid": okk,
        "actual": e, "base": b, "resid": e - b,
        "temp": sub[C.TEMP] if C.TEMP in sub else np.nan,
        "occ": sub[C.OCCUPANCY] if C.OCCUPANCY in sub else np.nan,
    }).groupby("seg", sort=True)
    t = g.agg(day_part=("day_part", "first"), start=("ts", "min"), end=("ts", "max"),
              n_hours=("ts", "size"), n_valid=("valid", "sum"), actual_sum=("actual", "sum"),
              base_sum=("base", "sum"), resid_sum=("resid", "sum"), temp_mean=("temp", "mean"),
              occ_mean=("occ", "mean")).reset_index()
    nv = t["n_valid"].replace(0, np.nan)
    t["resid_mean"] = t["resid_sum"] / nv
    t["base_mean"] = t["base_sum"] / nv
    t["source"] = source
    return t[SEGMENT_COLS]


def noise_scale(resid_mean: pd.Series, base_mean: pd.Series) -> float:
    """Segment-to-segment noise: robust (MAD) scale of first differences / √2.

    Differencing makes it insensitive to long elevated blocks (which inflate a plain MAD), so it
    measures day-to-day scatter only. Floored at 0.5 % of the typical baseline.
    """
    r = resid_mean.dropna().to_numpy(float)
    floor = max(0.005 * float(np.nanmedian(base_mean)) if base_mean.notna().any() else 0.0, 1e-3)
    if r.size < 3:
        return floor
    d = np.diff(r)
    s = 1.4826 * float(np.median(np.abs(d - np.median(d)))) / np.sqrt(2)
    return max(s, floor)


def score_segments(seg: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """Add z, rel, hi, lo flags per segment (noise estimated per source × day part)."""
    seg = seg.copy()
    seg["sigma"] = np.nan
    for _, idx in seg.groupby(["source", "day_part"]).groups.items():
        s = seg.loc[idx]
        # noise of a mean shrinks with √n: scale to each segment's own length (1-h Friday-night
        # stubs are noisier than full 6-h nights)
        n_typ = float(s["n_valid"][s["n_valid"] > 0].median()) if (s["n_valid"] > 0).any() else 1.0
        sig = noise_scale(s["resid_mean"], s["base_mean"])
        seg.loc[idx, "sigma"] = sig * np.sqrt(n_typ / s["n_valid"].clip(lower=1))
    seg["z"] = seg["resid_mean"] / seg["sigma"]
    seg["rel"] = seg["resid_mean"] / seg["base_mean"].where(seg["base_mean"] > 0)
    has = seg["n_valid"] > 0
    min_rel = np.where(seg["source"] == "rule", max(cfg["min_rel_hi"], cfg["offhours_min_rel"]), cfg["min_rel_hi"])
    seg["hi"] = has & (seg["z"] >= cfg["z_hi"]) & (seg["rel"].fillna(0) >= min_rel) \
        & (seg["resid_mean"] >= cfg["min_abs_hi_kwh_h"])
    seg["lo"] = has & (seg["z"] >= cfg["z_lo"]) & (seg["resid_mean"] > 0)
    seg["pos"] = has & (seg["resid_mean"] > 0)
    return seg


def detect_segments(pred_df: pd.DataFrame, cfg: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (hourly frame with residual columns, scored segment table for all sources)."""
    h = prepare_hourly(pred_df)
    seg = segment_table(h, C.BASELINE, "model")
    if seg.empty:
        return h, seg.assign(sigma=[], z=[], rel=[], hi=[], lo=[], pos=[])
    seg = score_segments(seg, cfg)
    h["occ_busy"] = busy_days_off(h, cfg)
    h["occ_adjusted"] = False
    if cfg.get("offhours_rule", True):
        # reference = workday nights the model did NOT flag (an injected/real night problem must not
        # raise the reference of the neighbouring days off)
        flagged = set(seg.loc[seg["lo"], "seg"].astype(int))
        h["rule_base"] = offhours_rule_baseline(h, cfg["offhours_ref_window_days"],
                                                cfg["offhours_min_ref_hours"], flagged)
        if h["rule_base"].notna().any():
            # people on a day off are not waste: the occupancy slope is fitted against the
            # occupancy-blind rule reference, then it lifts BOTH references on busy hours
            eff = occupancy_effect(h, h["rule_base"], cfg)
            if (eff > 0).any():
                h["rule_base"] = h["rule_base"] + eff
                busy = (eff > 0) & h["rule_base"].notna()
                h["occ_adjusted"] = busy
                h.loc[busy, C.BASELINE] = np.maximum(h.loc[busy, C.BASELINE], h.loc[busy, "rule_base"])
                h["resid"] = (h[C.ENERGY] - h[C.BASELINE]).where(valid_mask(h, C.BASELINE))
                seg = score_segments(segment_table(h, C.BASELINE, "model"), cfg)
            rule = segment_table(h, "rule_base", "rule", [C.DP_NONWORKDAY])
            if not rule.empty:
                seg = pd.concat([seg, score_segments(rule, cfg)], ignore_index=True)
    return h, seg
