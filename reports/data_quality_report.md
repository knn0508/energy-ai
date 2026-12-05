# Data quality report — 2025 dataset

Reproduce: `python -c "from src.data.loader import load_dataset; from src.data.validator import validate; print(validate(load_dataset('data/raw/Dataset_2025_ENERGY_AI_HACKATHON_v2.xlsx')).to_markdown())"`

Summary: file is clean — 8 760 continuous hourly rows, no duplicates/gaps/negatives/zeros, temperatures plausible (-2…32 °C), occupancy ≤ staff. 240 workdays, 125 non-workdays incl. 21 weekday holidays (taken from the file's day-type column). Spike check is per (hour, day-type) group (robust z>6): 0 hits, so waste is moderate/sustained rather than single-hour spikes.

## Errors
- none

## Warnings
- none

## Stats
| key | value |
|---|---|
| rows | 8760 |
| period_start | 2025-01-01 00:00 |
| period_end | 2025-12-31 23:00 |
| duplicate_timestamps | 0 |
| expected_hours | 8760 |
| missing_hours | 0 |
| energy_kwh_missing | 0 |
| temp_c_missing | 0 |
| energy_negative | 0 |
| energy_zero | 0 |
| energy_extreme_spikes | 0 |
| energy_longest_constant_run_h | 2 |
| energy_total_kwh | 1199912.91 |
| energy_mean_kwh | 136.98 |
| temp_min | -2.0 |
| temp_max | 32.0 |
| occupancy_max | 1380.0 |
| workdays | 240 |
| non_workdays | 125 |
| weekday_holidays | 21 |
| weekend_workdays | 0 |
