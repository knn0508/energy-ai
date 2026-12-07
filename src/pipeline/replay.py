"""Expanding-window replay: how early would the detector have raised each (final) finding?

Validates the "Waste Watchdog" assumption (an alert on the Nth elevated workday makes a large share
of the waste avoidable) with the real detector instead of a slide number. Owner: pipeline.

Method
------
1. `pred` = hourly predictions of the whole file. Callers fit the baseline ONCE on the full file
   (`fit_and_predict`). That is a deliberate, MILD LEAKAGE assumption: the baseline of an early day was
   learnt with later data in the training set (a true online system would have refitted on the data
   available that day). It is not corrected here — see `reports/early_warning_replay.md`.
2. FINAL findings = detector on all of `pred`. Blocks = non-structural final rows
   (`struktur` rows are constant offsets with no edge, there is nothing to "alert" on).
3. For every cut-off day D (end of D, 23:59) the detector is re-run on `pred` restricted to
   timestamps <= end of D. A partial row "alerts" a final block when it overlaps the block in time and
   has the same day_part. The FIRST cut-off day that does so is the alert date of the block.
4. Per block (the alert day itself, and `response_days` more, are not avoidable): lag in elevated workdays (elevated = share of block hours above `upper_kwh` >=
   `elevated_share`, counted from the block start through the alert day), and
   avoidable kWh = block kWh x (signed residual after the alert day / signed residual of the block).
5. FALSE alerts = partial non-structural rows that overlap no final block, clustered into episodes.
   Partial rows that overlap a final `struktur` block (same day_part) are early versions of that
   structural offset, not false alarms: they are counted separately (`structural_first_alert`).

Nothing here is tied to a particular year or file: every date comes from `pred`.
"""
from __future__ import annotations

import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from typing import Callable

import numpy as np
import pandas as pd

from src import contracts as C

# The slide assumption being tested (docs/SLAYD_PLANI.md): the alert comes on the 3rd elevated workday of a
# block, so avoidable kWh = block kWh x (1 - 3 / block workdays), reported there as ~80 % of the waste.
ASSUMED_ALERT_ELEVATED_DAY = 3


@dataclass
class ReplayConfig:
    min_history_days: int = 7        # first cut-off is this many days after the first timestamp
    step_days: int = 1               # 1 = every day
    elevated_share: float = 0.5      # a day is "elevated" if >= this share of block hours exceed upper_kwh
    response_days: int = 0           # days between the alert and the fix: waste on alert day + this many days
                                     # is NOT avoidable (0 = fixed from the next day on)
    max_rows: int = C.MAX_FINDINGS
    workers: int | None = None       # None → min(8, cpu); 1 = serial


@dataclass
class ReplayResult:
    blocks: pd.DataFrame             # one row per final non-structural block
    false_alerts: pd.DataFrame       # one row per false-alert episode
    cutoffs: pd.DataFrame            # per cut-off day: n rows, n alert rows, n false rows
    summary: dict = field(default_factory=dict)
    structural: pd.DataFrame = field(default_factory=pd.DataFrame)   # final struktur rows + first_alert date


# ── helpers ─────────────────────────────────────────────────────────────────────────────────

def _is_structural(f: pd.DataFrame) -> pd.Series:
    if f is None or f.empty or "confidence" not in f:
        return pd.Series(False, index=getattr(f, "index", None), dtype=bool)
    return f["confidence"].astype("string").str.strip().str.lower().eq(C.CONF_STRUCTURAL).fillna(False).astype(bool)


def _block_hours(pred: pd.DataFrame, row) -> pd.Series:
    """Hours of `pred` that belong to a finding row (time span x day-part)."""
    ts = pd.to_datetime(pred[C.TIMESTAMP])
    m = (ts >= pd.Timestamp(row.start_time)) & (ts <= pd.Timestamp(row.end_time))
    if row.day_part == C.DP_NONWORKDAY:
        m &= ~pred[C.IS_WORKDAY].astype(bool)
    elif row.day_part != C.DP_ALLDAY:
        m &= pred["day_part"].astype(str).eq(row.day_part) & pred[C.IS_WORKDAY].astype(bool)
    return m


