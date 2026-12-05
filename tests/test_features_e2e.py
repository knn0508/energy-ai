"""End-to-end: raw file -> load_dataset -> preprocess -> build_features."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from src import contracts as C
from src.features import build_features

loader = pytest.importorskip("src.data.loader")
preprocessing = pytest.importorskip("src.data.preprocessing")

RAW = Path(__file__).resolve().parents[1] / "data/raw/Dataset_2025_ENERGY_AI_HACKATHON_v2.xlsx"


@pytest.fixture(scope="module")
def clean():
    if not RAW.exists():
        pytest.skip("raw 2025 file not available")
    return preprocessing.preprocess(loader.load_dataset(RAW))


def test_e2e_real_file(clean):
    out, cols = build_features(clean)
    assert len(out) == len(clean) == 8760
    assert set(cols) <= set(out.columns)
    # every model feature is populated except the documented NaN sources
    allowed_nan = {"temp_lag1", "temp_lag2", "temp_lag3", "temp_roll3", "temp_roll24",
                   "hours_since_work_start", C.OCCUPANCY, "occ_ratio"}
    for c in set(cols) - allowed_nan:
        assert out[c].notna().all(), c
    assert out["temp_lag3"].isna().sum() == 3 and out["temp_roll3"].isna().sum() == 1
    assert (out.loc[~out[C.IS_WORKDAY], "day_part"] == C.DP_NONWORKDAY).all()


def test_e2e_long_energy_gap(clean):
    """preprocess leaves energy NaN on gaps > 3 h; features must not depend on it or crash."""
    raw = loader.load_dataset(RAW)
    raw = raw.drop(index=raw.index[1000:1010]).reset_index(drop=True)
    gap = preprocessing.preprocess(raw)
    assert gap[C.ENERGY].isna().sum() == 10
    out, cols = build_features(gap)
    ref, _ = build_features(clean)
    assert len(out) == 8760
    # model features do not use energy: identical where temp/occupancy are not imputed
    keep = ~gap[C.IS_IMPUTED].to_numpy()
    for c in ("hour", "day_part", C.IS_WORKDAY, "cdh"):
        assert (out.loc[keep, c].to_numpy() == ref.loc[keep, c].to_numpy()).all()
    assert np.isnan(out.loc[gap[C.ENERGY].isna(), "kwh_per_person"]).all()
