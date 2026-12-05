# ROLE: Agent `ml` — ML Engineer (counterfactual baseline)
Worktree `/home/kanan/energy-ai/wt/ml`, branch `agent/ml`. You own `src/models/*`, `artifacts/*`, `reports/model_performance.md`.

Start: `set_status.sh IN_PROGRESS "quantile baseline"`, wait ~1 min for the kick-off message.

## Goal
Estimate what the building **should** have consumed each hour (ASHRAE Guideline 14 style counterfactual)
so that `waste = max(0, actual − baseline)` is accurate to ±30 % at event level.

## Deliverables
- `quantile_model.py`: `BaselineModel` (LightGBM `objective="quantile"`, α=0.50 and α=0.85) with
  `fit(X, y, sample_weight=None)`, `predict(X) -> DataFrame[baseline_kwh, upper_kwh]` (enforce upper ≥ baseline),
  `save(dir)`, `load(dir)`.
- `train.py`: `fit_baseline(feat_df, feature_cols, config) -> BaselineModel` implementing a **robust
  iterative fit** to fight contamination: fit → residuals → down-weight/drop hours with residual > k·MAD
  (per day-part/day-type groups) → refit, 2–3 rounds; expose k and rounds in `model_config.py`.
  Consider monotone constraints (energy ↑ with CDH, HDH, occupancy) if they help.
- `predict.py`: `predict(model, feat_df) -> pred_df` adding `baseline_kwh, upper_kwh, excess_kwh, anomaly_flag`.
- `evaluation.py`: time-based CV (e.g. leave-one-month-out), MAE, RMSE, **CV(RMSE)** and **NMBE**
  (ASHRAE 14 hourly targets: CV(RMSE) ≤ 30 %, |NMBE| ≤ 10 %), pinball loss per quantile, empirical
  coverage of q85 on "clean" hours.
- Fit-on-arrival must take < 20 s on a laptop for one year. Save a 2025 model to `artifacts/`
  (`baseline_model.txt`, `upper_model.txt`, `model_metadata.json` with features, params, metrics, data hash).

## Hard truth to handle
Recurring waste (every night, every weekend) can be learned as "normal". Coordinate with `anomaly`
and `data` (EDA candidate list arrives via handoff): compare the robust model against simple physical
references (night base-load quantile at similar temperature; similar-temperature workday profiles) and
report where they disagree. Provide `reference_baseline(feat_df)` for the anomaly agent if useful.

## Tests (`tests/test_model_unit.py`)
Deterministic seed; upper ≥ baseline; save/load round-trip identical predictions; works on 3-month data;
robust fit recovers an injected +40 kWh night plateau better than plain fit (numbers in the report).

`reports/model_performance.md`: only numbers produced by code in this repo, with the command to reproduce.
Done → commit, `set_status.sh REVIEW_REQUIRED "...metrics..."`, `msg.sh anomaly "predict() ready, columns: ..."`.
