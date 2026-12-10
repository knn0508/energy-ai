# Validation report (owner: qa)

All numbers below come from commands run on branch `agent/qa` (main merged 2026-12-06, after
`merge: agent/dashboard`; §3 after anomaly v1). Re-run the commands to reproduce. 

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
Run on main after `merge: agent/anomaly` (anomaly v1). Combined file: 17.1 s, 14 findings.
Recall 4/7, kWh bonus 4/7, row precision 0.571 (3 FP rows, 7 rows on known real 2025 waste).

Per scenario (`--mode each`, one event per file, day resolution):

| event | detected | kWh err | row | failure |
|---|---|---|---|---|
| workday_block | yes | −1 % | 02-10..02-28 iş saatları | – |
| night_plateau | yes | −16 % | 05-12..05-22 gecə | – |
| early_start | yes | +2 % | 11-21..12-12 səhər tezdən (22 d vs 12 d true) | passes, near 2× limit |
| evening_late_stop | yes | +2 % | 10-06..10-17 axşam | – (also 1 FP: 03-01..11-30 qeyri-iş günü) |
| weekend_hvac | **no** | – | 03-01..11-30 qeyri-iş günü, 21 842 kWh | too long: 275 d vs 23 d |
| holiday_as_workday | **no** | – | 03-01..11-30 qeyri-iş günü, 23 143 kWh | too long: 275 d vs 3 d |
| heating_while_hot | **no** | – | 06-23..07-24 bütün gün, 30 522 kWh | too long: 32 d vs 7 d; merged with the real 06-23..07-16 work-hour waste |

Root cause of all 3 misses: the anomaly stage merges over long gaps. Non-workday excess becomes one
season-long row, and an all-day event merges with the neighbouring real work-hour block. That row also
changes the day-part of the largest real 2025 waste (06-23..07-16, iş saatları) to "bütün gün".

```
python -m scripts.synth.evaluate --mode each --input data/raw/Dataset_2025_ENERGY_AI_HACKATHON_v2.xlsx \
    --clean-days reports/clean_days_2025.json --known reports/eda_numbers.json --out-dir artifacts/synth_each
```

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

## 6. Held-out synthetic sets (guard against tuning to the 7 fixed scenarios)
`scripts/synth/holdout.py`: per seed, 6 events with random type (work-hour %, night, early, evening,
non-workday, all-day), random clean window (≥ 7 days apart), random duration and size.
Seeds 1–3 are shared with anomaly for tuning; **seeds ≥ 100 are kept for final validation only.**

```
python -m scripts.synth.holdout --input data/raw/Dataset_2025_ENERGY_AI_HACKATHON_v2.xlsx \
    --clean-days reports/clean_days_2025.json --known reports/eda_numbers.json --out-dir artifacts/holdout --seeds 1 2 3
```

Main @ 8649403 (anomaly v1): **detected 11/18, kWh bonus 11/18, 7 FP rows.** Misses: all 3 `allday`,
all 3 `nonworkday`, and `work_pct_2` (2025-06-10..06-19, next to the real 06-23 block). This is the
same merge-too-long failure as §3.

### 6.1 Private held-out (seeds ≥ 100, 10 seeds × 6 events), main @ de9618c (anomaly v3)
Aggregate only (seed specifics withheld on purpose). **Detected 42/60 (70 %), kWh bonus 39/60 (65 %),
13 false-positive rows.** On the fixed 7-scenario harness the same code scores 7/7 + 7/7 → the fixed
harness over-states performance; the held-out figure is the one to quote.
Fixed per-type recall on held-out: non-workday 10/10, evening 9/10, early 8/10, work-hour % 6/10,
all-day 5/10, night 4/10.
Reproduce: `python -m scripts.synth.holdout ... --seeds 100 101 102 103 104 105 106 107 108 109` (seeds 100–109 are not shared with anomaly).

### 6.2 Blind round on fresh seeds (10 seeds × 6 events), v4 vs v5
Seeds were generated after v4/v5 were written and never shared with the anomaly author; results are
aggregates only. v4 = main @ 0fffe3d, v5 = agent/anomaly @ c45c46a (merged as ffa0bcc); each run in a
throwaway worktree, same harness, same files.

| | v4 | v5 |
|---|---|---|
| detected (of 60) | 50 (83 %) | **56 (93 %)** |
| kWh bonus (±30 %) | 47 (78 %) | **54 (90 %)** |
| false-positive rows | 9 | 9 (1 pure FP, 8 wrong-day-part pieces) |

Per type, detected/bonus (10 events each), v4 → v5: night 6/5 → 10/10 · early 9/9 → 10/10 · all-day 8/6 → 9/7 ·
evening 10/10 → 10/10 · non-workday 10/10 → 10/10 · work-hour % 7/7 → 7/7.

