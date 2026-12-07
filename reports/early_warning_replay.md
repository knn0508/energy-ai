# "Israf gözətçisi" fərziyyəsinin real kodla yoxlanması (expanding-window replay)

Kod: `src/pipeline/replay.py` · testlər: `tests/test_pipeline_unit.py -k replay` · fayl: 2025 sayğac datası (8 760 saat).

## Sual
`docs/SLAYD_PLANI.md` fərz edir: xəbərdarlıq blokun **3-cü yüksək iş günündə** gəlir, qarşısı alınan =
Σ blokun kVt·saatı × (1 − 3 / blokun iş günü sayı) = **62 524 kVt·saat (≈ 80 %)**. Real detektor bunu təsdiq edirmi?

## Metod (necə ölçülüb)
1. Baza modeli **bir dəfə bütün fayl üzərində** öyrədilir (`fit_and_predict`) → hər saat üçün `baseline_kwh/upper_kwh`.
2. **Final tapıntılar** = `src.anomaly.generate_findings` bütün `pred` üzərində (7 adi blok + 1 `struktur` sətri).
3. Hər kəsim günü D üçün (D-nin sonu, 23:59) detektor yenidən işlədilir, yalnız `timestamp ≤ D` saatları ilə.
   Qismən sətir final blokla **vaxtca kəsişir və eyni günün hissəsini** daşıyırsa, blok üçün "həyəcan"dır; ilk belə D = **həyəcan tarixi**.
   Birinci kəsim günü: faylın 8-ci günü (7 gün tarixçə); 358 kəsim.
4. Blok üzrə: *yüksək iş günü* = blok saatlarının ≥ 50 %-i `upper_kwh`-dan yuxarıdır; **gecikmə** = blokun başlanğıcından
   həyəcan gününə qədər (daxil) yüksək iş günlərinin sayı. **Qarşısı alınan kVt·saat** = blokun kVt·saatı × (həyəcan
   günündən SONRAKI saatların işarəli qalığının payı), yəni problem həyəcandan sonrakı gündən düzəlir (`--response-days` ilə gecikdirmək olar).
5. **Yalançı həyəcan** = heç bir final bloka düşməyən qismən sətir (epizodlara yığılıb). Sonradan `struktur` çıxan sətrin
   erkən versiyaları yalançı sayılmır, ayrıca göstərilir.

## Nəticə (günlük kəsim, `response_days=0`)
| Blok | kVt·saat | Etibar | İş günü | Həyəcan tarixi | Gecikmə (təq. gün / yüksək iş günü) | Həyəcanda sətir kVt·saat | Qarşısı alınan (replay) | Slayd düsturu |
|---|---|---|---|---|---|---|---|---|
| 01-16 → 01-31 | 6 572 | yüksək | 11 | 01-22 | 6 / **3** | 1 861 | 4 710 (72 %) | 4 780 |
| 04-08 → 05-06 | 13 207 | yüksək | 21 | 04-09 | 1 / **2** | 916 | 12 291 (93 %) | 11 320 |
| 06-23 → 07-16 | 23 130 | yüksək | 17 | 06-23 | 0 / **1** | 904 | 22 226 (96 %) | 19 048 |
| 08-12 → 08-20 | 4 786 | yüksək | 7 | 08-13 | 1 / **2** | 910 | 3 876 (81 %) | 2 735 |
| 08-25 → 09-26 | 20 390 | yüksək | 25 | 08-25 | 0 / **1** | 653 | 19 737 (97 %) | 17 943 |
| 11-04 → 11-06 | 1 178 | orta | 3 | 11-05 | 1 / **2** | 713 | 465 (40 %) | 0 |
| 11-12 → 11-28 | 8 707 | yüksək | 13 | 11-12 | 0 / **1** | 916 | 7 791 (89 %) | 6 698 |
| **Cəmi** | **77 970** | | | | median **2** (1–3) | | **71 097 (91,2 %)** | **62 524 (80,2 %)** |

(Tarixlər 2025; qapalı yoxlama: slayd düsturu 62 524 kVt·saatı eyni blok cədvəlindən təkrarlayır.)

**Nəticə:** 7 blokun 7-si erkən tutulur; detektor 3-cü yox, **1–3-cü yüksək iş günündə** (median 2) həyəcan verir, çünki
böyük bloklar (+15…+29 %) tək gündə də seçilir. Bu, slayd fərziyyəsindən **mühafizəkardır**: replay 71 097 kVt·saat
(91 %) verir, fərziyyə 62 524 (80 %); fərq +8 573 kVt·saat. Ən qısa blok (3 gün, 1 178 kVt·saat) slayd düsturunda 0 verir,
replay-də 2-ci gündə tutulur (465 kVt·saat).

## Həssaslıq (eyni kod, eyni fayl)
| Ssenari | Qarşısı alınan | Pay |
|---|---|---|
| Həyəcandan sonrakı gündən düzəlir (əsas) | 71 097 | 91,2 % |
| 1 gün cavab gecikməsi | 65 914 | 84,5 % |
| **2 gün gecikmə** | 61 367 | **78,7 %** (slayd 62 524-dən aşağı) |
| 3 gün gecikmə | 60 836 | 78,0 % |
| 5 gün gecikmə | 55 144 | 70,7 % |
| Həftəlik kəsim (7 gündə bir) | 67 919 | 87,1 % |

