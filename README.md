# Energy AI — A binası: elektrik israfının aşkarlanması

Saatlıq sayğac datasından (XLSX/CSV) elektrik israfını tapır, kVt·saat ilə ölçür, izah edir və
rəsmi formatda **ən çox 25 sətirlik tapıntılar cədvəli** çıxarır.

## Quraşdırma
### Linux / WSL
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.lock
```
Python 3.12 (Linux-da 3.12.3 ilə yoxlanılıb).

### Windows
64-bit Windows, Python 3.13 ([python.org](https://www.python.org/downloads/)). PowerShell, layihə qovluğunda:
```powershell
py -3.13 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.lock colorama
python run_pipeline.py --input <fayl.xlsx|csv> --output findings.xlsx
streamlit run app.py
```
- `PYTHONUTF8` artıq `run_pipeline.py` üçün mütləq deyil: skript konsolu özü UTF-8-ə keçirir (cp1252 konsolunda
  `UnicodeEncodeError` xətası düzəldilib). Başqa alətlərdə (məs. `streamlit`) hərflər pozulsa:
  `$env:PYTHONUTF8 = "1"`.
- Orkestratorun real Windows-da yoxlaması (Anaconda Python 3.13, `PYTHONUTF8` olmadan): pipeline çıxış kodu 0, eyni
  7 tapıntı, isti icra 10,8–11,1 s, 174 sürətli test keçdi.
- **Nümayişdən əvvəl pipeline-ı bir dəfə işə salın** — quraşdırmadan sonrakı ilk icra yavaşdır (ölçülən: 50 s, o anda
  paralel olaraq Linux testləri də işləyirdi).
- `activate` icra siyasətinə görə bloklanarsa: `Set-ExecutionPolicy -Scope Process RemoteSigned`.
- 3.12 üçün paketlər wheelhouse-a daxildir, amma Windows-da yalnız 3.13 sınaqdan keçib.

### İnternetsiz quraşdırma (USB)
Wheelhouse qovluqları git-ə daxil deyil. İnternetli Linux/WSL maşınında yaradılır:
`scripts/make_wheelhouse.sh` (→ `wheels/`, Linux) və `scripts/make_wheelhouse.sh --windows` (→ `wheels-windows/`).
Qovluğu layihə ilə birlikdə USB-yə köçürüb `pip install` əmrinə əlavə edin:
- Linux: `pip install --no-index --find-links wheels -r requirements.lock`
- Windows: `pip install --no-index --find-links wheels-windows -r requirements.lock colorama`

Windows kompüterində Python yoxdursa, onun quraşdırıcısını da USB-yə qoyun.

## İşə salma
```bash
python run_pipeline.py --input <fayl.xlsx|csv> --output findings.xlsx
streamlit run app.py
```
Nəticə: `findings.xlsx` (1-ci vərəq `Tapıntılar` — rəsmi sütunlar; `Detallar` — kateqoriya, AZN,
tövsiyə) və yanında `findings.csv` (UTF-8 BOM, Excel-də Azərbaycan hərfləri düzgün görünür).

| Parametr | Mənası |
|---|---|
| `--input`, `-i` | saatlıq sayğac faylı (.xlsx/.xls/.csv; başlıq sətri və sütun adları avtomatik tapılır) |
| `--output`, `-o` | `.xlsx` (+ `.csv`) və ya yalnız `.csv`; standart `findings.xlsx` |
| `--config`, `-c` | `PipelineConfig` sahələrini dəyişən JSON fayl (bax `src/pipeline/config.py`) |
| `--max-rows` | maksimum sətir (≤ 25) |
| `--no-refit` | modeli yenidən öyrətmə, `artifacts/`-dakı saxlanmış modeli istifadə et |
| `--hourly-out` | saatlıq proqnozları (baza, yuxarı hədd, artıq) CSV-yə yaz |
| `--tariff` | tarif, AZN/kVt·saat |
| `--report` | markdown xülasəni fayla yaz |

Çıxış kodları: `0` uğurlu, `2` fayl tapılmadı, `3` data/mərhələ xətası (hansı sütunlar tapıldı/tapılmadı
yazılır), `4` yanlış parametr/konfiqurasiya, `1` gözlənilməz xəta.

Konfiqurasiya nümunəsi (`config.json`):
```json
{"max_rows": 25, "tariff_azn_per_kwh": 0.125, "base_temp_c": 18.0, "mad_k": 3.0}
```

## Hakaton günü / Hackathon day

### 1. Əmrlər / Commands
```bash
python -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt   # təzə klon / fresh clone
python -m pytest -q -m "not slow"                                # sürətli: ölçülüb ~56 s / fast: measured ~56 s
python -m pytest -q                                              # tam (14 naməlum format daxil): ölçülüb 5,5 dəq / full incl. 14 unseen layouts: 5.5 min
python run_pipeline.py --input <yeni_fayl.xlsx|csv> --output findings.xlsx --report summary.md
streamlit run app.py
```

#### Dəqiq versiyalar və oflayn quraşdırma / Exact versions and offline install
- **AZ:** `requirements.lock` — test edilmiş dəqiq paket versiyaları (`requirements.txt` isə yalnız aralıqları verir).
  İnternet varsa: `pip install -r requirements.lock`.
  İnternetsiz məkan üçün əvvəlcədən (internetli maşında) `scripts/make_wheelhouse.sh` işlədin: `requirements.lock`
  üçün bütün wheel-ləri `wheels/` qovluğuna yükləyir (USB-yə köçürün). Orkestratorun yoxladığı: 47 wheel, 170 MB,
  Python 3.12, Linux — hədəf maşında eyni OS/arxitektura və Python 3.12 olmalıdır. Hədəf maşında:
- **EN:** `requirements.lock` pins the exact tested package versions (`requirements.txt` only gives ranges).
  Online: `pip install -r requirements.lock`. For a venue without reliable Wi-Fi, run `scripts/make_wheelhouse.sh`
  beforehand on an online machine: it downloads every wheel for `requirements.lock` into `wheels/` (copy to a USB
  stick). Verified by the orchestrator: 47 wheels, 170 MB, Python 3.12, Linux — the target machine needs the same
  OS/architecture and Python 3.12. On the target machine:
```bash
python3 -m venv .venv && source .venv/bin/activate && pip install --no-index --find-links wheels -r requirements.lock
```
Orkestratorun oflayn quraşdırma yoxlaması / orchestrator's offline-install check: pipeline 7,2 s, 166 sürətli test keçdi /
166 fast tests passed (mənim ölçmələrim deyil / not my own measurements).

### 2. Gözlənilən müddət / Expected runtime
Ölçülüb / measured (2025 faylı, 8 760 saat, WSL2, 20 nüvə, Python 3.12.3; 3 təkrar):

| Rejim / mode | Cəmi / total | Baza modeli / baseline fit |
|---|---|---|
| standart (fit-on-arrival) | 6,5–6,8 s | 6,0–6,3 s |
| `--no-refit` | 0,6 s | — |

Büdcə / budget: < 60 s — `tests/test_pipeline_unit.py::test_runtime_budget_real_file` bunu yoxlayır /
asserts it. Hər mərhələnin müddəti hesabatın sonunda `Mərhələlər (s)` bölməsində çap olunur /
per-stage timings are printed at the end of the report.

### 3. Model öyrədilmirsə / If the baseline fit fails
- **AZ:** Avtomatik: pipeline `artifacts/`-dakı saxlanmış modelə keçir, `Model: artifacts (fallback after
  fit failure)` yazır və xəbərdarlıqda səbəbi göstərir. Bu model 2025 faylında öyrədilib — başqa bina/dövr
  üçün keyfiyyət aşağıdır, nəticəni ehtiyatla təqdim edin. Əl ilə məcburi etmək: `--no-refit`.
  `artifacts/` da yüklənməsə: çıxış kodu `3`, mesaj `[model] no usable baseline …`.
- **EN:** Automatic: the pipeline falls back to the saved model in `artifacts/`, prints
  `Model: artifacts (fallback after fit failure)` and the reason as a warning. That model was fitted on
  2025 data — degraded mode on another building/period. Force it with `--no-refit`. If `artifacts/` cannot
  be loaded either: exit code `3`, message `[model] no usable baseline …`.

### 4. Fayl oxunmursa / If the file is rejected
- **AZ:** Çıxış kodu `3`, `XƏTA (load): Cannot map required column(s): [...]` — mesajda tapılan başlıqlar
  və hansı sütunun tanınmadığı yazılır. Tələb olunan: vaxt (tarix+saat və ya datetime), enerji (kVt·saat),
  temperatur. Həll: faylın **surətində** başlığı tanınan ada dəyişin (məs. `energy_kwh`, `temp_c`,
  `timestamp`; açar sözlər `src/contracts.py → COLUMN_ALIASES`) və yenidən işə salın.
- **EN:** Exit code `3`, `XƏTA (load): Cannot map required column(s): [...]` lists the headers found and
  what is missing. Required: time (date+hour or datetime), energy (kWh), temperature. Fix: rename the
  header in a **copy** of the file to a recognised name (e.g. `energy_kwh`, `temp_c`, `timestamp`;
  keywords in `src/contracts.py → COLUMN_ALIASES`) and rerun.

### 5. Xəbərdarlıqları oxumaq / Reading the warnings
Hesabatın `## Xəbərdarlıqlar` bölməsi (və `PipelineResult.warnings`) / the report's warnings section:

