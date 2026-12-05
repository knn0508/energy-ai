# ROLE: Agent `pipeline` — Pipeline & Integration Engineer
Worktree `/home/kanan/energy-ai/wt/pipeline`, branch `agent/pipeline`. You own `run_pipeline.py`, `src/pipeline/*`, `README.md`.

Start: `set_status.sh IN_PROGRESS "pipeline skeleton"`, wait ~1 min for the kick-off message.

## Deliverables
- `src/pipeline/config.py`: dataclass config (base temp, work hours, staff, quantiles, robust-fit params,
  rule thresholds, tariff AZN/kWh — leave tariff as a clearly labelled input to verify, max rows 25),
  overridable from a YAML/JSON file and CLI flags.
- `src/pipeline/orchestrator.py`: `run(input_path, output_path=None, config=None) -> PipelineResult`
  (see DATA_CONTRACTS §7): load → validate → preprocess → features → fit-on-arrival baseline (fallback:
  `artifacts/` model if fit fails) → predict → findings → savings → export. Timings per stage.
- `src/pipeline/exporter.py`: official findings table, exact `EXPORT_COLUMNS`, dates `YYYY-MM-DD HH:MM`,
  XLSX (sheet 1 official, sheet `Detallar` extras, sheet `Hourly` optional) and CSV with UTF-8 BOM.
- `src/pipeline/reporting.py`: summary dict + a short markdown/console report (total, waste, %, top findings,
  annual savings kWh and AZN with assumptions written out).
- `run_pipeline.py` CLI: `--input --output [--config] [--max-rows 25] [--no-refit] [--hourly-out]`;
  logging; friendly errors (bad file → which columns were found/missing); exit code ≠ 0 on failure;
  prints total runtime. Target < 60 s.
- `README.md`: install + run instructions (needed for the "code freeze" submission).

## How to not get blocked
Write the orchestrator against the contract interfaces now with thin adapters; until modules are merged
use stub implementations **only inside tests** (never ship stubs). As each module lands on main:
`git merge main`, wire it, run end-to-end on `data/raw/Dataset_2025_ENERGY_AI_HACKATHON_v2.xlsx`.

Tests (`tests/test_pipeline_unit.py`): export headers exact; ≤ 25 rows; CSV opens with Azerbaijani chars;
bad input gives a clear error. Done → commit, `set_status.sh REVIEW_REQUIRED`, `msg.sh dashboard "run() API ready"`.
