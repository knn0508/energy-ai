"""Robust fit-on-arrival of the counterfactual baseline.

Why robust: the baseline is trained on the same period that contains the waste. A plain fit learns
recurring waste as "normal". We therefore
  1. predict every hour **out-of-fold** (model trained on other contiguous time blocks), so an
     episode cannot explain itself;
  2. drop hours whose residual is > k·MAD above the median residual of their (day-part, day-type)
     group (and > k_neg·MAD below it — outages bias the baseline down);
  3. repeat 2–3 rounds on the cleaned set, then fit q50 and q85 on the kept hours.
"""
from __future__ import annotations

import hashlib
import time

import numpy as np
import pandas as pd

from src import contracts as C
from src.models.model_config import ModelConfig, as_config
from src.models.quantile_model import BaselineModel

MAD_SCALE = 1.4826


def select_features(feat_df: pd.DataFrame, feature_cols, config: ModelConfig) -> list[str]:
    excl = set(config.exclude_features)
    cols = [c for c in feature_cols if c in feat_df.columns and c not in excl]
    if not cols:
        raise ValueError("fit_baseline: no usable feature columns after exclusions")
    return cols


def group_keys(df: pd.DataFrame, config: ModelConfig) -> pd.Series:
    """(day-part, day-type) label per hour; derived from timestamp if the columns are absent."""
    parts = []
    ts = pd.to_datetime(df[C.TIMESTAMP]) if C.TIMESTAMP in df.columns else None
    for g in config.group_cols:
        if g in df.columns:
            parts.append(df[g].astype(str))
        elif g == "day_part" and ts is not None:
            parts.append(ts.dt.hour.map(C.hour_to_day_part))
        elif g == C.IS_WORKDAY and ts is not None:
            parts.append((ts.dt.dayofweek < 5).astype(str))
    if not parts:
        return pd.Series("all", index=df.index)
    key = parts[0]
    for p in parts[1:]:
        key = key + "|" + p
    return key


