# PROJECT STATUS (owner: orchestrator)

Live per-agent status: `status.sh` (or the `monitor` tmux window). This file holds the plan & milestones.

## Timeline (today = 5 Dec 2026, hackathon = 11 Dec, 09:00–18:00, BANM)
| Date | Milestone | Gate (must be true to pass) |
|---|---|---|
| 5 Dec | Contracts frozen · loader reads 2025 file · EDA candidate wastes listed | `load_dataset()` returns 8 760 canonical rows; `reports/eda_report.md` merged |
| 6 Dec | Features done · first robust q50/q85 baseline · synthetic-injection harness | QA harness runs; model CV(RMSE)/NMBE reported |
| 7 Dec | Anomaly events + day-parts + categories · first ≤25-row findings on 2025 data | findings pass format test; each row has evidence |
| 8 Dec | `run_pipeline.py` end-to-end · CSV/XLSX export · QA E2E tests | one command, < 60 s, on 2025 + 3 perturbed files |
| 9 Dec | Streamlit demo · stress tests (CSV, shifted header, renamed cols, missing occupancy, other year) | demo works offline from fresh clone |
| 10 Dec | Freeze · bug fixes · savings & ROI numbers checked · 7 slides · rehearsal · backup USB/zip | code freeze tag `v1.0` |
| 11 Dec | Live run on hidden dataset | — |

## Integration log
| time | merged branch | by | tests |
|---|---|---|---|
| 2026-12-05 23:30 | agent/features (143d697) | orchestrator | 12 passed |
| 2026-12-05 23:45 | agent/data (9cc6f72) | orchestrator | 32 passed (main, incl. 12 features) — follow-up: date-only datetime bug |
| 2026-12-05 23:58 | agent/data (c454d6f) date-only fix | orchestrator | see below |
| 2026-12-05 23:58 | agent/features (9454440) e2e via loader | orchestrator | 36 passed in 5.90s |
| 2026-12-06 00:00 | agent/features (6269957) reference_profile | orchestrator | 40 passed in 6.54s |
| 2026-12-06 00:10 | agent/data (46fd215) EDA report | orchestrator | 40 passed in 6.47s; eda script reproduces json byte-identical |
| 2026-12-06 00:20 | agent/features (f597df8) similar_day_reference | orchestrator | 44 passed in 6.91s; 6 EDA blocks reproduced at 0.92–1.12× EDA kWh |
| 2026-12-06 00:30 | agent/features (b65e5ab) similar-day trimming n_pass=3 | orchestrator | 45 passed in 6.20s; 2025 blocks 0.93–1.12× EDA; synth majority block 99.5% |
| 2026-12-06 00:40 | agent/data (2a40747) loader robustness + clean_days for qa | orchestrator | 60 passed in 7.90s; false-positive checks OK |
| 2026-12-06 00:55 | agent/ml (48ccafd) robust q50/q85 baseline | orchestrator | 72 passed in 66.61s (0:01:06); LOMO clean CV(RMSE) 13.8% NMBE -1.1%; 2025 blocks 0.90–1.15× EDA (signed) |
| 2026-12-06 01:10 | agent/ml (7a8e468) speed, q_upper 0.88, short-file guard | orchestrator | 75 passed, 1 skipped in 20.52s; 2025 blocks 0.96–1.20× EDA (Aug–Sep 1.20 — watch) |
| 2026-12-06 01:30 | agent/ml thermal-lag experiment (not adopted) | orchestrator | 75 passed, 1 skipped in 20.46s |
| 2026-12-06 01:45 | agent/pipeline (11afbf8) run()+CLI+exporter | orchestrator | 89 passed, 1 skipped in 43.30s; real file E2E 6.3 s; 45-d CSV 2027 OK |
| 2026-12-06 01:55 | agent/pipeline (b905830) warnings, annualisation flag, CLI smoke | orchestrator | 91 passed, 1 skipped in 54.38s |
| 2026-12-06 02:10 | agent/pipeline (623660e, 874c3ff) runtime test + README | orchestrator | ok |
| 2026-12-06 02:12 | agent/dashboard (9292c11) Streamlit app | orchestrator | 108 passed, 1 skipped in 61.61s (0:01:01); app boots (health ok); fixture gated by env |
| 2026-12-06 02:40 | agent/anomaly (369b5b1) generate_findings v1 | orchestrator | 119 passed; 2025 → 8 rows, E2E 11.7 s, 7 iş saatları blocks ≈ EDA windows |

## ⏸ PAUSE — 2026-12-06 (usage limit, Sənan's instruction)
**State of main (71b23e5):** every module merged and working end to end. Full suite: [exited with code 0].
- `python run_pipeline.py --input data/raw/Dataset_2025_ENERGY_AI_HACKATHON_v2.xlsx --output findings.xlsx`
  → 7 official rows (all `iş saatları`, windows ≈ EDA), waste 77 970 kWh (6.5 %), 9 746 AZN/yr,
  + 1 `struktur` row (non-workday gap 16 554 kWh) in `Detallar` only; ~8 s.
