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
