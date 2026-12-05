**ENERGY AI HACKATHON**

**İştirakçılar üçün texniki tapşırıq**

*Enerji israfını tap. Onun qarşısını alan ideyanı yarat. İdeyanı işlək
formada göstər.*

# 1. Ssenari: A binası

"A binası" Bakıda yerləşən inzibati binadır. Binanın rəhbərliyi elektrik
enerjisinin bir hissəsinin boşa getdiyindən şübhələnir: bəzən binada az
adam olur, amma istehlak azalmır; bəzən hava eyni olur, amma bina daha
çox enerji sərf edir.

Rəhbərlik sizdən iki şey istəyir: **israfın harada və nə vaxt baş
verdiyini tapmaq** və ən əsası, **bunun gələcəkdə təkrarlanmasının
qarşısını alan innovativ həll təklif etmək.**

| **Təyinatı**       | İnzibati bina                                                                                           |
|--------------------|---------------------------------------------------------------------------------------------------------|
| **Sahəsi**         | 18 600 m²                                                                                               |
| **İşçi sayı**      | Ştat üzrə 1 600 nəfər; qeyri-iş günlərində 2–6 nəfər növbətçi heyət                                     |
| **İş rejimi**      | Bazar ertəsi – Cümə, 08:00–18:00 (binanın iş təqviminə görə qeyri-iş günləri istisna)                   |
| **Əsas sistemlər** | Mərkəzi çiller/VRF soyutma, qazanxana isitməsi, işıqlandırma, AHU ventilyasiyası, liftlər, server otağı |

# 2. Sizə verilən məlumatlar

| **Fayl**                                      | **Məzmun**                                                                                                                       |
|-----------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------|
| Dataset_2025_ENERGY_AI_HACKATHON_v2.xlsx      | 2025-ci ilin hər saatı üzrə binanın elektrik istehlakı, xarici temperatur, binadakı insan sayı və iş/qeyri-iş günü (8 760 sətir) |
| Avadanliqlar_Uzre_Illik_Istehlak_2025_v2.xlsx | 6 avadanlıq qrupu üzrə illik elektrik istehlakı və payı (illik cəm saatlıq dataset ilə üst-üstə düşür)                           |

## Məlumat lüğəti

| **Sütun**                    | **İzah**                                                                                                                                                            | **Vahid** |
|------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------|-----------|
| Tarix                        | Gün (İİİİ-AA-GG)                                                                                                                                                    | —         |
| Saat                         | Saatlıq intervalın başlanğıcı (məs., 08:00 = 08:00–08:59)                                                                                                           | —         |
| Elektrik enerjisi sərfiyyatı | Həmin saatda binanın ümumi elektrik istehlakı                                                                                                                       | kVt·saat  |
| İş / qeyri-iş günü           | "İş günü" və ya "Qeyri-iş günü" — binanın 2025-ci il iş təqviminə görədir                                                                                           | —         |
| İş / qeyri-iş saatı          | İş günlərində 08:00–18:00 "İş saatı"dır ("Saat" sütununda 08:00–17:00 sətirləri), qalan saatlar "Qeyri-iş saatı"; qeyri-iş günlərində bütün saatlar "Qeyri-iş günü" | —         |
| Xarici temperatur            | Saatlıq xarici hava temperaturu                                                                                                                                     | °C        |
| İşçi / istifadəçi sayı       | Həmin saatda binada olan insan sayı                                                                                                                                 | nəfər     |
| Qeyd                         | Bu datasetdə boşdur                                                                                                                                                 | —         |

## Avadanlıq qrupları (illik fayl)

- Mərkəzi çiller və VRF soyutma

- AHU ventilyasiyası və VAV

- Mərkəzi isitmə: qazanxana və nasoslar

- Fərdi elektrik qızdırıcıları və rozetkalar

- İşıqlandırma, liftlər və İT avadanlıqları

- Server otağının dəqiq kondisionerləri

# 3. Tapşırıq

## Addım 1. İsrafı tapın

Datanı öyrənin və binanın **lazım olduğundan çox** enerji sərf etdiyi
dövrləri tapın. Hər tapıntı üçün göstərin: nə vaxt başlayıb və bitib,
günün hansı hissəsində olub, təxminən neçə kVt·saat artıq sərf olunub,
ehtimal olunan səbəb nədir və bunu datada nəyə əsasən müəyyən etdiniz
(qısa sübut: rəqəm, müqayisə və ya qrafik).

Datada neçə israf halı olduğu açıqlanmır. İsraf müəyyən dövrdə baş verən
hal da, hər gün təkrarlanan vəziyyət də ola bilər. Səbəbi sayğac
datasından dəqiq bilmək mümkün deyil — əsaslandırılmış fərziyyə
kifayətdir.

## Addım 2. İnnovativ ideya təklif edin

Tapdığınız israfın **gələcəkdə təkrarlanmasının qarşısını necə almaq
olar?** Yalnız "nə baş verib" yox, "bir daha baş verməməsi üçün nə etmək
lazımdır" sualına cavab verin.

- İdeya yeni olmalıdır: hər kəsin ağlına gələn standart həllər az bal
  alır.

- İdeya bu binanın datası ilə əsaslandırılmalıdır: hansı israfın
  qarşısını alır və nə qədər?

- İdeya real dövlət binasında tətbiq oluna bilən olmalıdır: mövcud
  sistemlər və insanlarla işləməlidir.

- İdeyanın digər binalara da tətbiq oluna bilməsi üstünlükdür.

## Addım 3. İdeyanı göstərin: prototip və ya konsepsiya sübutu (Proof of Concept)

