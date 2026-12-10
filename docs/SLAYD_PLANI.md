# Slayd planı (7 slayd) — owner: orchestrator

**Rəsmi data: v3** (`data/raw/Dataset_2025_ENERGY_AI_HACKATHON_v3.xlsx`, 27 900 m², 2400 işçi). v2 rəqəmləri köhnədir.
Hazır təqdimat: `docs/Energy_AI_Teqdimat.pptx`; generator: `docs/deck/build.js` (rəqəmlər orada sabit yazılıb).
Hakaton günü yeni fayl verilərsə, canlı ekrandakı rəqəmlər deyilir.

## Rəqəmlər və mənbələri
| Kəmiyyət | Dəyər | Mənbə |
|---|---|---|
| İsraf | 37 907 kVt·saat (1,9 %), 25 tapıntı (limit) | `run_pipeline.py --input <v3>` |
| Pul | 4 738 AZN/il (0,125 AZN/kVt·saat — **tarif təsdiq gözləyir**) | `summary` |
| İş saatlarından kənar / bütün gün | 26 182 kVt·saat (iş saatları 11 725 = 31 %) | tapıntılar, günün hissəsi üzrə |
| Qarşısı alınan: eyni gün / 1 / 2 / 3 iş günü | 54,7 / 35,9 / 24,9 / 20,3 % (20 719 / 13 599 / 9 436 / 7 678 kVt·saat) | `python -m scripts.synth.replay_online -i <v3> --response-days 0 1 2 3` |
| Aşkarlanma gecikməsi | 25-dən 17-si 0–2 təqvim günü, 3-ü daha gec, 5-i heç | eyni əmr |
| BMS qrafiki ilə hədəflənən | 16 304 kVt·saat (səhər + axşam + gecə + qeyri-iş günü) — **fərziyyə, ölçülməyib** | tapıntılar |
| Model (ay-ay çarpaz yoxlama) | israfsız saatlar: CV(RMSE) 15,0 %, NMBE +0,7 %; bütün saatlar 18,5 % / +2,6 % | `python -m src.models.evaluation --input <v3> --out e.json --skip-injection` |

## Deyiləndə şərtlər
- Qənaət faizi **həmişə reaksiya müddəti ilə** deyilir (v2-dəki "≥ 70 %" artıq doğru deyil).
- Replay-də "həqiqi dövr" detektorun öz çıxışıdır: dövrlərin israf olduğunu sübut etmir.
- Reaksiya müddəti və israfın təkrarlanması fərziyyədir.
- v3 üçün düzgün cavablar məlum deyil.
- QA: dolu istirahət günlərinin hamısı israflıdırsa, kVt·saat az görünür (`reports/validation_report.md` §8).

## Sənan üçün açıq
Komanda adı və üzvlər (slayd 1, 7), dashboard ekran görüntüsü (slayd 4), tarifin təsdiqi.
