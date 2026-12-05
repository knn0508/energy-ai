# EDA report — A binası 2025 (agent `data`)

**Reproduce everything below:** `python notebooks/eda_2025.py [input_file]` (≈2 s) →
`reports/eda_numbers.json` (every number here) + interactive charts in `reports/figures/*.html`.
The §4 table is `report_windows` in the JSON (windows hand-tightened from the daily residuals, listed in `REPORT_WINDOWS_2025`).

## 1. Dataset in one paragraph
8 760 hourly rows, 2025-01-01 00:00 → 2025-12-31 23:00, no gaps/duplicates (see
`data_quality_report.md`). Total **1 199 913 kWh** (= equipment-file total 1 199 912.91).
240 workdays, 125 non-workdays of which 21 are weekday holidays. Outdoor temperature is a smooth
seasonal curve (daily mean 2.0 °C in Jan → 28.0 °C mid-Jul, intraday swing ≈ 8 °C), so **days with the
same daily temperature in spring and autumn are directly comparable** — this is the key to the reference.

## 2. Load profiles
| | median kWh/h |
|---|---|
| workday 08–17 (work hours) | 342.3 |
| workday night 23–04 | 38.7 |
| non-workday (any hour) | 45.2 |
| 5 % quantile (base load) | 34.0 |

- Workday shape: 38 kWh/h until 07:59 → step to ~280 at 08:00 → plateau 340–360 (09–16) → 318 at 17 →
  174 at 18 → 95 at 19 → back to base at 20:00. Ramp-up starts exactly at 08:00 and ramp-down is complete by
  20:00, matching occupancy (≈ 580 at 08, ≈ 1 150–1 300 at 09–16, ≈ 500 at 18, ≈ 150 at 19, ≤ 25 at night).
  **No early-start, late-stop or night anomalies are visible** in 2025.
- Non-workdays: flat ~45–50 kWh/h all day (duty staff 2–6), slight winter rise (50 in Jan, 41 in Apr–May).
- Work-hour load is temperature-driven in a V-shape: ~270 kWh/h at 12–18 °C (Oct reference), ~335 at 2 °C,
  ~465 at 28 °C. Off-hour load barely depends on temperature (37–50).
- Work-hour occupancy is ~1 120 persons on every workday (sd of daily mean 16.8). **Occupancy does not
  explain any of the candidates below** (candidate vs reference occupancy differ by < 1 %).
- Charts: `profile_hour_daytype.html`, `energy_vs_temp_workhours.html`, `energy_vs_temp_offhours.html`,
  `baseload_daily.html`, `heatmap_hour_week_residual.html`, `workhour_residual_daily.html`.

## 3. Reference (baseline) used for the kWh estimates
For each hour-of-day and day type, baseline = **median of the same hour on clean days of the same type whose
daily mean temperature is within ±1.5 °C** (widened to ±3/±6 °C if < 6 reference days).
Pass 1 (35 % quantile, all days) flags workdays whose 08–17 mean residual > 25 kWh/h; pass 2 recomputes the
median baseline excluding flagged work hours. Residual noise (MAD): work hours 16.8, night 3.5, early
morning 3.6, evening 4.2 kWh/h. Excess = Σ(actual − baseline) over all 08:00–17:59 hours of the block
(negative hours included, so it is not inflated). No model trained, no future data used for features — this
is a retrospective EDA reference, not the production baseline.

## 4. Candidate waste list (ranked by kWh)
All strong candidates are **workday, 08:00–17:59 → day-part `iş saatları`**. Weekends/holidays inside the
windows are normal (they are excluded from the kWh sums automatically since `is_work_hour` is False).

