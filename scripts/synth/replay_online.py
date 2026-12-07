"""True-online replay for the leakage caveat: the baseline is REFIT on data up to the cut-off day only.

Features only use current/past hours (contract rule 4), so they are built once and truncated by time;
the model is refit per cut-off (`fit_and_predict`), the detector re-run, and the first cut-off whose partial
rows overlap each final block (same day-part) is the ONLINE alert date. Compared with the offline alert
date (baseline fit once on the full file). Cut-offs tried per block: block start day … min(+N-1 days,
block end). Avoidable kWh uses the same definition as replay_check (share of the full-file signed
residual after the alert day + response delay); a block never alerted online counts as 0. The delay only
changes this arithmetic, not the alert dates, so all delays come from one set of refits. Delays are
CALENDAR days; the `workday delay` totals count working days (from the file's calendar) instead.

    python -m scripts.synth.replay_online -i data/raw/Dataset_2025_ENERGY_AI_HACKATHON_v2.xlsx [--days 16] [--response-days 0 1 2 3]
"""
from __future__ import annotations

from scripts.synth import utf8_stdout

import argparse
import multiprocessing as mp
from concurrent.futures import ProcessPoolExecutor

import pandas as pd

from src import contracts as C
from scripts.synth.replay_check import _hours

_FEAT = None
_FC = None


def _init(feat, fc):
    global _FEAT, _FC
    _FEAT, _FC = feat, fc


def _partial(cut):
    from src.anomaly import generate_findings
    from src.models import fit_and_predict
    sub = _FEAT[_FEAT[C.TIMESTAMP] <= cut]
    pred, _ = fit_and_predict(sub, _FC)
    f = pd.DataFrame(generate_findings(pred, max_rows=C.MAX_FINDINGS))
    return cut, (f if f.empty else f[f["confidence"] != "struktur"])


def avoidable_share(ts: pd.Series, resid: pd.Series, alert, delay_days: int) -> float:
    """Share of the block's signed residual that falls after the alert day plus `delay_days`."""
    if alert is None or resid.sum() <= 0:
        return 0.0
    after = ts >= alert + pd.Timedelta(days=1 + delay_days)
    return max(0.0, min(1.0, resid[after].sum() / resid.sum()))


def calendar_delay_for_workdays(workdays: list, alert, n: int) -> int:
    """Calendar-day delay equivalent to waiting `n` full working days after the alert day."""
    if alert is None or n == 0:
        return n
    later = [d for d in workdays if d > alert]
    return (later[n - 1] - alert).days if len(later) >= n else 10_000


def main(argv=None):
    utf8_stdout()
    from src.data.loader import load_dataset
    from src.data.preprocessing import preprocess
    from src.features.feature_pipeline import build_features
    from src.pipeline.orchestrator import run
    ap = argparse.ArgumentParser()
    ap.add_argument("-i", "--input", required=True)
    ap.add_argument("--days", type=int, default=16)
    ap.add_argument("--response-days", type=int, nargs="+", default=[0, 1, 2, 3])
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args(argv)
    res = run(a.input)
    final = res.findings[res.findings["confidence"] != "struktur"].reset_index(drop=True)
    feat, fc = build_features(preprocess(load_dataset(a.input)))
    feat[C.TIMESTAMP] = pd.to_datetime(feat[C.TIMESTAMP])
    pred = res.hourly.copy()
    pred[C.TIMESTAMP] = pd.to_datetime(pred[C.TIMESTAMP])

    def cuts_of(b):
        first, last = pd.Timestamp(b["start_time"]).normalize(), pd.Timestamp(b["end_time"]).normalize()
        n = min(a.days, (last - first).days + 1)
        return [first + pd.Timedelta(days=k, hours=23, minutes=59) for k in range(n)]
    jobs = sorted({c for _, b in final.iterrows() for c in cuts_of(b)})
    with ProcessPoolExecutor(a.workers, mp_context=mp.get_context("spawn"), initializer=_init, initargs=(feat, fc)) as ex:
        part = dict(ex.map(_partial, jobs))
    rows = []
    workdays = sorted(set(pred.loc[pred[C.IS_WORKDAY].astype(bool), C.TIMESTAMP].dt.normalize()))
    for _, b in final.iterrows():
        bs, be = pd.Timestamp(b["start_time"]), pd.Timestamp(b["end_time"])
        alert = None
        for cut in cuts_of(b):
            p = part[cut]
            if len(p) and ((pd.to_datetime(p["start_time"]) <= be) & (pd.to_datetime(p["end_time"]) >= bs)
                           & (p["day_part"] == b["day_part"])).any():
                alert = cut.normalize()
                break
        m = _hours(pred, bs, be, b["day_part"])
        resid = (pred.loc[m, C.ENERGY] - pred.loc[m, C.BASELINE]).fillna(0.0)
        row = dict(start=bs.date(), end=be.date(), kwh=float(b["excess_kwh"]),
                   online_alert_date=alert.date() if alert is not None else "never",
                   lag_calendar_days=(alert - bs.normalize()).days if alert is not None else None)
        for d in a.response_days:
            row[f"avoid_kwh_delay{d}"] = round(avoidable_share(pred.loc[m, C.TIMESTAMP], resid, alert, d) * row["kwh"])
            wd = calendar_delay_for_workdays(workdays, alert, d)
            row[f"avoid_kwh_wd{d}"] = round(avoidable_share(pred.loc[m, C.TIMESTAMP], resid, alert, wd) * row["kwh"])
        rows.append(row)
    df = pd.DataFrame(rows)
    print(df.drop(columns=[c for c in df.columns if c.startswith("avoid_kwh_wd")]).to_string(index=False))
    for d in a.response_days:
        got = df[f"avoid_kwh_wd{d}"].sum()
        print(f"workday delay={d}  avoidable {got:.0f}  share {got / df.kwh.sum():.3f}")
    for d in a.response_days:
        got = df[f"avoid_kwh_delay{d}"].sum()
        print(f"TOTAL delay={d}d  kwh {df.kwh.sum():.0f}  avoidable {got:.0f}  share {got / df.kwh.sum():.3f}"
              f"  alerted {(df.online_alert_date != 'never').sum()}/{len(df)}")


if __name__ == "__main__":
    main()
