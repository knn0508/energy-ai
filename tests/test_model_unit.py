"""Unit tests for src.models (owner: ml). Synthetic data only — deterministic and fast."""
from __future__ import annotations

import time

import numpy as np
import pandas as pd
import pytest

from src import contracts as C
from src.features import build_features
from src.models.evaluation import inject_plateau, regression_metrics
from src.models.model_config import ModelConfig
from src.models.predict import predict
from src.models.quantile_model import BaselineModel
from src.models.reference import REFERENCE, reference_baseline
from src.models.train import fit_baseline

FAST = dict(n_estimators=150, learning_rate=0.08)


def synth_canon(start="2031-01-01", days=182, seed=0, noise=0.03) -> pd.DataFrame:
    """Clean office building: base load 40 kWh, work hours add 250 kWh + HVAC on CDH/HDH."""
    ts = pd.date_range(start, periods=24 * days, freq="h")
    rng = np.random.default_rng(seed)
    doy = ts.day_of_year.to_numpy()
    hour = ts.hour.to_numpy()
    temp = 15 - 12 * np.cos(2 * np.pi * (doy - 15) / 365) + 4 * np.sin(2 * np.pi * (hour - 9) / 24) \
        + rng.normal(0, 1.0, len(ts))
    workday = ts.day_of_week.to_numpy() < 5
    work = workday & (hour >= C.WORK_START_HOUR) & (hour < C.WORK_END_HOUR)
    occ = np.where(work, rng.normal(1120, 20, len(ts)), rng.integers(2, 8, len(ts))).astype(float)
    cdh, hdh = np.maximum(0, temp - 18), np.maximum(0, 18 - temp)
    e = 40 + work * (250 + 9 * cdh + 6 * hdh)
    e = e * (1 + rng.normal(0, noise, len(ts)))
    return pd.DataFrame({C.TIMESTAMP: ts, C.ENERGY: e, C.TEMP: temp, C.OCCUPANCY: occ,
                         C.IS_WORKDAY: workday, C.IS_WORK_HOUR: work, C.IS_IMPUTED: False})


@pytest.fixture(scope="module")
def feat():
    return build_features(synth_canon())


def absorbed(feat_df, fc, cfg, **inj):
    """Mean rise of the baseline on injected hours (kWh/h) and recovered share of injected kWh."""
    inj_df, mask = inject_plateau(feat_df, **inj)
    p0 = predict(fit_baseline(feat_df, fc, cfg), feat_df)
    p1 = predict(fit_baseline(inj_df, fc, cfg), inj_df)
    truth = (inj_df[C.ENERGY] - feat_df[C.ENERGY])[mask].sum()
    rec = ((p1[C.ENERGY] - p1[C.BASELINE]) - (p0[C.ENERGY] - p0[C.BASELINE]))[mask].sum()
    return float((p1[C.BASELINE] - p0[C.BASELINE])[mask].mean()), float(rec / truth)


def test_predict_contract_and_upper_ge_baseline(feat):
    f, fc = feat
    m = fit_baseline(f, fc, ModelConfig(**FAST, robust_rounds=1))
    p = predict(m, f)
    for c in (C.BASELINE, C.UPPER, C.EXCESS, C.ANOMALY_FLAG):
        assert c in p
    assert (p[C.UPPER] >= p[C.BASELINE]).all()
    assert (p[C.BASELINE] >= 0).all() and (p[C.EXCESS] >= 0).all()
    assert p[C.ANOMALY_FLAG].dtype == bool
    np.testing.assert_allclose(p[C.EXCESS], np.maximum(0, p[C.ENERGY] - p[C.BASELINE]))
    assert p.index.equals(f.index)
    # fit quality on clean synthetic data
    met = regression_metrics(p[C.ENERGY], p[C.BASELINE])
    assert met["cv_rmse_pct"] < 15 and abs(met["nmbe_pct"]) < 5


def test_deterministic(feat):
    f, fc = feat
    cfg = ModelConfig(**FAST, robust_rounds=1)
    a = predict(fit_baseline(f, fc, cfg), f)
    b = predict(fit_baseline(f, fc, cfg), f)
    pd.testing.assert_frame_equal(a, b)


