# Waste findings — analysis (agent `anomaly`)

**Reproduce:** `python -m src.anomaly.report data/raw/Dataset_2025_ENERGY_AI_HACKATHON_v2.xlsx` (baseline fit 18.3 s, findings 0.34 s). Charts: `reports/figures/anomaly_finding_NN.html`.

## Method (generic — no dates, columns or values of the 2025 file in the code)
1. **Residual** per hour = energy − `baseline_kwh` (ml q50 counterfactual); NaN/imputed hours never count.
2. **Segments**: maximal runs of consecutive hours with the same official day part (one workday 08–17, one night 23–04, one weekend/holiday block …). Single hourly flags are never reported.
3. **Noise** per day part = robust MAD of day-to-day *differences* of segment mean residuals / √2 (insensitive to multi-week blocks), scaled by √(typical hours / segment hours).
4. **Runs** (hysteresis): start/continue on z ≥ 1.5, ≥ 1 weak positive segment may be bridged, then trimmed to the first/last segment with z ≥ 3 and ≥ 5 % above baseline → tight window. Accepted if ≥ 2 strong segments (or one with z ≥ 5), ≥ 5 % mean excess, ≥ 0.05 % of total energy.
5. **kWh** = signed Σ(actual − reference) over the run's valid hours (negatives included, not inflated).
6. **Day part**: the run's own part; ≥ 3 different parts overlapping in time → `bütün gün`.
7. **Rule detector (model-independent)**: non-working-day hours vs the median of measured workday-night hours within ±7 days (both unoccupied). A model fitted on the whole period absorbs a waste that lasts all season; this rule cannot. Reported with low confidence.
8. Same day part + ≥ 50 % overlap → keep the larger row only (no double counting). Rank by kWh, ≤ 25 rows.

Noise scale σ (kWh/h, typical segment): model/axşam 1.87, model/gecə 1.91, model/iş saatları 10.73, model/qeyri-iş günü 0.44, model/səhər tezdən 1.63, rule/qeyri-iş günü 0.86

## Findings on `Dataset_2025_ENERGY_AI_HACKATHON_v2.xlsx` — 16 rows, Σ 94,184 kWh (7.8% of 1,199,913 kWh)

