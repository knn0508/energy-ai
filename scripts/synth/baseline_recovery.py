"""How much of each injected event's kWh does the baseline's excess column recover?

recovered = Σ excess_kwh(injected run) − Σ excess_kwh(clean run) over the event's injected hours.
Independent of the anomaly stage; isolates the baseline's tendency to absorb waste.

    python -m scripts.synth.baseline_recovery --input <raw.xlsx> --clean-days reports/clean_days_2025.json --out-dir <dir>
"""
from __future__ import annotations

from scripts.synth import utf8_stdout

import argparse
from pathlib import Path

import pandas as pd

from src import contracts as C
from scripts.synth import inject as I


def recovery(input_path, clean_days, out_dir, seed=0) -> pd.DataFrame:
    from src.pipeline.orchestrator import run
    out_dir = Path(out_dir)
    data = out_dir / "synth_combined.xlsx"
    truth = I.inject(input_path, clean_days, data, list(I.SCENARIOS), seed)
    base = run(input_path).hourly.set_index(C.TIMESTAMP)
    inj = run(data).hourly.set_index(C.TIMESTAMP)
    rows = []
    for e in truth["events"]:
        hrs = pd.to_datetime(e["hours"])
        rec = float(inj.loc[hrs, C.EXCESS].sum() - base.loc[hrs, C.EXCESS].sum())
        above_upper = float((inj.loc[hrs, C.ENERGY] > inj.loc[hrs, C.UPPER]).mean())
        rows.append({"event": e["name"], "day_part": e["day_part"], "true_kwh": e["kwh"],
                     "recovered_kwh": round(rec, 0), "recovery": round(rec / e["kwh"], 2),
                     "share_hours_above_upper": round(above_upper, 2)})
    return pd.DataFrame(rows)


def main(argv=None):
    utf8_stdout()
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--clean-days", required=True)
    ap.add_argument("--out-dir", default="artifacts/synth")
    a = ap.parse_args(argv)
    print(recovery(a.input, a.clean_days, a.out_dir).to_string(index=False))


if __name__ == "__main__":
    main()
