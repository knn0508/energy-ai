# Canlı nümayiş ssenarisi — Slayd 4 (~5 dəq)

Bütün rəqəmlər 2026-12-10-da `main` (f0ff48b) üzərində rəsmi 2025 faylı (**v3**) ilə real işə salınmadan götürülüb. Yenidən yoxlamaq üçün:
`python run_pipeline.py --input data/raw/Dataset_2025_ENERGY_AI_HACKATHON_v3.xlsx --output findings.xlsx`
Nümayiş günü rəqəmlər dəyişə bilər (yeni verilənlər, yeni model) — **slaydlara bu cədvəldəki rəqəmləri deyil, canlı ekrandakıları yazın.**

## Əvvəlcədən (nümayişdən 10 dəq əvvəl)
- [ ] `source /home/kanan/energy-ai/.venv/bin/activate && streamlit run app.py` — brauzerdə `localhost:8501`, zoom 110–125 %.
- [ ] `ENERGY_DEMO_FIXTURE` təyin **olunmayıb** (`echo $ENERGY_DEMO_FIXTURE` boş olmalıdır) — yoxsa sintetik məlumat göstərilir.
- [ ] Yeni fayl masaüstündə/açıq qovluqda hazırdır (sürüklə-burax üçün). Ehtiyat: soldakı **"2025 nümunə məlumatı ilə işlət"** düyməsi (`data/raw`-dakı ən yeni versiyanı, hazırda v3-ü açır).
- [ ] Qısa fayl ehtiyatda: `coord/handoff/dashboard/short_demo_3months_v3.csv` (3 aylıq CSV).
- [ ] Ağır proseslər (testlər, model qiymətləndirməsi) **bağlanıb** — onlar işləyəndə emal bir neçə dəfə yavaşlayır.
- [ ] İnternet lazım deyil (şəbəkəsiz yoxlanılıb); yenə də Wi-Fi söndürülə bilər.
- [ ] Bir dəfə qabaqcadan yükləyin — nəticə keşlənir, canlıda eyni faylın təkrar yüklənməsi ani olur.

## Təmiz quraşdırma (təzə `git clone` + yeni venv, 2026-12-06 ölçülüb)
`git clone` <1 s · `python -m venv` 4 s · `pip install -r requirements.txt` 42 s (**internet lazımdır, yalnız quraşdırmada**) ·
`streamlit run app.py` 1 s-də hazır. Nümayişdən əvvəl quraşdırmanı **internet olan yerdə** edin.
`streamlit run app.py` 1 s-də hazır · real fayl yüklənəndən nəticəyə 7,3 s (təkrar göstəriş 0,2 s, keşdən) ·
**Emal müddəti (v3, 2026-12-10, 20 nüvəli iş kompüteri):** ≈20 s; başqa ağır proseslər işləyəndə (yük ≈25–35) 72–90 s ölçülüb.
Keşdən təkrar göstəriş ≈1 s. Nümayiş noutbukunda müddəti əvvəlcədən ölçün.

## Axın

| Vaxt | Addım | Nə deyirik / göstəririk |
|---|---|---|
| 0:00–0:30 | **Giriş** | "Yeni, görünməmiş fayl veririk; sistem saatlıq sayğac məlumatından israfı tapır, kVt·saatla ölçür və izah edir." Boş ekran: yalnız yükləmə sahəsi. |
| 0:30–1:15 | **1. Yükləmə** | Faylı sürüklə-burax. Status "emal olunur…" → "emal olundu — ~20 s". Statusu açın: mərhələlər üzrə saniyələr (oxuma, yoxlama, təmizləmə, əlamətlər, baza modeli, tapıntılar). Mesaj: format/başlıq sətri avtomatik tanınır, **model yeni fayl üzərində yenidən öyrədilir**. v3 faylında sarı xəbərdarlıq çıxır: 30 ekstremal sıçrayış tapılıb, silinməyib (israf ola bilər) — sistem məlumat problemlərini gizlətmir. |
| 1:15–2:00 | **2. Göstəricilər + qrafik** | 5 kart: ümumi istehlak 1 988 290 kVt·saat, israf 37 907 kVt·saat (1,9 %), 25 tapıntı, illik qənaət 37 907 kVt·saat və 4 738 AZN. Sonra "Faktiki istehlak və baza modeli": mavi = faktiki, yaşıl zolaq = norma (q50–q85), **qırmızı nöqtələr = tapıntıların əhatə etdiyi saatlar**. Aşağıdakı sürgü ilə bir dövrə yaxınlaşın. İstilik xəritəsi: təkrarlanan israf şaquli/üfüqi zolaq kimi dərhal görünür. |
| 2:00–3:15 | **3. Tapıntılar + drill-down** | "Tapıntılar (rəsmi format)" cədvəli: tapşırığın tələb etdiyi 7 sütun, 25 sətir (maksimum), hər sətirdə sübut; günün hissələri müxtəlifdir (iş saatları, səhər tezdən, axşam, gecə, qeyri-iş günü, bütün gün). **Birinci sətrə klik** (4–8 avqust, bütün gün, 7 092 kVt·saat) → qrafik həmin dövrə yaxınlaşır, altında: artıq kVt·saat, günün hissəsi, saat/gün sayı, sübut mətni (faktiki vs gözlənilən yük, % artım, insan sayı), tövsiyə. İkinci sətirlə təkrarlayın (6–31 dekabr, qeyri-iş günləri: yalnız həmin günlərin saatları işarələnir). |
| 3:15–4:15 | **4. Qənaət** | "Qənaət" bölməsi: illik kVt·saat və AZN. Sağda **fərziyyələr** (israf = tapıntıların cəmi; illik = 8760 / ölçülmüş saat; tarif və mənbəyi; sabit haqq daxil deyil). Burada heç bir rəqəm əl ilə yazılmayıb. |
| 4:15–4:40 | **5. Yükləmə** | ⬇ XLSX → faylı açın: vərəq `Tapıntılar` (rəsmi başlıqlar tam eynidir) və `Detallar` (kateqoriya, AZN, tövsiyə). CSV Excel-də Azərbaycan hərflərini düzgün göstərir (UTF-8 BOM). |
| 4:40–5:00 | **Bonus: qısa fayl** (vaxt qalsa) | `short_demo_3months_v3.csv` yükləyin (emal tam fayla yaxın vaxt aparır, ≈20 s). Qısa dövr üçün **⚠️ xəbərdarlıq** çıxır: fayl ilin ~25 %-ni əhatə edir, illik ekstrapolyasiya (× 4,06) qeyri-müəyyəndir. Mesaj: sistem etibarsız rəqəmi sakitcə təqdim etmir. |

