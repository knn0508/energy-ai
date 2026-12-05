**Energy AI Hackathon: Qalib ML Modeli Arxitekturası və Strateji
Fəaliyyət Planı**

*İnzibati Binalarda Enerji İsrafının Aşkarlanması, ASHRAE 14 Əsaslı
Modelləşdirmə və Yekun Çıxış Strategiyası*

<table>
<colgroup>
<col style="width: 100%" />
</colgroup>
<thead>
<tr class="header">
<th><strong>RƏHBƏR XÜLASƏ VƏ ƏSAS HƏDƏF<br />
</strong>Bu sənəd 11 dekabr tarixində Bakı Ali Neft Məktəbində
keçiriləcək Energetika Hakatonunda birinciliyi təmin etmək üçün elmi
əsaslandırılmış texniki strategiyanı və fəaliyyət planını ehtiva edir.
Yarışın əsas sınağı qiymətləndirmə günü veriləcək yeni, fərqli rəqəmli
datasetin canlı rejimdə analizi, israfın ±30% dəqiqliklə hesablanması və
maksimum 25 sətirlik tapıntılar cədvəlinin tərtib edilməsidir. Təklif
olunan həll beynəlxalq ASHRAE 14 standartına söykənən LightGBM Quantile
Reqressiyası və domen qaydaları mühərrikindən ibarət hibrid
arxitekturaya əsaslanır.</th>
</tr>
</thead>
<tbody>
</tbody>
</table>

# 1. Hakaton Konteksti, Qaydalar və Qiymətləndirmə Meyarları

Tədbir 11 dekabr tarixində səhər saat 09:00-dan axşam 18:00-a qədər
davam edəcək. Hər komandaya ümumilikdə 20 dəqiqə vaxt ayrılır: 10 dəqiqə
təqdimat və canlı prototip nümayişi, 10 dəqiqə isə münsiflərin
sual-cavabı. Münsiflər heyəti komandaları cəmi 100 bal üzərindən
aşağıdakı 6 meyar üzrə qiymətləndirəcək:

| **Qiymətləndirmə Meyarı**                  | **Maks. Bal** | **Qələbə Taktikası və Əsas Fokus**                                                 |
|--------------------------------------------|---------------|------------------------------------------------------------------------------------|
| Enerji probleminin aşkarlanması və təhlili | **20 bal**    | Məlumatdakı israf nöqtələrini dəqiq vaxt pəncərələri ilə sübut etmək.              |
| Həllin texniki işləkliyi                   | **20 bal**    | Canlı nümayişdə yeni dataseti xətasız oxuyub saniyələr içində nəticə çıxarmaq.     |
| Enerji və maliyyə qənaəti                  | **25 bal**    | ASHRAE 14 əsaslı hesablama apararaq ±30% dəqiqlik həddini qorumaq (Ən yüksək bal). |
| Praktik tətbiq və miqyaslandırma           | **20 bal**    | Bina idarəetmə sisteminə (BMS) fiziki qoşulma və dövlət binalarına adaptasiya.     |
| İnnovativ yanaşma                          | **10 bal**    | Klassik statik hədlər yerinə havanı və doluluğu nəzərə alan dinamik ML əyrisi.     |
| Təqdimat və çıxış                          | **5 bal**     | Dəqiq 7 slaydda 10 dəqiqəlik intizamlı, vizual zəngin və inandırıcı çıxış.         |

*Kritik Qayda (Anti-cheating): Təşkilatçılar iclasda xüsusi
vurğulamışdır ki, komandalar yalnız əvvəlcədən təqdim edilmiş məlumata
uyğunlaşdırılmış statik cavablarla kifayətlənə bilməz. Təqdimat zamanı
yeni, gizli dataset veriləcək və hazırlanmış model bu dataseti yerindəcə
emal etməlidir.*

# 2. Elmi Əsaslar: ASHRAE Guideline 14 və Əks-faktiki Modelləşdirmə