| # | Start | End | Day part | kWh | Category | Conf. | Chart |
|---|---|---|---|---|---|---|---|
| 1 | 2025-06-23 08:00 | 2025-07-16 17:59 | iş saatları | 23,130 | İş saatlarında soyutma israfı | yüksək | [html](figures/anomaly_finding_01.html) |
| 2 | 2025-08-25 08:00 | 2025-09-26 17:59 | iş saatları | 20,390 | İş saatlarında soyutma israfı | yüksək | [html](figures/anomaly_finding_02.html) |
| 3 | 2025-04-08 08:00 | 2025-05-06 17:59 | iş saatları | 13,207 | Keçid mövsümündə HVAC israfı | yüksək | [html](figures/anomaly_finding_03.html) |
| 4 | 2025-11-12 08:00 | 2025-11-28 17:59 | iş saatları | 8,707 | İş saatlarında isitmə israfı | yüksək | [html](figures/anomaly_finding_04.html) |
| 5 | 2025-01-16 08:00 | 2025-01-31 17:59 | iş saatları | 6,572 | İş saatlarında isitmə israfı | yüksək | [html](figures/anomaly_finding_05.html) |
| 6 | 2025-08-12 08:00 | 2025-08-20 17:59 | iş saatları | 4,786 | İş saatlarında soyutma israfı | yüksək | [html](figures/anomaly_finding_06.html) |
| 7 | 2025-03-01 00:00 | 2025-04-01 23:59 | qeyri-iş günü | 3,551 | Qeyri-iş günü israfı | aşağı | [html](figures/anomaly_finding_07.html) |
| 8 | 2025-06-06 00:00 | 2025-06-29 23:59 | qeyri-iş günü | 2,541 | Qeyri-iş günü israfı | aşağı | [html](figures/anomaly_finding_08.html) |
| 9 | 2025-11-01 00:00 | 2025-11-30 23:59 | qeyri-iş günü | 1,968 | Qeyri-iş günü israfı | aşağı | [html](figures/anomaly_finding_09.html) |
| 10 | 2025-08-02 00:00 | 2025-08-31 23:59 | qeyri-iş günü | 1,766 | Qeyri-iş günü israfı | aşağı | [html](figures/anomaly_finding_10.html) |
| 11 | 2025-07-05 00:00 | 2025-07-27 23:59 | qeyri-iş günü | 1,739 | Qeyri-iş günü israfı | aşağı | [html](figures/anomaly_finding_11.html) |
| 12 | 2025-05-03 00:00 | 2025-06-01 23:59 | qeyri-iş günü | 1,585 | Qeyri-iş günü israfı | aşağı | [html](figures/anomaly_finding_12.html) |
| 13 | 2025-11-04 08:00 | 2025-11-06 17:59 | iş saatları | 1,178 | İş saatlarında isitmə israfı | orta | [html](figures/anomaly_finding_13.html) |
| 14 | 2025-10-04 00:00 | 2025-10-26 23:59 | qeyri-iş günü | 1,086 | Qeyri-iş günü israfı | aşağı | [html](figures/anomaly_finding_14.html) |
| 15 | 2025-09-06 00:00 | 2025-09-28 23:59 | qeyri-iş günü | 1,002 | Qeyri-iş günü israfı | aşağı | [html](figures/anomaly_finding_15.html) |
| 16 | 2025-04-05 00:00 | 2025-04-27 23:59 | qeyri-iş günü | 976 | Qeyri-iş günü israfı | aşağı | [html](figures/anomaly_finding_16.html) |

### Evidence and cause per row
1. **İş saatlarında soyutma israfı** — Faktiki orta 599 vs baza 463 kVt·saat/saat (+29%); 17 iş günü, 170 saat; 17 seqment > 3σ (maks z=18); ən böyük artım saat 17:00 (+173); doluluq 1117 (adi 1120); oxşar temperaturlu günlərlə yoxlama: +23347 kVt·saat.  
   *Səbəb:* Mərkəzi çiller və VRF soyutma: soyutma yükü eyni temperaturlu günlərdən yüksəkdir — kondensatorun çirklənməsi, setpoint sürüşməsi və ya çillerlərin artıq sayda işləməsi ehtimalı.  
   *Tövsiyə:* Çiller/VRF setpoint və ardıcıllıq qrafikini yoxlayın, kondensatoru təmizləyin, kVt/ton göstəricisini həftəlik izləyin.
2. **İş saatlarında soyutma israfı** — Faktiki orta 405 vs baza 323 kVt·saat/saat (+25%); 25 iş günü, 250 saat; 25 seqment > 3σ (maks z=12); ən böyük artım saat 12:00 (+92); doluluq 1123 (adi 1120); oxşar temperaturlu günlərlə yoxlama: +18166 kVt·saat.  
   *Səbəb:* Mərkəzi çiller və VRF soyutma: soyutma yükü eyni temperaturlu günlərdən yüksəkdir — kondensatorun çirklənməsi, setpoint sürüşməsi və ya çillerlərin artıq sayda işləməsi ehtimalı.  
   *Tövsiyə:* Çiller/VRF setpoint və ardıcıllıq qrafikini yoxlayın, kondensatoru təmizləyin, kVt/ton göstəricisini həftəlik izləyin.
