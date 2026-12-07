"""Held-out synthetic sets: random event types, windows, durations and magnitudes per seed.

The 7 fixed scenarios in inject.py are what the anomaly stage is tuned on; scoring only on them
over-states performance. Each seed here draws K new events at random clean windows.

    python -m scripts.synth.holdout --input <raw.xlsx> --clean-days reports/clean_days_2025.json \
        --known reports/eda_numbers.json --out-dir artifacts/holdout --seeds 1 2 3 [--k 6]
"""
from __future__ import annotations

from scripts.synth import utf8_stdout

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from src import contracts as C
from scripts.synth.inject import _event, read_grid, write_grid

# type: (day_part, (min_days, max_days) calendar span, magnitude sampler, unit)
TYPES = {
    "work_pct":   (C.DP_WORK,       (5, 25), lambda r: r.uniform(0.12, 0.30), "pct"),
    "night":      (C.DP_NIGHT,      (3, 14), lambda r: r.uniform(20, 60), "kwh"),
    "early":      (C.DP_EARLY,      (5, 15), lambda r: r.uniform(40, 120), "kwh"),
    "evening":    (C.DP_EVENING,    (5, 15), lambda r: r.uniform(30, 90), "kwh"),
    "nonworkday": (C.DP_NONWORKDAY, (7, 28), lambda r: r.uniform(40, 100), "kwh"),
    "allday":     (C.DP_ALLDAY,     (2, 7),  lambda r: r.uniform(25, 60), "kwh"),
}
GAP_DAYS = 7   # min calendar days between events, so a correct row can't overlap two events


def _hours_mask(g, typ: str, days: list[pd.Timestamp], wd_set: set) -> pd.Series:
    ts, dn, h = g.ts, g.ts.dt.normalize(), g.ts.dt.hour
    in_days = dn.isin(days)
    if typ == "work_pct":
        return in_days & g.workday & h.between(8, 17)
    if typ == "early":
        return in_days & g.workday & h.between(5, 7)
    if typ == "evening":
        return in_days & g.workday & h.between(18, 22)
    if typ == "nonworkday":
        return in_days & ~g.workday & h.between(8, 17)
    if typ == "allday":
        return in_days
    if typ == "night":   # night of D (D 23:00 … D+1 04:59) only when D and D+1 are both workdays
        m = pd.Series(False, index=ts.index)
        for d in days:
            if d in wd_set and d + pd.Timedelta(days=1) in wd_set:
                m |= (ts >= d + pd.Timedelta(hours=23)) & (ts < d + pd.Timedelta(hours=29))
        return m
    raise ValueError(typ)


def make_holdout(input_path, clean_days_path, out_path, seed: int, k: int = 6, max_tries: int = 500) -> dict:
    g = read_grid(input_path)
    clean = json.loads(Path(clean_days_path).read_text(encoding="utf-8"))
    ok = {pd.Timestamp(d) for d in clean["clean_workdays"] + clean["clean_nonworkdays"]}
    wd_set = {pd.Timestamp(d) for d in clean["clean_workdays"]}
    rng = np.random.default_rng(seed)
    first, last = g.ts.min().normalize(), g.ts.max().normalize()
    blocked: set[pd.Timestamp] = set()
    total = pd.Series(0.0, index=g.energy.index)
    events, skipped = [], []
    types = list(rng.permutation(list(TYPES)))
    types = (types * (k // len(types) + 1))[:k]
    for typ in types:
        dp, (lo, hi), mag_fn, unit = TYPES[typ]
        for attempt in range(max_tries):
            # after half the tries, fall back to the shortest allowed duration (tight calendars)
            L = int(rng.integers(lo, hi + 1)) if attempt < max_tries // 2 else lo
            start = first + pd.Timedelta(days=int(rng.integers(0, (last - first).days - L)))
            span = list(pd.date_range(start, periods=L + 1 if typ == "night" else L, freq="D"))
            pad = pd.date_range(start - pd.Timedelta(days=GAP_DAYS), span[-1] + pd.Timedelta(days=GAP_DAYS), freq="D")
            if not all(d in ok for d in span) or any(d in blocked for d in pad):
                continue
            days = span[:-1] if typ == "night" else span
            m = _hours_mask(g, typ, days, wd_set) & g.energy.notna()
            if m.sum() < 3:
                continue
            mag = float(mag_fn(rng))
            noise = rng.uniform(0.9, 1.1, len(g.energy))
            add = (g.energy * mag * noise if unit == "pct" else pd.Series(mag * noise, index=g.energy.index)).where(m, 0.0)
            meta = dict(name=f"{typ}_{len(events) + 1}", day_part=dp, cause=f"holdout {typ}",
                        magnitude=round(mag, 3), unit=unit)
            events.append(_event(g, add, meta))
            total += add
            blocked.update(pad)
            break
        else:
            skipped.append(typ)   # no clean window left for this type: record, don't crash the batch
    out = write_grid(g, g.energy + total, out_path)
    truth = {"source": str(input_path), "output": str(out), "seed": seed, "kind": "holdout",
             "total_injected_kwh": round(float(total.sum()), 1), "events": events, "skipped_types": skipped}
    Path(out).with_suffix(".truth.json").write_text(json.dumps(truth, ensure_ascii=False, indent=2), encoding="utf-8")
    return truth


def main(argv=None):
    utf8_stdout()
    from src.pipeline.orchestrator import run
    from scripts.synth.score import format_report, score
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--input", required=True)
    ap.add_argument("--clean-days", required=True)
    ap.add_argument("--known", default=None)
    ap.add_argument("--out-dir", default="artifacts/holdout")
    ap.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3])
    ap.add_argument("--k", type=int, default=6)
    ap.add_argument("--resolution", choices=["day", "hour"], default="day")
    ap.add_argument("--no-run", action="store_true", help="only write files + truth")
    a = ap.parse_args(argv)
    out_dir = Path(a.out_dir)
    agg = {"events": 0, "detected": 0, "bonus": 0, "fp": 0}
    for s in a.seeds:
        t = make_holdout(a.input, a.clean_days, out_dir / f"holdout_s{s}.xlsx", s, a.k)
        if t["skipped_types"]:
            print(f"   (seed {s}: no clean window for {t['skipped_types']} — skipped)")
        print(f"── seed {s}: " + ", ".join(f"{e['name']} {e['start'][:10]}..{e['end'][:10]} {e['kwh']:.0f}" for e in t["events"]))
        if a.no_run:
            continue
        res = run(t["output"], output_path=out_dir / f"findings_s{s}.xlsx")
        sc = score(out_dir / f"findings_s{s}.xlsx", t, a.known, a.resolution)
        print(format_report(sc))
        agg["events"] += sc["n_events"]; agg["detected"] += sc["n_detected"]
        agg["bonus"] += sc["n_kwh_bonus"]; agg["fp"] += sc["n_false_positive_rows"]
        (out_dir / f"score_s{s}_{a.resolution}.json").write_text(json.dumps(sc, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    if not a.no_run:
        print(f"TOTAL seeds={a.seeds}: detected {agg['detected']}/{agg['events']}, kWh bonus {agg['bonus']}/{agg['events']}, FP rows {agg['fp']}")


if __name__ == "__main__":
    main()