def contiguous_folds(n: int, k: int) -> np.ndarray:
    k = max(2, min(k, n // 24 or 2))
    return np.minimum(np.arange(n) * k // n, k - 1)


def interleaved_folds(ts: pd.Series, k: int, block_days: int) -> np.ndarray:
    """Blocks of `block_days` consecutive days assigned round-robin to k folds: every fold covers
    every season (no seasonal extrapolation), yet a block never sees its own hours."""
    day = (ts.dt.normalize() - ts.dt.normalize().min()).dt.days.to_numpy()
    return (day // block_days) % k


def oof_baseline(X: pd.DataFrame, y: np.ndarray, keep: np.ndarray, feature_cols, config: ModelConfig,
                 w: np.ndarray | None = None, ts: pd.Series | None = None) -> np.ndarray:
    """Out-of-fold q50 prediction for every row; training uses only `keep` rows of other folds."""
    if ts is not None and config.oof_block_days:
        folds = interleaved_folds(ts, config.oof_folds, config.oof_block_days)
    else:
        folds = contiguous_folds(len(X), config.oof_folds)
    if len(np.unique(folds)) < 2:  # e.g. period shorter than two blocks
        folds = contiguous_folds(len(X), config.oof_folds)
    screen_cfg = ModelConfig.from_dict(dict(config.to_dict(), n_estimators=config.oof_n_estimators,
                                            learning_rate=config.oof_learning_rate))
    pred = np.full(len(X), np.nan)
    for f in np.unique(folds):
        tr = (folds != f) & keep
        te = folds == f
        if tr.sum() < 48:  # not enough training hours for this fold: leave it unscreened
            continue
        m = BaselineModel(feature_cols, screen_cfg)
        m.fit(X[tr], y[tr], sample_weight=None if w is None else w[tr], quantiles=("baseline",))
        pred[te] = m.predict(X[te])[C.BASELINE].to_numpy()
    return pred


def trim_mask(resid: np.ndarray, groups: pd.Series, config: ModelConfig) -> tuple[np.ndarray, dict]:
    """True = keep. Per-group median/MAD thresholds with a cap on the dropped share."""
    keep = np.ones(len(resid), dtype=bool)
    stats = {}
    for g, idx in groups.groupby(groups.to_numpy()).indices.items():
        r = resid[idx]
        fin = np.isfinite(r)
        if fin.sum() < 10:
            continue
        med = np.median(r[fin])
        mad = max(MAD_SCALE * np.median(np.abs(r[fin] - med)), config.min_mad_kwh)
        z = (r - med) / mad
        drop = (z > config.mad_k) | (z < -config.mad_k_neg)
        cap = int(config.max_drop_frac * len(idx))
        if drop.sum() > cap:  # keep only the most extreme ones
            sev = np.where(z > 0, z / config.mad_k, -z / config.mad_k_neg)
            order = np.argsort(-np.where(drop, sev, -np.inf))
            drop = np.zeros_like(drop)
            drop[order[:cap]] = True
        keep[idx[drop]] = False
        stats[str(g)] = dict(n=int(len(idx)), median=round(float(med), 3), mad=round(float(mad), 3),
                             dropped=int(drop.sum()))
    return keep, stats


def day_trim_mask(y: np.ndarray, pred: np.ndarray, ts: pd.Series, groups: pd.Series, usable: np.ndarray,
                  config: ModelConfig) -> tuple[np.ndarray, dict]:
    """Day-level exclusion (True = keep). Unit = one calendar day x one (day-part, day-type) group.

    Multi-week waste blocks raise every hour by only ~20 %, inside hour-level noise, but a whole
    day-segment's consumption/prediction ratio is far less noisy. Units whose ratio exceeds the group's
    low-quantile ("clean") ratio by > day_k * lower-side MAD (and by at least `day_min_excess`) are
    dropped entirely.
    """
    keep = np.ones(len(y), dtype=bool)
    unit = pd.Series(ts.dt.strftime("%Y-%m-%d").to_numpy(), index=groups.index) + "#" + groups
    t = pd.DataFrame({"unit": unit.to_numpy(), "g": groups.to_numpy(),
                      "y": np.where(usable, y, np.nan), "p": np.where(usable, pred, np.nan)})
    t = t[np.isfinite(t["y"]) & np.isfinite(t["p"])]
    agg = t.groupby("unit").agg(g=("g", "first"), y=("y", "sum"), p=("p", "sum"), n=("y", "size"))
    agg = agg[(agg["n"] >= config.day_min_hours) & (agg["p"] > 0)]
    agg["ratio"] = agg["y"] / agg["p"]
    stats, drop_units = {}, []
    for g, a in agg.groupby("g"):
        if len(a) < 8:
            continue
        # Waste only ADDS energy and may cover a large share of days (2025: ~40 % of workdays at
        # +20 %), which makes the ratio distribution bimodal. Anchor the "clean" level on a low
        # quantile and measure spread from the lower side only, where waste days do not reach.
        r = a["ratio"]
        med = float(r.quantile(config.day_center_q))
        low = r[r <= med]
        mad = max(MAD_SCALE * float((med - low).median()) if len(low) >= 4 else 0.0, config.day_min_mad)
        z = (r - med) / mad
        bad = (z > config.day_k) & (r - med > config.day_min_excess)
        cap = int(config.day_max_drop_frac * len(a))
        if bad.sum() > cap:
            bad = z.where(bad).nlargest(cap).index
            bad = a.index.isin(bad)
        units = list(a.index[np.asarray(bad)])
        drop_units += units
        stats[str(g)] = dict(days=int(len(a)), median_ratio=round(med, 4), mad=round(mad, 4),
                             dropped_days=len(units))
    keep[unit.isin(set(drop_units)).to_numpy()] = False
    return keep, stats


def data_hash(feat_df: pd.DataFrame) -> str:
    cols = [c for c in (C.TIMESTAMP, C.ENERGY, C.TEMP) if c in feat_df.columns]
    h = pd.util.hash_pandas_object(feat_df[cols], index=False).to_numpy()
    return hashlib.sha256(h.tobytes()).hexdigest()[:16]


def fit_baseline(feat_df: pd.DataFrame, feature_cols, config=None) -> BaselineModel:
    """Fit the robust baseline. The returned model carries `train_mask_` (hours used in the final fit)
    and `metadata['robust']` (per-round drop statistics)."""
    t0 = time.perf_counter()
    cfg = as_config(config)
    df = feat_df.reset_index(drop=True)
    if C.TIMESTAMP in df.columns:
        df = df.sort_values(C.TIMESTAMP, kind="stable").reset_index(drop=True)
    cols = select_features(df, feature_cols, cfg)
    y = pd.to_numeric(df[C.ENERGY], errors="coerce").to_numpy(dtype=float)
    X = df[cols]
    w = np.ones(len(df))
    if C.IS_IMPUTED in df.columns:
        w = np.where(df[C.IS_IMPUTED].fillna(False).astype(bool), cfg.imputed_weight, 1.0)
    keep = np.isfinite(y) & (w > 0)
    groups = group_keys(df, cfg)
    usable = keep.copy()
    ts = pd.to_datetime(df[C.TIMESTAMP]) if C.TIMESTAMP in df.columns else None

    history = []
    n_days = (ts.max() - ts.min()).days + 1 if ts is not None else len(df) // 24
    rounds = cfg.robust_rounds if n_days >= cfg.min_train_days else 0
    for r in range(rounds):
        oof = oof_baseline(X, y, keep, cols, cfg, w, ts)
        new_keep, stats = trim_mask(y - oof, groups, cfg)
        day_stats = {}
        if cfg.day_level and ts is not None:
            day_keep, day_stats = day_trim_mask(y, oof, ts, groups, usable, cfg)
            new_keep &= day_keep
        new_keep &= usable
        changed = int((new_keep != keep).sum())
        keep = new_keep
        history.append(dict(round=r + 1, kept=int(keep.sum()), dropped=int((~keep).sum()), changed=changed,
                            groups=stats, day_groups=day_stats))
        if changed == 0:
            break

    model = BaselineModel(cols, cfg)
    model.fit(X[keep], y[keep], sample_weight=w[keep])
    model.train_mask_ = pd.Series(keep, index=df.index if C.TIMESTAMP not in df else pd.Index(df[C.TIMESTAMP]))
    model.metadata = dict(
        n_rows=int(len(df)), n_train=int(keep.sum()), robust=history, robust_skipped=rounds < cfg.robust_rounds, data_hash=data_hash(df),
        period_start=str(df[C.TIMESTAMP].min()) if C.TIMESTAMP in df else None,
        period_end=str(df[C.TIMESTAMP].max()) if C.TIMESTAMP in df else None,
        fit_seconds=round(time.perf_counter() - t0, 2),
    )
    return model
