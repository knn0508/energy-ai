"""Shared data contract. Owner: orchestrator. Do not edit without approval (see DATA_CONTRACTS.md)."""
from __future__ import annotations

# ── Canonical hourly frame
TIMESTAMP = "timestamp"
ENERGY = "energy_kwh"
TEMP = "temp_c"
OCCUPANCY = "occupancy"
IS_WORKDAY = "is_workday"
IS_WORK_HOUR = "is_work_hour"
IS_IMPUTED = "is_imputed"
CANON_COLS = [TIMESTAMP, ENERGY, TEMP, OCCUPANCY, IS_WORKDAY, IS_WORK_HOUR, IS_IMPUTED]
REQUIRED_COLS = [TIMESTAMP, ENERGY, TEMP]

# Keyword aliases for fuzzy column mapping (lower-cased, matched as substrings).
# Raw-only columns (date / hour / day type / hour type) are resolved into canonical ones by the loader.
COLUMN_ALIASES: dict[str, list[str]] = {
    "date": ["tarix", "date", "gün", "day"],
    "hour": ["saat", "hour", "time", "vaxt"],
    "datetime": ["datetime", "timestamp", "tarix və saat", "date_time"],
    ENERGY: ["elektrik", "kvt", "kwh", "sərfiyyat", "istehlak", "energy", "consumption", "load",
                "power", "güc", "enerji", "demand", "kw", "mwh", "mvt"],  # power/MW headers: loader converts units
    TEMP: ["temperatur", "temp", "°c", "hava"],
    OCCUPANCY: ["işçi", "istifadəçi", "nəfər", "occupancy", "people", "persons", "doluluq"],
    "day_type": ["iş / qeyri-iş günü", "iş günü", "workday", "day type", "day_type"],
    "hour_type": ["iş / qeyri-iş saatı", "iş saatı", "work hour", "hour_type"],
    "note": ["qeyd", "note", "comment"],
}
# Resolution order for column mapping. Each raw column is claimed by at most ONE key, first
# key in this order wins. Specific keys go before generic ones because aliases collide on the
# real file: "saat" ⊂ "kVt·saat" and "İş / qeyri-iş saatı"; "gün" ⊂ "İş / qeyri-iş günü".
ALIAS_RESOLUTION_ORDER = ["datetime", "day_type", "hour_type", ENERGY, TEMP, OCCUPANCY, "note", "date", "hour"]


def normalize_label(s: object) -> str:
    """Normalise a header or categorical cell for matching.

    Python's str.lower() maps 'İ' to 'i' + U+0307 (combining dot), so 'İş günü'.lower() != 'iş günü'.
    Always compare labels/values through this function, never through bare .lower().
    """
    t = str(s).replace("İ", "i").replace("̇", "").lower()
    return " ".join(t.split())


# Categorical values, compared by EXACT equality after normalize_label() (not substring:
# "qeyri-iş günü" contains "iş günü").
WORKDAY_VALUES = {"iş günü", "workday", "working day", "1", "true", "yes"}
NONWORKDAY_VALUES = {"qeyri-iş günü", "non-working day", "weekend", "holiday", "0", "false", "no"}
WORK_HOUR_VALUES = {"iş saatı", "work hour", "working hour", "1", "true", "yes"}
NONWORK_HOUR_VALUES = {"qeyri-iş saatı", "qeyri-iş günü", "non-working hour", "0", "false", "no"}

# ── Building constants (defaults; config may override)
BASE_TEMP_C = 18.0
WORK_START_HOUR = 8
WORK_END_HOUR = 18  # exclusive
STAFF = 1600
AREA_M2 = 18600

# ── Day parts (official wording — must match exactly)
DP_NIGHT = "gecə"            # 23:00–04:59
DP_EARLY = "səhər tezdən"    # 05:00–07:59
DP_WORK = "iş saatları"      # 08:00–17:59
DP_EVENING = "axşam"         # 18:00–22:59
DP_ALLDAY = "bütün gün"
DP_NONWORKDAY = "qeyri-iş günü"
DAY_PARTS = [DP_NIGHT, DP_EARLY, DP_WORK, DP_EVENING, DP_ALLDAY, DP_NONWORKDAY]


def hour_to_day_part(hour: int) -> str:
    """Day part of a single hour on a working day (official ranges)."""
    if hour >= 23 or hour <= 4:
        return DP_NIGHT
    if 5 <= hour <= 7:
        return DP_EARLY
    if 8 <= hour <= 17:
        return DP_WORK
    return DP_EVENING


# ── Prediction columns
BASELINE = "baseline_kwh"   # q = 0.50
UPPER = "upper_kwh"         # q = 0.85
EXCESS = "excess_kwh"       # max(0, energy - baseline)
ANOMALY_FLAG = "anomaly_flag"
QUANTILE_BASELINE = 0.50
QUANTILE_UPPER = 0.85  # nominal; ml fits 0.88 so EMPIRICAL out-of-sample coverage ≈ 85 % (model_performance.md)

# ── Findings (internal)
FINDING_FIELDS = [
    "start_time", "end_time", "day_part", "category", "excess_kwh", "probable_cause",
    "evidence", "n_hours", "n_days", "estimated_savings_azn", "recommendation", "confidence",
]
MAX_FINDINGS = 25

# ── Finding confidence (value of the `confidence` field)
CONF_HIGH = "yüksək"
CONF_MEDIUM = "orta"
CONF_LOW = "aşağı"
# Structural: a constant offset with no event edges (e.g. present for most of the period). NOT a
# finding for the official table and NOT in headline savings; exported to the "Detallar" sheet as a
# recommendation with its own stated assumption.
CONF_STRUCTURAL = "struktur"
CONFIDENCE_LEVELS = [CONF_HIGH, CONF_MEDIUM, CONF_LOW, CONF_STRUCTURAL]

# ── Export (official format, exact headers)
EXPORT_COLUMNS = [
    "№", "Başlanğıc tarixi", "Son tarix", "Günün hissəsi",
    "Artıq istehlak, kVt·saat", "Ehtimal olunan səbəb", "Sübut (qısa)",
]
EXPORT_MAP = {
    "start_time": "Başlanğıc tarixi", "end_time": "Son tarix", "day_part": "Günün hissəsi",
    "excess_kwh": "Artıq istehlak, kVt·saat", "probable_cause": "Ehtimal olunan səbəb",
    "evidence": "Sübut (qısa)",
}
EXPORT_DATETIME_FMT = "%Y-%m-%d %H:%M"

# ── Money (tariff is a config input, verify before quoting it in the presentation)
DEFAULT_TARIFF_AZN_PER_KWH = None  # set in src/pipeline/config.py after checking the current non-household tariff
