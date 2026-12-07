# Slayd planı (7 slayd) — QARALAMA (owner: orchestrator)

Rəqəmlərin mənbəyi: `python run_pipeline.py --input data/raw/Dataset_2025_ENERGY_AI_HACKATHON_v2.xlsx --output findings.xlsx`
(main, anomaly v5). **Hakaton günü slaydlarda canlı ekrandakı / yeni faylın rəqəmləri yazılır, bu cədvəlin yox.**
Qiymətləndirmə çəkiləri: tapıntı 20 · texniki işləklik 20 · **qənaət 25** · **tətbiq 20** · innovasiya 10 · təqdimat 5.

## İdeya (Addım 2): "Israf gözətçisi" (Waste Watchdog)
Eyni əks-faktiki baza modeli (bu bina bu saatda, bu temperaturda, bu qədər insanla nə qədər işlətməli idi?) sayğac
məlumatı gəldikcə hər gün işləyir. Ardıcıl **3 yüksək iş günü** (hər biri adi gündəlik dəyişmənin 3 qatından çox)
→ xəbərdarlıq: günün hissəsi + təxmini kVt·saat + ehtimal olunan avadanlıq qrupu + tövsiyə.
İsraf "ilin sonunda hesabatda" yox, **3-cü gündə** tapılır; 2025-də bloklar 3–25 iş günü davam edib (ən qısası 3 gün, orta etibarlılıq; 3-cü gün qaydası onda 0 kVt·saat qənaət edir).
Yenilik: (a) baza özü israfı "normal" öyrənməsin deyə robust (gün səviyyəsində təmizlənən) fit;
(b) üç müstəqil yoxlama (model, oxşar-temperaturlu günlər, EDA) eyni kVt·saatı verir; (c) hər xəbərdarlıq
rəsmi "günün hissəsi" ilə və insan sayının normal olduğunu göstərən sübutla gəlir; (d) sabit (hadisəsiz) fərq
tapıntı yox, BMS təqvim tövsiyəsi kimi ayrılır (saxta qənaət şişirtməsi yoxdur).

## Qənaət (Addım 4) — hesablama və fərziyyələr
| Kəmiyyət | Dəyər | Mənbə |
|---|---|---|
| İsraf (2025, struktur xaric) | 77 970 kVt·saat = 6.5 % | pipeline `summary.waste_kwh` |
| Pul qarşılığı | 9 746 AZN/il (0.125 AZN/kVt·saat) | tarif **təsdiq gözləyir** (Sənan) |
| Gözətçi ilə qarşısı alınan (mühafizəkar başlıq rəqəmi) | **≈ 62 500 kVt·saat (80 %) ≈ 7 800 AZN/il** | düstur: 3-cü gün xəbərdarlığı |
| Real replay (7/7 blok 1–3-cü yüksək iş günündə tutulur, median 2) | 71 097 kVt·saat (91 %) — problem xəbərdarlıqdan sonrakı gün düzəlsə; 61 367 (79 %) — 2 gün gecikmə ilə; 55 144 (71 %) — 5 gün | `python -m src.pipeline.replay -i <fayl>`; QA/orkestrator təkrar edib |
| Ayrıca struktur tövsiyə (qeyri-iş günü) | ≤ 16 554 kVt·saat/il | `summary.structural_kwh`, tapıntı deyil, qənaətə daxil deyil |

