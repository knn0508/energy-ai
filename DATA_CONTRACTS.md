# DATA CONTRACTS (owner: orchestrator)

Code constants live in `src/contracts.py`. Import them; never retype strings.

## 1. Raw input (known 2025 file)
Sheet `Dataset`, 9 metadata rows, header on Excel row 10:
`Tarix | Saat | Elektrik enerjisi sərfiyyatı (kVt·saat) | İş / qeyri-iş günü | İş / qeyri-iş saatı | Xarici temperatur (°C) | İşçi / istifadəçi sayı (mövcuddursa) | Qeyd (mövcuddursa)`
- `Saat` is a string like `08:00` = interval 08:00–08:59.
- Day type values: `İş günü` / `Qeyri-iş günü`. Hour type: `İş saatı` / `Qeyri-iş saatı` / `Qeyri-iş günü`.
The hidden file may be CSV, have a different header row, slightly different names, or English names.
`loader.load_dataset()` must detect the header row and map columns by fuzzy/keyword matching
(see `COLUMN_ALIASES`) and fail with a clear message listing what it could not map.

Verified on the real file (5 Dec): 8 760 rows, header at 0-based row 9, `Tarix`/`Saat` are strings,
`Qeyd` is empty, occupancy is int (2…1380), 240 workdays / 125 non-workdays (→ ~21 weekday holidays).
Matching rules (both bugs reproduced on the real file):
- Normalise every header/cell with `contracts.normalize_label()` — bare `.lower()` turns `İ` into `i̇`.
- Resolve columns in `ALIAS_RESOLUTION_ORDER`; each raw column is claimed once (substring aliases
  collide: `saat` ⊂ `kVt·saat`, `gün` ⊂ `İş / qeyri-iş günü`).
- Day/hour-type values: exact match against `WORKDAY_VALUES` / `NONWORKDAY_VALUES` /
  `WORK_HOUR_VALUES` / `NONWORK_HOUR_VALUES`, never substring.

## 2. Canonical hourly frame — output of `src.data` (`CANON_COLS`)
| column | dtype | note |
|---|---|---|
| `timestamp` | datetime64 (naive, local Baku) | start of the hour, unique, sorted |
| `energy_kwh` | float | required |
| `temp_c` | float | required (if missing → loader error) |
| `occupancy` | float | NaN allowed if absent in file |
| `is_workday` | bool | from day-type column; if absent → Mon–Fri |
| `is_work_hour` | bool | `is_workday & 8 <= hour < 18` unless file provides it |
| `is_imputed` | bool | True for rows filled by preprocessing |

## 3. Feature frame — output of `src.features.build_features(df) -> (df, feature_cols)`
Canonical columns + features. Minimum feature set: `hour, dow, month, is_weekend, is_workday,
is_work_hour, cdh, hdh, temp_lag1..3, temp_roll3, temp_roll24, occupancy, occ_ratio,
day_part` (+ anything justified). Same function for train and inference. Past-only windows.
Implemented (7a8262c): `src.features.FEATURE_COLS` is the authoritative list — also `is_holiday_weekday,
hours_since_work_start, prev_day_workday, temp_c, temp_day_mean_sofar, temp_day_max_sofar, occupied,
occupancy_missing`. `day_part` is a pandas Categorical (categories = `DAY_PARTS`). `kwh_per_person` is in
`ANALYSIS_ONLY_COLS` (uses the target) — never a model input.

## 4. Predictions — output of `src.models.predict`
Feature frame + `baseline_kwh` (q=0.50), `upper_kwh` (q=0.85), `excess_kwh = max(0, energy_kwh - baseline_kwh)`,
`anomaly_flag` (bool, `energy_kwh > upper_kwh`).
Implemented (main, ml 48ccafd): pipeline entry `src.models.fit_and_predict(feat_df, feature_cols) -> (pred_df, model)`;
adds `in_baseline_training` (False = hour excluded by the robust fit as suspected waste).
**kWh rule:** a finding's kWh = Σ(energy_kwh − baseline_kwh) **signed** over its hours, NOT Σ`excess_kwh`
(clipping at 0 turns noise into fake waste: 2025 non-work hours signed 2.6 MWh vs clipped 9.4 MWh).
q85 coverage is 81.6 % on clean hours → never report single flagged hours as findings.

