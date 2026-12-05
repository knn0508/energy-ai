"""Unit tests for src.data (loader, validator, preprocessing)."""
from __future__ import annotations

import csv
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.contracts import (CANON_COLS, ENERGY, IS_IMPUTED, IS_WORK_HOUR, IS_WORKDAY, OCCUPANCY,
                           TEMP, TIMESTAMP, normalize_label)
from src.data.loader import load_dataset, map_columns
from src.data.preprocessing import preprocess
from src.data.validator import validate

RAW = Path(__file__).resolve().parents[1] / "data/raw/Dataset_2025_ENERGY_AI_HACKATHON_v2.xlsx"
needs_raw = pytest.mark.skipif(not RAW.exists(), reason="raw 2025 file not present")


@pytest.fixture(scope="module")
def real_df():
    return load_dataset(RAW)


@pytest.fixture(scope="module")
def raw_table():
    """The 2025 data table exactly as in the file (header + rows), as strings."""
    return pd.read_excel(RAW, header=9, dtype=str)


def _write_csv(df: pd.DataFrame, path: Path, sep=";", meta_rows=0, encoding="utf-8-sig"):
    with open(path, "w", newline="", encoding=encoding) as f:
        w = csv.writer(f, delimiter=sep)
        for i in range(meta_rows):
            w.writerow([f"Metadata line {i}: İşçi sayı", "x"])
        w.writerow(df.columns)
        w.writerows(df.itertuples(index=False))
    return path


def _assert_matches_real(df, real):
    assert list(df.columns) == CANON_COLS
    assert len(df) == len(real)
    pd.testing.assert_series_equal(df[TIMESTAMP], real[TIMESTAMP])
    np.testing.assert_allclose(df[ENERGY], real[ENERGY])
    np.testing.assert_allclose(df[TEMP], real[TEMP])


# ── loader on the real file
@needs_raw
def test_real_file_acceptance(real_df):
    d = real_df
    assert list(d.columns) == CANON_COLS
    assert len(d) == 8760
    assert d[TIMESTAMP].is_unique and d[TIMESTAMP].is_monotonic_increasing
    assert d[IS_WORKDAY].sum() / 24 == 240
    assert d[IS_WORK_HOUR].sum() == 2400
    assert d[OCCUPANCY].notna().all()
    assert not d[IS_IMPUTED].any()
    assert d[TIMESTAMP].iloc[0] == pd.Timestamp("2025-01-01 00:00")
    assert d[TIMESTAMP].iloc[8] == pd.Timestamp("2025-01-01 08:00")


@needs_raw
def test_csv_semicolon_same_as_xlsx(tmp_path, raw_table, real_df):
    p = _write_csv(raw_table, tmp_path / "d.csv", sep=";", meta_rows=0)
    _assert_matches_real(load_dataset(p), real_df)


@needs_raw
@pytest.mark.parametrize("sep,enc", [(",", "utf-8"), ("\t", "utf-8-sig"), (";", "utf-8")])
def test_csv_delimiters_encodings(tmp_path, raw_table, real_df, sep, enc):
    p = _write_csv(raw_table, tmp_path / "d.csv", sep=sep, encoding=enc, meta_rows=3)
    _assert_matches_real(load_dataset(p), real_df)


@needs_raw
def test_csv_comma_decimals(tmp_path, raw_table, real_df):
    t = raw_table.copy()
    for c in t.columns[[2, 5]]:
        t[c] = t[c].str.replace(".", ",", regex=False)
    p = _write_csv(t, tmp_path / "d.csv", sep=";")
    _assert_matches_real(load_dataset(p), real_df)


@needs_raw
def test_header_shifted_xlsx(tmp_path, raw_table, real_df):
    p = tmp_path / "shift.xlsx"
    with pd.ExcelWriter(p) as w:
        pd.DataFrame({"a": ["Cover sheet"]}).to_excel(w, sheet_name="Info", index=False)
        pd.DataFrame([["Hesabat"], ["Bina: test"]]).to_excel(w, sheet_name="Data", index=False, header=False)
        raw_table.to_excel(w, sheet_name="Data", index=False, startrow=17)
    _assert_matches_real(load_dataset(p), real_df)


