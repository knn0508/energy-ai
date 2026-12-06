# Canlı nümayiş ssenarisi — Slayd 4 (~5 dəq)

Bütün rəqəmlər 2026-12-06-da `main` (anomaly v5) üzərində real işə salınmadan götürülüb. Yenidən yoxlamaq üçün:
`python run_pipeline.py --input data/raw/Dataset_2025_ENERGY_AI_HACKATHON_v2.xlsx --output findings.xlsx`
Nümayiş günü rəqəmlər dəyişə bilər (yeni verilənlər, yeni model) — **slaydlara bu cədvəldəki rəqəmləri deyil, canlı ekrandakıları yazın.**

## Əvvəlcədən (nümayişdən 10 dəq əvvəl)
- [ ] `source /home/kanan/energy-ai/.venv/bin/activate && streamlit run app.py` — brauzerdə `localhost:8501`, zoom 110–125 %.
- [ ] `ENERGY_DEMO_FIXTURE` təyin **olunmayıb** (`echo $ENERGY_DEMO_FIXTURE` boş olmalıdır) — yoxsa sintetik məlumat göstərilir.
- [ ] Yeni fayl masaüstündə/açıq qovluqda hazırdır (sürüklə-burax üçün). Ehtiyat: soldakı **"2025 nümunə məlumatı ilə işlət"** düyməsi.
- [ ] Qısa fayl ehtiyatda: `coord/handoff/dashboard/short_demo_3months.csv` (3 aylıq CSV).
- [ ] İnternet lazım deyil (şəbəkəsiz yoxlanılıb); yenə də Wi-Fi söndürülə bilər.
- [ ] Bir dəfə qabaqcadan yükləyin — nəticə keşlənir, canlıda eyni faylın təkrar yüklənməsi ani olur.

## Təmiz quraşdırma (təzə `git clone` + yeni venv, 2026-12-06 ölçülüb)
`git clone` <1 s · `python -m venv` 4 s · `pip install -r requirements.txt` 42 s (**internet lazımdır, yalnız quraşdırmada**) ·
`streamlit run app.py` 1 s-də hazır · real fayl yüklənəndən nəticəyə 7,3 s (təkrar göstəriş 0,2 s, keşdən) ·
qısa CSV 3,4 s. Server jurnalında xəta yoxdur. Nümayişdən əvvəl quraşdırmanı **internet olan yerdə** edin.

## Axın

| Vaxt | Addım | Nə deyirik / göstəririk |
|---|---|---|
| 0:00–0:30 | **Giriş** | "Yeni, görünməmiş fayl veririk; sistem saatlıq sayğac məlumatından israfı tapır, kVt·saatla ölçür və izah edir." Boş ekran: yalnız yükləmə sahəsi. |
| 0:30–1:15 | **1. Yükləmə** | Faylı sürüklə-burax. Status "emal olunur…" → "emal olundu — ~8–14 s". Statusu açın: mərhələlər üzrə saniyələr (oxuma, yoxlama, təmizləmə, əlamətlər, baza modeli, tapıntılar). Mesaj: format/başlıq sətri avtomatik tanınır, **model yeni fayl üzərində yenidən öyrədilir**. Xəbərdarlıq çıxsa (məs. çatışmayan saatlar) onu oxuyun — sistem məlumat problemlərini gizlətmir. |
| 1:15–2:00 | **2. Göstəricilər + qrafik** | 5 kart: ümumi istehlak, israf (kVt·saat və %), tapıntı sayı, illik qənaət. Sonra "Faktiki istehlak və baza modeli": mavi = faktiki, yaşıl zolaq = norma (q50–q85), **qırmızı nöqtələr = tapıntıların əhatə etdiyi saatlar**. Aşağıdakı sürgü ilə bir dövrə yaxınlaşın. İstilik xəritəsi: təkrarlanan israf şaquli/üfüqi zolaq kimi dərhal görünür. |
| 2:00–3:15 | **3. Tapıntılar + drill-down** | "Tapıntılar (rəsmi format)" cədvəli: tapşırığın tələb etdiyi 7 sütun, ≤25 sətir, hər sətirdə sübut. **Birinci sətrə klik** → qrafik həmin dövrə yaxınlaşır, altında: artıq kVt·saat, günün hissəsi, saat/gün sayı, sübut mətni (faktiki vs baza, % artım, doluluq, oxşar temperaturlu günlərlə yoxlama), tövsiyə. İkinci sətirlə təkrarlayın. |
| 3:15–4:15 | **4. Qənaət** | "Qənaət" bölməsi: illik kVt·saat və AZN. Sağda **fərziyyələr** (israf = tapıntıların cəmi; illik = 8760 / ölçülmüş saat; tarif və mənbəyi; sabit haqq daxil deyil). Burada heç bir rəqəm əl ilə yazılmayıb. "Struktur tövsiyələr" qutusu: bütün il sabit qalan yük — **tapıntı deyil, qənaət rəqəminə daxil deyil**, ayrıca tövsiyədir. |
| 4:15–4:40 | **5. Yükləmə** | ⬇ XLSX → faylı açın: vərəq `Tapıntılar` (rəsmi başlıqlar tam eynidir) və `Detallar` (kateqoriya, AZN, tövsiyə, struktur sətirlər). CSV Excel-də Azərbaycan hərflərini düzgün göstərir (UTF-8 BOM). |
| 4:40–5:00 | **Bonus: qısa fayl** (vaxt qalsa) | `short_demo_3months.csv` yükləyin: ~5 s. Qısa dövr üçün **⚠️ xəbərdarlıq** çıxır: "fayl ilin ~25 %-ni əhatə edir, illik ekstrapolyasiya qeyri-müəyyəndir". Mesaj: sistem etibarsız rəqəmi sakitcə təqdim etmir. |