İdeyanızın işlədiyini göstərin. Bu tam məhsul olmaya bilər, lakin
işləməlidir: məsələn, datanı oxuyan və israfı aşkarlayan proqram,
xəbərdarlıq sistemi, idarəetmə alqoritmi və ya ideyanın əsas hissəsini
nümayiş etdirən **konsepsiya sübutu (Proof of Concept)**.

## Addım 4. Qənaəti hesablayın

Təklifiniz tətbiq olunsa, ildə neçə kVt·saat qənaət ediləcək? Hesablama
hansı fərziyyələrə əsaslanır?

# 4. Təhvil veriləcək nəticələr

1.  **Tapıntılar cədvəli** (Excel və ya CSV) — aşağıdakı formatda, ən
    çox 25 sətir.

2.  **Prototip və ya konsepsiya sübutu (Proof of Concept)** — kod
    GitHub-da və ya təşkilatçıların göstərdiyi platformada, işə salma
    təlimatı ilə ("code freeze" saatına qədər).

3.  **Yekun təqdimat** — 7 slayd, aşağıdakı struktur üzrə.

## Tapıntılar cədvəlinin formatı

| **№** | **Başlanğıc tarixi** | **Son tarix**  | **Günün hissəsi**                                                     | **Artıq istehlak, kVt·saat** | **Ehtimal olunan səbəb** | **Sübut (qısa)** |
|-------|----------------------|----------------|-----------------------------------------------------------------------|------------------------------|--------------------------|------------------|
| 1     | 2025-\_\_-\_\_       | 2025-\_\_-\_\_ | gecə / səhər tezdən / iş saatları / axşam / bütün gün / qeyri-iş günü | \_\_\_\_                     | ...                      | ...              |

Günün hissəsi üçün yalnız bu variantlardan birini seçin: gecə
(23:00–04:59), səhər tezdən (05:00–07:59), iş saatları (08:00–17:59),
axşam (18:00–22:59), bütün gün, qeyri-iş günü.

Eyni dövrdə bir neçə müstəqil problem ola bilər — hər birini ayrıca
sətirdə göstərin.

## Təqdimatın strukturu

| **Slayd** | **Mövzu**                   | **Cavablandırılan sual**                                                  |
|-----------|-----------------------------|---------------------------------------------------------------------------|
| 1         | Problem                     | Nə tapdınız? Ən vacib israf halları hansılardır?                          |
| 2         | Sübut                       | Hansı data və müqayisə ilə müəyyən etdiniz?                               |
| 3         | İdeya                       | İsrafın təkrarlanmasının qarşısını necə alırsınız? İdeyanızda yeni nədir? |
| 4         | Prototip / Proof of Concept | Canlı nümayiş: həll necə işləyir?                                         |
| 5         | Qənaət                      | Neçə kVt·saat qənaət mümkündür, hansı fərziyyələrlə?                      |
| 6         | Tətbiq                      | Bu həll bu binada və digər dövlət binalarında necə tətbiq edilə bilər?    |
| 7         | Məhdudiyyətlər              | Həllin riskləri və məhdudiyyətləri nədir, növbəti addımlar hansılardır?   |

# 5. Qiymətləndirmə

# 

| **№** | **Meyar**                                  | **Bal** | **Əsas sual**                                                                               |
|-------|--------------------------------------------|---------|---------------------------------------------------------------------------------------------|
| 1     | Enerji probleminin aşkarlanması və təhlili | 20      | Komanda məlumat bazasındakı real səmərəsizlikləri nə dərəcədə düzgün müəyyən edib?          |
| 2     | Həllin texniki işləkliyi                   | 20      | Prototip işləyirmi? Nəticələr təkrarlana bilirmi? İstifadə olunan yanaşma əsaslandırılıbmı? |
| 3     | Enerji və maliyyə qənaəti                  | 25      | Qənaət düzgün hesablanıbmı? Təklif olunan tədbirlər realdırmı?                              |
| 4     | Praktik tətbiq və miqyaslandırma           | 20      | Həll real bina və müəssisələrdə tətbiq oluna bilərmi?                                       |
| 5     | İnnovativ yanaşma                          | 10      | Həll mövcud problemi daha effektiv və ya fərqli üsulla həll edirmi?                         |
| 6     | Təqdimat                                   | 5       | Komanda problemini, həllini və nəticəsini aydın təqdim edə bilirmi?                         |
|       | **Cəmi**                                   | **100** |                                                                                             |

Tapıntılar cədvəli belə yoxlanılır: sətrin dövrü israfın faktiki dövrü
ilə kəsişməli, ondan 2 dəfədən çox uzun olmamalı və günün hissəsi düzgün
olmalıdır. Göstərilən kVt·saat faktiki artıq istehlakdan ±30%-dən çox
fərqlənmirsə, əlavə bal verilir. Sübutu (cədvəldə və ya təqdimatda)
göstərilməyən sətir nəzərə alınmır. Eyni tapıntını təkrarlayan və ya
hissələrə bölən sətirlər bir tapıntı sayılır, həcmləri toplanır.

# 6. Qaydalar

- İstənilən proqramlaşdırma dili, data analitikası vasitəsi və süni
  intellekt texnologiyasından, o cümlədən böyük dil modellərindən
  (ChatGPT, Claude, Gemini və s.) istifadə etmək olar. İstifadə olunan
  əsas alətləri təqdimatda göstərin.

- Hazır kommersiya məhsulu təqdim etmək olmaz. Həll hakaton çərçivəsində
  komanda tərəfindən hazırlanmalıdır.

- Mentorlar istiqamət verir, lakin hazır kod və ya cavab vermir.

- Bütün komandalar eyni data ilə işləyir.