def test_save_load_roundtrip(feat, tmp_path):
    f, fc = feat
    m = fit_baseline(f, fc, ModelConfig(**FAST, robust_rounds=1))
    m.save(tmp_path)
    m2 = BaselineModel.load(tmp_path)
    assert m2.feature_cols == m.feature_cols
    pd.testing.assert_frame_equal(predict(m, f), predict(m2, f))
    assert m2.metadata["data_hash"] == m.metadata["data_hash"]


def test_time_features_excluded(feat):
    f, fc = feat
    assert "month" in fc
    m = fit_baseline(f, fc, ModelConfig(**FAST, robust_rounds=0))
    assert "month" not in m.feature_cols and C.ENERGY not in m.feature_cols


def test_three_month_period_and_no_occupancy():
    canon = synth_canon(start="2040-06-01", days=91, seed=3).assign(**{C.OCCUPANCY: np.nan})
    f, fc = build_features(canon)
    p = predict(fit_baseline(f, fc, ModelConfig(**FAST)), f)
    assert p[C.BASELINE].notna().all()
    assert regression_metrics(p[C.ENERGY], p[C.BASELINE])["cv_rmse_pct"] < 20


def test_nan_and_imputed_rows_not_trained_on(feat):
    f, fc = feat
    f = f.copy()
    f.loc[f.index[100:110], C.ENERGY] = np.nan
    f.loc[f.index[200:205], C.IS_IMPUTED] = True
    f.loc[f.index[200:205], C.ENERGY] = 10_000.0  # absurd imputed values must not leak into the fit
    m = fit_baseline(f, fc, ModelConfig(**FAST, robust_rounds=1))
    assert m.metadata["n_train"] <= len(f) - 15
    p = predict(m, f)
    assert (p.loc[f.index[100:110], C.EXCESS] == 0).all()
    assert not p.loc[f.index[100:110], C.ANOMALY_FLAG].any()
    assert p[C.BASELINE].max() < 2_000


def test_clean_data_is_not_over_trimmed(feat):
    f, fc = feat
    m = fit_baseline(f, fc, ModelConfig(**FAST))
    assert m.metadata["n_train"] / m.metadata["n_rows"] > 0.93


def test_robust_beats_plain_on_night_plateau(feat):
    f, fc = feat
    start = pd.to_datetime(f[C.TIMESTAMP]).min() + pd.Timedelta(days=60)
    inj = dict(start=start, n_days=28, kwh=40.0)
    a_plain, r_plain = absorbed(f, fc, ModelConfig(**FAST, robust_rounds=0), **inj)
    a_rob, r_rob = absorbed(f, fc, ModelConfig(**FAST), **inj)
    assert a_rob < a_plain
    assert r_rob >= 0.85, (r_rob, r_plain)


def test_robust_recovers_workday_block(feat):
    f, fc = feat
    start = pd.to_datetime(f[C.TIMESTAMP]).min() + pd.Timedelta(days=100)
    inj = dict(start=start, n_days=28, pct=0.25, hours=tuple(range(C.WORK_START_HOUR, C.WORK_END_HOUR)),
               only_workday=True)
    _, r_plain = absorbed(f, fc, ModelConfig(**FAST, robust_rounds=0), **inj)
    _, r_rob = absorbed(f, fc, ModelConfig(**FAST), **inj)
    assert r_rob >= 0.70 and r_rob > r_plain, (r_rob, r_plain)


def test_fit_speed_one_year():
    f, fc = build_features(synth_canon(days=365, seed=1))
    t = time.perf_counter()
    fit_baseline(f, fc, ModelConfig())
    assert time.perf_counter() - t < 30


def test_reference_baseline(feat):
    f, _ = feat
    ref = reference_baseline(f)
    assert ref.name == REFERENCE and ref.notna().all()
    night = pd.to_datetime(f[C.TIMESTAMP]).dt.hour.isin([1, 2, 3])
    assert abs(ref[night].median() - 40) < 5


def test_fit_and_predict_marks_excluded_hours(feat):
    from src.models import fit_and_predict

    f, fc = feat
    start = pd.to_datetime(f[C.TIMESTAMP]).min() + pd.Timedelta(days=40)
    inj, mask = inject_plateau(f, start=start, n_days=14, kwh=60.0)
    out, model = fit_and_predict(inj, fc, ModelConfig(**FAST))
    assert out.index.equals(inj.index)
    assert out["in_baseline_training"].dtype == bool
    assert (~out.loc[mask, "in_baseline_training"]).mean() > 0.8
    assert out.loc[~mask, "in_baseline_training"].mean() > 0.9
