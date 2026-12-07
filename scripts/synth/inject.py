"""Inject synthetic waste events with known windows / day-parts / kWh into a meter file.

The output keeps the input file's own layout (metadata rows, header, labels) and only changes the
energy cells, so the pipeline faces exactly the same parsing path as on the real file.

Ground truth is written to JSON: one record per event with start/end (first/last injected hour,
EXPORT_DATETIME_FMT), day_part, true injected kWh, n_hours.

Usage:
    python -m scripts.synth.inject --input data/raw/Dataset_2025_ENERGY_AI_HACKATHON_v2.xlsx \
        --clean-days reports/clean_days_2025.json --out-dir artifacts/synth [--scenario all|<name>] [--seed 0]
"""
from __future__ import annotations

from scripts.synth import utf8_stdout

import argparse
import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from src import contracts as C
from src.data.loader import _find_header, _parse_dates, _parse_hours, _read_excel_grids, _to_float


# ─────────────────────────── raw-grid access ───────────────────────────

@dataclass
class RawGrid:
    grid: pd.DataFrame           # whole sheet, header=None, dtype=object
    hrow: int                    # header row index; data starts at hrow+1
    energy_col: int
    ts: pd.Series                # timestamp per grid row (NaT for non-data rows), index = grid index
    energy: pd.Series            # float energy per grid row
    temp: pd.Series
    workday: pd.Series           # bool per grid row (calendar from the file, fallback Mon–Fri)
    source: Path = field(default=None)


def read_grid(path: str | Path) -> RawGrid:
    path = Path(path)
    if path.suffix.lower() not in (".xlsx", ".xlsm", ".xls"):
        raise ValueError("injector works on the raw xlsx layout")
    grids = _read_excel_grids(path)
    scored = [(g, *_find_header(g)) for g in grids]
    grid, hrow, mapping, _, _ = max(scored, key=lambda t: t[3])
    body = grid.iloc[hrow + 1:]
    if "datetime" in mapping:
        ts = _parse_dates(body.iloc[:, mapping["datetime"]])
    else:
        ts = _parse_dates(body.iloc[:, mapping["date"]]).dt.normalize()
        if "hour" in mapping:
            ts = ts + pd.to_timedelta(_parse_hours(body.iloc[:, mapping["hour"]]), unit="h")
    ts = pd.to_datetime(ts, errors="coerce")
    energy = _to_float(body.iloc[:, mapping[C.ENERGY]])
    temp = _to_float(body.iloc[:, mapping[C.TEMP]])
    wd = pd.Series(ts.dt.day_of_week < 5, index=body.index)
    if "day_type" in mapping:
        lab = body.iloc[:, mapping["day_type"]].map(C.normalize_label)
        wd = lab.map(lambda v: True if v in C.WORKDAY_VALUES else False if v in C.NONWORKDAY_VALUES else None)
        wd = wd.where(wd.notna(), ts.dt.day_of_week < 5).astype(bool)
    return RawGrid(grid=grid.copy(), hrow=hrow, energy_col=mapping[C.ENERGY], ts=ts, energy=energy,
                   temp=temp, workday=wd, source=path)


def write_grid(g: RawGrid, new_energy: pd.Series, out_path: str | Path) -> Path:
    out = g.grid.copy()
    col = g.energy_col
    out.iloc[g.hrow + 1:, col] = [round(float(v), 2) if pd.notna(v) else o
                                  for v, o in zip(new_energy, out.iloc[g.hrow + 1:, col])]
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out.to_excel(out_path, header=False, index=False)
    return out_path


# ─────────────────────────── scenarios ───────────────────────────
# Each scenario returns (add: Series aligned to body rows, event dict without kwh).

def _days(clean: list[str], start: str, end: str, n: int | None = None) -> list[pd.Timestamp]:
    d = [pd.Timestamp(x) for x in clean if start <= x <= end]
    return d[:n] if n else d


def _mask(g: RawGrid, days, hours) -> pd.Series:
    dn = g.ts.dt.normalize()
    return dn.isin(days) & g.ts.dt.hour.isin(list(hours))