| Başlanğıc / prefix | Mənası / meaning | Nə etməli / action |
|---|---|---|
| `data: loader: …` | yükləyici faylı çevirib (vahid, kumulyativ sayğac, resample, atılan sətirlər) / loader converted the file | çevirmənin düzgün olduğunu yoxlayın / check the conversion is right |
| `data: …` | data keyfiyyəti (boşluqlar, dublikatlar, sıfırlar, sıçrayışlar) / data quality | > 3 saatlıq boşluqlar NaN qalır (doldurulmur); təqdimatda qeyd edin / gaps > 3 h stay NaN (not imputed); mention it |
| `Baseline fit failed …` | ehtiyat model istifadə olunub / fallback model used | bax §3 / see §3 |
| `… uncertain extrapolation …` | fayl ilin < 1/3-ni əhatə edir, illik qənaət ekstrapolyasiyadır / file covers < 1/3 of a year | illik rəqəmi "təxmini" kimi təqdim edin / present yearly figure as an estimate |
| `Anomaly stage … not available` | tapıntı modulu yoxdur → 0 sətir / findings module missing → 0 rows | `main`-i yoxlayın / check `main` is up to date |
| `rule_thresholds … ignored` | config-dəki hədlər tapıntı mərhələsinə ötürülmədi / thresholds not passed | config-i yoxlayın / check config |

