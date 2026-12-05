# Energy AI — A binası: elektrik israfının aşkarlanması

Saatlıq sayğac datasından (XLSX/CSV) elektrik israfını tapır, kVt·saat ilə ölçür, izah edir və
rəsmi formatda **ən çox 25 sətirlik tapıntılar cədvəli** çıxarır.

## Quraşdırma
```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```
Python 3.11+ (3.12 ilə yoxlanılıb).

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
