"""Unit tests for src.features. Fixture: real 2025 file via load_dataset() + preprocess()."""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src import contracts as C
from src.data.loader import load_dataset
from src.data.preprocessing import preprocess
from src.features import ANALYSIS_ONLY_COLS, build_features

RAW = Path(__file__).resolve().parents[1] / "data/raw/Dataset_2025_ENERGY_AI_HACKATHON_v2.xlsx"


@pytest.fixture(scope="module")
def canon() -> pd.DataFrame:
    if not RAW.exists():
        pytest.skip("raw 2025 file not available")
    return preprocess(load_dataset(RAW))


def synth(start="2030-03-01", hours=24 * 10, occ=True) -> pd.DataFrame:
    ts = pd.date_range(start, periods=hours, freq="h")
    rng = np.random.default_rng(0)
    return pd.DataFrame({
        C.TIMESTAMP: ts,
        C.ENERGY: rng.uniform(100, 500, hours),
        C.TEMP: rng.uniform(-5, 35, hours),
        C.OCCUPANCY: rng.integers(0, 1400, hours).astype(float) if occ else np.nan,
    })


def test_cdh_hdh_math():
    df = synth(hours=5)
    df[C.TEMP] = [10.0, 18.0, 25.5, -2.0, 18.1]
    out, _ = build_features(df)
    assert np.allclose(out["cdh"], [0, 0, 7.5, 0, 0.1])
    assert np.allclose(out["hdh"], [8, 0, 0, 20, 0])


def test_lags_and_rolls_values():
    df = synth(hours=30)
    df[C.TEMP] = np.arange(30, dtype=float)
    out, _ = build_features(df)
    assert np.isnan(out["temp_lag1"].iloc[0])
    assert out["temp_lag1"].iloc[5] == 4 and out["temp_lag3"].iloc[5] == 2
    assert out["temp_roll3"].iloc[5] == pytest.approx((2 + 3 + 4) / 3)
    assert out["temp_roll24"].iloc[29] == pytest.approx(np.mean(np.arange(5, 29)))
    assert out["temp_day_max_sofar"].iloc[5] == 5 and out["temp_day_mean_sofar"].iloc[5] == 2.5


def test_lags_respect_gaps():
    df = synth(hours=10).drop(index=[4]).reset_index(drop=True)  # hour 04:00 missing
    out, _ = build_features(df)
    # row for 05:00: its 1-hour lag (04:00) is missing, not the 03:00 value
    assert np.isnan(out.loc[out[C.TIMESTAMP].dt.hour == 5, "temp_lag1"]).all()


def test_no_leakage(canon):
    df = canon.iloc[: 24 * 40].copy()
    base, cols = build_features(df)
    cut = 24 * 20 + 13
    mod = df.copy()
    mod.loc[cut:, C.TEMP] += 50
    mod.loc[cut:, C.OCCUPANCY] += 999
    mod.loc[cut:, C.ENERGY] *= 10
    changed, _ = build_features(mod)
    pd.testing.assert_frame_equal(base.loc[: cut - 1, cols], changed.loc[: cut - 1, cols])


def test_target_not_in_features(canon):
    _, cols = build_features(canon.iloc[:100])
    assert C.ENERGY not in cols and not set(ANALYSIS_ONLY_COLS) & set(cols)


@pytest.mark.parametrize("variant", ["nan", "absent"])
def test_missing_occupancy(variant):
    df = synth(occ=False)
    if variant == "absent":
        df = df.drop(columns=[C.OCCUPANCY])
    out, cols = build_features(df)
    assert out["occupancy_missing"].all()
    assert out["occ_ratio"].isna().all()
    assert (out["occupied"] == out[C.IS_WORK_HOUR]).all()
    assert set(cols) <= set(out.columns)


def test_non_2025_short_period_and_fallback_flags():
    df = synth(start="2031-12-30 20:00", hours=50)  # crosses year end, no day/hour type columns
    out, cols = build_features(df)
    assert len(out) == 50
    assert set(out["month"]) == {12, 1}
    exp_workday = out[C.TIMESTAMP].dt.day_of_week < 5
    assert (out[C.IS_WORKDAY] == exp_workday).all()
    h = out[C.TIMESTAMP].dt.hour
    assert (out[C.IS_WORK_HOUR] == (exp_workday & (h >= 8) & (h < 18))).all()


def test_day_part(canon):
    out, _ = build_features(canon)
    assert set(out["day_part"].cat.categories) == set(C.DAY_PARTS)
    nw = ~out[C.IS_WORKDAY]
    assert (out.loc[nw, "day_part"] == C.DP_NONWORKDAY).all()
    wd = out[~nw]
    assert (wd["day_part"].astype(str) == wd["hour"].map(C.hour_to_day_part)).all()
    hol = out["is_holiday_weekday"]
    assert hol.any() and (~out.loc[hol, C.IS_WORKDAY]).all() and (out.loc[hol, "dow"] < 5).all()