Bu cədvəl oflayn replay-dir (gecikmə təqvim günü ilə); slayd rəqəmi üçün aşağıdakı "Slayd üçün təklif" bölməsinə baxın.
Slayd düsturunun ≈ 80 %-i burada yalnız həyəcandan sonra **≈ 2 gün ərzində** düzəliş edilərsə qorunur; replay-nin 91 %-i
"növbəti gün düzəlir" fərziyyəsinə söykənir və cavab müddəti ölçülməyib (bu, binadakı prosesdən asılıdır, datadan yox).
Həftəlik yoxlama da fərziyyədən yaxşı nəticə verir.

## Yalançı həyəcanlar (final blokdan kənar)
- 358 kəsim gününün **3-də (0,84 %)** ən azı bir yalançı sətir var — **1 epizod**: 2025-01-09 iş saatları, 281 kVt·saat,
  həyəcan 01-09 → 01-14 (3 kəsim), sonra final nəticədə yoxdur. Həftəlik kəsimdə 0 epizod.
- `struktur` (qeyri-iş günü, final 16 554 kVt·saat): erkən versiyası ilk dəfə **2025-03-15**-də adi sətir kimi çıxır
  və final-da `struktur` kimi ayrılır. Canlı rejimdə bu sətir aylarla "həyəcan" kimi görünə bilərdi; ayrı təsnif
  (hadisəsiz sabit fərq → tövsiyə) vaxt tələb edir. Yalançı saymadım, amma bu, real məhdudiyyətdir.

## Məhdudiyyətlər (dürüst)
- **Sızma (sonradan QA ölçüb):** bu replay-də baza modeli bütün fayl üzərində bir dəfə öyrədilib, yəni erkən günlərin
  bazası sonrakı datadan öyrənilib. QA hər kəsimdə yalnız keçmiş data ilə yenidən öyrədərək təkrar edib
  (`python -m scripts.synth.replay_online -i <fayl>`, `reports/validation_report.md` §7.1; mən özüm işlətməmişəm):
  **67 821 kVt·saat (87,0 %)** (bu hesabatdakı 91,2 % əvəzinə), 7/7 blok; gecikmə 3 blokda 0 gün, 3 blokda 2 gün,
  yanvar blokunda 8 gün (tarixçə az); 3 günlük blok yalnız son günündə tutulur → 0 kVt·saat. Onlayn **yalançı
  həyəcanlar ölçülməyib** (yoxlama yalnız final blokların içindəki kəsimlərdə aparılıb) — 3/358 yalnız oflayn rəqəmdir.
- **Dairəvilik:** "final blok" detektorun öz çıxışıdır, əsl (injeksiya edilməmiş) həqiqət yox. Final bloklar gec
  başlayıbsa/bitibsə gecikmə və pay həmin sərhədlərə nisbətəndir. Real blokların həqiqi başlanğıcı bilinmir.
- **7 blok, 1 bina, 1 il** — statistik güc zəifdir; median 2 gün bir nümunədir, zəmanət yox.
- Detektor dondurulub (`src/anomaly`); nəticə onun cari versiyasınındır.
- "Yüksək iş günü" təyini (blok saatlarının ≥ 50 %-i `upper_kwh`-dan yuxarı) mənim seçimimdir; 75 %-lə median gecikmə 1-dir
  (qarşısı alınan kVt·saat dəyişmir, çünki o saatlardan hesablanır).
- Qarşısı alınan = işarəli qalıq payı × tapıntının kVt·saatı; qaydalar əsasında yaranan sətirlərdə baza fərqli ola bilər (təxmini).
- Gələn il blokların oxşar say/uzunluqda təkrarlanması fərziyyəsi (slayd fərziyyə 3) bu yoxlamada **yoxlanmayıb**.

## Slayd üçün təklif
Bu hesabatın əvvəlki "≈ 80 %" təklifi **ləğv edilib**. Qüvvədə olan mətn `docs/SLAYD_PLANI.md`-dədir; başlıq rəqəmi:

> **Düzəliş 2 iş günü ərzində olarsa, artıq istehlakın ən azı 70 %-nin qarşısı alınır.**

QA-nın sızmasız (hər kəsimdə yalnız keçmiş data) ölçməsi, `reports/validation_report.md` §7.1 (mən özüm işlətməmişəm):

| Reaksiya müddəti | Qarşısı alınan |
|---|---|
| 2 **iş** günü (başlığın əsası) | 58 307 kVt·saat (74,8 %) |
| 2 təqvim günü | 61 367 kVt·saat (78,7 %) |
| 3 iş günü | 53 441 kVt·saat (68,5 %) |

"Ən azı 70 %" şərtsiz deyilməməlidir: 3 iş günündə 68,5 %-ə düşür. Bina B.e.–Cümə işlədiyi üçün iş günü əsas götürülüb.

## Necə təkrar etmək
```bash
python -m src.pipeline.replay --input data/raw/Dataset_2025_ENERGY_AI_HACKATHON_v2.xlsx              # günlük, ≈ 25–30 s
python -m src.pipeline.replay -i <fayl> --step 7                                                      # həftəlik
python -m src.pipeline.replay -i <fayl> --response-days 2                                             # cavab gecikməsi
python -m pytest -q tests/test_pipeline_unit.py -k replay
```
Ölçülmüş icra müddəti (20 nüvə, 8 işçi proses): günlük replay 25,6–31,4 s (bütün hesab daxil deyil, yalnız replay).