Regression checks on v5: fixed 7-scenario harness 7/7 detected + 7/7 kWh bonus (combined and one-file-per-scenario);
real 2025 file → official table and detail sheet identical to v4 (7 rows).
Seed-to-seed spread: v4 scored 75 % on the first private set and 83 % on this one, so differences below ≈ ±8 points are noise.

### 6.3 End-to-end unseen formats on main (v4)
`python -m pytest -q -m slow tests/test_e2e_unseen.py` → 16 passed in 142 s (main @ 0fffe3d).
Fast suite after merging v5: `python -m pytest -q -m "not slow"` → 166 passed, 1 skipped, 16 deselected in 71.5 s.

## 7. PRESENTATION CHECK — every number planned for the slides (`docs/SLAYD_PLANI.md`, draft)
Independently re-run by qa on main @ 6707b83 (2026-12-06). ✅ = reproduced from a fresh run; ⚠ = reproduced but
the slide wording is inaccurate / needs a qualifier; ❌ = not reproducible. One-off figure source: `r = run(<file>)`
(`from src.pipeline.orchestrator import run`), `r.summary`, `r.findings`; or the CLI
`python run_pipeline.py --input data/raw/Dataset_2025_ENERGY_AI_HACKATHON_v2.xlsx --output findings.xlsx`.

| # | Slide | Number / claim in plan | Value qa got | Reproduce | Status |
|---|---|---|---|---|---|
| 1 | 1,5 | Waste 77 970 kWh = 6.5 % | 77 970 kWh (Σ of the 7 non-structural rows); 6.5 % = `summary` | `r.summary['waste_kwh']`, `['waste_pct']` | ✅ |
| 2 | 5 | 9 746 AZN/yr at 0.125 AZN/kWh | 77 970 × 0.125 = 9 746.25 | `r.summary['savings_azn_year']` | ✅ arithmetic; tariff itself is an external fact — **not verifiable by code**, Sənan to confirm |
| 3 | 5 | Avoidable 62 524 kWh (80 %) ≈ 7 815 AZN | arithmetic reproduced (62 523.9 kWh, 80.2 %), but it rests on an assumed "alert on the 3rd day" | formula over `r.findings` (`confidence != 'struktur'`) | ⚠ **superseded** by the measured true-online figure: see rows 24–25 and §7.1 |
| 4 | 1,5 | Structural ≤ 16 554 kWh/yr (non-workday) | 16 554 kWh, 95 non-workdays, 44 vs 37 kWh/h (+20 %) | `r.findings[confidence=='struktur']` | ✅ |
| 5 | 1 | "7 waste blocks, all workday work-hours" | 7 official rows, all `iş saatları` | `r.findings` | ✅ |
| 6 | 1 | "+14…+30 %" | blocks are **+15 … +29 %** (29, 25, 23, 24, 18, 16, 15) | evidence text of each row | ⚠ change to "+15…+29 %" |
| 7 | 1 | Largest: 23 Jun–16 Jul, 23.1 MWh | 2025-06-23 → 07-16, 23 130 kWh (+29 %, 17 workdays) | row 1 | ✅ |
| 8 | 1 | "Night / evening / weekend quiet" | night & evening: no finding. Non-workdays: constant +7 kWh/h (+20 %) offset reported as the `struktur` row | row `struktur` | ⚠ "weekend quiet" contradicts the structural row — say "no waste events at night/evening/weekends; a constant ~+20 % non-workday offset is a BMS-schedule recommendation" |
| 9 | 2 | Occupancy 1117 vs 1120 | 1117 vs 1120 for block 1 (other blocks 1112–1129) | evidence text | ✅ |
| 10 | 2 | "3 independent methods within 0.9–1.3×" | ml vs EDA kWh ratios 0.96–1.20× over the 6 EDA blocks (`model_performance.md` table, thermal-lag "base" row); similar-day check for block 1: 23 347 vs 23 130 kWh (1.01×) | `reports/model_performance.md` §thermal-lag; evidence text | ✅ (ranges are looser than measured; 0.96–1.20 is the exact figure) |
| 11 | 2,7 | Model CV(RMSE) 15 %, NMBE −2 % (ASHRAE 14: 30 % / ±10 %) | **clean hours only**: CV(RMSE) 14.97 %, NMBE −2.02 %, q85 coverage 84.6 %. **All hours: CV(RMSE) 25.7 %, NMBE +5.5 %** (includes the waste hours) | `python -m src.models.evaluation --input data/raw/Dataset_2025_ENERGY_AI_HACKATHON_v2.xlsx --out <f.json> --skip-injection` → `cv_month_robust.clean_hours` / `.all_hours` (re-run by qa, identical to committed `artifacts/evaluation.json`) | ⚠ slide must say "on clean (non-waste) hours, leave-one-month-out"; quoting 15 %/−2 % without the qualifier would be misleading |
| 12 | 4 | "8–14 s" for a new file | 8.1 s (fresh clone, idle machine), 7.3–10 s other runs, **18.9 s** while other agents were running | `r.timings['total']` | ⚠ say "under 20 s" (≈ 8 s on an idle machine) |
| 13 | 6 | "16 file formats tested" | **14 format variants** (16 pytest tests = 14 variants + variant-list check + other-year check) | `python -m pytest -q -m slow tests/test_e2e_unseen.py` → 16 passed | ❌ as worded → write "14 format variants" |
| 14 | 6,7 | Short file: 3-month example 934 kWh waste, annualised 3 706 kWh ≈ 463 AZN | 934 kWh (0.38 %), factor 3.97 → 3 706 kWh, 463 AZN, `annualisation_uncertain = True`; file = `coord/handoff/dashboard/short_demo_3months.csv` | `run(<that file>).summary` | ✅ |
| 15 | 7 | Same block 13 207 kWh in full year vs 934 in 3-month file | full year: Apr 8–May 6 block = 13 207 kWh ✅; 3-month file: only a 2-day finding 04-23..24 = 934 kWh ✅ (cause not proven; baseline absorption is the working hypothesis) | both runs above | ✅ numbers; cause = hypothesis |
| 16 | 7 | "Hidden test: 93 % found, 90 % kWh bonus" | blind seeds, v5: 56/60 = 93.3 %, 54/60 = 90 % (§6.2) | `python -m scripts.synth.holdout ... --seeds <fresh>` | ⚠ one round only, 60 events, seed-to-seed spread ≈ ±8 points → say "about 90 %"; label as our own synthetic test (the slide already does) |
| 17 | 7 | Lowest detected +12–17 % | work-hour blocks only: lowest detected +13.9 %, highest missed +16.9 %, 3 of 10 missed in +12.7–16.9 %; +12 % was never shown to be detected (§6.2) | blind round | ⚠ say "work-hour blocks of about +13–17 % may be missed" (corrects my earlier ✅) |
| 18 | 3 | "2025 blocks lasted 6–25 workdays" | 7 official blocks: 3, 7, 11, 13, 17, 21, 25 workdays | `r.findings['n_days']` | ⚠ shortest block is 3 workdays, not 6 (the 3-day block has `orta` confidence); the 3-day alert rule gives no avoidable kWh for it |
| 19 | 3 | "3 yoxlama eyni kVt·saatı verir" (model, similar days, EDA) | see row 10 | — | ✅ |