| # | Window (workdays) | Day-part | Excess kWh | Mean actual vs base kWh/h | Excess % | Temp °C | Likely group | Conf. |
|---|---|---|---|---|---|---|---|---|
| 1 | **2025-06-23 → 2025-07-16** (17 wd) | iş saatları | **≈ 23 800** | 599 vs 459 (+140) | +30 % | 27–28 | Chiller/VRF cooling | high |
| 2 | **2025-08-25 → 2025-09-26** (25 wd) | iş saatları | **≈ 17 000** | 405 vs 337 (+68) | +20 % | 19–25 | Chiller/VRF cooling | medium |
| 3 | **2025-04-07 → 2025-04-28** (16 wd) | iş saatları | **≈ 10 400** | 334 vs 269 (+65) | +24 % | 13–18 | AHU/VAV + simultaneous heat & cool | high |
| 4 | **2025-11-12 → 2025-11-28** (13 wd) | iş saatları | **≈ 7 700** | 343 vs 285 (+59) | +21 % | 6–9 | Electric heaters / heating pumps | high |
| 5 | **2025-01-21 → 2025-01-31** (9 wd) | iş saatları | **≈ 6 200** | 403 vs 335 (+68) | +20 % | 2–3 | Electric heaters / heating pumps | high |
| 6 | **2025-08-13 → 2025-08-20** (6 wd) | iş saatları | **≈ 3 700** | 498 vs 437 (+61) | +14 % | 26 | Chiller/VRF cooling | medium |
| 7 | 2025-04-29 → 2025-05-06 (tail of #3, 6 wd) | iş saatları | ≈ 2 100 | 315 vs 279 (+36) | +13 % | 18–20 | as #3 | low–med |
| 8 | 2025-11-04 → 2025-11-06 (3 wd) | iş saatları | ≈ 1 100 | 307 vs 269 (+38) | +14 % | 10 | heating (lead-in of #4) | low |
| 9 | 2025-01-15 → 2025-01-16 (2 wd) | iş saatları | ≈ 1 000 | 385 vs 337 (+48) | +14 % | 2 | heating (lead-in of #5) | low |
| S | all non-workdays (125 d) | qeyri-iş günü | ≤ 20 800 (upper bound) | 45.2 vs 38.7 (+6.5) | +17 % | all | HVAC/lighting not set back on days off | low |

Sum of #1–#9 ≈ 73 000 kWh ≈ 6.1 % of annual consumption.

### Evidence per candidate (short, numeric — ready for the "Sübut" column)
1. **Jun 23 – Jul 16.** Work-hour mean 599 vs 459 kWh/h for same-temperature clean workdays (Jul 21 – Aug 8,
   27–28 °C); daily excess grows steadily +83 (Jun 23) → +201 (Jul 15), then drops to +88 (Jul 16) and ~+30
   (Jul 17–18, possibly tail), ~0 from Jul 21. 100 % of work hours above baseline; occupancy 1 117 vs 1 123 in reference.
   Edge hours 15–17 carry the most (+146…+155). Pattern = progressive cooling fault (e.g. fouled condenser /
   setpoint drift) on the chiller plant, cleared on Jul 16. Chillers = 32.6 % (390 847 kWh) of annual use.
   If anomaly wants a tighter core: Jun 30 – Jul 15 averages > +120 kWh/h.
2. **Aug 25 – Sep 26.** +68 kWh/h vs same-temperature workdays (May–Jun at 19–25 °C); sharp step down on
   Sep 29 (−19) with no temperature step (18.4 °C vs 19.1). Weak days inside (Aug 27 +21, Sep 1 +26, Sep 4 +22)
   but the block is coherent. *Caveat:* reference comes from spring; part of it could be autumn thermal lag,
   hence medium confidence and the kWh may be over-stated by up to ~25 kWh/h (the spring residuals in pass 1
   were ~ −25). Aug 13–20 (#6) has the same signature and could be the same problem interrupted by Aug 21–22
   (≈ −5); report separately to keep windows tight.
3. **Apr 7 – Apr 28.** +65 kWh/h at 13–18 °C, a temperature at which neither heating nor cooling should run
   (October at identical temperatures: 265–277 kWh/h, residual ≈ 0). Peaks Apr 14–15 (+82) and Apr 23–25
   (+86…+120); Apr 21–22 lower (+23…+31). Tapering tail until May 6 (#7), clean again May 7 (−20).
   Signature of simultaneous heating & cooling / AHU running at full flow in the shoulder season
   (AHU/VAV = 21.8 %, heating 14.3 %).
4. **Nov 12 – Nov 28.** +59 kWh/h at 6–9 °C vs Dec 1–12 / early-Nov clean days; strongest Nov 12–18
   (+87…+104), dips Nov 19 (+14) and Nov 21 (+19). Biggest excess at 09:00 (+88) → morning warm-up /
   personal electric heaters switched on at arrival (heaters & sockets = 12.5 %). Off-hours unaffected
   (nights +4, inside noise).
5. **Jan 21 – Jan 31.** +68 kWh/h vs Jan 6–14 at identical 2 °C; 9:00 hour +117. Clean again Feb 3 (−9).
   Lead-in Jan 15–16 (#9, +37/+59). Same heating signature as #4.
6. **Aug 13 – Aug 20.** +61 kWh/h at 26 °C vs Aug 4–11 & Jul 21–31; drops to −6 on Aug 21. Cooling.

### What we checked and did NOT find (2025)
- Night (23–04), early morning (05–07), evening (18–22) on workdays: residual runs ≤ 7 kWh/h, all inside
  noise (MAD ≈ 4). No "HVAC left on overnight", no early start, no late ramp-down.
- Non-workdays: individual days at most +3.8 kWh/h above same-temperature non-workdays (e.g. Jul 20 – Aug 2,
  Nov 15–30 weekends +2…+4) → too small to report on their own.
- Structural point S: non-workday all-day load (45.2) is 6.5 kWh/h above workday nights (38.7) with only
  2–6 people in the building. If days off could run at the night set-back level, ≤ 20 800 kWh/yr could be
  saved. It is constant all year (not an event), so it is probably a design property of the data; keep it
  as an optional low-ranked row or recommendation, not a top finding.
- No zero/negative/stuck-meter readings, no single-hour spikes (robust z > 6 within the same hour & day type: 0).

## 5. Notes for other agents
- **anomaly:** use day-part `iş saatları` for #1–#9; start 08:00 on the first day, end 17:59 (or 18:00) on
  the last day. Windows above are tight (first/last strongly elevated workday). Splitting #1 or #2 into weekly
  rows risks being merged as "split pieces" — one row per block. Holidays inside blocks: Jun 26 (in #1),
  Nov 10–11 just before #4.
- **ml:** these blocks are long (up to 4 weeks) and same-temperature days are few in July, so a model trained
  on the whole year will partly learn the excess as "normal" (especially #1, where ~half of all 27–28 °C
  workdays are affected). Options: exclude flagged work hours from training (pass-1 flags), or use a low
  quantile / robust objective and compare. Also expect the autumn/spring asymmetry question (#2).
- **qa:** sanity targets — total 1 199 913 kWh; 2 400 work hours; ≈ 6 % of energy in candidate excess.
- The method in `notebooks/eda_2025.py` contains nothing specific to 2025 (dates/thresholds are data-driven
  except FLAG_KWH_H=25 kWh/h, which should be scaled for a building of very different size).