Real inzibati binalarda enerji israfının aşkarlanmasında əsas problem
anomaliyaların əvvəlcədən etiketlənməməsidir (unlabeled data). Bu
səbəbdən klassik binar təsnifat (classification) modelləri etibarsız
nəticələr verir. Beynəlxalq tədqiqatlarda (BD4NRG, Elsevier və arXiv
icmalları) və AEE (Association of Energy Engineers) təlimatlarında qızıl
standart hesab edilən 'Əks-faktiki Baza Modelləşdirməsi' (Counterfactual
Baseline Modeling) tətbiq olunur:

> **İsraf (kVt·saat) = ∑ max(0, Faktiki İstehlak_t - Dinamik Baza_t)**

ASHRAE Guideline 14 və IPMVP standartları tələb edir ki, binanın enerji
bazası xarici amillərlə (temperatur, doluluq, günün saatı)
əlaqələndirilsin. Bu yanaşma hakaton tələblərində qoyulan 'hesablanan
israf faktiki artıq istehlakdan ±30%-dən çox fərqlənməməlidir' şərtini
ən yüksək riyazi zəmanətlə təmin edir.

# 3. Qalib Maşın Öyrənməsi (ML) Arxitekturası

Optimal həll üç mərhələdən ibarət Hibrid ML Pipeline kimi qurulur: (1)
Termodinamik və təqvim xüsusiyyət mühəndisliyi, (2) LightGBM Quantile
Reqressiya Baza Modeli, (3) Domen Qaydaları ilə filtrasiya və
klasterləşdirmə.

## 3.1. Xüsusiyyət Mühəndisliyi (Feature Engineering)

Xammal kimi verilən saatlıq elektrik istehlakı, temperatur və doluluq
məlumatlarından aşağıdakı yüksək informativ xüsusiyyətlər generasiya
olunur:

- **Termodinamik Göstəricilər:** Baza temperaturu 18°C qəbul edilərək
  Soyutma Dərəcə-Saatları (CDH = max(0, T - 18)) və İsitmə
  Dərəcə-Saatları (HDH = max(0, 18 - T)) hesablanır. Bu, HVAC sisteminin
  enerji tələbatını birbaşa təmsil edir.

- **Təqvim və İş Rejimi Göstəriciləri:** Günün saatı (0-23), həftənin
  günü (0-6), iş günü/qeyri-iş günü binar göstəricisi və günün dörd
  fazası (Gecə, Səhər tezdən, İş saatları, Axşam).

- **Doluluq Dinamikası:** Doluluq dərəcəsi (Occupancy ratio) və iş
  saatlarında adam başına düşən xüsusi kVt·saat istehlakı.

- **İstilik Ətaləti (Lags / Rolling):** Binanın divarlarının və daxili
  mühitinin temperatur yaddaşını nəzərə almaq üçün əvvəlki 1, 2 və 3
  saatın sürüşkən temperatur ortalamaları.

## 3.2. Baza Modeli: Niyə LightGBM Quantile Reqressiyası?

Aparılan elmi təcrübələr sübut edir ki, tabular saatlıq bina
verilənlərində Gradient Boosting (xüsusilə LightGBM və CatBoost) dərin
neyron şəbəkələrindən (LSTM, Transformer) daha üstündür. Səbəblər:  
• İfrat uyğunlaşmanın (Overfitting) qarşısının alınması: Məhdud həcmli
təlim məlumatlarında stabillik saxlayır.  
• İcra Sürəti: Hakaton günü yeni dataset təqdim olunduqda modeli
saniyələr içində yenidən kalibrasiya etmək mümkündür.  
• Kvantil Hədləri: Model q=0.50 (median gözlənilən istehlak) və q=0.85
(yuxarı tolerantlıq həddi) üzrə öyrədilir. Faktiki istehlak q=0.85
həddini aşdıqda həmin saat şübhəli anomaliya kimi qeydə alınır.

## 3.3. Domen Qaydaları Mühərriki və İsraf Kateqoriyaları

