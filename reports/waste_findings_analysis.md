# Waste findings — analysis (agent `anomaly`)

**Reproduce:** `python -m src.anomaly.report data/raw/Dataset_2025_ENERGY_AI_HACKATHON_v2.xlsx` (baseline fit 5.7 s, findings 0.58 s). Charts: `reports/figures/anomaly_finding_NN.html`.

## Method (generic — no dates, columns or values of the 2025 file in the code)
1. **Residual** per hour = energy − `baseline_kwh` (ml q50 counterfactual); NaN/imputed hours never count.
2. **Segments**: maximal runs of consecutive hours with the same official day part (one workday 08–17, one night 23–04, one weekend/holiday block …). Single hourly flags are never reported.
3. **Noise** per day part = robust MAD of day-to-day *differences* of segment mean residuals / √2 (insensitive to multi-week blocks), scaled by √(typical hours / segment hours).
4. **Runs** (hysteresis): start/continue on z ≥ 1.5 (a single weak positive segment may be bridged), trimmed to the first/last segment with z ≥ 3 and ≥ 5 % above baseline → tight window. A sharp level step inside a run (t ≥ 10, step ≥ 50 %) splits it into two problems.
5. **Acceptance = statistical significance, not size relative to the year**: run z = Σ excess / √Σ σ² ≥ 4, ≥ 2 strong segments (or one with z ≥ 5), ≥ 5 % mean excess, and a practical floor on the mean excess rate (≥ 6 % of the building's mean hourly load, data-derived). Runs smaller than 0.05 % of total energy are kept but their confidence is capped at `orta`.
6. **kWh** = signed Σ(actual − reference) over the run's valid hours (negatives included, not inflated).
7. **All-day (`bütün gün`)** is detected per calendar day *before* the part-level step: a workday counts when ≥ 2 distinct off-hour parts (night / early / evening) are ≥ 15 % above baseline and the work part is not below baseline (its noise is ~10× larger); normal days off between elevated workdays do not break the event; ≥ 30 % of its kWh must lie outside work hours. Its segments leave the part-level pool, so a neighbouring work-hour block cannot absorb them.
8. **Rule detector (model-independent)**: non-working-day hours vs the median of measured workday-night hours within ±7 days (both unoccupied; flagged nights excluded). A model fitted on the whole period absorbs a constant offset; this rule cannot. A rule run covering ≥ 50 % of the period has no event edges → ONE row with confidence `struktur` (a recommendation, not an event: excluded from the official table and headline savings by the pipeline); rule runs touching it are its ragged edge.
**Occupancy on non-working days:** hours with occupancy far above the file's usual day-off level are not 'empty building' hours; the kWh per extra person is fitted on the file's own non-working days (Theil–Sen, needs ≥ 3 busy days) and added to both references, and the cause text does not claim an empty building.
9. Same day part + ≥ 50 % overlap → keep one row (model beats rule); rank by kWh; ≤ 25 non-struktur rows.

Noise scale σ (kWh/h, typical segment): model/axşam 1.87, model/gecə 1.91, model/iş saatları 10.73, model/qeyri-iş günü 0.52, model/səhər tezdən 1.63, rule/qeyri-iş günü 0.72

## Findings on `Dataset_2025_ENERGY_AI_HACKATHON_v2.xlsx` — 8 rows, Σ 94,524 kWh (7.9% of 1,199,913 kWh)

| # | Start | End | Day part | kWh | Category | Conf. | Chart |
|---|---|---|---|---|---|---|---|
| 1 | 2025-06-23 08:00 | 2025-07-16 17:59 | iş saatları | 23,130 | İş saatlarında soyutma israfı | yüksək | [html](figures/anomaly_finding_01.html) |
| 2 | 2025-08-25 08:00 | 2025-09-26 17:59 | iş saatları | 20,390 | İş saatlarında soyutma israfı | yüksək | [html](figures/anomaly_finding_02.html) |
| 3 | 2025-02-23 00:00 | 2025-11-30 23:59 | qeyri-iş günü | 16,554 | Struktur fərq (tövsiyə): qeyri-iş günü israfı | struktur | [html](figures/anomaly_finding_03.html) |
| 4 | 2025-04-08 08:00 | 2025-05-06 17:59 | iş saatları | 13,207 | Keçid mövsümündə isitmə-soyutma israfı | yüksək | [html](figures/anomaly_finding_04.html) |
| 5 | 2025-11-12 08:00 | 2025-11-28 17:59 | iş saatları | 8,707 | İş saatlarında isitmə israfı | yüksək | [html](figures/anomaly_finding_05.html) |
| 6 | 2025-01-16 08:00 | 2025-01-31 17:59 | iş saatları | 6,572 | İş saatlarında isitmə israfı | yüksək | [html](figures/anomaly_finding_06.html) |
| 7 | 2025-08-12 08:00 | 2025-08-20 17:59 | iş saatları | 4,786 | İş saatlarında soyutma israfı | yüksək | [html](figures/anomaly_finding_07.html) |
| 8 | 2025-11-04 08:00 | 2025-11-06 17:59 | iş saatları | 1,178 | İş saatlarında isitmə israfı | orta | [html](figures/anomaly_finding_08.html) |

### Evidence and cause per row
1. **İş saatlarında soyutma israfı** — Orta yük 599 vs gözlənilən 463 kVt·saat/saat (+29%); 17 iş günü, 170 saat; insan sayı normal (1117, adi 1120); ən çox artım 17:00-da; yoxlama (oxşar temperaturlu günlər): +23347 kVt·saat.  
   *Səbəb:* Mərkəzi çiller və VRF soyutma: soyutma yükü eyni temperaturlu günlərdən yüksəkdir — kondensatorun çirklənməsi, temperatur təyinatının (setpoint) sürüşməsi və ya çillerlərin artıq sayda işləməsi ehtimalı.  
   *Tövsiyə:* Çiller/VRF temperatur təyinatını və işə düşmə ardıcıllığını yoxlayın, kondensatoru təmizləyin, kVt/ton göstəricisini həftəlik izləyin.
2. **İş saatlarında soyutma israfı** — Orta yük 405 vs gözlənilən 323 kVt·saat/saat (+25%); 25 iş günü, 250 saat; insan sayı normal (1123, adi 1120); ən çox artım 12:00-da; yoxlama (oxşar temperaturlu günlər): +18166 kVt·saat.  
   *Səbəb:* Mərkəzi çiller və VRF soyutma: soyutma yükü eyni temperaturlu günlərdən yüksəkdir — kondensatorun çirklənməsi, temperatur təyinatının (setpoint) sürüşməsi və ya çillerlərin artıq sayda işləməsi ehtimalı.  
   *Tövsiyə:* Çiller/VRF temperatur təyinatını və işə düşmə ardıcıllığını yoxlayın, kondensatoru təmizləyin, kVt/ton göstəricisini həftəlik izləyin.
3. **Struktur fərq (tövsiyə): qeyri-iş günü israfı** — Daimi rejim fərqi (hadisə deyil, struktur tövsiyə): orta yük 44 vs gözlənilən 37 kVt·saat/saat (+20%); 95 qeyri-iş günü, 2280 saat; insan sayı normal (4, adi 4); baza: ±7 gün iş günü gecələrinin medianı; başlanğıc/bitmə anı yoxdur.  
   *Səbəb:* Daimi rejim fərqi, hadisə deyil — AHU ventilyasiyası və VAV / Mərkəzi çiller və VRF soyutma: qeyri-iş günlərində isitmə-soyutma-ventilyasiya sistemi (HVAC) və ya işıqlandırma iş günü gecəsi səviyyəsinə endirilmir (bina boşdur).  
   *Tövsiyə:* Tövsiyə: həftəsonu/bayram üçün bina idarəetmə sistemində (BMS) ayrıca təqvim qurun, növbətçi zonaları ayrıca idarə edin.
4. **Keçid mövsümündə isitmə-soyutma israfı** — Orta yük 331 vs gözlənilən 268 kVt·saat/saat (+23%); 21 iş günü, 210 saat; insan sayı normal (1119, adi 1120); ən çox artım 15:00-da; yoxlama (oxşar temperaturlu günlər): +12925 kVt·saat.  
   *Səbəb:* AHU ventilyasiyası və VAV: isitmə/soyutma lazım olmayan temperaturda AHU tam hava sərfi ilə və ya eyni vaxtda isitmə və soyutma rejimində işləyir.  
   *Tövsiyə:* AHU/VAV rejimini (economizer, minimal hava sərfi) və isitmə-soyutma kilidini yoxlayın.
5. **İş saatlarında isitmə israfı** — Orta yük 343 vs gözlənilən 277 kVt·saat/saat (+24%); 13 iş günü, 130 saat; insan sayı normal (1119, adi 1120); ən çox artım 09:00-da; yoxlama (oxşar temperaturlu günlər): +8573 kVt·saat.  
   *Səbəb:* Fərdi elektrik qızdırıcıları və rozetkalar / Mərkəzi isitmə: qazanxana və nasoslar: səhər işə gəlişdə fərdi qızdırıcılar və isitmə nasosları normadan artıq işləyir.  
   *Tövsiyə:* Mərkəzi isitmənin səhər əvvəlcədən qızdırma qrafikini düzəldin, fərdi qızdırıcılara taymerli rozetka qoyun.
6. **İş saatlarında isitmə israfı** — Orta yük 399 vs gözlənilən 339 kVt·saat/saat (+18%); 11 iş günü, 110 saat; insan sayı normal (1129, adi 1120); ən çox artım 09:00-da; yoxlama (oxşar temperaturlu günlər): +6630 kVt·saat.  
   *Səbəb:* Fərdi elektrik qızdırıcıları və rozetkalar / Mərkəzi isitmə: qazanxana və nasoslar: səhər işə gəlişdə fərdi qızdırıcılar və isitmə nasosları normadan artıq işləyir.  
   *Tövsiyə:* Mərkəzi isitmənin səhər əvvəlcədən qızdırma qrafikini düzəldin, fərdi qızdırıcılara taymerli rozetka qoyun.
7. **İş saatlarında soyutma israfı** — Orta yük 494 vs gözlənilən 426 kVt·saat/saat (+16%); 7 iş günü, 70 saat; insan sayı normal (1112, adi 1120); ən çox artım 15:00-da; yoxlama (oxşar temperaturlu günlər): +4413 kVt·saat.  
   *Səbəb:* Mərkəzi çiller və VRF soyutma: soyutma yükü eyni temperaturlu günlərdən yüksəkdir — kondensatorun çirklənməsi, temperatur təyinatının (setpoint) sürüşməsi və ya çillerlərin artıq sayda işləməsi ehtimalı.  
   *Tövsiyə:* Çiller/VRF temperatur təyinatını və işə düşmə ardıcıllığını yoxlayın, kondensatoru təmizləyin, kVt/ton göstəricisini həftəlik izləyin.
8. **İş saatlarında isitmə israfı** — Orta yük 307 vs gözlənilən 268 kVt·saat/saat (+15%); 3 iş günü, 30 saat; insan sayı normal (1122, adi 1120); ən çox artım 12:00-da; yoxlama (oxşar temperaturlu günlər): +1082 kVt·saat.  
   *Səbəb:* Fərdi elektrik qızdırıcıları və rozetkalar / Mərkəzi isitmə: qazanxana və nasoslar: iş saatları ərzində isitmə yükü normadan yüksəkdir.  
   *Tövsiyə:* İsitmənin iş saatları üzrə işləmə qrafikini və temperatur təyinatını yoxlayın, fərdi qızdırıcılara taymerli rozetka qoyun.

## Cross-check against the independent EDA reference (`reports/eda_numbers.json`)
EDA = temperature-matched median of clean days (agent `data`), not the ml model. Scoring proxy: kWh ratio within 0.7–1.3, window ratio ≤ 2.

| EDA window | EDA kWh | our row | our kWh | ratio | window ratio |
|---|---|---|---|---|---|
| 2025-06-23 → 2025-07-16 | 23,822 | #1 2025-06-23 → 2025-07-16 | 23,130 | 0.97 | 0.98 |
| 2025-08-25 → 2025-09-26 | 16,989 | #2 2025-08-25 → 2025-09-26 | 20,390 | 1.20 | 0.98 |
| 2025-04-07 → 2025-04-28 | 10,400 | #4 2025-04-08 → 2025-05-06 | 13,207 | 1.27 | 1.29 |
| 2025-11-12 → 2025-11-28 | 7,658 | #5 2025-11-12 → 2025-11-28 | 8,707 | 1.14 | 0.97 |
| 2025-01-21 → 2025-01-31 | 6,166 | #6 2025-01-16 → 2025-01-31 | 6,572 | 1.07 | 1.40 |
| 2025-08-13 → 2025-08-20 | 3,670 | #7 2025-08-12 → 2025-08-20 | 4,786 | 1.30 | 1.05 |
| 2025-04-29 → 2025-05-06 | 2,125 | #4 2025-04-08 → 2025-05-06 | 13,207 | 6.22 | 3.55 |
| 2025-11-04 → 2025-11-06 | 1,136 | #8 2025-11-04 → 2025-11-06 | 1,178 | 1.04 | 0.81 |
| 2025-01-15 → 2025-01-16 | 960 | #6 2025-01-16 → 2025-01-31 | 6,572 | 6.85 | 7.71 |

EDA lists low-confidence tails/lead-ins (e.g. a block's tail or a 2-day lead-in) as separate candidates; where our run absorbs them, the same row appears twice above and its ratio for the small candidate is meaningless — compare the row with the sum of the EDA windows it covers.

## Notes / limits
- The non-working-day row (rule) has a different reference (workday nights). In Dec–Feb the two are equal, in Mar–Nov non-working days run +5…12 kWh/h higher with the same 2–6 people present. A rule run covering ≥ 50 % of the period (`structural_min_share`) has no event edges → ONE row with confidence `struktur`; it never wins dedupe against model events, and hours already reported by model events are excluded from its kWh (no double counting).
- Work-hour blocks show the expected temperature signature (cooling in summer, heating in winter, AHU/simultaneous heat-cool at 13–18 °C), which drives the cause wording; the meter cannot prove the cause.
- Known limits (measured on synthetic injections, QA harness): work-hour excess of ~12–17 % is close to the day-to-day noise of that day part (σ ≈ 11 kWh/h on ≈ 340) and may be missed or under-sized; a block whose own days sit in the same-temperature reference pool (e.g. a second July block) is partly absorbed by the baseline (ml and similar-day references alike). A weekend-only all-day event is labelled `qeyri-iş günü`.
- Thresholds live in `src/anomaly/domain_rules.py::DEFAULT_CONFIG` and can be overridden through the pipeline config `rule_thresholds`.
