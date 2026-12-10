"""Unit tests for src.anomaly on synthetic series with injected events of known kWh."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src import contracts as C
from src.anomaly import generate_findings
from src.anomaly.domain_rules import make_config

START = "2025-03-03"  # a Monday


def make_pred(days: int = 140, seed: int = 0, noise: float = 0.03) -> pd.DataFrame:
    """Synthetic pred_df: perfect baseline + multiplicative noise; Mon–Fri workdays 08–17."""
    rng = np.random.default_rng(seed)
    ts = pd.date_range(START, periods=days * 24, freq="h")
    wd = ts.day_of_week < 5
    hr = ts.hour
    work = wd & (hr >= 8) & (hr <= 17)
    base = np.where(work, 300.0, 40.0)
    base = np.where(wd & (hr == 18), 150.0, base)
    df = pd.DataFrame({
        C.TIMESTAMP: ts, C.TEMP: 15 + 8 * np.sin(np.arange(len(ts)) / (24 * 365) * 2 * np.pi),
        C.OCCUPANCY: np.where(work, 1100.0, 5.0), C.IS_WORKDAY: wd, C.IS_WORK_HOUR: work,
        C.IS_IMPUTED: False, C.BASELINE: base,
    })
    df[C.ENERGY] = base * (1 + noise * rng.standard_normal(len(ts)))
    df[C.UPPER] = base * 1.05
    return df


def inject(df: pd.DataFrame, start: str, end: str, hours, kwh_h: float, workday: bool | None = True) -> float:
    """Add kwh_h to the selected hours in [start, end] (dates inclusive); return true injected kWh."""
    ts = df[C.TIMESTAMP]
    m = (ts >= pd.Timestamp(start)) & (ts < pd.Timestamp(end) + pd.Timedelta(days=1)) & ts.dt.hour.isin(hours)
    if workday is not None:
        m &= df[C.IS_WORKDAY] == workday
    df.loc[m, C.ENERGY] += kwh_h
    return kwh_h * int(m.sum())


def match(f: pd.DataFrame, start: str, end: str, day_part: str, true_kwh: float):
    """The row that scores for this truth: overlaps, ≤ 2× longer, right day part, kWh ±30 %."""
    t0, t1 = pd.Timestamp(start), pd.Timestamp(end) + pd.Timedelta(days=1)
    true_len = (t1 - t0).total_seconds()
    for _, r in f.iterrows():
        overl = r.start_time < t1 and r.end_time > t0
        length = (r.end_time - r.start_time).total_seconds()
        if overl and length <= 2 * true_len and r.day_part == day_part:
            assert abs(r.excess_kwh - true_kwh) <= 0.3 * true_kwh, (r.excess_kwh, true_kwh)
            return r
    raise AssertionError(f"no row for {start}..{end} {day_part}:\n{f[['start_time', 'end_time', 'day_part', 'excess_kwh']]}")


def test_workhour_block_recovered():
    df = make_pred()
    true = inject(df, "2025-04-07", "2025-04-25", range(8, 18), 60)
    f = generate_findings(df)
    r = match(f, "2025-04-07", "2025-04-25", C.DP_WORK, true)
    assert r.n_days == 15
    assert r.start_time == pd.Timestamp("2025-04-07 08:00")


def test_offhours_events_recovered_with_day_parts():
    df = make_pred(seed=1)
    truths = [
        ("2025-03-17", "2025-03-28", C.DP_NIGHT, inject(df, "2025-03-17", "2025-03-28", [0, 1, 2, 3, 4, 23], 15)),
        ("2025-05-05", "2025-05-16", C.DP_EVENING, inject(df, "2025-05-05", "2025-05-16", range(18, 23), 30)),
        ("2025-06-02", "2025-06-13", C.DP_EARLY, inject(df, "2025-06-02", "2025-06-13", [5, 6, 7], 40)),
        ("2025-04-12", "2025-05-04", C.DP_NONWORKDAY,
         inject(df, "2025-04-12", "2025-05-04", range(24), 12, workday=False)),
    ]
    f = generate_findings(df)
    for s, e, dp, kwh in truths:
        match(f, s, e, dp, kwh)
    assert set(f.day_part) <= set(C.DAY_PARTS)


def test_all_day_event_labelled_bütün_gün():
    df = make_pred(seed=2)
    kwh = inject(df, "2025-05-12", "2025-05-23", range(24), 40, workday=True)
    f = generate_findings(df)
    r = match(f, "2025-05-12", "2025-05-23", C.DP_ALLDAY, kwh)
    assert r.excess_kwh > 0


def test_no_events_no_findings_and_no_crash():
    df = make_pred(seed=3)
    f = generate_findings(df)
    assert list(f.columns) == C.FINDING_FIELDS
    assert f["excess_kwh"].sum() < 0.002 * df[C.ENERGY].sum()  # at most tiny noise rows
    assert generate_findings(df.iloc[:0]).empty
    flat = df.assign(**{C.ENERGY: df[C.BASELINE]})
    assert generate_findings(flat).empty


def test_at_most_25_rows_and_ranked():
    df = make_pred(days=364, seed=4)
    for k in range(40):  # 40 separate 3-day work-hour events, a week apart
        d0 = pd.Timestamp(START) + pd.Timedelta(weeks=k + 1)
        inject(df, str(d0.date()), str((d0 + pd.Timedelta(days=2)).date()), range(8, 18), 50 + k)
    f = generate_findings(df)
    assert 0 < (f.confidence != C.CONF_STRUCTURAL).sum() <= 25
    assert f["excess_kwh"].is_monotonic_decreasing
    assert (generate_findings(df, max_rows=5).confidence != C.CONF_STRUCTURAL).sum() == 5


def test_deterministic():
    df = make_pred(seed=5)
    inject(df, "2025-04-07", "2025-04-18", range(8, 18), 50)
    pd.testing.assert_frame_equal(generate_findings(df), generate_findings(df))


def test_missing_energy_not_counted():
    df = make_pred(seed=6)
    true = inject(df, "2025-04-07", "2025-04-25", range(8, 18), 60)
    m = (df[C.TIMESTAMP].dt.date == pd.Timestamp("2025-04-15").date()) & df[C.IS_WORK_HOUR]
    lost = 60 * int(m.sum())
    df.loc[m, C.ENERGY] = np.nan
    df.loc[m, C.IS_IMPUTED] = True
    f = generate_findings(df)
    r = match(f, "2025-04-07", "2025-04-25", C.DP_WORK, true - lost)
    assert r.n_days == 14  # still one row, the gap day neither splits nor counts


def test_signed_kwh_not_clipped():
    df = make_pred(seed=7, noise=0.05)
    true = inject(df, "2025-04-07", "2025-04-25", range(8, 18), 45)
    r = match(generate_findings(df), "2025-04-07", "2025-04-25", C.DP_WORK, true)
    assert abs(r.excess_kwh - true) <= 0.1 * true


def test_every_row_has_evidence_and_valid_fields():
    df = make_pred(seed=8)
    inject(df, "2025-04-07", "2025-04-25", range(8, 18), 60)
    f = generate_findings(df, tariff_azn_per_kwh=0.1)
    assert len(f) >= 1
    assert f["evidence"].str.len().gt(20).all()
    assert f["probable_cause"].str.len().gt(10).all()
    assert (f["end_time"] > f["start_time"]).all()
    assert np.allclose(f["estimated_savings_azn"], (f["excess_kwh"] * 0.1).round(1), atol=0.1)


def test_config_override_and_unknown_key():
    assert make_config(thresholds={"z_hi": 4})["z_hi"] == 4
    with pytest.raises(KeyError):
        make_config({"nope": 1})


def test_works_without_optional_columns():
    df = make_pred(seed=9).drop(columns=[C.OCCUPANCY, C.IS_IMPUTED, C.UPPER])
    inject(df, "2025-04-07", "2025-04-25", range(8, 18), 60)
    assert len(generate_findings(df)) >= 1


def test_structural_nonworkday_gap_one_row_and_events_survive():
    df = make_pred(days=200, seed=10)
    inject(df, START, "2025-09-30", range(24), 6, workday=False)          # constant +15 % on days off
    df.loc[~df[C.IS_WORKDAY], C.BASELINE] += 6   # a model fitted on the period absorbs a constant gap
    true = inject(df, "2025-05-03", "2025-05-04", range(24), 60, workday=False)  # weekend HVAC left on
    f = generate_findings(df)
    s = f[f.confidence == C.CONF_STRUCTURAL]
    assert len(s) == 1 and s.iloc[0].day_part == C.DP_NONWORKDAY
    assert "struktur" in s.iloc[0].evidence
    ev = f[f.confidence != C.CONF_STRUCTURAL]
    match(ev, "2025-05-03", "2025-05-04", C.DP_NONWORKDAY, true)


def test_short_event_next_to_long_block_keeps_both_labels():
    df = make_pred(days=120, seed=11)
    block = inject(df, "2025-04-07", "2025-05-02", range(8, 18), 120)
    allday = inject(df, "2025-05-05", "2025-05-09", range(24), 45, workday=True)
    f = generate_findings(df)
    match(f, "2025-04-07", "2025-05-02", C.DP_WORK, block)
    match(f, "2025-05-05", "2025-05-09", C.DP_ALLDAY, allday)


def test_holiday_inside_long_nonworkday_block_gets_tight_window():
    df = make_pred(days=120, seed=12)
    hol = (df[C.TIMESTAMP] >= "2025-04-14") & (df[C.TIMESTAMP] < "2025-04-19")   # Mon–Fri holiday week
    df.loc[hol, C.IS_WORKDAY] = False
    df.loc[hol, C.IS_WORK_HOUR] = False
    df.loc[hol, C.OCCUPANCY] = 5.0       # a holiday: the building is empty
    df.loc[hol, C.BASELINE] = 40.0
    df.loc[hol, C.ENERGY] = 40.0 * (1 + 0.03 * np.random.default_rng(0).standard_normal(int(hol.sum())))
    true = inject(df, "2025-04-16", "2025-04-18", range(8, 18), 200, workday=False)
    f = generate_findings(df)
    match(f, "2025-04-16", "2025-04-18", C.DP_NONWORKDAY, true)


def test_short_allday_across_workday_and_weekend():
    df = make_pred(seed=13)
    true = inject(df, "2025-05-15", "2025-05-17", range(24), 40, workday=None)   # Thu–Sat
    f = generate_findings(df)
    match(f, "2025-05-15", "2025-05-17", C.DP_ALLDAY, true)
    assert not ((f.day_part == C.DP_NONWORKDAY) & (f.start_time >= "2025-05-17") & (f.start_time < "2025-05-18")).any()


def test_short_low_event_reported_by_significance_not_size():
    """A 3-night plateau of a few hundred kWh is below 0.05 % of the year yet statistically clear."""
    df = make_pred(days=200, seed=21)
    true = inject(df, "2025-04-07", "2025-04-09", [0, 1, 2, 3, 4, 23], 20)
    f = generate_findings(df, config={"min_kwh_frac": 0.05})   # makes every run 'small' vs the year
    r = match(f, "2025-04-07", "2025-04-09", C.DP_NIGHT, true)
    assert r.confidence != C.CONF_HIGH            # size caps confidence instead of dropping the row


def test_negligible_rate_not_reported():
    """+1 kWh/h evenings for 10 days is statistically visible but practically nothing."""
    df = make_pred(days=200, seed=22, noise=0.005)
    inject(df, "2025-04-07", "2025-04-18", range(18, 23), 1.0)
    assert generate_findings(df).empty


def test_allday_with_weak_work_part():
    """All-day +32 kWh/h: off-hour parts are unmistakable, the noisy work part alone is not."""
    df = make_pred(seed=23, noise=0.04)
    true = inject(df, "2025-05-12", "2025-05-15", range(24), 32, workday=True)
    f = generate_findings(df)
    match(f, "2025-05-12", "2025-05-15", C.DP_ALLDAY, true)
    assert (f.day_part == C.DP_ALLDAY).sum() == 1


def test_allday_next_to_work_block_not_absorbed():
    df = make_pred(days=120, seed=24)
    block = inject(df, "2025-04-07", "2025-04-30", range(8, 18), 90)
    allday = inject(df, "2025-05-02", "2025-05-08", range(24), 40, workday=True)
    f = generate_findings(df)
    match(f, "2025-04-07", "2025-04-30", C.DP_WORK, block)
    match(f, "2025-05-02", "2025-05-08", C.DP_ALLDAY, allday)


def test_night_plateau_across_weekend_is_not_allday():
    """Elevated nights only (incl. the Friday-23:00 stub) must stay one 'gecə' row."""
    df = make_pred(days=100, seed=25)
    true = inject(df, "2025-05-12", "2025-05-22", [0, 1, 2, 3, 4, 23], 35, workday=None)
    f = generate_findings(df)
    match(f, "2025-05-12", "2025-05-22", C.DP_NIGHT, true)
    assert not (f.day_part == C.DP_ALLDAY).any()


# ── v1.1: occupancy on non-working days, season-aware wording ─────────────────────────────────

def _with_people(df, dates, people, kwh_per_person):
    """Raise occupancy (and the load it causes) on the given days."""
    df = df.copy()
    m = df[C.TIMESTAMP].dt.normalize().isin(pd.to_datetime(dates))
    df.loc[m, C.ENERGY] += kwh_per_person * (people - df.loc[m, C.OCCUPANCY])
    df.loc[m, C.OCCUPANCY] = people
    return df


def _days_off(df, n):
    d = df.loc[df[C.TIMESTAMP].dt.dayofweek >= 5, C.TIMESTAMP].dt.normalize().unique()
    return list(d[4:4 + 4 * n:4])


def test_busy_days_off_are_not_waste():
    base = make_pred()
    days = _days_off(base, 6)
    busy = _with_people(base, days, 200.0, 0.3)
    assert (generate_findings(busy, config={"occupancy_adjust": False}).day_part == C.DP_NONWORKDAY).any()
    f = generate_findings(busy)
    off = f[(f.day_part == C.DP_NONWORKDAY) & (f.confidence != C.CONF_STRUCTURAL)]
    assert off.excess_kwh.sum() < 0.15 * 0.3 * 195 * 24 * len(days)
    assert not off.probable_cause.str.contains("bina boşdur").any()


def test_describe_occupancy_and_season_wording():
    from src.anomaly.domain_rules import describe
    assert "bina boşdur" in describe(C.DP_NONWORKDAY, "cooling", None)[1]
    for state in ("busy", "adjusted", "unknown"):
        assert "bina boşdur" not in describe(C.DP_NONWORKDAY, "cooling", None, state)[1]
    assert "isitmə" not in describe(C.DP_EARLY, "cooling", 6)[1]
    assert "isitmə" in describe(C.DP_EARLY, "heating", 6)[1]


def test_daytime_only_busy_day_off_is_labelled_busy():
    df = make_pred()
    day = _days_off(df, 1)[0]
    m = df[C.TIMESTAMP].dt.normalize() == day
    df.loc[m & df[C.TIMESTAMP].dt.hour.between(8, 17), C.OCCUPANCY] = 200.0
    df.loc[m, C.ENERGY] += 60.0
    f = generate_findings(df)
    row = f[(f.day_part == C.DP_NONWORKDAY) & (f.start_time.dt.normalize() == day)].iloc[0]
    assert "insan sayı yüksək" in row.category
    assert "bina boşdur" not in row.probable_cause


def test_allday_cause_claims_24h_only_when_nights_are_elevated():
    for hours, round_the_clock in ((range(24), True), (range(6, 20), False)):
        df = make_pred(seed=13)
        inject(df, "2025-05-12", "2025-05-16", hours, 60)
        f = generate_findings(df)
        row = f[f.day_part == C.DP_ALLDAY].iloc[0]
        assert ("24 saat" in row.probable_cause) is round_the_clock
        assert ("gecə saatları normal" in row.evidence) is not round_the_clock
