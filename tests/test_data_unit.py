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
    r = validate(d, staff=1600)  # toy frame carries no file metadata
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


# ── robustness: odd shapes the hidden file may have
def _hourly_frame(n=24 * 14, seed=0):
    rng = np.random.default_rng(seed)
    ts = pd.date_range("2026-02-02", periods=n, freq="h")
    e = 40 + 300 * ((ts.hour >= 8) & (ts.hour < 18)) + rng.normal(0, 5, n)
    return ts, e.round(3), (5 + rng.normal(0, 1, n)).round(2)


def test_15min_energy_summed_to_hourly(tmp_path):
    ts, e, t = _hourly_frame()
    q = pd.date_range(ts[0], periods=len(ts) * 4, freq="15min")
    parts = np.repeat(e / 4, 4)
    df = pd.DataFrame({"Tarix və saat": q.strftime("%Y-%m-%d %H:%M"), "Sərfiyyat (kVt·saat)": parts,
                       "Temperatur (°C)": np.repeat(t, 4)})
    d = load_dataset(_write_csv(df, tmp_path / "q.csv"))
    assert len(d) == len(ts) and (d[TIMESTAMP].to_numpy() == ts.to_numpy()).all()
    np.testing.assert_allclose(d[ENERGY], e, rtol=1e-9)
    np.testing.assert_allclose(d[TEMP], t)
    assert any("sub-hourly" in n for n in d.attrs["load_notes"])
    assert not d[IS_IMPUTED].any()


def test_15min_missing_interval_scaled_and_flagged(tmp_path):
    ts, e, t = _hourly_frame(48)
    q = pd.date_range(ts[0], periods=len(ts) * 4, freq="15min")
    df = pd.DataFrame({"timestamp": q, "energy (kWh)": np.repeat(e / 4, 4), "temp": 1.0}).drop(index=[9])
    d = load_dataset(_write_csv(df, tmp_path / "q.csv", sep=","))
    assert len(d) == 48
    np.testing.assert_allclose(d[ENERGY], e, rtol=1e-9)  # hour 2: 3 quarters scaled by 4/3
    assert d[IS_IMPUTED].sum() == 1 and d[IS_IMPUTED].iloc[2]


def test_15min_power_kw_is_averaged(tmp_path):
    ts, e, t = _hourly_frame()
    q = pd.date_range(ts[0], periods=len(ts) * 4, freq="15min")
    df = pd.DataFrame({"Date": q.strftime("%d.%m.%Y %H:%M"), "Active load (kW)": np.repeat(e, 4),
                       "Outdoor temperature": np.repeat(t, 4)})
    d = load_dataset(_write_csv(df, tmp_path / "kw.csv", sep=";"))
    np.testing.assert_allclose(d[ENERGY], e)
    assert any("kW" in n for n in d.attrs["load_notes"])


def test_mwh_converted(tmp_path):
    ts, e, t = _hourly_frame(48)
    df = pd.DataFrame({"Datetime": ts, "Consumption (MWh)": e / 1000, "Temp °C": t})
    d = load_dataset(_write_csv(df, tmp_path / "m.csv", sep=","))
    np.testing.assert_allclose(d[ENERGY], e, rtol=1e-9)


def test_hourly_kw_unchanged(tmp_path):
    ts, e, t = _hourly_frame(48)
    df = pd.DataFrame({"Tarix": ts.strftime("%Y-%m-%d"), "Saat": ts.strftime("%H:%M"),
                       "Elektrik yükü (kVt)": e, "Temperatur": t})
    d = load_dataset(_write_csv(df, tmp_path / "kw.csv"))
    np.testing.assert_allclose(d[ENERGY], e)


def test_two_header_rows_units_row(tmp_path):
    """Temperature column is only identifiable via the second (units) header row."""
    ts, e, t = _hourly_frame(72)
    rows = [["Hesabat: bina A", "", "", "", ""], [""] * 5,
            ["Date", "Hour", "Consumption", "Outside", "Staff"],
            ["", "", "kWh", "temperature °C", "persons"]]
    rows += [[a, b, c, f, 10] for a, b, c, f in zip(ts.strftime("%Y-%m-%d"), ts.strftime("%H:%M"), e, t)]
    p = tmp_path / "two.xlsx"
    pd.DataFrame(rows).to_excel(p, index=False, header=False)
    d = load_dataset(p)
    assert len(d) == 72
    np.testing.assert_allclose(d[ENERGY], e)
    np.testing.assert_allclose(d[TEMP], t)
    assert (d[OCCUPANCY] == 10).all()