**Cannot reproduce (❌/open):** tariff category (external), "alert on the 3rd high workday" detection delay
(since measured, §7.1), the *cause* of the short-file shortfall.
**Added on re-check:** row 11 also needs this: the "clean" hours are the ones the robust model itself did not exclude
for large residuals (`clean_mask = model.train_mask_`), so 15.0 % / −2.0 % is partly self-selected and optimistic.

**Wording fixes required before the slides:** rows 6, 8, 11, 12, 13, 16, 18.

### 7.1 Early-warning replay (feeds slide 5), re-run independently by qa
| # | Number / claim | Value qa got | Reproduce | Status |
|---|---|---|---|---|
| 20 | Replay, daily cut-offs: 71 097 kWh avoidable (91.2 %), 7/7 blocks alerted | 71 097 (91.2 %), 7/7; median lag 2 elevated workdays | `python -m src.pipeline.replay -i data/raw/Dataset_2025_ENERGY_AI_HACKATHON_v2.xlsx`; own re-implementation `python -m scripts.synth.replay_check -i <same>` gives the identical total | ✅ |
| 21 | Weekly cut-offs: 67 919 (87.1 %) | identical, both implementations | add `--step 7` | ✅ |
| 22 | Offline replay, 2-**calendar**-day delay (supporting detail): 61 367 (78.7 %) | identical, both implementations | add `--response-days 2` | ✅ |
| 23 | False alerts: 3 of 358 cut-off days | 3/358 daily, 0/52 weekly | both implementations | ✅ |
| 24 | **True-online check** (not in the replay): baseline refit on past data only, at the cut-off days inside each block (start … +15 d) | **67 821 kWh (87.0 %)**, 7/7 alerted; lag 0 d for 3 blocks, 2 d for 3 blocks, 8 d for the January block (little history); the 3-day block alerts on its last day → 0 | `python -m scripts.synth.replay_online -i <same>` (≈ 5–10 min) | ✅ measured by qa |
| 25 | Slide headline "ən azı 70 %" | true-online, **2 working days**: 74.8 % (58 307 kWh ≈ 7 288 AZN), rounded down to 70 % (orchestrator decision: building works Mon–Fri). The rule "2 days, round down to 5 %" was fixed before measuring; the working-day reading was chosen **after** seeing both (it is the lower one). Not an unconditional floor: 3 working days gives 68.5 % | table below | ✅ only with the "2 working days" condition beside it |

