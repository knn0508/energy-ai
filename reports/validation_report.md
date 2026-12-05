# Validation report (owner: qa)

All numbers below come from commands run on branch `agent/qa` (main merged 2026-12-06, after
`merge: agent/dashboard`). Re-run the commands to reproduce. **Anomaly stage not merged yet** →
the pipeline produces 0 findings, so jury-style scores are not yet meaningful (§3).

## 1. Synthetic-injection harness
`scripts/synth/inject.py` adds known waste to the raw 2025 xlsx, editing only the energy cells
(metadata rows, header, labels untouched → same parsing path as the real file). Injection only on
days listed as clean in `reports/clean_days_2025.json`. Ground truth → `*.truth.json` (start, end,
day-part, kWh, exact injected hours).

```
python -m scripts.synth.inject --input data/raw/Dataset_2025_ENERGY_AI_HACKATHON_v2.xlsx \
    --clean-days reports/clean_days_2025.json --out-dir artifacts/synth          # seed 0
```

| event | window | day-part | injected | kWh |
|---|---|---|---|---|
| workday_block | 2025-02-10 08:00 .. 02-28 17:00 | iş saatları | +22 % (±10 %) of load, 08–17, 15 workdays | 10 117 |
| night_plateau | 2025-05-12 23:00 .. 05-22 04:00 | gecə | +35 kWh/h, 23–04, 10 nights | 2 111 |
| weekend_hvac | 2025-10-04 08:00 .. 10-26 17:00 | qeyri-iş günü | +70 kWh/h, 08–17, 8 weekend days | 5 620 |
| early_start | 2025-12-01 05:00 .. 12-12 07:00 | səhər tezdən | +90 kWh/h, 05–07, 10 workdays | 2 688 |
| evening_late_stop | 2025-10-06 18:00 .. 10-17 22:00 | axşam | +80→+40 kWh/h ramp, 18–22, 10 workdays | 3 004 |
| holiday_as_workday | 2025-03-24 08:00 .. 03-26 17:00 | qeyri-iş günü | 08–17 lifted to median clean-workday profile | 6 930 |
| heating_while_hot | 2025-07-17 00:00 .. 07-23 23:00 | bütün gün | +45 kWh/h all day, 5 workdays, mean T 27.9 °C | 5 449 |

Total injected: 35 920 kWh (combined file).

## 2. Jury-mimicking scorer
`scripts/synth/score.py` — first 25 rows only; rows with empty "Sübut" ignored; a row matches an
event if it overlaps it, is ≤ 2× its length and has the same day-part; rows matching one event
are merged and their kWh summed; kWh bonus if within ±30 %. Unmatched rows overlapping real 2025
waste windows (`reports/eda_numbers.json → report_windows`) are reported as `known_real_waste`,
not as false positives. Default resolution = calendar days (template shows dates); `--resolution hour` is stricter.

```
python -m scripts.synth.score --findings findings.xlsx --truth artifacts/synth/synth_combined.truth.json \
    --known reports/eda_numbers.json
```

## 3. End-to-end: inject → run() → score
```
python -m scripts.synth.evaluate --input data/raw/Dataset_2025_ENERGY_AI_HACKATHON_v2.xlsx \
    --clean-days reports/clean_days_2025.json --known reports/eda_numbers.json --out-dir artifacts/synth
```
Result now: pipeline ran in 6.97 s, **0 findings** (warning: "Anomaly stage … not available"),
recall 0/7. Will be re-run as soon as `src.anomaly.generate_findings` is on main.

## 4. Baseline-level kWh recovery (independent of the anomaly stage)
recovered = Σ excess_kwh(injected run) − Σ excess_kwh(original run) over each event's injected hours.

```
python -m scripts.synth.baseline_recovery --input data/raw/Dataset_2025_ENERGY_AI_HACKATHON_v2.xlsx \
    --clean-days reports/clean_days_2025.json --out-dir artifacts/synth
```

| event | true kWh | recovered kWh | recovery | hours above q_upper |
|---|---|---|---|---|
| workday_block | 10 117 | 8 443 | 0.83 | 0.88 |
| night_plateau | 2 111 | 2 084 | 0.99 | 1.00 |
| weekend_hvac | 5 620 | 5 545 | 0.99 | 1.00 |
| early_start | 2 688 | 2 577 | 0.96 | 1.00 |
| evening_late_stop | 3 004 | 2 972 | 0.99 | 1.00 |
| holiday_as_workday | 6 930 | 6 951 | 1.00 | 1.00 |
| heating_while_hot | 5 449 | 5 482 | 1.01 | 0.93 |

All 7 events within the ±30 % kWh band at baseline level. Weakest: the 3-week +22 % workday block
(83 %, 12 % of its hours under q_upper) — the 2025 file's real waste has exactly this shape, so this
is the case to watch once anomaly thresholds are applied.

## 5. Unseen-format readiness
`scripts/synth/perturb.py` builds 14 variants of the 2025 file; `tests/test_e2e_unseen.py` runs each
through `run()` + export and checks: hourly frame monotonic & unique, excess ≥ 0, ≤ 25 rows, exact
export headers, valid day-parts, non-empty evidence, runtime < 120 s.

Variants: csv `,` (with metadata rows) · csv `;` + decimal comma · header shifted 5 rows · no metadata ·
English column names · columns reversed · no occupancy · no day/hour-type columns · extra columns ·
single datetime column · year 2026 · 3 months (2 208 h) · duplicated hour + 76 missing hours
(incl. 6 h and 30 h gaps) · 50 blank energy cells.

```
python -m pytest -q tests/test_e2e_unseen.py     # 16 passed in 115.09 s
python -m pytest -q tests/test_synth_harness.py  # 17 passed
```