def test_units_row_below_full_header(tmp_path):
    ts, e, t = _hourly_frame(48)
    df = pd.DataFrame({"Tarix": ts.strftime("%Y-%m-%d"), "Saat": ts.strftime("%H:%M"),
                       "Elektrik enerjisi": e, "Xarici temperatur": t})
    p = tmp_path / "u.csv"
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(df.columns)
        w.writerow(["", "", "MWh", "°C"])
        w.writerows(df.assign(**{"Elektrik enerjisi": e / 1000}).itertuples(index=False))
    d = load_dataset(p)
    np.testing.assert_allclose(d[ENERGY], e, rtol=1e-9)


def test_merged_cells_and_totals_row_xlsx(tmp_path):
    from openpyxl import Workbook
    ts, e, t = _hourly_frame(72)
    wb = Workbook()
    ws = wb.active
    ws.append(["ENERJİ İSTEHLAKI"])
    ws.merge_cells("A1:E1")
    ws.append(["Tarix", "Saat", "Elektrik enerjisi sərfiyyatı (kVt·saat)", "Xarici temperatur (°C)", "Qeyd"])
    for i, (x, ei, ti) in enumerate(zip(ts, e, t)):
        ws.append([x.to_pydatetime() if x.hour == 0 else None, f"{x.hour:02d}:00", float(ei), float(ti), None])
    for day in range(3):  # date cell merged vertically over the day's 24 rows
        r0 = 3 + day * 24
        ws.merge_cells(start_row=r0, start_column=1, end_row=r0 + 23, end_column=1)
    ws.append(["Cəmi", None, float(e.sum()), None, None])
    ws.append([])
    ws.append(["Hazırladı: enerji şöbəsi"])
    p = tmp_path / "merged.xlsx"
    wb.save(p)
    d = load_dataset(p)
    assert len(d) == 72 and (d[TIMESTAMP].to_numpy() == ts.to_numpy()).all()
    np.testing.assert_allclose(d[ENERGY], e)
    assert abs(d[ENERGY].sum() - e.sum()) < 1e-6  # totals row not counted


def test_totals_row_csv(tmp_path, raw_table, real_df):
    t = pd.concat([raw_table, pd.DataFrame([{raw_table.columns[0]: "CƏMİ",
                                             raw_table.columns[2]: "1199912.91"}])])
    d = load_dataset(_write_csv(t, tmp_path / "tot.csv"))
    _assert_matches_real(d, real_df)


def test_cumulative_register(tmp_path):
    ts, e, t = _hourly_frame(48)
    reg = 100000 + np.cumsum(e)
    df = pd.DataFrame({"Tarix": ts.strftime("%Y-%m-%d %H:%M"), "Sayğac göstəricisi (kVt·saat)": reg,
                       "Temperatur": t})
    d = load_dataset(_write_csv(df, tmp_path / "c.csv"))
    assert len(d) == 47
    np.testing.assert_allclose(d[ENERGY], e[1:], rtol=1e-9)
    assert any("cumulative" in n for n in d.attrs["load_notes"])


def test_real_file_not_decumulated_or_converted(real_df):
    assert not any("cumulative" in n or "converted" in n or "sub-hourly" in n
                   for n in real_df.attrs.get("load_notes", []))


@pytest.mark.parametrize("suffix", ["+04:00", "Z"])
def test_timezone_aware_strings_to_baku_local(tmp_path, suffix):
    ts, e, t = _hourly_frame(24)
    stamps = (ts - pd.Timedelta("4h")).strftime("%Y-%m-%dT%H:%M:%S") + "Z" if suffix == "Z" \
        else ts.strftime("%Y-%m-%dT%H:%M:%S") + suffix
    df = pd.DataFrame({"timestamp": stamps, "kWh": e, "temperature": t})
    d = load_dataset(_write_csv(df, tmp_path / "tz.csv", sep=","))
    assert (d[TIMESTAMP].to_numpy() == ts.to_numpy()).all()


def test_validator_reports_load_notes(tmp_path):
    ts, e, t = _hourly_frame(48)
    q = pd.date_range(ts[0], periods=len(ts) * 4, freq="15min")
    df = pd.DataFrame({"timestamp": q, "energy (kWh)": np.repeat(e / 4, 4), "temp": 1.0})
    r = validate(load_dataset(_write_csv(df, tmp_path / "q.csv", sep=",")))
    assert any("loader: sub-hourly" in w for w in r.warnings)
    assert "energy_kwh←energy (kWh)" in r.stats["source_columns"]


