# Layer diagnosis — baseline vs anomaly aggregation (public hold-out seeds 1–3, v3 on main)

Question: for every event that was missed or mis-sized, is the **baseline** the culprit or the
**anomaly aggregation**? Read-only analysis; no model/config change. Public seeds only (18 events);
nothing here touches the private held-out.

Reproduce (≈ 1 min):
```
python -m src.models.exp_layer_diagnosis --input data/raw/Dataset_2025_ENERGY_AI_HACKATHON_v2.xlsx \
    --clean-days reports/clean_days_2025.json --known reports/eda_numbers.json --out-dir <dir> --seeds 1 2 3
```
Definitions (per event, over its injected hours): `rec_signed` = [Σ(energy−baseline) injected run − same on
original run] ÷ true kWh (the signed-kWh rule); `above_upper` = share of hours with energy > `upper_kwh`;
`excluded` = share of hours the robust fit left out of training. Verdict for events that are not
(detected and within ±30 %): **BASELINE** if `rec_signed` ∉ [0.70, 1.30], else **ANOMALY**.

## Summary (5 lines)
| class | events | what the numbers say |
|---|---|---|
| ok (detected, kWh ±30 %) | 14 / 18 | baseline `rec_signed` 0.96–1.02 on all 14 |
| **ANOMALY** — `bütün gün` missed | 3 (seed 1, 2, 3) | baseline recovers it: `rec_signed` 0.93 / 0.98 / 0.99, 84–94 % of hours above `upper_kwh`, 86–100 % excluded → anomaly merged/dropped an all-day event (2–7 d) |
| **BASELINE** — work_pct under-reported | 1 (seed 1) | `rec_signed` 0.46 (reported 4 236 of 6 938 kWh), only 53 % of hours above upper, only 57 % excluded |
| baseline-level misses in other classes | 0 | night / early / evening / non-workday all `rec_signed` 0.96–1.02 |

## Per event
| seed | event | day_part | true kWh | reported | detected | ±30 % | rec_signed | above_upper | excluded | verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | nonworkday_1 | qeyri-iş günü | 5216 | 5203 | yes | yes | 1.00 | 1.00 | 1.00 | ok |
| 1 | **work_pct_2** | iş saatları | 6938 | 4236 | yes | **no** | **0.46** | 0.53 | 0.57 | **BASELINE** |
| 1 | early_3 | səhər tezdən | 992 | 1002 | yes | yes | 1.01 | 1.00 | 1.00 | ok |
| 1 | night_4 | gecə | 1028 | 814 | yes | yes | 0.99 | 1.00 | 1.00 | ok |
| 1 | **allday_5** | bütün gün | 4206 | 0 | **no** | no | 0.93 | 0.84 | 0.86 | **ANOMALY** |
| 1 | evening_6 | axşam | 3782 | 3800 | yes | yes | 1.02 | 1.00 | 1.00 | ok |
| 2 | evening_1 | axşam | 1807 | 1828 | yes | yes | 1.00 | 1.00 | 1.00 | ok |
| 2 | **allday_2** | bütün gün | 4246 | 0 | **no** | no | 0.98 | 0.94 | 1.00 | **ANOMALY** |
| 2 | early_3 | səhər tezdən | 809 | 759 | yes | yes | 0.96 | 1.00 | 1.00 | ok |
| 2 | nonworkday_4 | qeyri-iş günü | 1668 | 1671 | yes | yes | 1.00 | 1.00 | 1.00 | ok |
| 2 | work_pct_5 | iş saatları | 3202 | 3031 | yes | yes | 0.99 | 0.84 | 1.00 | ok |
| 2 | night_6 | gecə | 1969 | 1992 | yes | yes | 1.00 | 1.00 | 1.00 | ok |
| 3 | early_1 | səhər tezdən | 723 | 733 | yes | yes | 1.00 | 1.00 | 1.00 | ok |
| 3 | **allday_2** | bütün gün | 1609 | 0 | **no** | no | 0.99 | 0.92 | 1.00 | **ANOMALY** |
| 3 | nonworkday_3 | qeyri-iş günü | 2862 | 3059 | yes | yes | 1.01 | 1.00 | 1.00 | ok |
| 3 | night_4 | gecə | 1404 | 1401 | yes | yes | 0.99 | 1.00 | 1.00 | ok |
| 3 | evening_5 | axşam | 1097 | 1140 | yes | yes | 1.01 | 1.00 | 1.00 | ok |
| 3 | work_pct_6 | iş saatları | 4282 | 4371 | yes | yes | 0.96 | 0.74 | 1.00 | ok |

## The one baseline-level miss (seed 1, `work_pct_2`: +23 % on 7 workdays 10–19 June, 28.5 °C)
Day by day the final model's actual/baseline ratio on the event's work hours is 1.05–1.18 instead of ≈ 1.23,
and 3 of the 7 injected days (13, 17, 18 June) were **kept** in training. Cause (supported by counts, not
tuned): the event sits in the hottest regime, where clean data is scarce. Only 38 workdays have a mean work-hour
temperature of 27–30 °C; ≈ 19 of them are the real 23 Jun–18 Jul EDA block, plus these 7 injected days →
≈ 68 % of that regime is waste. The day-level exclusion assumes waste days are a minority of comparable
days; in this temperature regime they are not, so the out-of-fold prediction for the event days is itself
inflated and the block is partly learned as normal. Evidence: in the original file 15 of the 38 hot workdays are
mostly excluded; in the injected file only 10 are (the injection made the model *more* permissive there).
This is a property of the 2025 file (one hot block that is itself mostly waste), not a general failure: the
other 2 work_pct events (seeds 2–3) recover at 0.99 and 0.96.

## Conclusion
- The 3 missed events are **all-day** events lost in the anomaly stage — the baseline sees them
  (rec_signed 0.93–0.99). That is where v4 (all-day detector) should be judged; no baseline change would help.
- Baseline contribution to the remaining gap is a single case, a work-hour block inside a temperature regime
  that is already mostly waste. Mitigation would be regime-aware exclusion (compare days against days of the same
  temperature band), which is a model change and needs a no-regression gate on QA scenarios — not applied.
