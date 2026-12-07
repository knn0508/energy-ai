# Slayd planı (7 slayd) — QARALAMA (owner: orchestrator)

Rəqəmlərin mənbəyi: `python run_pipeline.py --input data/raw/Dataset_2025_ENERGY_AI_HACKATHON_v2.xlsx --output findings.xlsx`
(main, anomaly v5). **Hakaton günü slaydlarda canlı ekrandakı / yeni faylın rəqəmləri yazılır, bu cədvəlin yox.**
Qiymətləndirmə çəkiləri: tapıntı 20 · texniki işləklik 20 · **qənaət 25** · **tətbiq 20** · innovasiya 10 · təqdimat 5.

## İdeya (Addım 2): "Israf gözətçisi" (Waste Watchdog)
Eyni əks-faktiki baza modeli (bu bina bu saatda, bu temperaturda, bu qədər insanla nə qədər işlətməli idi?) sayğac
məlumatı gəldikcə hər gün işləyir. İsraf gözlənilən səviyyəni statistik olaraq aydın keçəndə
→ xəbərdarlıq: günün hissəsi + təxmini kVt·saat + ehtimal olunan avadanlıq qrupu + tövsiyə.
İsraf "ilin sonunda hesabatda" yox, ilk günlərdə tapılır (2025 sınağı: 7 blokdan 6-sı 0–2 gün ərzində, yanvar bloku
8 gün); 2025-də bloklar 3–25 iş günü davam edib. Hazır məhsul deyil: gündəlik avtomatik xidmət qurulmayıb, 2025
datasında təkrar sınaqla göstərilən konsepsiyadır.
Yenilik: (a) baza özü israfı "normal" öyrənməsin deyə robust (gün səviyyəsində təmizlənən) fit;
(b) üç müstəqil yoxlama (model, oxşar-temperaturlu günlər, EDA) eyni kVt·saatı verir; (c) hər xəbərdarlıq
rəsmi "günün hissəsi" ilə və insan sayının normal olduğunu göstərən sübutla gəlir; (d) sabit (hadisəsiz) fərq
tapıntı yox, BMS təqvim tövsiyəsi kimi ayrılır (saxta qənaət şişirtməsi yoxdur).

## Qənaət (Addım 4) — hesablama və fərziyyələr
| Kəmiyyət | Dəyər | Mənbə |
|---|---|---|
| İsraf (2025, struktur xaric) | 77 970 kVt·saat = 6.5 % | pipeline `summary.waste_kwh` |
| Pul qarşılığı | 9 746 AZN/il (0.125 AZN/kVt·saat) | tarif **təsdiq gözləyir** (Sənan) |
| Gözətçi ilə qarşısı alınan (**başlıq rəqəmi**) | **düzəliş 2 iş günü ərzində olarsa, ən azı 70 %** (şərtsiz deyilməməlidir: 3 iş günündə 68,5 %) — ölçülən 58 307 kVt·saat (74,8 %) ≈ 7 300 AZN/il | `python -m scripts.synth.replay_online -i <fayl>`, `validation_report.md` §7.1 |
| Dəstəkləyici: sızmasız yoxlama, digər gecikmələr | 87,0 % (67 821) gecikməsiz; 78,7 % (61 367) 2 təqvim günü; 77,3 % (60 254) 3 təqvim günü | eyni əmr |
| Ayrıca struktur tövsiyə (qeyri-iş günü) | ≤ 16 554 kVt·saat/il | `summary.structural_kwh`, tapıntı deyil, qənaətə daxil deyil |

