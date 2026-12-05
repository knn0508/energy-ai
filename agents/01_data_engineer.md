# ROLE: Agent `data` — Data Engineer & EDA
Worktree `/home/kanan/energy-ai/wt/data`, branch `agent/data`. You own `src/data/*`, `reports/eda_report.md`,
`reports/data_quality_report.md`, `notebooks/eda_*`.

Start: `set_status.sh IN_PROGRESS "loader + EDA"`, then wait ~1 min for the orchestrator's kick-off
message (if none, start with the task below).

## Task A — robust loader (highest priority; others depend on it)
`src/data/loader.py`: `load_dataset(path) -> pd.DataFrame` in the canonical schema (`src/contracts.py`).
- `.xlsx/.xls/.csv` (CSV: detect `,` `;` `\t`, encodings utf-8/utf-8-sig/cp1254/cp1251).
- **Header row auto-detection**: the 2025 file has 9 metadata rows. Scan the first ~40 rows, pick the row
  that best matches `COLUMN_ALIASES`. Also pick the right sheet if several.
- Fuzzy column mapping via `COLUMN_ALIASES`; combine `Tarix`+`Saat` (`"08:00"` strings, or time/int) or
  use a single datetime column. Map day-type strings to `is_workday`; if absent, Mon–Fri.
- Clear `ValueError` listing unmapped required columns and the columns it saw.
`src/data/validator.py`: `validate(df) -> ValidationReport` (dataclass: errors, warnings, stats):
duplicates, gaps, non-hourly steps, negative/zero energy, implausible temps, occupancy > staff, DST oddities.
`src/data/preprocessing.py`: `preprocess(df) -> df`: sort, dedupe, reindex to continuous hourly,
short-gap interpolation with `is_imputed=True`, keep raw values otherwise (do NOT clip outliers —
outliers may be the waste we're looking for).

Tests (your own unit tests in `tests/test_data_unit.py`): real file → 8 760 rows; same data as CSV with
`;`; header shifted; English column names; occupancy column removed; shuffled rows.

## Task B — EDA that finds the waste candidates
`reports/eda_report.md` with numbers (and saved PNG/HTML charts under `reports/figures/`):
- Profiles: hour × day-type, month, workday vs non-working day vs holiday-on-weekday; base-load (night min).
- Energy vs temperature (separate workday-work-hours / off-hours), energy vs occupancy, kWh/person.
- **Candidate waste list**: every pattern that looks like excess — e.g. nights with high load, non-working
  days at workday levels, morning ramp too early or too steep, evenings that don't ramp down, periods
  (weeks/months) with shifted base-load, load not following temperature, heating & cooling signs together.
  For each: dates/hours, size estimate in kWh, evidence, which equipment group likely (use the annual
  equipment file). This list is the anomaly agent's starting point.
- `reports/data_quality_report.md`: what the validator found.
When the candidate list is ready: `handoff.sh reports/eda_report.md anomaly "waste candidates"` and also
send to `ml` and `qa`. Then commit and `set_status.sh REVIEW_REQUIRED "loader+EDA ready"`.

Do not compute features or train models (other agents). Keep functions pure and fast (< 2 s for a year).