@needs_raw
def test_english_names_reordered(tmp_path, raw_table, real_df):
    t = raw_table.copy()
    t.columns = ["Date", "Hour", "Energy consumption (kWh)", "Day type", "Work hour flag",
                 "Outdoor temperature (°C)", "Occupancy (people)", "Note"]
    t = t[["Outdoor temperature (°C)", "Hour", "Date", "Energy consumption (kWh)",
           "Occupancy (people)", "Day type", "Work hour flag", "Note"]]
    t["Day type"] = t["Day type"].map({"İş günü": "Workday", "Qeyri-iş günü": "Non-working day"})
    t["Work hour flag"] = t["Work hour flag"].map(
        {"İş saatı": "Work hour", "Qeyri-iş saatı": "Non-working hour", "Qeyri-iş günü": "Non-working hour"})
    d = load_dataset(_write_csv(t, tmp_path / "en.csv", sep=","))
    _assert_matches_real(d, real_df)
    assert d[IS_WORKDAY].sum() == real_df[IS_WORKDAY].sum()
    assert d[IS_WORK_HOUR].sum() == 2400


@needs_raw
def test_occupancy_and_flags_removed(tmp_path, raw_table, real_df):
    t = raw_table.drop(columns=[raw_table.columns[3], raw_table.columns[4], raw_table.columns[6]])
    d = load_dataset(_write_csv(t, tmp_path / "noocc.csv"))
    _assert_matches_real(d, real_df)
    assert d[OCCUPANCY].isna().all()
    # fallback calendar Mon–Fri
    assert (d[IS_WORKDAY] == (d[TIMESTAMP].dt.day_of_week < 5)).all()
    assert d[IS_WORK_HOUR].sum() == d[IS_WORKDAY].sum() / 24 * 10


@needs_raw
def test_shuffled_rows(tmp_path, raw_table, real_df):
    t = raw_table.sample(frac=1, random_state=0)
    _assert_matches_real(load_dataset(_write_csv(t, tmp_path / "shuf.csv")), real_df)


def test_single_datetime_column_dayfirst(tmp_path):
    ts = pd.date_range("2024-03-01", periods=48, freq="h")
    t = pd.DataFrame({"Timestamp": ts.strftime("%d.%m.%Y %H:%M"), "kWh": np.arange(48.0),
                      "Temperature": 10.0})
    d = load_dataset(_write_csv(t, tmp_path / "dt.csv", sep=";"))
    assert (d[TIMESTAMP].to_numpy() == ts.to_numpy()).all()
    assert d[IS_WORKDAY].iloc[0] == (ts[0].day_of_week < 5)


def test_date_column_with_time_no_hour_csv(tmp_path):
    ts = pd.date_range("2026-01-01", periods=72, freq="h")
    t = pd.DataFrame({"Tarix": ts.strftime("%Y-%m-%d %H:%M"), "Elektrik (kVt·saat)": np.arange(72.0),
                      "Temperatur": 1.0})
    d = load_dataset(_write_csv(t, tmp_path / "dt.csv", sep=","))
    assert len(d) == 72 and d[TIMESTAMP].is_unique
    assert (d[TIMESTAMP].to_numpy() == ts.to_numpy()).all()


def test_date_column_excel_datetime_no_hour(tmp_path):
    ts = pd.date_range("2026-01-01", periods=72, freq="h")
    t = pd.DataFrame({"Tarix": ts, "Elektrik (kVt·saat)": np.arange(72.0), "Temperatur": 1.0})
    p = tmp_path / "dt.xlsx"
    t.to_excel(p, index=False, startrow=4)
    d = load_dataset(p)
    assert len(d) == 72 and (d[TIMESTAMP].to_numpy() == ts.to_numpy()).all()
    np.testing.assert_allclose(d[ENERGY], np.arange(72.0))


def test_hour_as_int_1_to_24(tmp_path):
    t = pd.DataFrame({"Date": ["2024-01-02"] * 24, "Hour": range(1, 25), "Energy": 1.0, "Temp": 0.0})
    d = load_dataset(_write_csv(t, tmp_path / "h.csv", sep=","))
    assert d[TIMESTAMP].dt.hour.tolist() == list(range(24))


