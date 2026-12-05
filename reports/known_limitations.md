# Known limitations (owner: qa)

## Scorer interpretation (TEXNIKI_TAPSIRIQ §5 is not explicit)
- **Resolution.** We score on calendar days by default because the template columns read
  "2025-__-__". If the jury compares hours, a night row stamped `05-13 00:00` vs a truth starting
  `05-12 23:00` still overlaps, but a 1-day event reported as 3 days fails the 2× rule. `--resolution hour` checks this.
- **2× rule on split pieces.** Applied per row. If the jury applies it to the union of merged pieces,
  a long event reported as many short rows is unaffected, but scattered rows spanning > 2× would fail.
- **"Real excess consumption".** Our truth is the exact injected kWh. The jury's own reference is
  unknown; on real data their number can differ from any baseline.
- **Duplicates** add kWh (per the rules: "həcmləri toplanır"), so a repeated row can push the sum out
  of ±30 % — tested in `test_split_pieces_can_overshoot_kwh`.

## Harness
- Scenario dates are fixed for the 2025 file (harness only, not pipeline code). On another file
  the injector raises if a scenario finds no clean day.
- One seed, one magnitude per scenario so far; no sweep of size / duration yet (planned).
- The base file still contains real waste (≈73 MWh, data's EDA). Findings there are labelled
  `known_real_waste` using EDA windows — if those windows are wrong, precision is mis-stated.

## Pipeline (observed)
- Anomaly v1 merges over long gaps: non-workday waste → one 03-01..11-30 row; an all-day event merged with the Jun–Jul work-hour block (validation_report §3). 3/7 synthetic events lost to the 2× rule.
- `data:` warning "229 extreme energy spikes (robust z>6.0)" appears on the injected file — the
  injected events themselves trip the validator's spike check (kept, as intended).
- Multi-week workday block recovered at 83 % only; long sustained waste is partly absorbed by the baseline.