3. **Keçid mövsümündə HVAC israfı** — Faktiki orta 331 vs baza 268 kVt·saat/saat (+23%); 21 iş günü, 210 saat; 19 seqment > 3σ (maks z=11); ən böyük artım saat 15:00 (+84); doluluq 1119 (adi 1120); oxşar temperaturlu günlərlə yoxlama: +12925 kVt·saat.  
   *Səbəb:* AHU ventilyasiyası və VAV: isitmə/soyutma lazım olmayan temperaturda AHU tam hava sərfi ilə və ya eyni vaxtda isitmə və soyutma rejimində işləyir.  
   *Tövsiyə:* AHU/VAV rejimini (economizer, minimal hava sərfi) və isitmə-soyutma kilidini yoxlayın.
4. **İş saatlarında isitmə israfı** — Faktiki orta 343 vs baza 277 kVt·saat/saat (+24%); 13 iş günü, 130 saat; 10 seqment > 3σ (maks z=11); ən böyük artım saat 09:00 (+91); doluluq 1119 (adi 1120); oxşar temperaturlu günlərlə yoxlama: +8573 kVt·saat.  
   *Səbəb:* Fərdi elektrik qızdırıcıları və rozetkalar / Mərkəzi isitmə: qazanxana və nasoslar: səhər işə gəlişdə fərdi qızdırıcılar və isitmə nasosları normadan artıq işləyir.  
   *Tövsiyə:* Mərkəzi isitmənin səhər əvvəlcədən qızdırma qrafikini düzəldin, fərdi qızdırıcılara taymerli rozetka qoyun.
5. **İş saatlarında isitmə israfı** — Faktiki orta 399 vs baza 339 kVt·saat/saat (+18%); 11 iş günü, 110 saat; 10 seqment > 3σ (maks z=8); ən böyük artım saat 09:00 (+97); doluluq 1129 (adi 1120); oxşar temperaturlu günlərlə yoxlama: +6630 kVt·saat.  
   *Səbəb:* Fərdi elektrik qızdırıcıları və rozetkalar / Mərkəzi isitmə: qazanxana və nasoslar: səhər işə gəlişdə fərdi qızdırıcılar və isitmə nasosları normadan artıq işləyir.  
   *Tövsiyə:* Mərkəzi isitmənin səhər əvvəlcədən qızdırma qrafikini düzəldin, fərdi qızdırıcılara taymerli rozetka qoyun.
6. **İş saatlarında soyutma israfı** — Faktiki orta 494 vs baza 426 kVt·saat/saat (+16%); 7 iş günü, 70 saat; 7 seqment > 3σ (maks z=8); ən böyük artım saat 15:00 (+102); doluluq 1112 (adi 1120); oxşar temperaturlu günlərlə yoxlama: +4413 kVt·saat.  
   *Səbəb:* Mərkəzi çiller və VRF soyutma: soyutma yükü eyni temperaturlu günlərdən yüksəkdir — kondensatorun çirklənməsi, setpoint sürüşməsi və ya çillerlərin artıq sayda işləməsi ehtimalı.  
   *Tövsiyə:* Çiller/VRF setpoint və ardıcıllıq qrafikini yoxlayın, kondensatoru təmizləyin, kVt/ton göstəricisini həftəlik izləyin.
7. **Qeyri-iş günü israfı** — Faktiki orta 45 vs baza 37 kVt·saat/saat (+22%); 18 qeyri-iş günü, 432 saat; 5 seqment > 3σ (maks z=20); doluluq 4 (adi 4); 2025-03-01→2025-11-30 davamlı nümunəsinin 1/9 hissəsi (cəmi 16,213 kVt·saat); baza = ±7 gün iş günü gecələrinin medianı (bina boş); aşağı etibarlılıq: struktur nümunə, aylarla sabit — ML bazası onu normal sayır, yalnız qayda ilə görünür.  
   *Səbəb:* AHU ventilyasiyası və VAV / Mərkəzi çiller və VRF soyutma: qeyri-iş günlərində HVAC və ya işıqlandırma iş günü gecəsi səviyyəsinə endirilmir (bina boşdur).  
   *Tövsiyə:* Həftəsonu/bayram üçün ayrıca BMS təqvimi qurun, növbətçi zonaları ayrıca idarə edin.