## 5. Findings — output of `src.anomaly.generate_findings(pred_df, max_rows=25)`
Internal (English keys, `FINDING_FIELDS`):
`start_time, end_time, day_part, category, excess_kwh, probable_cause, evidence, n_hours, n_days,
estimated_savings_azn, recommendation, confidence`
- `day_part` ∈ `DAY_PARTS` exactly: `gecə` (23:00–04:59), `səhər tezdən` (05:00–07:59),
  `iş saatları` (08:00–17:59), `axşam` (18:00–22:59), `bütün gün`, `qeyri-iş günü`.
- A recurring daily problem may be one row covering start date → end date with one day-part,
  but the window must stay tight (≤2× the true waste duration).
- `evidence` = short, numeric (e.g. "Gecə orta 112 kWh/saat vs baza 48; 31 gecə; doluluq ≤6").
- ≤ 25 rows, ranked by `excess_kwh`; independent problems in the same period → separate rows.
- `confidence` ∈ `CONFIDENCE_LEVELS` (`yüksək, orta, aşağı, struktur`). **`struktur`** = constant offset without
  event edges (decided 6 Dec on the 2025 non-workday gap: same +6–9 kWh/h all year, no start/end). Such rows are
  excluded from the official sheet and from `waste_kwh`/`savings_*`; the exporter writes them to `Detallar`
  (marked as recommendation) and the summary reports them separately as `structural_kwh`.
- Splitting one run into calendar pieces costs rows and the jury merges pieces anyway — only split when it
  can plausibly make a piece match a shorter true episode, and never for `struktur` rows.

## 6. Export (official format — `EXPORT_COLUMNS`)
`№ | Başlanğıc tarixi | Son tarix | Günün hissəsi | Artıq istehlak, kVt·saat | Ehtimal olunan səbəb | Sübut (qısa)`
Dates as `YYYY-MM-DD HH:MM`. XLSX and CSV (UTF-8 with BOM so Excel shows Azerbaijani letters).
Extra columns (category, AZN, recommendation) go to a second sheet `Detallar`.

## 7. Pipeline API — `src.pipeline.orchestrator.run(input_path, output_path=None, config=None) -> PipelineResult`
`PipelineResult(hourly: DataFrame (predictions), findings: DataFrame, summary: dict, validation: ValidationReport, timings: dict)`
`summary` keys: `total_kwh, waste_kwh, waste_pct, n_findings, savings_kwh_year, savings_azn_year, period_start, period_end`.
The dashboard uses only this.
Implemented (b905830): `PipelineResult` also has `outputs, model_source, warnings`. `warnings` = ALL user-facing
warnings (`'data: '`-prefixed validation/loader notes first, then pipeline ones) — show this list only, never
concatenate `validation.warnings` again. Extra summary keys: `structural_kwh, n_structural` (struktur rows, excluded from `waste_kwh`/`savings_*`), `measured_hours, annualisation_factor,
annualisation_uncertain, tariff_azn_per_kwh, model_source, n_warnings`.

## Change process
Need a change? `msg.sh orchestrator "CONTRACT CHANGE REQUEST: ..."`. Orchestrator edits, merges to main,
broadcasts. Then everyone `git merge main`.

## 3b. Contamination-guard reference — `src.features.reference` (merged 0cd18ce)
`reference_profile(feat, q=0.10, min_group=5)` → `ref_kwh, ref_n, ref_level`: low quantile of energy among
similar hours (day type × hour × 3 °C temp bin, coarser fallback). Uses the target over the whole period →
**analysis/detection only, never a model feature**. `ref_kwh` (q10) is biased LOW by design: use it to
*detect / sanity-check* waste, never as the kWh counterfactual (excess vs q10 overstates kWh → fails ±30 %).
`similar_day_reference(feat, k=10, temp_tol=1.5, exclude_window_days=14)` → one row per workday
(`date, work_kwh, ref_kwh, ratio, excess_kwh, ref_n, ref_method, clean…`): work-hour kWh vs MEDIAN of the K
closest-temperature measured workdays ≥14 days away. Median → `excess_kwh` IS a usable kWh estimate
(on 2025 it reproduces the 6 EDA blocks at 0.92–1.12× EDA kWh). Detection/analysis only, not a model feature.

## 2b. Loader metadata (merged 2a40747)
`load_dataset()` returns `df.attrs["load_notes"]` (list of human-readable conversions: units, sub-hourly
aggregation, merged cells, dropped rows, de-cumulation) and `df.attrs["source_columns"]`; `preprocess()` keeps
attrs; `validate()` surfaces them as warnings. Pipeline/dashboard should show these notes to the user.