def test_occupied_on_real_file(canon):
    out, _ = build_features(canon)
    # weekend duty staff (2–6 people) must not count as occupied
    assert not out.loc[~out[C.IS_WORKDAY], "occupied"].any()


def test_stable_and_deterministic(canon):
    a, ca = build_features(canon)
    b, cb = build_features(canon)
    assert ca == cb and list(a.columns) == list(b.columns)
    pd.testing.assert_frame_equal(a, b)
    a2, ca2 = build_features(synth(occ=False))
    assert ca2 == ca and list(a2.columns) == list(a.columns)
    assert list(canon.columns) == list(a.columns[: len(canon.columns)])


def test_speed(canon):
    assert len(canon) == 8760
    t0 = time.perf_counter()
    build_features(canon)
    assert time.perf_counter() - t0 < 1.0


# ── End-to-end: raw file -> load_dataset -> preprocess -> build_features

def test_e2e_real_file(canon):
    out, cols = build_features(canon)
    assert len(out) == len(canon) == 8760
    assert set(cols) <= set(out.columns)
    # every model feature is populated except the documented NaN sources
    allowed_nan = {"temp_lag1", "temp_lag2", "temp_lag3", "temp_roll3", "temp_roll24",
                   "hours_since_work_start", C.OCCUPANCY, "occ_ratio"}
    for c in set(cols) - allowed_nan:
        assert out[c].notna().all(), c
    assert out["temp_lag3"].isna().sum() == 3 and out["temp_roll3"].isna().sum() == 1


def test_e2e_long_energy_gap(canon):
    """preprocess leaves energy NaN on gaps > 3 h; features must not depend on it or crash."""
    raw = load_dataset(RAW)
    raw = raw.drop(index=raw.index[1000:1010]).reset_index(drop=True)
    gap = preprocess(raw)
    assert gap[C.ENERGY].isna().sum() == 10
    out, _ = build_features(gap)
    ref, _ = build_features(canon)
    assert len(out) == 8760
    keep = ~gap[C.IS_IMPUTED].to_numpy()
    for c in ("hour", "day_part", C.IS_WORKDAY, "cdh"):
        assert (out.loc[keep, c].to_numpy() == ref.loc[keep, c].to_numpy()).all()
    assert np.isnan(out.loc[gap[C.ENERGY].isna(), "kwh_per_person"]).all()


# ── Reference (contamination guard) helpers

def test_reference_keys():
    df = synth(hours=3)
    df[C.TEMP] = [-0.5, 2.9, 3.0]
    out, cols = build_features(df)
    assert list(out["temp_bin"]) == [-3, 0, 3]
    assert out["ref_key"].iloc[0] == f"{out['day_type_key'].iloc[0]}|00|-3"
    assert not {"temp_bin", "day_type_key", "ref_key"} & set(cols)


def test_reference_profile_quantile_and_fallback():
    from src.features import reference_profile
    df = synth(start="2030-03-04", hours=24 * 14)  # Mon, two full weeks
    df[C.TEMP] = 20.0
    df[C.ENERGY] = 100.0
    df.loc[df[C.TIMESTAMP].dt.hour == 2, C.ENERGY] = np.arange(14) + 10.0  # one per day
    df.loc[0, C.TEMP] = 40.0  # lone row in its temp bin -> must fall back
    feat, _ = build_features(df)
    prof = reference_profile(feat, q=0.0, min_group=5)
    wd2 = (feat["hour"] == 2) & feat[C.IS_WORKDAY] & (feat.index > 0)
    assert prof.loc[wd2, "ref_level"].eq("ref_key").all()
    assert prof.loc[wd2, "ref_kwh"].eq(prof.loc[wd2, "ref_kwh"].iloc[0]).all()
    assert prof.loc[0, "ref_level"] == "ref_key_hour"
    assert prof["ref_kwh"].notna().all()


def test_reference_ignores_nan_and_imputed():
    from src.features import reference_profile
    df = synth(hours=24 * 7)
    df[C.TEMP] = 20.0
    df[C.ENERGY] = 50.0
    df[C.IS_IMPUTED] = False
    df.loc[:5, C.ENERGY] = np.nan
    df.loc[24:30, C.ENERGY] = 1.0
    df.loc[24:30, C.IS_IMPUTED] = True
    feat, _ = build_features(df)
    prof = reference_profile(feat, q=0.0, min_group=1)
    assert (prof["ref_kwh"] == 50.0).all()


def test_reference_on_real_file_below_actual(canon):
    from src.features import reference_profile
    feat, _ = build_features(canon)
    prof = reference_profile(feat, q=0.10)
    assert prof["ref_kwh"].notna().all()
    assert (prof["ref_kwh"] <= feat[C.ENERGY].fillna(np.inf)).mean() > 0.85


# ── Day-level similar-workday reference