def _night_mask(g: RawGrid, nights) -> pd.Series:
    """Night of day D = D 23:00 … D+1 04:59."""
    m = pd.Series(False, index=g.ts.index)
    for d in nights:
        m |= (g.ts >= d + pd.Timedelta(hours=23)) & (g.ts < d + pd.Timedelta(hours=29))
    return m


def sc_workday_block(g, clean, rng):
    """2025's real pattern: +22 % during work hours for ~3 weeks of workdays."""
    days = _days(clean["clean_workdays"], "2025-02-10", "2025-02-28")
    m = _mask(g, days, range(8, 18))
    add = (g.energy * 0.22 * rng.uniform(0.9, 1.1, len(g.energy))).where(m, 0.0)
    return add, dict(name="workday_block", day_part=C.DP_WORK, cause="work-hour load +22 % (HVAC/lighting setpoint)")


def sc_night_plateau(g, clean, rng):
    """Flat +35 kWh/h at night (23–04) for 10 consecutive nights."""
    nights = pd.date_range("2025-05-12", periods=10, freq="D")
    m = _night_mask(g, nights)
    add = pd.Series(35.0 + rng.normal(0, 2, len(g.energy)), index=g.energy.index).where(m, 0.0)
    return add, dict(name="night_plateau", day_part=C.DP_NIGHT, cause="equipment left on overnight")


def sc_weekend_hvac(g, clean, rng):
    """HVAC running 08–18 on non-workdays (4 weekends) at +70 kWh/h."""
    days = [d for d in _days(clean["clean_nonworkdays"], "2025-10-04", "2025-10-26")
            if d.day_of_week >= 5][:8]
    m = _mask(g, days, range(8, 18)) & ~g.workday
    add = pd.Series(70.0 + rng.normal(0, 4, len(g.energy)), index=g.energy.index).where(m, 0.0)
    return add, dict(name="weekend_hvac", day_part=C.DP_NONWORKDAY, cause="HVAC schedule ignores weekends")


def sc_early_start(g, clean, rng):
    """HVAC starts at 05:00 instead of ~07:30: +90 kWh/h 05–07 on 10 workdays."""
    days = _days(clean["clean_workdays"], "2025-12-01", "2025-12-31", n=10)
    m = _mask(g, days, range(5, 8)) & g.workday
    add = pd.Series(90.0 + rng.normal(0, 4, len(g.energy)), index=g.energy.index).where(m, 0.0)
    return add, dict(name="early_start", day_part=C.DP_EARLY, cause="early-morning HVAC start")


def sc_evening_late_stop(g, clean, rng):
    """Load does not ramp down after 18:00: +80 → +40 kWh/h 18–22 on 10 workdays."""
    days = _days(clean["clean_workdays"], "2025-10-06", "2025-10-31", n=10)
    m = _mask(g, days, range(18, 23)) & g.workday
    ramp = g.ts.dt.hour.map({18: 80, 19: 70, 20: 60, 21: 50, 22: 40}).fillna(0.0).astype(float)
    add = (ramp + rng.normal(0, 3, len(g.energy))).where(m, 0.0)
    return add, dict(name="evening_late_stop", day_part=C.DP_EVENING, cause="lighting/HVAC not switched off in the evening")


def sc_holiday_as_workday(g, clean, rng):
    """Weekday holidays run as workdays: 08–17 lifted to the median clean-workday profile."""
    hol = [d for d in _days(clean["clean_nonworkdays"], "2025-03-01", "2025-04-06") if d.day_of_week < 5]
    # longest run of consecutive weekday holidays (one contiguous event, not scattered days)
    runs, cur = [], []
    for d in hol:
        if cur and (d - cur[-1]).days != 1:
            runs.append(cur); cur = []
        cur.append(d)
    if cur:
        runs.append(cur)
    hol = max(runs, key=len) if runs else []
    ref_days = _days(clean["clean_workdays"], "2025-03-01", "2025-04-06")
    ref = g.energy[g.ts.dt.normalize().isin(ref_days)].groupby(g.ts.dt.hour).median()
    m = _mask(g, hol, range(8, 18)) & ~g.workday
    target = g.ts.dt.hour.map(ref).astype(float)
    add = (target - g.energy).clip(lower=0).where(m, 0.0).fillna(0.0)
    return add, dict(name="holiday_as_workday", day_part=C.DP_NONWORKDAY, cause="holiday operated on workday schedule")


