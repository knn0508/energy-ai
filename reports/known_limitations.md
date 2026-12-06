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
- Anomaly v1's long-gap merging (season-long non-workday row, all-day merged with the Jun–Jul block) was fixed in v3–v5; see validation_report §3 for the v1 numbers and §6 for current ones.
- `data:` warning "229 extreme energy spikes (robust z>6.0)" appears on the injected file — the
  injected events themselves trip the validator's spike check (kept, as intended).
- Multi-week workday block recovered at 83 % only; long sustained waste is partly absorbed by the baseline.

## Anomaly v5 — remaining weaknesses (blind aggregates, validation_report §6.2)
- **Low-percentage work-hour blocks.** About 3 of 10 blocks of roughly +13–17 % are not reported at all
  (detected ones ranged +14 % to +28 %); the threshold sits in that band and depends on noise. A real
  +15 % block next to the 2025 Jun–Jul waste can be missed.
- **All-day events.** Mostly reported correctly now (9/10), but some come out as separate day-part
  rows (counted as wrong-day-part false positives) or with kWh 30–70 % low.
- **Held-out ≠ jury data.** Injected waste is additive and clean; the real hidden dataset may have
  noisier, ramped or overlapping waste. Held-out recall (93 %) is an upper-ish estimate for that case.
- **Sample size.** 60 events per round; ±8 points seed-to-seed spread was observed.

## Short files: waste covering most of the file is absorbed by the baseline
When the input is short (e.g. 3 months) and a waste block covers a large share of it, the baseline is
fit on data that already contains the waste, so the excess shrinks. Observed (dashboard measurement):
the Apr–May block of 13 207 kWh in the full-year file shows as 934 kWh in a 3-month file. Related:
`known: waste present on every night of the whole period is absorbed` (ml note, 0 % recovery).
**Guidance:** for files shorter than ~1 year (the pipeline already flags `annualisation_uncertain`),
present the findings and the savings figure as a **lower bound**, never as a point estimate, and say
that the reference period is short. The hackathon dataset is expected to be a full year, where this
effect is small (see §6 recovery 83–101 % per injected event).
