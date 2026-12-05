"""Model evaluation: ASHRAE 14 metrics, time-block CV, contamination (injection) experiment.

CLI (writes JSON with every number used in reports/model_performance.md):
    python -m src.models.evaluation --input data/raw/Dataset_2025_ENERGY_AI_HACKATHON_v2.xlsx \
        --out artifacts/evaluation.json [--save-model artifacts]
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from src import contracts as C
from src.models.model_config import ModelConfig, as_config
from src.models.predict import predict
from src.models.reference import reference_baseline
from src.models.train import fit_baseline

# ASHRAE Guideline 14 calibration targets for hourly data
CVRMSE_TARGET = 30.0
NMBE_TARGET = 10.0


# ── metrics ─────────────────────────────────────────────────────────────────────────────────
def pinball(y, q, alpha: float) -> float:
    d = np.asarray(y, float) - np.asarray(q, float)
    return float(np.mean(np.maximum(alpha * d, (alpha - 1) * d)))


def regression_metrics(y, yhat, n_params: int = 1) -> dict:
    """MAE, RMSE, CV(RMSE) %, NMBE % (ASHRAE 14 definitions, n - p in the denominator)."""
    y = np.asarray(y, float)
    yhat = np.asarray(yhat, float)
    ok = np.isfinite(y) & np.isfinite(yhat)
    y, yhat = y[ok], yhat[ok]
    n = len(y)
    if n <= n_params:
        return dict(n=n, mae=np.nan, rmse=np.nan, cv_rmse_pct=np.nan, nmbe_pct=np.nan)
    ybar = y.mean()
    rmse = float(np.sqrt(np.sum((y - yhat) ** 2) / (n - n_params)))
    return dict(
        n=int(n), mae=float(np.mean(np.abs(y - yhat))), rmse=rmse,
        cv_rmse_pct=float(100 * rmse / ybar),
        nmbe_pct=float(100 * np.sum(y - yhat) / ((n - n_params) * ybar)),
    )


def _r(d: dict, nd: int = 3) -> dict:
    return {k: (round(v, nd) if isinstance(v, float) else v) for k, v in d.items()}


# ── time-block cross-validation ─────────────────────────────────────────────────────────────
def cross_validate(feat_df: pd.DataFrame, feature_cols, config=None, block: str = "M",
                   clean_mask: pd.Series | None = None) -> dict:
    """Leave-one-block-out (default: calendar month). The robust fit is re-run on each training set.

    `clean_mask` (aligned to feat_df.index; True = believed waste-free, e.g. the full-data robust fit's
    kept hours) restricts the "clean" metrics and q85 coverage.
    """
    cfg = as_config(config)
    df = feat_df.sort_values(C.TIMESTAMP)
    ts = pd.to_datetime(df[C.TIMESTAMP])
    blocks = ts.dt.to_period(block).astype(str)
    preds = []
    t0 = time.perf_counter()
    for b in blocks.unique():
        te = blocks == b
        if te.sum() < 24 or (~te).sum() < 24 * 14:
            continue
        m = fit_baseline(df[~te], feature_cols, cfg)
        p = predict(m, df[te])
        p["cv_block"] = b
        preds.append(p)
    oof = pd.concat(preds)
    y, b50, b85 = oof[C.ENERGY], oof[C.BASELINE], oof[C.UPPER]
    res = dict(
        block=block, n_blocks=len(preds), seconds=round(time.perf_counter() - t0, 1),
        all_hours=_r(regression_metrics(y, b50)),
        pinball_q50=round(pinball(y, b50, cfg.quantile_baseline), 3),
        pinball_q85=round(pinball(y, b85, cfg.quantile_upper), 3),
        coverage_q85_all=round(float((y <= b85).mean()), 4),
        per_block={b: _r(regression_metrics(g[C.ENERGY], g[C.BASELINE]), 2)
                   for b, g in oof.groupby("cv_block")},
    )
    if clean_mask is not None:
        cm = clean_mask.reindex(oof.index).fillna(False).astype(bool)
        res["clean_hours"] = _r(regression_metrics(y[cm], b50[cm]))
        res["coverage_q85_clean"] = round(float((y[cm] <= b85[cm]).mean()), 4)
        res["coverage_q50_clean"] = round(float((y[cm] <= b50[cm]).mean()), 4)
    res["_oof"] = oof
    return res


# ── contamination experiment ────────────────────────────────────────────────────────────────
def inject_plateau(feat_df: pd.DataFrame, start, n_days: int, kwh: float = 40.0,
                   hours=(23, 0, 1, 2, 3, 4), only_nonworkday: bool = False) -> tuple[pd.DataFrame, pd.Series]:
    """Add `kwh` to the given hours of every day in [start, start + n_days). Returns (df, injected_mask)."""
    df = feat_df.copy()
    ts = pd.to_datetime(df[C.TIMESTAMP])
    t0 = pd.Timestamp(start)
    mask = (ts >= t0) & (ts < t0 + pd.Timedelta(days=n_days)) & ts.dt.hour.isin(hours)
    if only_nonworkday:
        mask &= ~df[C.IS_WORKDAY].astype(bool)
    df.loc[mask, C.ENERGY] = df.loc[mask, C.ENERGY] + kwh
    return df, mask


def injection_experiment(feat_df: pd.DataFrame, feature_cols, scenarios: list[dict], config=None) -> list[dict]:
    """For each scenario: how much of the injected plateau the baseline absorbs, plain vs robust.

    absorbed_kwh_per_h = mean over injected hours of (baseline_fit_on_injected − baseline_fit_on_original).
    recovered_pct = Σ_inj (y_inj − baseline_inj) − Σ_inj (y_orig − baseline_orig), as % of injected kWh.
    """
    cfg = as_config(config)
    variants = {"plain": ModelConfig.from_dict(dict(cfg.to_dict(), robust_rounds=0)), "robust": cfg}
    base_pred = {k: predict(fit_baseline(feat_df, feature_cols, c), feat_df) for k, c in variants.items()}
    out = []
    for sc in scenarios:
        inj, mask = inject_plateau(feat_df, **sc)
        truth = float((inj[C.ENERGY] - feat_df[C.ENERGY])[mask].sum())
        row = dict(scenario={k: str(v) for k, v in sc.items()}, injected_hours=int(mask.sum()),
                   injected_kwh=round(truth, 1))
        for k, c in variants.items():
            p = predict(fit_baseline(inj, feature_cols, c), inj)
            p0 = base_pred[k]
            absorbed = float((p[C.BASELINE] - p0[C.BASELINE])[mask].mean())
            rec = float(((p[C.ENERGY] - p[C.BASELINE]) - (p0[C.ENERGY] - p0[C.BASELINE]))[mask].sum())
            row[k] = dict(absorbed_kwh_per_h=round(absorbed, 2), recovered_pct=round(100 * rec / truth, 1),
                          flagged_pct=round(100 * float(p[C.ANOMALY_FLAG][mask].mean()), 1))
        out.append(row)
    return out


def reference_disagreement(pred_df: pd.DataFrame, ref: pd.Series) -> dict:
    """Where the ML baseline sits well above the low-quantile physical reference (per day-part/day-type)."""
    ts = pd.to_datetime(pred_df[C.TIMESTAMP])
    wd = pred_df[C.IS_WORKDAY].astype(bool).map({True: "workday", False: "non-workday"})
    key = wd + " | " + ts.dt.hour.map(C.hour_to_day_part)
    gap = pred_df[C.BASELINE] - ref
    tab = pd.DataFrame({"key": key, "baseline": pred_df[C.BASELINE], "reference": ref, "gap": gap,
                        "energy": pred_df[C.ENERGY]})
    agg = tab.groupby("key").agg(hours=("gap", "size"), mean_energy=("energy", "mean"),
                                 mean_baseline=("baseline", "mean"), mean_reference=("reference", "mean"),
                                 mean_gap=("gap", "mean"))
    agg["gap_pct_of_reference"] = 100 * agg["mean_gap"] / agg["mean_reference"]
    return agg.round(2).to_dict(orient="index")


# ── CLI ─────────────────────────────────────────────────────────────────────────────────────
def _load_canonical(path: str) -> pd.DataFrame:
    try:
        from src.data.loader import load_dataset  # type: ignore
    except ImportError:
        load_dataset = None
    if load_dataset is not None:
        df = load_dataset(path)
        try:
            from src.data.preprocessing import preprocess  # type: ignore
            df = preprocess(df)
            if isinstance(df, tuple):
                df = df[0]
        except ImportError:
            pass
        return df
    # DEV-ONLY fallback until src.data.loader is merged: positional reader for the known 2025 layout.
    print("WARNING: src.data.loader not available — using dev-only positional reader (2025 layout)")
    r = pd.read_excel(path, header=9)
    cols = list(r.columns)
    return pd.DataFrame({
        C.TIMESTAMP: pd.to_datetime(r[cols[0]].astype(str) + " " + r[cols[1]].astype(str)),
        C.ENERGY: r[cols[2]].astype(float), C.TEMP: r[cols[5]].astype(float),
        C.OCCUPANCY: r[cols[6]].astype(float),
        C.IS_WORKDAY: r[cols[3]].map(C.normalize_label).isin(C.WORKDAY_VALUES),
        C.IS_WORK_HOUR: r[cols[4]].map(C.normalize_label).isin(C.WORK_HOUR_VALUES),
        C.IS_IMPUTED: False,
    })


def default_scenarios(feat_df: pd.DataFrame) -> list[dict]:
    """Night plateaus of +40 kWh at several positions/lengths, plus a non-workday all-day plateau.
    Start dates are derived from the data period (no hard-coded dates)."""
    ts = pd.to_datetime(feat_df[C.TIMESTAMP])
    t0, span = ts.min().normalize(), (ts.max() - ts.min()).days
    sc = []
    for frac, days in [(0.15, 14), (0.20, 28), (0.55, 28), (0.40, 56), (0.70, 84)]:
        if days < span:
            sc.append(dict(start=(t0 + pd.Timedelta(days=int(frac * span))).date(), n_days=days, kwh=40.0))
    if 56 < span:
        sc.append(dict(start=(t0 + pd.Timedelta(days=int(0.3 * span))).date(), n_days=56, kwh=40.0,
                       hours=tuple(range(24)), only_nonworkday=True))
    sc.append(dict(start=t0.date(), n_days=span + 1, kwh=40.0))  # every night, whole period (worst case)
    return sc


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", default="artifacts/evaluation.json")
    ap.add_argument("--save-model", default=None, help="directory to save the full-data model")
    ap.add_argument("--skip-injection", action="store_true")
    a = ap.parse_args(argv)

    from src.features import build_features
    canon = _load_canonical(a.input)
    feat, fc = build_features(canon)
    cfg = ModelConfig()

    t = time.perf_counter()
    model = fit_baseline(feat, fc, cfg)
    fit_s = time.perf_counter() - t
    full = predict(model, feat)
    clean = pd.Series(model.train_mask_.to_numpy(), index=feat.sort_values(C.TIMESTAMP).index)

    report = dict(input=str(a.input), n_rows=len(feat), features=model.feature_cols,
                  config=cfg.to_dict(), fit_seconds_full=round(fit_s, 2),
                  robust_history=[{k: v for k, v in h.items() if k != "groups"} for h in model.metadata["robust"]],
                  in_sample=_r(regression_metrics(full[C.ENERGY], full[C.BASELINE])))
    for name, c in [("robust", cfg), ("plain", ModelConfig(robust_rounds=0))]:
        cv = cross_validate(feat, fc, c, clean_mask=clean)
        cv.pop("_oof")
        report[f"cv_month_{name}"] = cv
    ref = reference_baseline(feat)
    report["reference_disagreement"] = reference_disagreement(full, ref)
    if not a.skip_injection:
        report["injection"] = injection_experiment(feat, fc, default_scenarios(feat), cfg)

    if a.save_model:
        model.metadata["metrics"] = dict(in_sample=report["in_sample"],
                                         cv_month=report["cv_month_robust"]["all_hours"],
                                         cv_month_clean=report["cv_month_robust"].get("clean_hours"),
                                         coverage_q85_clean=report["cv_month_robust"].get("coverage_q85_clean"))
        model.save(a.save_model)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("fit_seconds_full", "in_sample")}, indent=1))
    for n in ("robust", "plain"):
        cv = report[f"cv_month_{n}"]
        print(n, cv["all_hours"], cv.get("clean_hours"), "cov85 clean", cv.get("coverage_q85_clean"))
    for row in report.get("injection", []):
        print(row)
    return report


if __name__ == "__main__":
    main()