def sc_heating_while_hot(g, clean, rng):
    """Electric heating running all day while outdoor T > 25 °C: +45 kWh/h, 5 days."""
    days = _days(clean["clean_workdays"], "2025-07-17", "2025-08-12", n=5)
    m = _mask(g, days, range(24))
    add = pd.Series(45.0 + rng.normal(0, 3, len(g.energy)), index=g.energy.index).where(m, 0.0)
    return add, dict(name="heating_while_hot", day_part=C.DP_ALLDAY, cause="heating running in hot weather")


SCENARIOS = {f.__name__[3:]: f for f in [sc_workday_block, sc_night_plateau, sc_weekend_hvac, sc_early_start,
                                         sc_evening_late_stop, sc_holiday_as_workday, sc_heating_while_hot]}


def _event(g: RawGrid, add: pd.Series, meta: dict) -> dict:
    hit = add > 0
    if not hit.any():
        raise ValueError(f"scenario {meta['name']} injected nothing (no matching clean days in this file)")
    t = g.ts[hit]
    return {**meta,
            "start": t.min().strftime(C.EXPORT_DATETIME_FMT),
            "end": t.max().strftime(C.EXPORT_DATETIME_FMT),
            "n_hours": int(hit.sum()),
            "n_days": int(t.dt.normalize().nunique()),
            "kwh": round(float(add[hit].sum()), 1),
            "mean_kwh_per_h": round(float(add[hit].mean()), 1),
            "mean_temp_c": round(float(g.temp[hit].mean()), 1),
            "hours": [x.strftime(C.EXPORT_DATETIME_FMT) for x in t]}


def inject(input_path, clean_days_path, out_path, scenarios: list[str], seed: int = 0) -> dict:
    g = read_grid(input_path)
    clean = json.loads(Path(clean_days_path).read_text(encoding="utf-8"))
    rng = np.random.default_rng(seed)
    total = pd.Series(0.0, index=g.energy.index)
    events = []
    for name in scenarios:
        add, meta = SCENARIOS[name](g, clean, rng)
        add = add.fillna(0.0).clip(lower=0) * g.energy.notna()
        if (add > 0).any() and ((total > 0) & (add > 0)).any():
            raise ValueError(f"scenario {name} overlaps an earlier scenario")
        events.append(_event(g, add, meta))
        total += add
    out = write_grid(g, g.energy + total, out_path)
    truth = {"source": str(input_path), "output": str(out), "seed": seed,
             "total_injected_kwh": round(float(total.sum()), 1), "events": events}
    Path(out).with_suffix(".truth.json").write_text(json.dumps(truth, ensure_ascii=False, indent=2), encoding="utf-8")
    return truth


def main(argv=None):
    utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--input", required=True)
    ap.add_argument("--clean-days", required=True)
    ap.add_argument("--out-dir", default="artifacts/synth")
    ap.add_argument("--scenario", default="all", help="'all' (one combined file), 'each' (one file per scenario) or a name")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args(argv)
    out_dir = Path(a.out_dir)
    if a.scenario == "all":
        jobs = [("combined", list(SCENARIOS))]
    elif a.scenario == "each":
        jobs = [(n, [n]) for n in SCENARIOS]
    else:
        jobs = [(a.scenario, [a.scenario])]
    for tag, names in jobs:
        t = inject(a.input, a.clean_days, out_dir / f"synth_{tag}.xlsx", names, a.seed)
        print(f"{tag}: {len(t['events'])} events, {t['total_injected_kwh']} kWh -> {t['output']}")
        for e in t["events"]:
            print(f"   {e['name']:<20} {e['start']} .. {e['end']}  {e['day_part']:<14} {e['kwh']:>9.1f} kWh  {e['n_hours']} h")


if __name__ == "__main__":
    main()