8. **Qeyri-iş günü israfı** — Faktiki orta 45 vs baza 36 kVt·saat/saat (+24%); 12 qeyri-iş günü, 288 saat; 5 seqment > 3σ (maks z=14); doluluq 4 (adi 4); 2025-03-01→2025-11-30 davamlı nümunəsinin 4/9 hissəsi (cəmi 16,213 kVt·saat); baza = ±7 gün iş günü gecələrinin medianı (bina boş); aşağı etibarlılıq: struktur nümunə, aylarla sabit — ML bazası onu normal sayır, yalnız qayda ilə görünür.  
   *Səbəb:* AHU ventilyasiyası və VAV / Mərkəzi çiller və VRF soyutma: qeyri-iş günlərində HVAC və ya işıqlandırma iş günü gecəsi səviyyəsinə endirilmir (bina boşdur).  
   *Tövsiyə:* Həftəsonu/bayram üçün ayrıca BMS təqvimi qurun, növbətçi zonaları ayrıca idarə edin.
9. **Qeyri-iş günü israfı** — Faktiki orta 47 vs baza 40 kVt·saat/saat (+17%); 12 qeyri-iş günü, 288 saat; 5 seqment > 3σ (maks z=10); doluluq 4 (adi 4); 2025-03-01→2025-11-30 davamlı nümunəsinin 9/9 hissəsi (cəmi 16,213 kVt·saat); baza = ±7 gün iş günü gecələrinin medianı (bina boş); aşağı etibarlılıq: struktur nümunə, aylarla sabit — ML bazası onu normal sayır, yalnız qayda ilə görünür.  
   *Səbəb:* AHU ventilyasiyası və VAV / Mərkəzi çiller və VRF soyutma: qeyri-iş günlərində HVAC və ya işıqlandırma iş günü gecəsi səviyyəsinə endirilmir (bina boşdur).  
   *Tövsiyə:* Həftəsonu/bayram üçün ayrıca BMS təqvimi qurun, növbətçi zonaları ayrıca idarə edin.
10. **Qeyri-iş günü israfı** — Faktiki orta 45 vs baza 37 kVt·saat/saat (+20%); 10 qeyri-iş günü, 240 saat; 5 seqment > 3σ (maks z=10); doluluq 4 (adi 4); 2025-03-01→2025-11-30 davamlı nümunəsinin 6/9 hissəsi (cəmi 16,213 kVt·saat); baza = ±7 gün iş günü gecələrinin medianı (bina boş); aşağı etibarlılıq: struktur nümunə, aylarla sabit — ML bazası onu normal sayır, yalnız qayda ilə görünür.  
   *Səbəb:* AHU ventilyasiyası və VAV / Mərkəzi çiller və VRF soyutma: qeyri-iş günlərində HVAC və ya işıqlandırma iş günü gecəsi səviyyəsinə endirilmir (bina boşdur).  
   *Tövsiyə:* Həftəsonu/bayram üçün ayrıca BMS təqvimi qurun, növbətçi zonaları ayrıca idarə edin.
11. **Qeyri-iş günü israfı** — Faktiki orta 47 vs baza 38 kVt·saat/saat (+24%); 8 qeyri-iş günü, 192 saat; 4 seqment > 3σ (maks z=11); doluluq 4 (adi 4); 2025-03-01→2025-11-30 davamlı nümunəsinin 5/9 hissəsi (cəmi 16,213 kVt·saat); baza = ±7 gün iş günü gecələrinin medianı (bina boş); aşağı etibarlılıq: struktur nümunə, aylarla sabit — ML bazası onu normal sayır, yalnız qayda ilə görünür.  
   *Səbəb:* AHU ventilyasiyası və VAV / Mərkəzi çiller və VRF soyutma: qeyri-iş günlərində HVAC və ya işıqlandırma iş günü gecəsi səviyyəsinə endirilmir (bina boşdur).  
   *Tövsiyə:* Həftəsonu/bayram üçün ayrıca BMS təqvimi qurun, növbətçi zonaları ayrıca idarə edin.
