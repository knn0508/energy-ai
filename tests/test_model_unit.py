"""Unit tests for src.models (owner: ml). Synthetic data only — deterministic and fast."""
from __future__ import annotations

import os
import time

import numpy as np
import pandas as pd
import pytest

from src import contracts as C
from src.features import build_features
from src.models.evaluation import inject_plateau, regression_metrics
from src.models.model_config import ModelConfig
from src.models.predict import fit_and_predict, predict
from src.models.quantile_model import BaselineModel
from src.models.reference import REFERENCE, reference_baseline
from src.models.train import fit_baseline

FAST = dict(n_estimators=120, learning_rate=0.1, oof_n_estimators=80, oof_learning_rate=0.15)


def synth_canon(start="2031-01-01", days=140, seed=0, noise=0.03) -> pd.DataFrame:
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
def model1(feat):
    f, fc = feat
    return fit_baseline(f, fc, ModelConfig(**FAST, robust_rounds=1))


@pytest.fixture(scope="module")
def feat():
    return build_features(synth_canon())


def test_predict_contract_and_upper_ge_baseline(feat, model1):
    f, fc = feat
    m = model1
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


def test_deterministic(feat, model1):
    f, fc = feat
    a = predict(model1, f)
    b = predict(fit_baseline(f, fc, ModelConfig(**FAST, robust_rounds=1)), f)
    pd.testing.assert_frame_equal(a, b)


def test_save_load_roundtrip(feat, model1, tmp_path):
    f, fc = feat
    m = model1
    m.save(tmp_path)
    m2 = BaselineModel.load(tmp_path)
    assert m2.feature_cols == m.feature_cols
    pd.testing.assert_frame_equal(predict(m, f), predict(m2, f))
    assert m2.metadata["data_hash"] == m.metadata["data_hash"]


def test_time_features_excluded(feat, model1):
    f, fc = feat
    assert "month" in fc
    m = model1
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


@pytest.mark.skipif(not os.environ.get("ML_SLOW"), reason="slow (~5 s); run with ML_SLOW=1")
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


@pytest.mark.parametrize("days", [3, 7, 30, 42])
def test_short_periods_degrade_gracefully(days):
    f, fc = build_features(synth_canon(start="2041-02-01", days=days, seed=days))
    m = fit_baseline(f, fc, ModelConfig(**FAST))
    p = predict(m, f)
    assert p[C.BASELINE].notna().all() and (p[C.UPPER] >= p[C.BASELINE]).all()
    assert m.metadata["robust_skipped"] == (days < ModelConfig().min_train_days)
    if days >= 30:
        assert regression_metrics(p[C.ENERGY], p[C.BASELINE])["cv_rmse_pct"] < 20


# ── contamination: one injected frame (night plateau + workday block), 4 fits shared by tests ──
WORK = tuple(range(C.WORK_START_HOUR, C.WORK_END_HOUR))


@pytest.fixture(scope="module")
def contamination(feat):
    f, fc = feat
    t0 = pd.to_datetime(f[C.TIMESTAMP]).min()
    inj, night = inject_plateau(f, start=t0 + pd.Timedelta(days=20), n_days=28, kwh=40.0)
    inj, block = inject_plateau(inj, start=t0 + pd.Timedelta(days=80), n_days=28, pct=0.25, hours=WORK,
                                only_workday=True)
    res = {}
    for name, cfg in [("plain", ModelConfig(**FAST, robust_rounds=0)), ("robust", ModelConfig(**FAST))]:
        p0, m0 = fit_and_predict(f, fc, cfg)
        p1, m1 = fit_and_predict(inj, fc, cfg)
        res[name] = dict(p0=p0, p1=p1, m0=m0)
    return dict(f=f, inj=inj, masks=dict(night=night, block=block), res=res)


def recovery(c, variant, which):
    """Recovered share of injected kWh and mean baseline rise (kWh/h) on the injected hours."""
    m = c["masks"][which]
    p0, p1 = c["res"][variant]["p0"], c["res"][variant]["p1"]
    truth = (c["inj"][C.ENERGY] - c["f"][C.ENERGY])[m].sum()
    rec = ((p1[C.ENERGY] - p1[C.BASELINE]) - (p0[C.ENERGY] - p0[C.BASELINE]))[m].sum()
    return float(rec / truth), float((p1[C.BASELINE] - p0[C.BASELINE])[m].mean())


def test_robust_beats_plain_on_night_plateau(contamination):
    r_plain, a_plain = recovery(contamination, "plain", "night")
    r_rob, a_rob = recovery(contamination, "robust", "night")
    assert a_rob < a_plain
    assert r_rob >= 0.85, (r_rob, r_plain)


def test_robust_recovers_workday_block(contamination):
    r_plain, _ = recovery(contamination, "plain", "block")
    r_rob, _ = recovery(contamination, "robust", "block")
    assert r_rob >= 0.70 and r_rob > r_plain, (r_rob, r_plain)


def test_clean_data_is_not_over_trimmed(contamination):
    meta = contamination["res"]["robust"]["m0"].metadata
    assert meta["n_train"] / meta["n_rows"] > 0.93


def test_fit_and_predict_marks_excluded_hours(contamination):
    p1 = contamination["res"]["robust"]["p1"]
    assert p1.index.equals(contamination["inj"].index)
    assert p1["in_baseline_training"].dtype == bool
    for m in contamination["masks"].values():
        assert (~p1.loc[m, "in_baseline_training"]).mean() > 0.8
    clean = ~(contamination["masks"]["night"] | contamination["masks"]["block"])
    assert p1.loc[clean, "in_baseline_training"].mean() > 0.9