Qarşısı alınan = Σ blokun kVt·saatı × (1 − 3 / blokun iş günü sayı). Fərziyyələr: (1) xəbərdarlıq blokun 3-cü
yüksək iş günündə verilir; (2) problem həmin gün/ertəsi gün düzəldilir; (3) 2025 blokları gələn ildə oxşar sayda
və uzunluqda təkrarlanır. **Yoxlandı (reports/early_warning_replay.md):** real detektor 3-cü yox, 1–3-cü yüksək iş günündə xəbərdarlıq verir; yalançı xəbərdarlıq
358 kəsim gününün 0,84 %-i (1 epizod). "≈ 80 %" rəqəmi xəbərdarlıqdan sonra ≈ 2 gün ərzində düzəliş olunduqda qorunur.
**Dürüst qeydlər (slayd 7):** (a) əsas replay-də baza bütün fayl üzərində öyrədilib; QA sızmasız versiyanı ölçüb (hər kəsimdə yalnız keçmiş data): 87 % (67 821 kVt·saat), 7/7 blok, yanvar blokunda gecikmə 8 gün — canlı rejimdə yalançı xəbərdarlıqlar ölçülməyib;
(b) "həqiqi blok" detektorun öz çıxışıdır (dairəvilik); (c) 7 blok, 1 bina, 1 il — median 2 gün zəmanət deyil;
(d) sabit qeyri-iş günü fərqi canlı rejimdə mart ayından "xəbərdarlıq" kimi görünərdi — ona görə struktur tövsiyə kimi ayrılır.

## Slaydlar
| # | Mövzu | Məzmun (qısa) | Sübut mənbəyi |
|---|---|---|---|
| 1 | Problem | 7 israf bloku, hamısı iş günü iş saatlarında, +15…+29 %; ən böyüyü 23 iyun–16 iyul, 23.1 MVt·saat (çiller). Gecə, axşam və həftəsonu üzrə israf HADİSƏSİ yoxdur; yalnız sabit struktur fərq var (qeyri-iş günü 44 vs 37 kVt·saat/saat, ayrıca BMS təqvim tövsiyəsi). | `findings.xlsx` |
| 2 | Sübut | Faktiki vs baza qrafiki; insan sayı normal (1117 vs 1120) → insan izah etmir; 3 müstəqil üsul 0.9–1.3 qat daxilində; model (israfsız saatlarda, ay-ay çarpaz yoxlama): CV(RMSE) 15.0 %, NMBE −2.0 % (ASHRAE 14 hədləri 30 %/±10 %); BÜTÜN saatlarda 25.7 % / +5.5 % — fərq israfın özüdür. | `reports/model_performance.md`, `eda_report.md` |
| 3 | İdeya | Israf gözətçisi (yuxarıda): 3 gün vs 3–4 həftə. Yenilik: robust baza, 3 yoxlama, sübutlu xəbərdarlıq, struktur ≠ hadisə. | bu sənəd |
| 4 | Prototip | Canlı: yeni fayl → 20 s-dən az → tapıntılar → drill-down → qənaət → XLSX. | `reports/demo_script.md` |
| 5 | Qənaət | Cədvəl yuxarıda; fərziyyələr açıq; AZN tarifi mənbə ilə. | `summary`, `assumptions_text` |
| 6 | Tətbiq | Yalnız saatlıq sayğac + temperatur lazımdır (insan sayı ixtiyari); 14 fərqli fayl formatı variantı sınaqdan keçib; bir əmr; digər dövlət binaları üçün eyni kod. | `tests/test_e2e_unseen.py` |
| 7 | Məhdudiyyətlər | Səbəb sayğacdan sübut olunmur (fərziyyə); ilin çox hissəsini tutan israf "normal" öyrənilir; qısa fayllarda rəqəm aşağı hədddir; ən aşağı aşkarlanan +12–17 %; özümüzün görünməmiş süni sınağında (60 hadisə, bir kor raund, ±8 bal dəyişkənlik) təxminən 90 % tapılma və kVt·saat uyğunluğu — rəsmi yoxlama deyil. | `reports/validation_report.md`, `known_limitations.md` |

## Açıq məsələlər (Sənan)
- Tarif 0.125 AZN/kVt·saat: kateqoriyanı və mənbəni təsdiqləyin (`src/pipeline/config.py`).
- Slaydları kim hazırlayır / hansı formatda (PPTX)? Mətni və rəqəmləri bu sənəddən götürmək olar.
- Təqdimat alətləri slaydda göstərilməlidir (tapşırıq tələbi): Python, pandas, LightGBM, Streamlit, Claude Code.