def _workday_frame(n_days=120, start="2032-02-02", seed=1):
    """Synthetic building: night 40 kWh, work hours 300 kWh, temp varies slowly by day."""
    ts = pd.date_range(start, periods=24 * n_days, freq="h")
    rng = np.random.default_rng(seed)
    day_idx = (ts - ts[0]).days
    # several warm/cold cycles so every temperature level occurs both inside and outside a block
    day_temp = 15 + 10 * np.sin(np.arange(n_days) / 2.5)
    df = pd.DataFrame({C.TIMESTAMP: ts, C.TEMP: day_temp[day_idx] + rng.normal(0, 0.3, len(ts))})
    wd = ts.day_of_week < 5
    wh = wd & (ts.hour >= 8) & (ts.hour < 18)
    df[C.ENERGY] = np.where(wh, 300.0, 40.0) * rng.normal(1, 0.01, len(ts))
    df[C.IS_WORKDAY] = wd
    df[C.IS_WORK_HOUR] = wh
    df[C.IS_IMPUTED] = False
    return df


def test_similar_day_detects_block():
    from src.features import similar_day_reference
    df = _workday_frame()
    ts = df[C.TIMESTAMP]
    blk = (ts >= ts[0] + pd.Timedelta(days=40)) & (ts < ts[0] + pd.Timedelta(days=54))
    df.loc[blk & df[C.IS_WORK_HOUR], C.ENERGY] *= 1.25
    feat, _ = build_features(df)
    d = similar_day_reference(feat)
    in_blk = (d["date"] >= ts[0] + pd.Timedelta(days=40)) & (d["date"] < ts[0] + pd.Timedelta(days=54))
    assert d.loc[in_blk, "ratio"].between(1.2, 1.3).all()
    assert d.loc[~in_blk, "ratio"].between(0.95, 1.05).all()
    # kWh estimate within ±5 % of the injected excess
    true_excess = 0.25 * df.loc[blk & df[C.IS_WORK_HOUR], C.ENERGY].sum() / 1.25
    assert d.loc[in_blk, "excess_kwh"].sum() == pytest.approx(true_excess, rel=0.05)
    assert set(d.columns) >= {"ref_kwh", "ratio", "ref_n", "ref_method"}
    assert (d["date"].dt.day_of_week < 5).all()


def test_similar_day_unclean_and_fallback():
    from src.features import similar_day_reference
    df = _workday_frame(n_days=40)
    ts = df[C.TIMESTAMP]
    noon = ts == ts[0] + pd.Timedelta(days=1, hours=12)
    df.loc[noon, C.ENERGY] = np.nan
    df.loc[noon, C.IS_IMPUTED] = True
    feat, _ = build_features(df)
    d = similar_day_reference(feat, temp_tol=0.01, min_ref=3)
    day1 = d["date"] == (ts[0] + pd.Timedelta(days=1)).normalize()
    assert not d.loc[day1, "clean"].any() and d.loc[day1, "ratio"].isna().all()
    assert d.loc[day1, "ref_kwh"].notna().all()
    assert (d["ref_method"] == "nearest").any()
    assert d["ref_n"].max() <= 10


def test_similar_day_no_workdays():
    from src.features import similar_day_reference
    df = synth(start="2033-01-01", hours=48)  # Sat+Sun only
    feat, _ = build_features(df)
    assert similar_day_reference(feat).empty


def test_similar_day_real_file(canon):
    from src.features import similar_day_reference
    feat, _ = build_features(canon)
    d = similar_day_reference(feat)
    assert len(d) == int(feat.groupby(feat[C.TIMESTAMP].dt.date)[C.IS_WORKDAY].first().sum())
    assert d["ref_kwh"].notna().all()
    assert 0.9 < d["ratio"].median() < 1.1


def test_similar_day_trimming_majority_block():
    """+25 % block covering ~62 % of the hot workdays: trimming passes recover the excess."""
    from src.features import similar_day_reference
    df = _workday_frame(n_days=140)
    ts = df[C.TIMESTAMP]
    day = (ts - ts[0]).dt.days.to_numpy()
    rng = np.random.default_rng(3)
    hot_days = np.r_[0:28, 84:112]
    day_temp = np.where(np.isin(np.arange(140), hot_days), 28.0, 10.0) + rng.normal(0, 0.6, 140)
    df[C.TEMP] = day_temp[day]
    blk_day = (day < 28) | ((day >= 84) & (day < 91))
    blk = blk_day & df[C.IS_WORK_HOUR].to_numpy()
    df.loc[blk, C.ENERGY] *= 1.25
    true_excess = 0.25 * df.loc[blk, C.ENERGY].sum() / 1.25
    feat, _ = build_features(df)

    d_ = similar_day_reference(feat, n_pass=1)
    d0 = d_["date"] - ts[0].normalize()
    in_blk = (d0.dt.days < 28) | ((d0.dt.days >= 84) & (d0.dt.days < 91))
    single = d_.loc[in_blk, "excess_kwh"].sum()
    d = similar_day_reference(feat)  # default n_pass=3
    assert d.loc[in_blk, "excess_kwh"].sum() == pytest.approx(true_excess, rel=0.05)
    assert single < 0.8 * true_excess  # without trimming the majority block hides itself
    clean_hot = ~in_blk & (d["temp_mean"] > 20)
    assert d.loc[clean_hot, "ratio"].between(0.95, 1.05).all()
