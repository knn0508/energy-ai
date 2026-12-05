"""Experiment: does a slow thermal-lag feature (past-only rolling mean temperature, 72 h / 168 h)
change block kWh, LOMO-CV and injection recovery?  Result and decision: reports/model_performance.md.

    python -m src.models.exp_thermal_lag <input.xlsx|csv> <eda_numbers.json> <out.json>
"""
import sys, json, time, pandas as pd, numpy as np

from src import contracts as C
from src.data.loader import load_dataset
from src.data.preprocessing import preprocess
from src.features import build_features
from src.models import fit_and_predict
from src.models.evaluation import cross_validate, injection_experiment, default_scenarios
from src.models.model_config import ModelConfig


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 3:
        raise SystemExit("usage: python -m src.models.exp_thermal_lag <input.xlsx|csv> <eda_numbers.json> <out.json>")
    input_path, eda_path, out_path = argv
    f, fc = build_features(preprocess(load_dataset(input_path)))
    f = f.sort_values(C.TIMESTAMP)
    t = f[C.TEMP].shift(1)  # past-only
    for h in (72, 168):
        f[f"temp_roll{h}"] = t.rolling(h, min_periods=h // 2).mean()
    eda = json.load(open(eda_path))["workhour_candidates"]
    variants = {"base": fc, "+roll72": fc + ["temp_roll72"], "+roll168": fc + ["temp_roll168"]}
    out = {}
    for name, cols in variants.items():
        t0 = time.perf_counter()
        p, m = fit_and_predict(f, cols)
        ts = pd.to_datetime(p[C.TIMESTAMP]); wh = p[C.IS_WORKDAY].astype(bool) & ts.dt.hour.between(8, 17)
        blocks = []
        for c in eda:
            w = wh & (ts >= c["start"]) & (ts < pd.Timestamp(c["end"]) + pd.Timedelta(days=1))
            signed = float((p[C.ENERGY] - p[C.BASELINE])[w].sum())
            blocks.append((c["start"], c["end"], round(signed), c["excess_kwh"], round(signed / c["excess_kwh"], 2)))
        cv = cross_validate(f, cols, ModelConfig(), clean_mask=pd.Series(p["in_baseline_training"].to_numpy(), index=p.index))
        inj = injection_experiment(f, cols, [s for s in default_scenarios(f) if s.get("pct") or s.get("n_days", 0) in (28, 56)])
        out[name] = dict(fit_s=round(time.perf_counter() - t0, 1), n_train=m.metadata["n_train"], blocks=blocks,
                         cv_all=cv["all_hours"], cv_clean=cv["clean_hours"], cov85=cv["coverage_q85_clean"],
                         per_month={k: v["nmbe_pct"] for k, v in cv["per_block"].items()},
                         inj=[(r["scenario"]["start"], r["scenario"].get("pct", "40kWh"), r["robust"]["recovered_pct"]) for r in inj])
        print(name, json.dumps(out[name], default=str), flush=True)
    json.dump(out, open(out_path, "w"), default=str, indent=1)


if __name__ == "__main__":
    main()
