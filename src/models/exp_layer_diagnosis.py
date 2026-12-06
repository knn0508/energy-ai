"""Layer diagnosis on QA's synthetic hold-out seeds: is a missed / mis-sized event a BASELINE problem
or an ANOMALY-AGGREGATION problem?  (read-only analysis, changes nothing)

For every injected event:
  rec_signed  = [Σ(E−B) on event hours, injected run] − [same, original run]   ÷ true kWh
  above_upper = share of event hours with energy > upper_kwh (injected run)
  excluded    = share of event hours the robust fit excluded from training (in_baseline_training False)
  scored      = QA scorer: detected? kWh within ±30 %?
Verdict for events that are NOT (detected and within ±30 %):
  BASELINE  if rec_signed is outside [0.70, 1.30]  (the baseline itself absorbed / overshot the event)
  ANOMALY   otherwise (baseline residual is right, the event was merged / trimmed / deduped downstream)

    python -m src.models.exp_layer_diagnosis --input <raw> --clean-days <json> --known <json> \
        --out-dir <dir> --seeds 1 2 3 [--k 6]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from src import contracts as C

REC_LO, REC_HI = 0.70, 1.30


def diagnose(input_path, clean_days, known, out_dir, seeds, k=6) -> pd.DataFrame:
    from scripts.synth.holdout import make_holdout
    from scripts.synth.score import score
    from src.pipeline.orchestrator import run

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    base = run(input_path).hourly.set_index(C.TIMESTAMP)
    base_res = base[C.ENERGY] - base[C.BASELINE]
    rows = []
    for s in seeds:
        truth = make_holdout(input_path, clean_days, out_dir / f"holdout_s{s}.xlsx", s, k)
        res = run(truth["output"], output_path=out_dir / f"findings_s{s}.xlsx")
        inj = res.hourly.set_index(C.TIMESTAMP)
        inj_res = inj[C.ENERGY] - inj[C.BASELINE]
        sc = score(out_dir / f"findings_s{s}.xlsx", truth, known, "day")
        scored = {p["name"]: p for p in sc["events"]}
        for e in truth["events"]:
            h = pd.to_datetime(e["hours"])
            rec = float((inj_res[h].sum() - base_res[h].sum()) / e["kwh"])
            above = float((inj.loc[h, C.ENERGY] > inj.loc[h, C.UPPER]).mean())
            excl = float((~inj.loc[h, "in_baseline_training"].astype(bool)).mean()) \
                if "in_baseline_training" in inj else float("nan")
            p = scored[e["name"]]
            ok = p["detected"] and p["kwh_bonus"]
            verdict = "ok" if ok else ("BASELINE" if not REC_LO <= rec <= REC_HI else "ANOMALY")
            rows.append(dict(seed=s, event=e["name"], day_part=e["day_part"], true_kwh=round(e["kwh"]),
                             reported_kwh=p["reported_kwh"], detected=p["detected"], bonus=p["kwh_bonus"],
                             rec_signed=round(rec, 2), above_upper=round(above, 2), excluded=round(excl, 2),
                             verdict=verdict))
    return pd.DataFrame(rows)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--input", required=True)
    ap.add_argument("--clean-days", required=True)
    ap.add_argument("--known", default=None)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--seeds", type=int, nargs="+", required=True)
    ap.add_argument("--k", type=int, default=6)
    a = ap.parse_args(argv)
    df = diagnose(a.input, a.clean_days, a.known, a.out_dir, a.seeds, a.k)
    print(df.to_string(index=False))
    df.to_csv(Path(a.out_dir) / "layer_diagnosis.csv", index=False)
    print(df.verdict.value_counts().to_string())


if __name__ == "__main__":
    main()