def test_missing_required_raises_clear_error(tmp_path):
    t = pd.DataFrame({"Date": ["2024-01-02"], "Hour": ["00:00"], "Energy (kWh)": [1.0]})
    with pytest.raises(ValueError, match="temp_c") as ei:
        load_dataset(_write_csv(t, tmp_path / "bad.csv", sep=","))
    assert "Energy (kWh)" in str(ei.value)


def test_map_columns_collisions_on_real_headers():
    h = ["Tarix", "Saat", "Elektrik enerjisi sərfiyyatı (kVt·saat)", "İş / qeyri-iş günü",
         "İş / qeyri-iş saatı", "Xarici temperatur (°C)", "İşçi / istifadəçi sayı (mövcuddursa)",
         "Qeyd (mövcuddursa)"]
    m = map_columns(h)
    assert m == {"date": 0, "hour": 1, ENERGY: 2, "day_type": 3, "hour_type": 4, TEMP: 5,
                 OCCUPANCY: 6, "note": 7}


def test_normalize_label_dotted_i():
    assert normalize_label("İş  günü") == "iş günü"


# ── validator
def _toy(n=72):
    ts = pd.date_range("2024-01-01", periods=n, freq="h")
    return pd.DataFrame({TIMESTAMP: ts, ENERGY: 50.0 + (ts.hour >= 8) * 100, TEMP: 5.0,
                         OCCUPANCY: 10.0, IS_WORKDAY: ts.day_of_week < 5,
                         IS_WORK_HOUR: (ts.day_of_week < 5) & (ts.hour >= 8) & (ts.hour < 18),
                         IS_IMPUTED: False})


def test_validator_detects_problems():
    d = _toy()
    d.loc[5, ENERGY] = -1
    d.loc[6, TEMP] = 80
    d.loc[7, OCCUPANCY] = 5000
    d = pd.concat([d, d.iloc[[10]]]).drop(index=[20, 21]).reset_index(drop=True)
    r = validate(d)
    assert any("negative energy" in e for e in r.errors)
    assert r.stats["duplicate_timestamps"] == 1
    assert r.stats["missing_hours"] == 2
    w = " ".join(r.warnings)
    assert "implausible temperatures" in w and "occupancy > staff" in w


@needs_raw
def test_validator_real_clean(real_df):
    r = validate(real_df)
    assert r.ok
    assert r.stats["missing_hours"] == 0 and r.stats["workdays"] == 240
    assert r.stats["weekday_holidays"] == 21


# ── preprocessing
def test_preprocess_gaps_dupes_unsorted():
    d = _toy()
    spike_idx = 30
    d.loc[spike_idx, ENERGY] = 9999  # outlier must survive
    d = d.drop(index=[10, 11, 40, 41, 42, 43, 44]).sample(frac=1, random_state=1)
    d = pd.concat([d, d.iloc[[0]]])
    p = preprocess(d)
    assert list(p.columns) == CANON_COLS
    assert len(p) == 72 and p[TIMESTAMP].is_unique and p[TIMESTAMP].is_monotonic_increasing
    assert p.loc[[10, 11], IS_IMPUTED].all() and p.loc[[10, 11], ENERGY].notna().all()
    assert p.loc[40:44, ENERGY].isna().all() and p.loc[40:44, IS_IMPUTED].all()  # long gap left NaN
    assert p.loc[40:44, TEMP].notna().all()
    assert p[IS_IMPUTED].sum() == 7
    assert p.loc[spike_idx, ENERGY] == 9999
    assert p[IS_WORK_HOUR].sum() == _toy()[IS_WORK_HOUR].sum()


@needs_raw
def test_preprocess_real_is_noop(real_df):
    p = preprocess(real_df)
    pd.testing.assert_frame_equal(p, real_df)


@needs_raw
def test_speed(real_df):
    import time
    t = time.perf_counter()
    validate(real_df)
    preprocess(real_df)
    assert time.perf_counter() - t < 2