def test_preprocess_keeps_attrs(real_df):
    assert preprocess(real_df).attrs["source_columns"] == real_df.attrs["source_columns"]


# ── regression: power/demand-style energy headers (aliases added 2026-12-06)
@pytest.mark.parametrize("header,factor", [
    ("Power (kW)", 1), ("Active power (kW)", 1), ("Aktiv güc (kVt)", 1), ("Güc, kVt", 1),
    ("Demand (MW)", 1000), ("Demand MW", 1000), ("Elektrik yükü (MVt)", 1000), ("Energy meter (kWh)", 1),
])
def test_power_demand_headers_map_with_units(tmp_path, header, factor):
    ts, e, t = _hourly_frame(48)
    df = pd.DataFrame({"Date": ts.strftime("%Y-%m-%d"), "Hour": ts.strftime("%H:%M"),
                       header: e / factor, "Temperature": t})
    d = load_dataset(_write_csv(df, tmp_path / "p.csv", sep=","))
    assert d.attrs["source_columns"][ENERGY] == header
    np.testing.assert_allclose(d[ENERGY], e, rtol=1e-9)
    np.testing.assert_allclose(d[TEMP], t)


def test_new_aliases_do_not_steal_other_columns(tmp_path):
    """'aktiv'/'kw'/'power' must not pull temperature or occupancy columns into energy."""
    ts, e, t = _hourly_frame(48)
    df = pd.DataFrame({"Tarix": ts.strftime("%Y-%m-%d"), "Saat": ts.strftime("%H:%M"),
                       "Load (kWh)": e, "Xarici temperatur": t, "Aktiv işçi sayı": 700})
    d = load_dataset(_write_csv(df, tmp_path / "s.csv", sep=","))
    assert d.attrs["source_columns"][ENERGY] == "Load (kWh)"
    assert d.attrs["source_columns"][OCCUPANCY] == "Aktiv işçi sayı"
    np.testing.assert_allclose(d[ENERGY], e)
    assert (d[OCCUPANCY] == 700).all()


# ───────────────────────── staff / area metadata (v1.1) ─────────────────────────
def _xlsx_with_meta(tmp_path, staff_cell, occ_value=500):
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Obyektin sahəsi (m²):", 27900, "İşçi sayı:", staff_cell])
    ws.append([])
    ws.append(["Tarix", "Saat", "Elektrik enerjisi sərfiyyatı (kVt·saat)", "Xarici temperatur (°C)",
               "İşçi / istifadəçi sayı (mövcuddursa)"])
    for d in range(3):
        for h in range(24):
            ws.append([f"2025-03-{d + 3:02d}", f"{h:02d}:00", 100 + h, 10.0, occ_value])
    p = tmp_path / "m.xlsx"
    wb.save(p)
    return p


def test_staff_and_area_parsed_from_metadata(tmp_path):
    df = load_dataset(_xlsx_with_meta(tmp_path, "2400 (ştat) / növbətçi heyət (3–9 nəfər)"))
    assert df.attrs["metadata"] == {"area_m2": 27900.0, "staff": 2400}
    rep = validate(df, staff=1600)  # file's own value wins over the argument
    assert rep.stats["meta_staff"] == 2400 and rep.stats["meta_area_m2"] == 27900.0
    assert not any("occupancy > staff" in w for w in rep.warnings)


def test_missing_staff_skips_check_without_default(tmp_path):
    df = load_dataset(_xlsx_with_meta(tmp_path, "məlum deyil", occ_value=1700))
    assert "staff" not in df.attrs["metadata"]
    rep = validate(df, staff=1600)  # the caller's configured default must not leak in
    assert not any("occupancy > staff" in w for w in rep.warnings)
    assert "skipped" in rep.stats["staff_check"]


def test_occupancy_above_parsed_staff_still_warns(tmp_path):
    df = load_dataset(_xlsx_with_meta(tmp_path, "300 (ştat)", occ_value=500))
    rep = validate(df)
    assert any("72 hours with occupancy > staff (300)" in w for w in rep.warnings)


@needs_raw
def test_v2_real_file_staff_metadata(real_df):
    assert real_df.attrs["metadata"]["staff"] == 1600
    assert validate(real_df).warnings == []
