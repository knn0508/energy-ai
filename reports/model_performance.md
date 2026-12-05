# Model performance — robust counterfactual baseline (owner: ml)

All numbers below come from `artifacts/evaluation.json`, produced by:

```
python -m src.models.evaluation --input data/raw/Dataset_2025_ENERGY_AI_HACKATHON_v2.xlsx \
    --out artifacts/evaluation.json --save-model artifacts
```
(data: `src.data.load_dataset` + `preprocess`, features: `src.features.build_features`; default
`ModelConfig`; runtime ≈ 3 min, of which the full fit is 4.9 s). Unit tests:
`python -m pytest -q tests/test_model_unit.py` (≈ 12 s; `ML_SLOW=1` also runs the one-year speed test).

Revision 2 (6 Dec): cheaper out-of-fold screening models (150 trees, lr 0.1), upper quantile 0.88,
short-period guard. Revision 1 of this report wrongly said "7-day blocks"; the measured config used
14-day blocks, as does this revision.

## Method
- LightGBM quantile regression: q = 0.50 → `baseline_kwh`; upper band `upper_kwh` (forced ≥ baseline)
  is fitted at **q = 0.88**, not the nominal 0.85: at q = 0.85 the out-of-sample coverage on clean hours
  was only 81.6 % (revision 1); at 0.88 it is 84.6 %, i.e. the band now behaves like a true 85 % band.
- Features: 23 of the 24 `FEATURE_COLS`; `month` (and any date/week/year index) is **excluded** so
  the model cannot learn "March is high" — it must explain load by hour, day type, temperature, occupancy.
- **Robust fit (contamination defence)**, up to 4 rounds, stop when the kept set no longer changes:
  1. predict every hour **out-of-fold** — 6 folds of 14-day blocks assigned round-robin (every fold
     covers every season, a block never predicts itself). Contiguous 2-month folds were tried first and
     failed: seasonal extrapolation made day ratios too noisy (MAD ≈ 0.25);
  2. hour level: drop hours with residual > 3·MAD (or < −5·MAD) of their (day-part × day-type) group;
  3. **day level**: for each day × (day-part, day-type) segment, ratio = Σactual / Σpredicted. Drop the
     whole segment if ratio > c + 3·MAD and > c + 6 %, where c = 30th percentile of the group's ratios
     and MAD is measured on the lower side only. Reason: in 2025 ≈ 40 % of workdays are in +20 % waste
     blocks, so the ratio distribution is bimodal and a median/symmetric MAD is itself contaminated
     (first attempt with median/MAD: MAD = 0.19–0.25, zero days dropped);
  4. final q50/q88 fit on kept hours. Imputed / NaN hours are never used for training.
- Short files: periods < 14 days skip the robust screening (plain fit, `metadata.robust_skipped`);
  folds with < 48 training hours are left unscreened. Tested at 3, 7, 30 and 42 days.
- LightGBM 4.7 rejects `monotone_constraints` with `objective="quantile"`, so no monotone constraints.

## 2025 fit
| | value |
|---|---|
| Fit time, full year (8 760 h) | 4.86 s |
| Hours kept for training | 7 122 / 8 760 (1 638 excluded as suspected waste) |
| Workday 08–18 segments excluded (final round) | 102 of 240 workdays |
| In-sample (all hours) | CV(RMSE) 24.2 %, NMBE 7.1 % |

Robust rounds (dropped hours): 818 → 1 354 → 1 582 → 1 638.
Mean workday 08–18 load 367.6 kWh/h vs baseline 333.4 kWh/h (2 400 h) → ≈ 82 MWh above baseline in
work hours, the same order as the EDA estimate (≈ 73 MWh, `coord/handoff/data/eda_report.md`).

Cross-check vs EDA (independent method). Excluded workdays vs business days inside
`eda_numbers.json → workhour_candidates`: **97 of 99 EDA days excluded**; 5 excluded days lie outside
EDA windows (01-09, 02-05, 02-25, 05-23, 08-12); EDA days not excluded: 07-17, 07-18.
Reproduce (script kept outside the repo because it reads the coord handoff file):
`fit_and_predict` on the 2025 features → compare `in_baseline_training == False` workday 08–17 dates
with `pd.bdate_range(start, end)` of each candidate.

## Leave-one-month-out CV (12 folds; robust fit re-run on each training set)
"Clean hours" = hours the full-data robust fit kept (7 122 h); "all hours" includes the waste,
so its positive NMBE is the waste itself, not model bias.

| variant | hours | CV(RMSE) | NMBE | MAE kWh | pinball q50 | pinball upper | upper coverage |
|---|---|---|---|---|---|---|---|
| **robust** (upper q=0.88) | clean | **15.0 %** | **−2.0 %** | 7.7 | | | **84.6 %** |
| robust | all | 25.7 % | 5.5 % | 15.8 | 7.88 | 6.95* | 74.2 % |
| plain (no trimming, q=0.85) | clean | 22.5 % | −6.2 % | 10.5 | | | 88.2 % |
| plain | all | 26.3 % | 2.1 % | 17.2 | 8.58 | 5.74 | 78.9 % |

\* pinball computed at the model's own upper quantile (0.88 robust, 0.85 plain) — not directly comparable.