## Son yoxlamadakı rəqəmlər (istinad, `main` / anomaly v5)
| Fayl | Müddət | Sətir | İsraf | İllik qənaət | Qeyd |
|---|---|---|---|---|---|
| 2025 tam (xlsx) | 14,0 s | 7 rəsmi + 1 struktur | 77 970 kVt·saat (6,5 %) | 77 970 kVt·saat ≈ 9 746 AZN | bütün sətirlər `iş saatları`; struktur 16 554 kVt·saat ayrıca |
| 3 aylıq (csv) | 5,5 s | 1 rəsmi + 1 struktur | 934 kVt·saat (0,38 %) | 3 706 kVt·saat ≈ 463 AZN | `annualisation_uncertain` = doğru, xəbərdarlıq çıxır |

## Suallara hazır cavablar (yalnız yoxlanmış faktlar)
- **Tarif 0,125 AZN/kVt·saat:** Tarif Şurasının qeyri-əhali "digər istehlakçılar" qiyməti (`src/pipeline/config.py`-də mənbə var). **Sənan təqdimatdan əvvəl kateqoriyanı təsdiq etməlidir.**
- **Qısa fayl niyə az tapır?** Müşahidə: tam fayldakı Aprel–May israfı (13 207 kVt·saat) qısa faylda yalnız 934 kVt·saat kimi görünür. Səbəb yoxlanılmayıb; ehtimal — baza modeli yalnız 3 ayda öyrədilir və israf həmin dövrün böyük hissəsidir (bu, fərziyyədir, QA/ml təsdiq etməyib). Bunu gizlətməyin; qısa fayl üzrə rəqəmlər aşağı hədd kimi təqdim olunur.
- **İnternet lazımdırmı?** Xeyr; şəbəkəsiz mühitdə yoxlanılıb, bütün resurslar lokaldır.
- **Qrafik/cədvəl real sətir klikinə cavab verirmi?** Cədvəldə sətir seçimi avtomatik testlə yoxlanıb; canlıdan əvvəl bir dəfə əl ilə klikləyib baxın.

## Nəsə səhv getsə
| Problem | Həll |
|---|---|
| Fayl oxunmur ("Faylın oxunması mərhələsində xəta") | Xətanın mətni hansı sütunun tapılmadığını yazır — göstərin, sonra "2025 nümunə" düyməsi ilə davam edin. |
| Ekranda "FIXTURE" xəbərdarlığı | `ENERGY_DEMO_FIXTURE` təyin olunub — söndürüb `streamlit run app.py`-ni yenidən başladın. |
| Brauzer açılmır | `streamlit run app.py --server.port 8599`, ya da terminalda `python run_pipeline.py --input <fayl> --output findings.xlsx`. |
| Tapıntı cədvəli boşdur | "Bu fayl üzrə tapıntı yaranmayıb" izahı çıxır — bu da düzgün nəticədir (israf yoxdur), baza modelinə görə əhəmiyyətli israf aşkarlanmayıb. |