12. **Qeyri-iş günü israfı** — Faktiki orta 43 vs baza 37 kVt·saat/saat (+15%); 12 qeyri-iş günü, 288 saat; 6 seqment > 3σ (maks z=8); doluluq 4 (adi 4); 2025-03-01→2025-11-30 davamlı nümunəsinin 3/9 hissəsi (cəmi 16,213 kVt·saat); baza = ±7 gün iş günü gecələrinin medianı (bina boş); aşağı etibarlılıq: struktur nümunə, aylarla sabit — ML bazası onu normal sayır, yalnız qayda ilə görünür.  
   *Səbəb:* AHU ventilyasiyası və VAV / Mərkəzi çiller və VRF soyutma: qeyri-iş günlərində HVAC və ya işıqlandırma iş günü gecəsi səviyyəsinə endirilmir (bina boşdur).  
   *Tövsiyə:* Həftəsonu/bayram üçün ayrıca BMS təqvimi qurun, növbətçi zonaları ayrıca idarə edin.
13. **İş saatlarında isitmə israfı** — Faktiki orta 307 vs baza 268 kVt·saat/saat (+15%); 3 iş günü, 30 saat; 3 seqment > 3σ (maks z=4); ən böyük artım saat 12:00 (+73); doluluq 1122 (adi 1120); oxşar temperaturlu günlərlə yoxlama: +1082 kVt·saat.  
   *Səbəb:* Fərdi elektrik qızdırıcıları və rozetkalar / Mərkəzi isitmə: qazanxana və nasoslar: səhər işə gəlişdə fərdi qızdırıcılar və isitmə nasosları normadan artıq işləyir.  
   *Tövsiyə:* Mərkəzi isitmənin səhər əvvəlcədən qızdırma qrafikini düzəldin, fərdi qızdırıcılara taymerli rozetka qoyun.
14. **Qeyri-iş günü israfı** — Faktiki orta 42 vs baza 36 kVt·saat/saat (+16%); 8 qeyri-iş günü, 192 saat; 4 seqment > 3σ (maks z=7); doluluq 4 (adi 4); 2025-03-01→2025-11-30 davamlı nümunəsinin 8/9 hissəsi (cəmi 16,213 kVt·saat); baza = ±7 gün iş günü gecələrinin medianı (bina boş); aşağı etibarlılıq: struktur nümunə, aylarla sabit — ML bazası onu normal sayır, yalnız qayda ilə görünür.  
   *Səbəb:* AHU ventilyasiyası və VAV / Mərkəzi çiller və VRF soyutma: qeyri-iş günlərində HVAC və ya işıqlandırma iş günü gecəsi səviyyəsinə endirilmir (bina boşdur).  
   *Tövsiyə:* Həftəsonu/bayram üçün ayrıca BMS təqvimi qurun, növbətçi zonaları ayrıca idarə edin.
15. **Qeyri-iş günü israfı** — Faktiki orta 42 vs baza 36 kVt·saat/saat (+14%); 8 qeyri-iş günü, 192 saat; 4 seqment > 3σ (maks z=7); doluluq 4 (adi 4); 2025-03-01→2025-11-30 davamlı nümunəsinin 7/9 hissəsi (cəmi 16,213 kVt·saat); baza = ±7 gün iş günü gecələrinin medianı (bina boş); aşağı etibarlılıq: struktur nümunə, aylarla sabit — ML bazası onu normal sayır, yalnız qayda ilə görünür.  
   *Səbəb:* AHU ventilyasiyası və VAV / Mərkəzi çiller və VRF soyutma: qeyri-iş günlərində HVAC və ya işıqlandırma iş günü gecəsi səviyyəsinə endirilmir (bina boşdur).  
   *Tövsiyə:* Həftəsonu/bayram üçün ayrıca BMS təqvimi qurun, növbətçi zonaları ayrıca idarə edin.