ASHRAE Guideline 14 hourly targets (CV(RMSE) ≤ 30 %, |NMBE| ≤ 10 %): **met** by the robust model on
clean hours and on all hours. q50 coverage on clean hours: 52.8 % (target 50 %).
Per-month CV(RMSE) is highest in Apr / Jul / Sep / Nov (30.6 / 34.2 / 31.8 / 29.6 %, NMBE +12.6 / +14.0 /
+14.8 / +13.1 %) — exactly the months with EDA waste blocks.

## Contamination test — synthetic injection into the real 2025 file
Recovered = (excess on injected hours after injection − before) / injected kWh. Absorbed = mean rise
of the baseline on injected hours. Start dates are fractions of the data period (no hard-coded dates).

| injected waste | injected kWh | plain: recovered / absorbed kWh/h | **robust: recovered / absorbed kWh/h** |
|---|---|---|---|
| +40 kWh nights 23–04, 14 d | 3 360 | 80.2 % / 7.9 | **102.4 % / −1.0** |
| +40 kWh nights, 28 d (Mar) | 6 720 | 66.7 % / 13.3 | **101.1 % / −0.5** |
| +40 kWh nights, 28 d (Jul) | 6 720 | 62.2 % / 15.1 | **101.7 % / −0.7** |
| +40 kWh nights, 56 d | 13 440 | 44.3 % / 22.3 | **97.7 % / 0.9** |
| +40 kWh nights, 84 d | 20 160 | 50.5 % / 19.8 | **99.3 % / 0.3** |
| +40 kWh all day on non-workdays, 56 d | 19 200 | 35.3 % / 25.9 | **100.4 % / −0.1** |
| +25 % workday 08–18, 28 d (Feb) | 15 383 | 57.1 % / 33.0 | **99.8 % / 0.2** |
| +25 % workday 08–18, 28 d (Jun) | 24 739 | 78.9 % / 29.0 | **98.1 % / 2.6** |
| +25 % workday 08–18, 21 d (Oct) | 10 479 | 40.9 % / 41.3 | **93.6 % / 4.5** |
| +25 % workday 08–18, 42 d (Aug) | 33 177 | 51.9 % / 53.2 | **99.4 % / 0.7** |
| +40 kWh **every** night, whole year | 87 600 | 0.2 % / 39.9 | **−0.3 % / 40.1** |

All block scenarios meet the ≥ 70 % target (weakest: Oct workday block, 93.6 %).

## Experiment: slow thermal-lag feature (6 Dec) — NOT adopted
Question (EDA caveat): is part of the Aug–Sep "waste" just building thermal mass (late-summer
cooling at the same outdoor temperature)? Added past-only rolling mean temperature over 72 h or 168 h to
the 23 features. Reproduce: `python -m src.models.exp_thermal_lag data/raw/Dataset_2025_ENERGY_AI_HACKATHON_v2.xlsx /home/kanan/energy-ai/coord/handoff/data/eda_numbers.json <out.json>`.
Signed residual Σ(actual − baseline) over workday 08–17 of each EDA window, ÷ EDA kWh:

| variant | Jun–Jul | **Aug–Sep** | Apr–May | Nov 12–28 | Jan 21–31 | Aug 13–20 | clean CV(RMSE) / NMBE | upper cov. | **Oct +25 % block recovery** |
|---|---|---|---|---|---|---|---|---|---|
| base (current) | 0.96 | **1.20** | 1.07 | 1.14 | 0.96 | 1.19 | 14.97 % / −2.02 % | 84.6 % | **93.6 %** |
| + temp_roll72 | 0.97 | 1.14 | 1.04 | 1.08 | 0.91 | 1.17 | 15.17 % / −1.81 % | 84.8 % | 68.6 % |
| + temp_roll168 | 0.97 | 1.18 | 1.08 | 1.13 | 0.93 | 1.17 | 13.90 % / −1.56 % | 85.3 % | 52.0 % |

Other injections (night plateaus, Feb/Jun/Aug workday blocks) stay 96–104 % in all variants.
September out-of-sample NMBE stays +14.6…+14.8 % in all three. **Conclusion:** thermal lag explains
little of Aug–Sep (block falls only 1.20 → 1.14–1.18×), but a slow feature lets the model recognise
individual weeks and absorb a 3-week waste block (Oct recovery falls below the 70 % target). Kept out.
The comparison above uses EDA kWh only as a reference point; nothing was tuned to it.

## Known limitations
- **Waste present in (nearly) the whole period is invisible to any baseline fitted on that period**
  (last row). It becomes "normal". Mitigation: `reference_baseline()` (q20 of comparable hours, same
  hour / day type / 4 °C temperature bin) and `src.features.similar_day_reference`. On 2025 the ML baseline
  is 2.5–10.8 % above the q20 reference in every segment (largest: non-workday nights), consistent with
  noise, i.e. no sign of all-year contamination; the anomaly stage should compare its own checks
  (e.g. non-workday 45.2 vs workday night 38.7 kWh/h from EDA) against these references.
- Day-level exclusion is capped at 50 % of a group's days; if more than half of all workdays are wasteful
  the baseline will be biased up.
- Below 14 days of data no robust screening is done; a waste covering most of such a short file is absorbed.
- Leave-one-month-out CV re-fits on 11 months; the hidden dataset may be shorter.
