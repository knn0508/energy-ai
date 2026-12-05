# Model performance — robust counterfactual baseline (owner: ml)

All numbers below come from `artifacts/evaluation.json`, produced by:

```
python -m src.models.evaluation --input data/raw/Dataset_2025_ENERGY_AI_HACKATHON_v2.xlsx \
    --out artifacts/evaluation.json --save-model artifacts
```
(data: `src.data.load_dataset` + `preprocess`, features: `src.features.build_features`; default
`ModelConfig`; runtime ≈ 4 min, of which the full fit is 8.4 s). Unit tests: `python -m pytest -q tests/test_model_unit.py`.

## Method
- LightGBM quantile regression, q = 0.50 → `baseline_kwh`, q = 0.85 → `upper_kwh` (forced ≥ baseline).
- Features: 23 of the 24 `FEATURE_COLS`; `month` (and any date/week/year index) is **excluded** so
  the model cannot learn "March is high" — it must explain load by hour, day type, temperature, occupancy.
- **Robust fit (contamination defence)**, up to 4 rounds, stop when the kept set no longer changes:
  1. predict every hour **out-of-fold** — 6 folds of 7-day blocks assigned round-robin (every fold
     covers every season, a block never predicts itself);
  2. hour level: drop hours with residual > 3·MAD (or < −5·MAD) of their (day-part × day-type) group;
  3. **day level**: for each day × (day-part, day-type) segment, ratio = Σactual / Σpredicted. Drop the
     whole segment if ratio > c + 3·MAD and > c + 6 %, where c = 30th percentile of the group's ratios
     and MAD is measured on the lower side only. Reason: in 2025 ≈ 40 % of workdays are in +20 % waste
     blocks, so the ratio distribution is bimodal and a median/symmetric MAD is itself contaminated
     (first attempt with median/MAD: MAD = 0.19–0.25, zero days dropped);
  4. final q50/q85 fit on kept hours. Imputed / NaN hours are never used for training.
- LightGBM 4.7 rejects `monotone_constraints` with `objective="quantile"`, so no monotone constraints.

## 2025 fit
| | value |
|---|---|
| Fit time, full year (8 760 h) | 8.43 s |
| Hours kept for training | 7 260 / 8 760 (1 500 excluded as suspected waste) |
| Workday 08–18 segments excluded (final round) | 91 of 240 workdays |
| In-sample (all hours) | CV(RMSE) 23.7 %, NMBE 6.6 % |

Robust rounds (dropped hours): 768 → 1 376 → 1 620 → 1 500.
Mean workday 08–18 load 367.6 kWh/h vs baseline 335.6 kWh/h (2 400 h) → ≈ 77 MWh above baseline in
work hours, the same order as the EDA estimate (≈ 73 MWh, `coord/handoff/data/eda_report.md`).
Cross-check: comparing excluded workdays with the EDA candidate windows (business days in
`eda_numbers.json → workhour_candidates`), 90 of the 91 excluded days are inside EDA windows; 9 EDA days
were not excluded (mostly window edges). EDA and the model were derived independently.

## Leave-one-month-out CV (12 folds; robust fit re-run on each training set)
"Clean hours" = hours the full-data robust fit kept (7 260 h); "all hours" includes the waste,
so its positive NMBE is the waste itself, not model bias.

| variant | hours | CV(RMSE) | NMBE | MAE kWh | pinball q50 | pinball q85 | q85 coverage |
|---|---|---|---|---|---|---|---|
| **robust** | clean | **13.8 %** | **−1.1 %** | 7.6 | | | **81.6 %** |
| robust | all | 25.6 % | 5.8 % | 15.5 | 7.75 | 7.29 | 71.5 % |
| plain (no trimming) | clean | 21.9 % | −5.6 % | 10.8 | | | 84.7 % |
| plain | all | 26.3 % | 2.1 % | 17.2 | 8.58 | 6.38 | 75.5 % |

ASHRAE Guideline 14 hourly targets (CV(RMSE) ≤ 30 %, |NMBE| ≤ 10 %): **met** by the robust model on
clean hours and on all hours. q50 coverage on clean hours: 51.4 % (target 50 %). q85 coverage on clean
hours is 81.6 % (target 85 %) — the band is slightly narrow, so `anomaly_flag` is a little sensitive;
the anomaly stage should not rely on single flagged hours.
Per-month CV(RMSE) is highest in Apr / Jul / Sep / Nov (30.9 / 34.4 / 32.2 / 30.0 %, NMBE +12.8 / +14.0 /
+14.8 / +13.2 %) — exactly the months with EDA waste blocks.

## Contamination test — synthetic injection into the real 2025 file
Recovered = (excess on injected hours after injection − before) / injected kWh. Absorbed = mean rise
of the baseline on injected hours. Start dates are fractions of the data period (no hard-coded dates).

| injected waste | injected kWh | plain: recovered / absorbed kWh/h | **robust: recovered / absorbed kWh/h** |
|---|---|---|---|
| +40 kWh nights 23–04, 14 d | 3 360 | 80.2 % / 7.9 | **102.4 % / −1.0** |
| +40 kWh nights, 28 d (Mar) | 6 720 | 66.7 % / 13.3 | **101.2 % / −0.5** |
| +40 kWh nights, 28 d (Jul) | 6 720 | 62.2 % / 15.1 | **101.5 % / −0.6** |
| +40 kWh nights, 56 d | 13 440 | 44.3 % / 22.3 | **97.4 % / 1.0** |
| +40 kWh nights, 84 d | 20 160 | 50.5 % / 19.8 | **99.5 % / 0.2** |
| +40 kWh all day on non-workdays, 56 d | 19 200 | 35.3 % / 25.9 | **100.3 % / −0.1** |
| +25 % workday 08–18, 28 d (Feb) | 15 383 | 57.1 % / 33.0 | **103.7 % / −2.8** |
| +25 % workday 08–18, 28 d (Jun) | 24 739 | 78.9 % / 29.0 | **98.4 % / 2.2** |
| +25 % workday 08–18, 21 d (Oct) | 10 479 | 40.9 % / 41.3 | **71.6 % / 19.8** |
| +25 % workday 08–18, 42 d (Aug) | 33 177 | 51.9 % / 53.2 | **106.0 % / −6.7** |
| +40 kWh **every** night, whole year | 87 600 | 0.2 % / 39.9 | **−0.1 % / 40.1** |

All block scenarios meet the ≥ 70 % target (weakest: Oct workday block, 71.6 %).

## Known limitations
- **Waste present in (nearly) the whole period is invisible to any baseline fitted on that period**
  (last row). It becomes "normal". Mitigation: `reference_baseline()` (q20 of comparable hours, same
  hour / day type / 4 °C temperature bin) and `src.features.similar_day_reference`. On 2025 the ML baseline
  is 3–11 % above the q20 reference in every segment (largest: non-workday nights, +10.8 %), consistent
  with noise, i.e. no sign of all-year contamination; the anomaly stage should compare its own checks
  (e.g. non-workday 45.2 vs workday night 38.7 kWh/h from EDA) against these references.
- Day-level exclusion is capped at 50 % of a group's days; if more than half of all workdays are wasteful
  the baseline will be biased up.
- q85 band is slightly narrow on clean hours (81.6 %).
- Leave-one-month-out CV re-fits on 11 months; the hidden dataset may be shorter. `tests/test_model_unit.py`
  covers a 3-month period without occupancy.