def _overlaps(a_start, a_end, b_start, b_end) -> bool:
    return pd.Timestamp(a_start) <= pd.Timestamp(b_end) and pd.Timestamp(b_start) <= pd.Timestamp(a_end)


_W: dict = {}   # worker-process state


def _init_worker(pred, generate, max_rows):
    _W.update(pred=pred, generate=generate, max_rows=max_rows)


def _run_cutoff(cut: pd.Timestamp) -> pd.DataFrame:
    pred = _W["pred"]
    part = pred[pd.to_datetime(pred[C.TIMESTAMP]) <= cut]
    f = pd.DataFrame(_W["generate"](part, max_rows=_W["max_rows"])).reset_index(drop=True)
    return f


def _default_generate():
    from src.anomaly import generate_findings
    return generate_findings


# ── main entry ──────────────────────────────────────────────────────────────────────────────

def replay_early_warning(pred: pd.DataFrame, config: ReplayConfig | None = None,
                         generate: Callable | None = None) -> ReplayResult:
    """Run the expanding-window replay on hourly predictions `pred` (see module docstring)."""
    cfg = config or ReplayConfig()
    generate = generate or _default_generate()
    pred = pred.reset_index(drop=True)
    ts = pd.to_datetime(pred[C.TIMESTAMP])
    first_day, last_day = ts.min().normalize(), ts.max().normalize()

    final = pd.DataFrame(generate(pred, max_rows=cfg.max_rows)).reset_index(drop=True)
    struct = _is_structural(final)
    blocks_df = final[~struct].reset_index(drop=True)
    structural = final[struct].reset_index(drop=True)

    cut_days = pd.date_range(first_day + pd.Timedelta(days=cfg.min_history_days), last_day, freq=f"{cfg.step_days}D")
    cuts = [d + pd.Timedelta(hours=23, minutes=59, seconds=59) for d in cut_days]
    workers = cfg.workers if cfg.workers is not None else min(8, os.cpu_count() or 1)
    if workers > 1 and len(cuts) > 4:
        with ProcessPoolExecutor(max_workers=workers, initializer=_init_worker,
                                 initargs=(pred, generate, cfg.max_rows)) as ex:
            partials = list(ex.map(_run_cutoff, cuts, chunksize=max(1, len(cuts) // (workers * 4))))
    else:
        _init_worker(pred, generate, cfg.max_rows)
        partials = [_run_cutoff(c) for c in cuts]

    # ── per cut-off bookkeeping: which partial rows alert which final block ─────────────────
    first_alert: dict[int, tuple[pd.Timestamp, pd.Series]] = {}
    struct_first: dict[int, pd.Timestamp] = {}
    false_rows = []
    cut_rows = []
    for cut, part in zip(cuts, partials):
        part = part[~_is_structural(part)] if len(part) else part
        n_alert = n_false = 0
        for r in part.itertuples(index=False):
            hit = [i for i, b in enumerate(blocks_df.itertuples(index=False))
                   if b.day_part == r.day_part and _overlaps(r.start_time, r.end_time, b.start_time, b.end_time)]
            if hit:
                n_alert += 1
                for i in hit:
                    first_alert.setdefault(i, (cut.normalize(), pd.Series(r._asdict())))
            elif [i for i, b in enumerate(structural.itertuples(index=False))
                  if b.day_part == r.day_part and _overlaps(r.start_time, r.end_time, b.start_time, b.end_time)]:
                for i, b in enumerate(structural.itertuples(index=False)):
                    if b.day_part == r.day_part and _overlaps(r.start_time, r.end_time, b.start_time, b.end_time):
                        struct_first.setdefault(i, cut.normalize())
            else:
                n_false += 1
                false_rows.append(dict(cutoff=cut.normalize(), start_time=pd.Timestamp(r.start_time),
                                       end_time=pd.Timestamp(r.end_time), day_part=r.day_part,
                                       kwh=float(r.excess_kwh), confidence=getattr(r, "confidence", None)))
        cut_rows.append(dict(cutoff=cut.normalize(), n_rows=len(part), n_alert_rows=n_alert, n_false_rows=n_false))
    cutoffs = pd.DataFrame(cut_rows, columns=["cutoff", "n_rows", "n_alert_rows", "n_false_rows"])

    # ── per block metrics ───────────────────────────────────────────────────────────────────
    day = ts.dt.normalize()
    resid = (pd.to_numeric(pred[C.ENERGY], errors="coerce") - pd.to_numeric(pred[C.BASELINE], errors="coerce"))
    valid = resid.notna() & ~pred.get(C.IS_IMPUTED, pd.Series(False, index=pred.index)).fillna(False).astype(bool)
    above = pd.to_numeric(pred[C.ENERGY], errors="coerce") > pd.to_numeric(pred[C.UPPER], errors="coerce")
    out = []
    for i, b in enumerate(blocks_df.itertuples(index=False)):
        m = _block_hours(pred, b) & valid
        per_day = pd.DataFrame({"d": day[m], "res": resid[m], "above": above[m]}).groupby("d").agg(
            res=("res", "sum"), share=("above", "mean"))
        elevated = per_day.index[per_day["share"] >= cfg.elevated_share]
        total_res = float(resid[m].sum())
        rec = dict(start_time=pd.Timestamp(b.start_time), end_time=pd.Timestamp(b.end_time), day_part=b.day_part,
                   kwh=float(b.excess_kwh), confidence=getattr(b, "confidence", None),
                   block_days=int(per_day.shape[0]), elevated_days=int(len(elevated)))
        if i in first_alert:
            alert_day = first_alert[i][0]
            after = float(resid[m & (day > alert_day + pd.Timedelta(days=cfg.response_days))].sum())
            lag_el = int((elevated <= alert_day).sum())
            share = after / total_res if total_res > 0 else np.nan
            rec.update(alerted=True, alert_date=alert_day, alert_row_kwh=float(first_alert[i][1]["excess_kwh"]),
                       alert_row_days=first_alert[i][1].get("n_days", np.nan),
                       lag_calendar_days=int((alert_day - pd.Timestamp(b.start_time).normalize()).days),
                       lag_elevated_days=lag_el, avoidable_share=share,
                       avoidable_kwh=float(b.excess_kwh) * share if np.isfinite(share) else np.nan)
        else:
            rec.update(alerted=False, alert_date=pd.NaT, alert_row_kwh=np.nan, alert_row_days=np.nan, lag_calendar_days=np.nan,
                       lag_elevated_days=np.nan, avoidable_share=0.0, avoidable_kwh=0.0)
        out.append(rec)
    blocks = pd.DataFrame(out)

    # ── false-alert episodes (cluster overlapping rows of the same day-part) ────────────────
    fa = pd.DataFrame(false_rows)
    episodes = []
    if len(fa):
        for dp, g in fa.sort_values("start_time").groupby("day_part"):
            cur = None
            for r in g.itertuples(index=False):
                if cur is not None and r.start_time <= cur["end_time"]:
                    cur["end_time"] = max(cur["end_time"], r.end_time)
                    cur["last_alert"] = r.cutoff
                    cur["n_cutoffs"] += 1
                    cur["max_kwh"] = max(cur["max_kwh"], r.kwh)
                else:
                    if cur:
                        episodes.append(cur)
                    cur = dict(day_part=dp, start_time=r.start_time, end_time=r.end_time, first_alert=r.cutoff,
                               last_alert=r.cutoff, n_cutoffs=1, max_kwh=r.kwh)
            episodes.append(cur)
    false_alerts = pd.DataFrame(episodes, columns=["day_part", "start_time", "end_time", "first_alert",
                                                   "last_alert", "n_cutoffs", "max_kwh"]).sort_values("first_alert")

    if len(structural):
        structural = structural.assign(first_alert=[struct_first.get(i, pd.NaT) for i in range(len(structural))])
    summary = _summarise(blocks, false_alerts, cutoffs, cfg)
    return ReplayResult(blocks=blocks, false_alerts=false_alerts.reset_index(drop=True), cutoffs=cutoffs,
                        summary=summary, structural=structural)


def _summarise(blocks: pd.DataFrame, false_alerts: pd.DataFrame, cutoffs: pd.DataFrame, cfg: ReplayConfig) -> dict:
    n = len(blocks)
    al = blocks[blocks["alerted"]] if n else blocks
    tot = float(blocks["kwh"].sum()) if n else 0.0
    avoid = float(blocks["avoidable_kwh"].fillna(0).sum()) if n else 0.0
    lag = al["lag_elevated_days"].dropna() if len(al) else pd.Series(dtype=float)
    k = ASSUMED_ALERT_ELEVATED_DAY
    ass_kwh = float((blocks["kwh"] * (1 - k / blocks["block_days"].clip(lower=1)).clip(lower=0)).sum()) if n else 0.0
    return {
        "n_blocks": n, "n_alerted": int(len(al)),
        "n_cutoffs": int(len(cutoffs)), "step_days": cfg.step_days,
        "block_kwh": round(tot, 1),
        "avoidable_kwh": round(avoid, 1),
        "avoidable_share": round(avoid / tot, 4) if tot > 0 else np.nan,
        "lag_elevated_days_median": float(lag.median()) if len(lag) else np.nan,
        "lag_elevated_days_min": float(lag.min()) if len(lag) else np.nan,
        "lag_elevated_days_max": float(lag.max()) if len(lag) else np.nan,
        "assumed_alert_elevated_day": ASSUMED_ALERT_ELEVATED_DAY,
        "assumed_avoidable_share": round(ass_kwh / tot, 4) if tot > 0 else np.nan,
        "assumed_avoidable_kwh": round(ass_kwh, 1),
        "assumption_gap_kwh": round(avoid - ass_kwh, 1),
        "n_false_episodes": int(len(false_alerts)),
        "false_alert_cutoff_days": int((cutoffs["n_false_rows"] > 0).sum()) if len(cutoffs) else 0,
        "false_alert_cutoff_share": round(float((cutoffs["n_false_rows"] > 0).mean()), 4) if len(cutoffs) else 0.0,
        "false_episode_kwh": round(float(false_alerts["max_kwh"].sum()), 1) if len(false_alerts) else 0.0,
    }


def main(argv=None) -> int:
    """`python -m src.pipeline.replay --input <file> [--step 1] [--response-days 0] [--elevated-share 0.5]`"""
    import argparse
    import json

    from src.pipeline.orchestrator import run
    from src.pipeline.reporting import ensure_utf8_console

    ensure_utf8_console()

    ap = argparse.ArgumentParser(description="Expanding-window early-warning replay (see module docstring).")
    ap.add_argument("--input", "-i", required=True)
    ap.add_argument("--step", type=int, default=1, help="cut-off every N days")
    ap.add_argument("--response-days", type=int, default=0)
    ap.add_argument("--elevated-share", type=float, default=0.5)
    ap.add_argument("--workers", type=int, default=None)
    a = ap.parse_args(argv)
    res = run(a.input)
    rep = replay_early_warning(res.hourly, ReplayConfig(step_days=a.step, response_days=a.response_days,
                                                        elevated_share=a.elevated_share, workers=a.workers))
    pd.set_option("display.width", 250, "display.max_columns", 30)
    print(rep.blocks.sort_values("start_time").to_string(index=False))
    print("\nfalse-alert episodes:\n", rep.false_alerts.to_string(index=False))
    print("\nstructural (final):\n", rep.structural[[c for c in ("start_time", "end_time", "excess_kwh", "first_alert")
                                                     if c in rep.structural]].to_string(index=False))
    print("\n" + json.dumps(rep.summary, default=str, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
