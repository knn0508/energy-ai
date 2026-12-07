"""Inject → run the full pipeline → score like the jury. One command for the validation report.

    python -m scripts.synth.evaluate --input data/raw/Dataset_2025_ENERGY_AI_HACKATHON_v2.xlsx \
        --clean-days reports/clean_days_2025.json --known reports/eda_numbers.json \
        --out-dir artifacts/synth [--mode combined|each] [--resolution day|hour]
"""
from __future__ import annotations

from scripts.synth import utf8_stdout

import argparse
import json
from pathlib import Path

from scripts.synth import inject as I
from scripts.synth.score import format_report, score


def evaluate(input_path, clean_days, out_dir, known=None, mode="combined", resolution="day", seed=0) -> list[dict]:
    from src.pipeline.orchestrator import run
    out_dir = Path(out_dir)
    jobs = [("combined", list(I.SCENARIOS))] if mode == "combined" else [(n, [n]) for n in I.SCENARIOS]
    results = []
    for tag, names in jobs:
        data = out_dir / f"synth_{tag}.xlsx"
        truth = I.inject(input_path, clean_days, data, names, seed)
        res = run(data, output_path=out_dir / f"findings_{tag}.xlsx")
        s = score(out_dir / f"findings_{tag}.xlsx", truth, known, resolution)
        s.update(tag=tag, runtime_s=res.timings.get("total"), n_findings=len(res.findings),
                 pipeline_warnings=res.warnings)
        results.append(s)
        print(f"── {tag}  (runtime {s['runtime_s']} s, {s['n_findings']} findings)")
        print(format_report(s))
    (out_dir / f"score_{mode}_{resolution}.json").write_text(json.dumps(results, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return results


def main(argv=None):
    utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--input", required=True)
    ap.add_argument("--clean-days", required=True)
    ap.add_argument("--known", default=None)
    ap.add_argument("--out-dir", default="artifacts/synth")
    ap.add_argument("--mode", choices=["combined", "each"], default="combined")
    ap.add_argument("--resolution", choices=["day", "hour"], default="day")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args(argv)
    evaluate(a.input, a.clean_days, a.out_dir, a.known, a.mode, a.resolution, a.seed)


if __name__ == "__main__":
    main()