## Python API
```python
from src.pipeline.orchestrator import run
res = run("data.xlsx", "findings.xlsx")   # PipelineResult
res.findings, res.hourly, res.summary, res.validation, res.timings
```

## Necə işləyir
load → validate → preprocess → features → baza modeli (LightGBM quantile q=0.50 / yuxarı hədd,
robust iterativ fit, yeni fayl üzərində yenidən öyrədilir; uğursuz olarsa `artifacts/` modeli) →
tapıntılar (≤ 25) → xülasə → ixrac. Ətraflı: `ARCHITECTURE.md`, `DATA_CONTRACTS.md`.

## Qənaət hesablaması və fərziyyələr
- İsraf = tapıntıların kVt·saat cəmi (faktiki − baza modeli, işarəli).
- İllik qənaət = israf × 8760 / ölçülmüş saat sayı (tam il üçün ×1); tapılan israfın aradan qaldırıla
  biləcəyi və müdaxilə olmadan eyni sürətlə təkrarlanacağı fərz edilir.
- Tarif: **0,125 AZN/kVt·saat** — Azərbaycan Tarif (Qiymət) Şurası, qeyri-əhali istehlakçıları,
  "digərləri" kateqoriyası (inzibati bina; sənaye və kənd təsərrüfatı üçün 10,6 qəpik), 02.01.2025-dən.
  Mənbə: <https://regulator.gov.az/en/istehlakcilar/tarifler-qiymetler> (2026-12-06 tarixində yoxlanılıb).
  Sabit aylıq haqq (3 AZN, üçfazalı) istehlakdan asılı olmadığı üçün nəzərə alınmır.
  Təqdimatdan əvvəl yenidən yoxlayın; `--tariff` ilə dəyişmək olar.

## Testlər
```bash
python -m pytest -q
```
