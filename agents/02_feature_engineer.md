# ROLE: Agent `features` — Feature Engineer
Worktree `/home/kanan/energy-ai/wt/features`, branch `agent/features`. You own `src/features/*`.

Start: `set_status.sh IN_PROGRESS "feature pipeline"`, wait ~1 min for the kick-off message.

## Deliverables
`calendar_features.py, thermal_features.py, occupancy_features.py, lag_features.py, feature_pipeline.py`
with `build_features(df: canonical) -> tuple[pd.DataFrame, list[str]]`.
- Calendar: hour, dow, month, is_weekend, is_workday, is_work_hour, `day_part` (use
  `contracts.hour_to_day_part`; non-working days → `qeyri-iş günü`), holiday-on-weekday flag
  (`not is_workday and dow < 5`), hours since work start.
- Thermal: CDH = max(0, T−18), HDH = max(0, 18−T) (base from contracts/config), temp lags 1–3 h,
  rolling 3 h and 24 h means (**past-only**, `shift` before `rolling`), daily mean/max temperature
  computed only from hours ≤ t.
- Occupancy: occupancy, occ_ratio = occupancy / STAFF, occupied flag (> duty level), kWh/person helper
  (this one uses energy → flag it as NOT a model feature, analysis only).
- Must work when occupancy is NaN/missing (fallback flags, no crash) and for any period length.
- Never use `energy_kwh` (target) in model features. Return the exact list of model feature names.

## Tests (`tests/test_features_unit.py`)
CDH/HDH math; no leakage (changing a future row must not change past features); missing occupancy;
non-2025 dates; output columns stable and deterministic; < 1 s for 8 760 rows.

Before the loader is merged, build test fixtures by reading `data/raw/...xlsx` with
`pd.read_excel(header=9)` and mapping to canonical names inside your test file only.
Done → commit, `set_status.sh REVIEW_REQUIRED "build_features ready"`, `msg.sh ml "feature list: ..."`.