- QA harness (fixed scenarios, seed 7, verified by orchestrator): recall 7/7, day-part 7/7, kWh bonus 7/7.
- Milestone 7 Dec (first ≤25-row findings) reached on 6 Dec.

**Decisions made (don't re-litigate):** signed-kWh rule; `struktur` confidence level (constant offset
without edges → not a finding, not in headline savings); ml q_upper 0.88; thermal-lag feature rejected;
no further ml threshold tuning without a QA scenario showing gain and no regression.

**On resume — orchestrator, in order:**
1. Read `coord/handoff/*/RESUME.md` and `status.sh`. Unmerged at pause: **anomaly v4** (all-day detector;
   claims public seeds 1–3 = 18/18 — NOT the private held-out) → review, then gate the merge on QA private
   held-out seeds 102–109 vs v3 (merge only if no regression on fixed harness + 2025 output unchanged).
   qa: nothing unmerged (REVIEW_REQUIRED = held-out run pending).
2. **TOP RISK — held-out gap.** QA private held-out (partial, before pause): seed 100 recall 5/6, kWh bonus 3/6;
   seed 101 recall 4/6, bonus 4/6 (missed a night event and a workday-% event) — vs 7/7 on the fixed harness.
   ⇒ v3 partly fits the fixed scenarios. QA runs seeds 102–109 (command in coord/handoff/qa/RESUME.md), reports
   to orchestrator only; orchestrator passes failure CLASSES (not seeds) to anomaly. Keep held-out raw results
   out of agents' reach by instruction (anomaly must not read coord/handoff/qa/private_holdout/).
3. Tariff 0.125 AZN/kWh — Sənan to verify category before slides.
4. 8–9 Dec gates: stress tests (other year/short file/missing occupancy) already pass in
   `tests/test_e2e_unseen.py`; next: fresh-clone install test, offline demo, 7 slides, `v1.0` tag on 10 Dec.
| 2026-12-06 03:30 | dashboard (daf5e24); anomaly v3, ml model card, pipeline README, qa holdout — batch --no-test, then one full suite | orchestrator | [exited with code 0] |
| 2026-12-06 20:10 | ml diagnosis, data alias fix, anomaly v4 (all-day detector), qa holdout fix | orchestrator | gate: PRIVATE held-out v3→v4: detected 42→45/60, kWh bonus 39→44/60, FP rows 13→7; fixed 7/7; 2025 table byte-identical |
| 2026-12-06 21:00 | anomaly v5 (significance gates, all-day first) | orchestrator | gate: BLIND fresh seeds 200-209, v4→v5: detected 50→56/60 (93%), kWh bonus 47→54/60 (90%), FP rows 9→9, fixed 7/7, 2025 table identical |
| 2026-12-06 21:20 | dashboard demo script (bbb366c) | orchestrator | docs only; main full suite after v5: 182 passed, 1 skipped (3m06s) |
| 2026-12-06 21:50 | requirements.lock + wheelhouse; anomaly text pass (fc9eb7c); dashboard fresh-clone doc; qa reports | orchestrator | offline venv install verified: pipeline 7.2 s, 166 fast tests pass; 2025 kWh list unchanged |
| 2026-12-06 22:30 | requirements.lock, anomaly text, README lock docs, docs/SLAYD_PLANI.md (draft) | orchestrator | main full suite: 182 passed, 1 skipped (3m56s) |
| 2026-12-06 23:10 | pipeline replay (5333ca5): Waste Watchdog validated | orchestrator | 4 replay tests pass; orchestrator re-ran weekly replay: 67 919 kWh (87.1%), median lag 2, 0 false episodes; docs/SLAYD_PLANI.md updated |
| 2026-12-07 19:30 | pipeline cp1252 fix, qa utf-8 fix + online replay, replay report | orchestrator | Linux full: 192 passed, 1 skipped; Windows py3.13 no PYTHONUTF8: pipeline exit 0 (warm 10.8–11.1 s, first run 50 s under load), 174 fast tests pass; pushed to origin |
| 2026-12-07 20:00 | qa true-online replay by delay | orchestrator | slide headline changed: "≈80%" -> "at least 70%" (measured 74.8%, 58 307 kWh at 2 working days) |
| 2026-12-07 | **tag v1.0** (code freeze; only serious bug fixes after this) | orchestrator | full suite 194 passed, 1 skipped; 2025 file: 7 findings, 77 970 kWh, 7.5 s |
| 2026-12-10 | **v1.1** (organizers' v3 data): staff from metadata, occupancy-aware days off, truthful cause texts, sample button → newest file, deck on v3 | data, anomaly, dashboard, qa, orchestrator | v3: 25 rows, 37 907 kWh; v2 unchanged: 7+1 rows, 77 970 kWh; QA blind hold-out no regression, false busy-day-off rows 8/15 → 1/15 |