16. **Qeyri-iş günü israfı** — Faktiki orta 41 vs baza 36 kVt·saat/saat (+14%); 8 qeyri-iş günü, 192 saat; 4 seqment > 3σ (maks z=7); doluluq 4 (adi 4); 2025-03-01→2025-11-30 davamlı nümunəsinin 2/9 hissəsi (cəmi 16,213 kVt·saat); baza = ±7 gün iş günü gecələrinin medianı (bina boş); aşağı etibarlılıq: struktur nümunə, aylarla sabit — ML bazası onu normal sayır, yalnız qayda ilə görünür.  
   *Səbəb:* AHU ventilyasiyası və VAV / Mərkəzi çiller və VRF soyutma: qeyri-iş günlərində HVAC və ya işıqlandırma iş günü gecəsi səviyyəsinə endirilmir (bina boşdur).  
   *Tövsiyə:* Həftəsonu/bayram üçün ayrıca BMS təqvimi qurun, növbətçi zonaları ayrıca idarə edin.

## Cross-check against the independent EDA reference (`reports/eda_numbers.json`)
EDA = temperature-matched median of clean days (agent `data`), not the ml model. Scoring proxy: kWh ratio within 0.7–1.3, window ratio ≤ 2.

| EDA window | EDA kWh | our row | our kWh | ratio | window ratio |
|---|---|---|---|---|---|
| 2025-06-23 → 2025-07-16 | 23,822 | #1 2025-06-23 → 2025-07-16 | 23,130 | 0.97 | 0.98 |
| 2025-08-25 → 2025-09-26 | 16,989 | #2 2025-08-25 → 2025-09-26 | 20,390 | 1.20 | 0.98 |
| 2025-04-07 → 2025-04-28 | 10,400 | #3 2025-04-08 → 2025-05-06 | 13,207 | 1.27 | 1.29 |
| 2025-11-12 → 2025-11-28 | 7,658 | #4 2025-11-12 → 2025-11-28 | 8,707 | 1.14 | 0.97 |
| 2025-01-21 → 2025-01-31 | 6,166 | #5 2025-01-16 → 2025-01-31 | 6,572 | 1.07 | 1.40 |
| 2025-08-13 → 2025-08-20 | 3,670 | #6 2025-08-12 → 2025-08-20 | 4,786 | 1.30 | 1.05 |
| 2025-04-29 → 2025-05-06 | 2,125 | #3 2025-04-08 → 2025-05-06 | 13,207 | 6.22 | 3.55 |
| 2025-11-04 → 2025-11-06 | 1,136 | #13 2025-11-04 → 2025-11-06 | 1,178 | 1.04 | 0.81 |
| 2025-01-15 → 2025-01-16 | 960 | #5 2025-01-16 → 2025-01-31 | 6,572 | 6.85 | 7.71 |

EDA lists low-confidence tails/lead-ins (e.g. a block's tail or a 2-day lead-in) as separate candidates; where our run absorbs them, the same row appears twice above and its ratio for the small candidate is meaningless — compare the row with the sum of the EDA windows it covers.

## Notes / limits
- The non-working-day row (rule) has a different reference (workday nights). In Dec–Feb the two are equal, in Mar–Nov non-working days run +5…12 kWh/h higher with the same 2–6 people present. Runs longer than 45 days are reported as calendar-month pieces (`split_long_days`): the scorer merges split pieces of one finding, while one 9-month row would fail the ≤ 2× window rule against a shorter true episode. Low confidence because it is structural (constant for months) and only the rule sees it.
- Work-hour blocks show the expected temperature signature (cooling in summer, heating in winter, AHU/simultaneous heat-cool at 13–18 °C), which drives the cause wording; the meter cannot prove the cause.
- Thresholds live in `src/anomaly/domain_rules.py::DEFAULT_CONFIG` and can be overridden through the pipeline config `rule_thresholds`.