Necə ölçülüb: hər blokun daxilindəki kəsim günlərində (başlanğıcdan +15 günə qədər) baza modeli yalnız keçmiş data ilə yenidən öyrədilir və detektor işlədilir;
qarşısı alınan = blokun düzəlişdən sonrakı hissəsi. Başlıq: 2 gün gecikmə, aşağı 5 %-ə yuvarlaqlaşdırma (qayda nəticədən əvvəl qoyulub; "iş günü" seçimi isə
hər iki variant görüldükdən sonra, aşağı olanı kimi edilib). Fərziyyələr: (1) xəbərdarlığa 2 iş günü ərzində reaksiya verilir (ölçülməyib, binadakı prosesdən
asılıdır); (2) 2025-dəki bloklara oxşar israf gələn il təkrarlanır (yoxlanılmayıb).
**Dürüst qeydlər (slayd 7):** (a) "həqiqi blok" detektorun öz çıxışıdır (dairəvilik): sınaq nə qədər tez tapdığımızı
göstərir, blokların israf olduğunu sübut etmir; (b) 7 blok, 1 bina, 1 il; (c) canlı rejimdə yalançı xəbərdarlıqlar
ölçülməyib (oflayn replay: 358 gündən 3-ü); (d) sabit qeyri-iş günü fərqi canlı rejimdə mart ayından "xəbərdarlıq"
kimi görünərdi — ona görə struktur tövsiyə kimi ayrılır.

## Slaydlar
| # | Mövzu | Məzmun (qısa) | Sübut mənbəyi |
|---|---|---|---|
| 1 | Problem | 7 israf bloku, hamısı iş günü iş saatlarında, +15…+29 %; ən böyüyü 23 iyun–16 iyul, 23.1 MVt·saat (çiller). Gecə, axşam və həftəsonu üzrə israf HADİSƏSİ yoxdur; yalnız sabit struktur fərq var (qeyri-iş günü 44 vs 37 kVt·saat/saat, ayrıca BMS təqvim tövsiyəsi). | `findings.xlsx` |
| 2 | Sübut | Faktiki vs baza qrafiki; insan sayı normal (1117 vs 1120) → insan izah etmir; 3 müstəqil üsul 0.9–1.3 qat daxilində; model (özünün israf kimi kənarlaşdırmadığı saatlarda, ay-ay çarpaz yoxlama; bu seçim nəticəni nikbin edə bilər): CV(RMSE) 15.0 %, NMBE −2.0 % (ASHRAE 14 hədləri 30 %/±10 %); BÜTÜN saatlarda 25.7 % / +5.5 % — fərqi əsasən israf saydığımız saatlar yaradır. | `reports/model_performance.md`, `eda_report.md` |
| 3 | İdeya | Israf gözətçisi (yuxarıda): günlər içində xəbərdarlıq vs həftələrlə davam edən israf. Yenilik: robust baza, 3 yoxlama, sübutlu xəbərdarlıq, struktur ≠ hadisə. | bu sənəd |
| 4 | Prototip | Canlı: yeni fayl → 20 s-dən az → tapıntılar → drill-down → qənaət → XLSX. | `reports/demo_script.md` |
| 5 | Qənaət | Cədvəl yuxarıda; fərziyyələr açıq; AZN tarifi mənbə ilə. | `summary`, `assumptions_text` |
| 6 | Tətbiq | Yalnız saatlıq sayğac + temperatur lazımdır (insan sayı ixtiyari); 14 fərqli fayl formatı variantı sınaqdan keçib; bir əmr; digər dövlət binaları üçün eyni kod. | `tests/test_e2e_unseen.py` |
| 7 | Məhdudiyyətlər | Səbəb sayğacdan sübut olunmur (fərziyyə); ilin çox hissəsini tutan israf "normal" öyrənilir; qısa fayllarda rəqəm aşağı hədddir; iş saatlarında təxminən +13–17 %-lik bloklar qaçırıla bilər; özümüzün görünməmiş süni sınağında (60 hadisə, bir kor raund, ±8 bal dəyişkənlik) təxminən 90 % tapılma və kVt·saat uyğunluğu — rəsmi yoxlama deyil. | `reports/validation_report.md`, `known_limitations.md` |

## Açıq məsələlər (Sənan)
- Tarif 0.125 AZN/kVt·saat: kateqoriyanı və mənbəni təsdiqləyin (`src/pipeline/config.py`).
- Slaydları kim hazırlayır / hansı formatda (PPTX)? Mətni və rəqəmləri bu sənəddən götürmək olar.
- Təqdimat alətləri slaydda göstərilməlidir (tapşırıq tələbi): Python, pandas, LightGBM, Streamlit, Claude Code.