**True-online avoidable share by response delay** (main @ fab60f2; 7/7 blocks alerted in every case; waste on the
alert day plus the delay is not counted). The headline uses **working days** (the building works Mon–Fri); calendar
days are supporting detail only.

| delay | **working days (headline basis)**: kWh / share | calendar days (supporting): kWh / share |
|---|---|---|
| 0 | 67 821 / 87.0 % | 67 821 / 87.0 % |
| 1 | 63 151 / 81.0 % | 63 733 / 81.7 % |
| **2** | **58 307 / 74.8 %** | 61 367 / 78.7 % |
| 3 | 53 441 / 68.5 % | 60 254 / 77.3 % |

Reproduce (all delays, both definitions, in one run, ≈ 5–10 min):
`python -m scripts.synth.replay_online -i data/raw/Dataset_2025_ENERGY_AI_HACKATHON_v2.xlsx --response-days 0 1 2 3`

- Headline: **if each alert is fixed within 2 working days, at least 70 % of the excess is avoidable** (74.8 % measured,
  rounded down). Never quote it without the condition: 3 working days gives 68.5 %.
- Calendar-day figures are higher because weekends absorb part of the delay; `src.pipeline.replay --response-days`
  counts calendar days.
- The 2-calendar-day total equals the offline replay's (61 367). Checked per block: online alerts come 1–2 days later
  for three blocks, but both first save waste on the same Monday. It is not evidence that leakage has no effect
  (87.0 % vs 91.2 % at delay 0).

**Caveats that must travel with these numbers**
- **Leakage (measured):** the pipeline replay fits the baseline once on the whole year, so early days are judged with
  later data. Removing it (row 24) lowers 91 % → 87 %. The online check was run only for cut-offs inside each final
  block, so it says nothing about online **false** alerts: the 3/358 figure is offline only.
- **Circularity (not removable):** the "truth" blocks are the detector's own final output. The replay shows how early the
  detector finds what it later reports, **not** that the blocks are real waste or that their boundaries are right.
  The online check shares this limit.
- **Response time is not measured** (it depends on building staff, not on data); 0-day response is the best case.
- 7 blocks, one building, one year; recurrence of similar blocks next year is assumed, not tested.
- Slide wording (matches `docs/SLAYD_PLANI.md`): "düzəliş 2 iş günü ərzində olarsa, artıq istehlakın ən azı 70 %-nin
  qarşısı alınır".

## 8. v1.1 gate: occupancy-aware non-working days (main `7cf8c6b` vs `agent/anomaly` `c4b14c5`)

Fresh private seeds 300–319; aggregates only. Scripts and raw results: `coord/private_qa/v11/`
(`gen.py`, `runner.py` once per branch, `eval.py`, `eval2.py`, `eval3.py`; run from a worktree with `PYTHONPATH=.`).

| Check | main | v1.1 candidate |
|---|---|---|
| 2025 v2 file: waste kWh / rows / structural kWh | 77 970 / 7 / 16 554 | 77 970 / 7 / 16 554 |
| Held-out, all event types: detected, kWh bonus | 57/60, 53/60 | 57/60, 53/60 |
| Held-out, day-off events only: detected, kWh bonus | 30/30, 30/30 | 30/30, 30/30 |
| Busy day off without waste: files with a false row | 8/15 | 1/15 |
| Waste on days off, only some of them busy: detected, bonus | 5/5, 5/5 | 5/5, 5/5 |
| Waste on days off, every busy day carries it: detected, bonus | 5/5, 3/5 | 4/5, **0/5** |
| v3 file + injected day-off waste: detected, bonus | 10/10, 9/10 | 10/10, 9/10 |

- On every v2-based input without busy days off, findings are numerically identical; only cause wording differs.
- **Risk of v1.1:** if the only unusually busy days off are also the wasteful ones, the fitted occupancy
  effect absorbs the waste and reported kWh drops to 5–11 % of the injected amount.
- The one remaining false row has only 2 busy days, below the 3-day minimum needed to fit the effect.
- Assumption in the synthetic busy days: legitimate load of 0.25 kWh per extra person-hour, derived from the
  v2 workday / day-off difference. It is not a measured value.
- The v3 file has no ground truth. As is, both give 25 rows: 40 838 kWh (main) and 37 907 kWh (candidate).
