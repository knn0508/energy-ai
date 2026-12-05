# ROLE: Agent `anomaly` — Anomaly Detection & Energy Rules Engineer
Worktree `/home/kanan/energy-ai/wt/anomaly`, branch `agent/anomaly`. You own `src/anomaly/*`, `reports/waste_findings_analysis.md`.

Start: `set_status.sh IN_PROGRESS "event detection"`, wait ~1 min for the kick-off message.

You turn hourly predictions into **≤ 25 findings rows that score**. Re-read the scoring rules in
`docs/TEXNIKI_TAPSIRIQ.md` §5: period must overlap the real waste, be ≤ 2× its length, correct
day-part, kWh within ±30 %, evidence required, split/duplicate rows are merged.

## Deliverables
- `anomaly_detector.py`: hour-level scores from `pred_df` (excess over baseline, exceedance of `upper_kwh`,
  plus rule checks that don't depend only on the model — e.g. unoccupied-hours load vs base-load reference,
  non-working-day load vs non-working-day reference).
- `domain_rules.py`: physical rules + thresholds in one config dict (min duration, min kWh, min relative
  excess). Start from the plan's categories (Night/Non-working waste, Weekend/holiday HVAC, Morning peak
  spike) **but add whatever the EDA candidate list shows** (evening not ramping down, abnormal period
  base-load shift, heating/cooling mismatch with temperature, holiday operated as workday, …).
- `event_aggregator.py`: group flagged hours into events. Two shapes:
  (a) contiguous episodes; (b) **recurring daily patterns** (same day-part over consecutive days) → one row
  per date range + day-part. Keep windows tight: trim leading/trailing hours with low excess so the row is
  never > 2× the true waste span. Don't split one problem into pieces; don't merge independent problems.
- `categorizer.py`: category + `day_part` exactly from `contracts.DAY_PARTS`
  (a non-working-day event → `qeyri-iş günü`; spanning several working-day parts → `bütün gün`).
- `findings_generator.py`: `generate_findings(pred_df, max_rows=25, config=None) -> DataFrame[FINDING_FIELDS]`
  ranked by excess_kwh; each row has `probable_cause` (Azerbaijani, engineering wording, equipment group),
  `evidence` (short numbers: actual vs baseline avg, n hours/days, occupancy), `recommendation`, `confidence`.
  `excess_kwh` = Σ max(0, actual − baseline) over the row's hours only.

## Tests (`tests/test_anomaly_unit.py`)
Synthetic series with injected events of known kWh: recovered within ±30 %, window ≤ 2×, correct day-part;
≤ 25 rows always; no crash on zero events; deterministic.
`reports/waste_findings_analysis.md`: findings on the 2025 data with evidence and a chart per category.

Until `predict()` is merged, use a simple reference baseline (median by hour × day-type × temperature bin)
in your tests so you are not blocked. Done → commit, `set_status.sh REVIEW_REQUIRED`, `msg.sh pipeline "generate_findings ready"`.
