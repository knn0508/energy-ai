# ARCHITECTURE

## Data flow
```
input file (.xlsx/.csv, unknown header row & column names)
  │  src/data/loader.py        load_dataset()      → canonical hourly DataFrame   [data]
  │  src/data/validator.py     validate()          → ValidationReport              [data]
  │  src/data/preprocessing.py preprocess()        → clean, continuous hourly df   [data]
  ▼
  src/features/feature_pipeline.py build_features() → df + FEATURE_COLS            [features]
  ▼
  src/models/train.py  fit_baseline()  (robust, fit-on-arrival)                    [ml]
  src/models/predict.py predict()      → baseline_kwh (q50), upper_kwh (q85)       [ml]
  ▼
  src/anomaly/*  detect → aggregate into events → categorise → rank → ≤25 findings  [anomaly]
  ▼
  src/pipeline/orchestrator.py run()  → PipelineResult (hourly df, findings, summary) [pipeline]
  run_pipeline.py (CLI)  ·  src/pipeline/exporter.py (CSV/XLSX in official format)
  ▼
  app.py + src/dashboard/*  (Streamlit; uses ONLY pipeline.run())                   [dashboard]
  tests/* + reports/validation_*.md                                                  [qa]
```

## Ownership (one owner per file — nobody else edits it)
| Agent | Branch | Owns |
|---|---|---|
| orchestrator | main | `CLAUDE.md`, `ARCHITECTURE.md`, `DATA_CONTRACTS.md`, `AGENT_COORDINATION.md`, `PROJECT_STATUS.md`, `src/contracts.py`, `requirements.txt`, `agents/*` |
| data | agent/data | `src/data/*`, `reports/eda_report.md`, `reports/data_quality_report.md`, `notebooks/eda_*` |
| features | agent/features | `src/features/*` |
| ml | agent/ml | `src/models/*`, `artifacts/*`, `reports/model_performance.md` |
| anomaly | agent/anomaly | `src/anomaly/*`, `reports/waste_findings_analysis.md` |
| pipeline | agent/pipeline | `run_pipeline.py`, `src/pipeline/*`, `README.md` |
| dashboard | agent/dashboard | `app.py`, `src/dashboard/*`, `.streamlit/*` |
| qa | agent/qa | `tests/*` (except a module owner may add `tests/test_<own_module>_unit.py`), `reports/validation_report.md`, `reports/known_limitations.md`, `scripts/synth/*` |

New dependency? Ask the orchestrator to add it to `requirements.txt`.

## Key modelling decisions & risks
1. **Counterfactual baseline (ASHRAE Guideline 14 / IPMVP style).**
   `waste_t = max(0, actual_t − baseline_t)`, summed over an event. Baseline depends on temperature
   (CDH/HDH, base 18 °C), occupancy, hour, day type.
2. **Contamination risk — the #1 technical trap.** The baseline is trained on the same year that
   contains the waste. A recurring waste (e.g. every night) will be *learned as normal* and disappear.
   Mitigations the ml + anomaly agents must implement and QA must test:
   - robust iterative fit: fit q50 → drop hours with residual > k·MAD → refit (2–3 rounds);
   - physics/peer references: for unoccupied hours compare against the building's own low-quantile
     base-load at similar temperature and hour; for workdays compare to similar-temperature workdays;
   - occupancy-normalised checks (kWh/person on workdays, kWh when occupancy ≈ duty staff).
3. **Fit-on-arrival.** The hidden dataset is unlabeled; the baseline is (re)fitted unsupervised on the
   uploaded file in seconds. A model pre-trained on 2025 is saved as fallback/prior. No tuning against
   answers we don't have.
4. **Validation by synthetic injection.** QA injects known waste (night plateau, weekend HVAC, morning
   spike, heating-while-hot, holiday-run-as-workday…) of known kWh into clean-ish data and checks:
   period overlap, ≤2× length, correct day-part, kWh within ±30 %. This is our proxy for the jury's scoring.
5. **Categories are hypotheses, not a whitelist.** The plan names Night/Non-working waste, Weekend HVAC,
   Morning peak. The data may contain others (a specific week/month with abnormal base-load,
   temperature-insensitive load, holidays run as workdays, simultaneous heating & cooling…). EDA decides.
6. **Equipment annual file** (6 groups, sums to hourly total) is used for plausibility and root-cause
   wording (e.g. cooling 32.6 % share), not as a model input.