## Son yoxlamadakı rəqəmlər (istinad, `main` f0ff48b, v3)
| Fayl | Sətir | İsraf | İllik qənaət | Qeyd |
|---|---|---|---|---|
| 2025 v3 tam (xlsx) | 25 | 37 907 kVt·saat (1,9 %) | 37 907 kVt·saat ≈ 4 738 AZN | struktur sətir yoxdur |
| v3-dən ilk 3 ay (csv) | 4 | 5 328 kVt·saat (1,2 %) | 21 608 kVt·saat ≈ 2 701 AZN | `annualisation_uncertain` = doğru, xəbərdarlıq çıxır |

Günün hissəsi üzrə (tam fayl): iş saatları 6 sətir / 11 725 kVt·saat · bütün gün 2 / 9 878 · qeyri-iş günü 6 / 7 540 ·
səhər tezdən 3 / 5 775 · axşam 6 / 2 509 · gecə 2 / 480. Etibarlılıq: yüksək 10 sətir (28 657 kVt·saat),
orta 6 (4 677), aşağı 9 (4 573).

## Suallara hazır cavablar (yalnız yoxlanmış faktlar)
- **Tarif 0,125 AZN/kVt·saat:** Tarif Şurasının qeyri-əhali "digər istehlakçılar" qiyməti (`src/pipeline/config.py`-də mənbə var). **Sənan təqdimatdan əvvəl kateqoriyanı təsdiq etməlidir.**
- **Rəqəmlər nə qədər dəqiqdir?** v3 faylında israfın "düzgün cavabı" (etiket) yoxdur; kVt·saat rəqəmləri model qiymətləndirməsidir. Hər sətrin etibarlılıq səviyyəsi və sübutu var.
- **Qısa fayl niyə fərqli nəticə verir?** İlk 3 ay üçün qısa fayl 4 sətir / 5 328 kVt·saat verir; tam ilin nəticəsində tamamilə həmin dövrə düşən 3 sətir var / 3 063 kVt·saat. Model yalnız verilən dövr üzərində öyrədilir, ona görə qısa fayl nəticəsi ilkin hesab olunmalıdır.
- **İnternet lazımdırmı?** Xeyr; şəbəkəsiz mühitdə yoxlanılıb, bütün resurslar lokaldır.
- **Qrafik/cədvəl real sətir klikinə cavab verirmi?** Cədvəldə sətir seçimi avtomatik testlə yoxlanıb; canlıdan əvvəl bir dəfə əl ilə klikləyib baxın.

## Nəsə səhv getsə
| Problem | Həll |
|---|---|
| Fayl oxunmur ("Faylın oxunması mərhələsində xəta") | Xətanın mətni hansı sütunun tapılmadığını yazır — göstərin, sonra "2025 nümunə" düyməsi ilə davam edin. |
| Ekranda "FIXTURE" xəbərdarlığı | `ENERGY_DEMO_FIXTURE` təyin olunub — söndürüb `streamlit run app.py`-ni yenidən başladın. |
| Brauzer açılmır | `streamlit run app.py --server.port 8599`, ya da terminalda `python run_pipeline.py --input <fayl> --output findings.xlsx`. |
| Tapıntı cədvəli boşdur | "Bu fayl üzrə tapıntı yaranmayıb" izahı çıxır — bu da düzgün nəticədir (israf yoxdur), baza modelinə görə əhəmiyyətli israf aşkarlanmayıb. |