Riyazi anomaliyaları münsiflər üçün inandırıcı mühəndislik dili ilə izah
etmək məqsədilə aşkarlanan hallar 3 əsas kateqoriyaya təsnif olunur:

| **İsraf Kateqoriyası**               | **Fiziki / Texniki Şərt**                                                 | **Kök Səbəb və Təklif Olunan Həll**                                                                                                           |
|--------------------------------------|---------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------|
| **Gecə / Qeyri-İş Günü İsrafı**      | Doluluq = 0, lakin istehlak baza yükündən \>30% yüksəkdir.                | Söndürülməmiş daxili işıqlandırma, işlək saxlanılan ofis kompüterləri. Həll: Ağıllı rele və hərəkət sensorları.                               |
| **Həftəsonu HVAC Səmərəsizliyi**     | Binada işçi yoxdur, lakin mərkəzi havalandırma iş rejimi gücündə çalışır. | HVAC avtomatikasının təqvimlə inteqrasiya edilməməsi. Həll: BMS üzərindən həftəsonu eko-rejiminə keçid.                                       |
| **Səhər Pik Sıçrayışı (Peak Spike)** | Saat 07:30 - 08:30 aralığında kəskin ani güc artımı.                      | Bütün mexaniki aqreqatların eyni anda işə salınması. Həll: Pilləli (staggered) start alqoritmi ilə pik güc cərimələrinin qarşısının alınması. |

# 4. Canlı Qiymətləndirmə üçün Texniki Tətbiq (Pipeline və Dashboard)

Yarış günü noutbukda bir toxunuşla icra olunacaq strukturlaşdırılmış
avtomatlaşdırma sistemi qurulmalıdır:  
1. Tək Skript Əmri: Terminaldan 'python run_pipeline.py --input
new_eval_dataset.csv --output findings.csv' əmri vasitəsilə model yeni
dataseti dərhal qəbul edir, baza əyrisini çəkir və anomaliyaları cədvələ
ixrac edir.  
2. Streamlit / Panel İnterfeysi: Münsiflərə canlı nümayiş zamanı vizual
təsir yaratmaq üçün interaktiv qrafiklər nümayiş olunur. Burada
istifadəçi yeni faylı 'Drag & Drop' edir, Plotly qrafikində qırmızı
nöqtələrlə israf anları işıqlandırılır və ümumi qənaət (kVt·saat və AZN
ilə) real vaxtda göstərilir.

# 5. Tapıntılar Cədvəlinin Standartlaşdırılması (Maks. 25 Sətir)

Texniki tapşırığın ən vacib tələblərindən biri ən çox 25 sətirdən ibarət
Excel/CSV cədvəlidir. Cədvəldə hər tapıntının dövrü faktiki israfla
kəsişməli, günün hissəsi dəqiq seçilməli və kVt·saat qənaət
hesablanmalıdır:

| **№** | **Dövr (Başlanğıc - Son)** | **Günün Hissəsi** | **Aşkarlanan Problem**                   | **Hesablanan İsraf** |
|-------|----------------------------|-------------------|------------------------------------------|----------------------|
| 1     | 2024-03-12 00:00 - 05:00   | Gecə              | İşıqlandırmanın açıq qalması             | **420 kVt·saat**     |
| 2     | 2024-03-16 08:00 - 20:00   | Qeyri-iş günü     | Şənbə günü HVAC-ın tam gücdə işləməsi    | **1,850 kVt·saat**   |
| 3     | 2024-03-18 07:00 - 08:30   | Səhər tezdən      | Aqreqatların eyni anda işə düşməsi (Pik) | **610 kVt·saat**     |

# 6. Yekun Təqdimat Strategiyası: Dəqiq 7 Slaydın Məzmunu

Təqdimat tam olaraq 7 slayddan ibarət olmalı və hər bir slayd
münsiflərin qiymətləndirmə vərəqindəki konkret suala cavab verməlidir:

- **Slayd 1 \| Problem:** Binadakı ən böyük israf nöqtələri haradadır?
  Əsas tapıntıların vizual xülasəsi (məsələn, ümumi istehlakın 18%-nin
  qeyri-iş saatlarında itirilməsi).

- **Slayd 2 \| Sübut:** Bunu necə sübut edirik? Saatlıq profil
  qrafikləri, temperatur və doluluq korrelyasiyaları, ASHRAE 14
  standartına uyğun baza xətti ilə faktiki fərq.

- **Slayd 3 \| İdeya:** İsrafın təkrarlanmasının qarşısını necə alırıq?
  Mövcud BMS sisteminə qoşulan süni intellekt əsaslı intellektual
  optimallaşdırma modulu.

- **Slayd 4 \| Prototip / Canlı Demo:** Sistem necə işləyir? 2 dəqiqəlik
  canlı nümayiş: yeni verilən CSV faylının sistemə yüklənməsi, xətaların
  dərhal aşkarlanması və cədvəlin generasiyası.

- **Slayd 5 \| Qənaət:** Nə qədər qənaət ediləcək? Dəqiq riyazi
  fərziyyələr: illik kVt·saat qənaəti və Azərbaycanda qeyri-əhali
  elektrik tarifi ilə illik büdcə qənaəti (AZN).

- **Slayd 6 \| Tətbiq və Miqyas:** Dövlət binalarında necə tətbiq
  olunacaq? IoT sensorlar, mövcud sayğac infrastrukturu ilə uyğunluq və
  investisiyanın geri qayıtma müddəti (ROI \< 6 ay).

- **Slayd 7 \| Məhdudiyyətlər və Yol Xəritəsi:** Risklər və növbəti
  addımlar: Məlumat itkisi zamanı davranış, qaz və istilik sistemlərinin
  növbəti mərhələdə inteqrasiyası.

# 7. İcra Qrafiki və Fəaliyyət Planı (Milestones)

| **Mərhələ / Tarix**        | **Görüləcək Əsas İşlər**                                                                                         | **Nəticə və Təhvil**                                      |
|----------------------------|------------------------------------------------------------------------------------------------------------------|-----------------------------------------------------------|
| **Mərhələ 1 (1-3 Dekabr)** | Təlim datasetinin dərindən təhlili, EDA, baza yükünün (base-load) və iş qrafiklərinin təyini.                    | Təmizlənmiş təlim məlumatları və korrelyasiya qrafikləri. |
| **Mərhələ 2 (4-7 Dekabr)** | LightGBM Quantile Reqressiya modelinin qurulması, xüsusiyyət mühəndisliyi və hiperparametrlərin nizamlanması.    | Hazır model çəkiləri və baza əyrisi çıxarışı.             |
| **Mərhələ 3 (8-9 Dekabr)** | Avtomatlaşdırılmış pipeline və Streamlit interfeysinin yazılması. 25 sətirlik cədvəl generasiyasının sınağı.     | Tək kliklə işləyən CLI və veb demo prototipi.             |
| **Mərhələ 4 (10 Dekabr)**  | 7 slaydlıq təqdimatın hazırlanması, 10 dəqiqəlik çıxış məşqləri, potensial münsif suallarının cavablandırılması. | Yekun təqdimat faylı və çıxış skripti.                    |
| **Mərhələ 5 (11 Dekabr)**  | BANM-də canlı iştirak, yeni verilən datasetin canlı emalı, çıxış və sual-cavab mərhələsi.                        | Qalibiyyət və kommersiyalaşma fürsəti.                    |

**Yekun Nəticə: Bu strateji plan texniki dəqiqlik, beynəlxalq
standartlara uyğunluq və yüksək təqdimat intizamını birləşdirərək
hakaton münsiflərinin tələblərinə 100% cavab verir. Hazırlanmış prototip
yalnız yarışda qalibiyyəti təmin etməklə kifayətlənmir, həm də ölkədə
binaların enerji pasportlaşdırılması prosesində tətbiq oluna biləcək
kommersiya potensiallı məhsulun təməlini qoyur.**
