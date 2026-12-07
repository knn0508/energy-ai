"""Independent re-implementation of the early-warning replay (does NOT import src.pipeline.replay).

For each cut-off day D the detector is run on predictions up to the end of D. A block's alert date is
the first D at which a non-structural partial row overlaps the block in time with the same day-part.
Avoidable kWh = block kWh × (signed residual after alert day + response_days) / (signed residual of block).

    python -m scripts.synth.replay_check -i data/raw/Dataset_2025_ENERGY_AI_HACKATHON_v2.xlsx [--step 1] [--response-days 0]
"""
from __future__ import annotations

from scripts.synth import utf8_stdout

import argparse
from concurrent.futures import ProcessPoolExecutor

import pandas as pd

from src import contracts as C

_PRED = None


def _partial(cut: pd.Timestamp) -> pd.DataFrame:
    from src.anomaly import generate_findings
    f = pd.DataFrame(generate_findings(_PRED[_PRED[C.TIMESTAMP] <= cut], max_rows=C.MAX_FINDINGS))
    return f if f.empty else f[f["confidence"] != "struktur"]


def _init(pred):
    global _PRED
    _PRED = pred


def _hours(pred, start, end, dp):
    m = (pred[C.TIMESTAMP] >= start) & (pred[C.TIMESTAMP] <= end)
    if dp == C.DP_NONWORKDAY:
        return m & ~pred[C.IS_WORKDAY]
    if dp == C.DP_ALLDAY:
        return m
    return m & pred[C.IS_WORKDAY] & (pred[C.TIMESTAMP].dt.hour.map(C.hour_to_day_part) == dp)


def main(argv=None):
    utf8_stdout()
    from src.pipeline.orchestrator import run
    ap = argparse.ArgumentParser()
    ap.add_argument("-i", "--input", required=True)
    ap.add_argument("--step", type=int, default=1)
    ap.add_argument("--response-days", type=int, default=0)
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args(argv)
    res = run(a.input)
    pred = res.hourly.copy()
    pred[C.TIMESTAMP] = pd.to_datetime(pred[C.TIMESTAMP])
    final = res.findings[res.findings["confidence"] != "struktur"].reset_index(drop=True)
    days = pd.date_range(pred[C.TIMESTAMP].min().normalize() + pd.Timedelta(days=7), pred[C.TIMESTAMP].max().normalize(), freq=f"{a.step}D")
    cuts = [d + pd.Timedelta(hours=23, minutes=59) for d in days]
    with ProcessPoolExecutor(a.workers, initializer=_init, initargs=(pred,)) as ex:
        partials = list(ex.map(_partial, cuts, chunksize=4))
    out = []
    for _, b in final.iterrows():
        bs, be = pd.Timestamp(b["start_time"]), pd.Timestamp(b["end_time"])
        alert = None
        for cut, p in zip(cuts, partials):
            if len(p) and ((pd.to_datetime(p["start_time"]) <= be) & (pd.to_datetime(p["end_time"]) >= bs)
                           & (p["day_part"] == b["day_part"])).any():
                alert = cut.normalize(); break
        m = _hours(pred, bs, be, b["day_part"])
        resid = (pred.loc[m, C.ENERGY] - pred.loc[m, C.BASELINE]).where(lambda s: s.notna(), 0.0)
        share = 0.0
        if alert is not None and resid.sum() > 0:
            after = pred.loc[m, C.TIMESTAMP] >= alert + pd.Timedelta(days=1 + a.response_days)
            share = max(0.0, min(1.0, resid[after].sum() / resid.sum()))
        out.append((bs.date(), be.date(), float(b["excess_kwh"]), alert.date() if alert is not None else None, share, share * float(b["excess_kwh"])))
    df = pd.DataFrame(out, columns=["start", "end", "kwh", "alert_date", "share", "avoidable_kwh"])
    print(df.round(3).to_string(index=False))
    print(f"TOTAL kwh {df.kwh.sum():.0f}  avoidable {df.avoidable_kwh.sum():.0f}  share {df.avoidable_kwh.sum()/df.kwh.sum():.3f}  alerted {df.alert_date.notna().sum()}/{len(df)}")
    fa = 0
    for cut, p in zip(cuts, partials):
        if len(p) and not any(((pd.to_datetime(p["start_time"]) <= pd.Timestamp(e)) & (pd.to_datetime(p["end_time"]) >= pd.Timestamp(s))).any()
                              for s, e in zip(final["start_time"], final["end_time"])):
            fa += 1
    print(f"cut-offs with a partial row overlapping NO final block: {fa}/{len(cuts)}")


if __name__ == "__main__":
    main()
