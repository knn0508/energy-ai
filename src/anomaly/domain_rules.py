"""Thresholds and physical/domain rules for waste detection (owner: anomaly).

Everything tunable lives in DEFAULT_CONFIG. Nothing here is specific to the 2025 file:
noise scales, references and minimum sizes are derived from the data at run time.
"""
from __future__ import annotations

from copy import deepcopy

from src import contracts as C

DEFAULT_CONFIG: dict = {
    # ── segment flags (z = mean residual of a day-part segment / day-to-day noise of that day part)
    "z_hi": 3.0,             # a segment is "strongly elevated" above this
    "z_lo": 1.5,             # a run may continue through segments above this
    "min_rel_hi": 0.05,      # strong segments must also exceed baseline by ≥ 5 %
    "min_abs_hi_kwh_h": 1.0, # … and by ≥ 1 kWh/h (meter resolution guard)
    "max_bridge": 1,         # weak-but-positive segments allowed between elevated ones inside a run
    # ── run acceptance
    "min_hi_segments": 2,    # recurring pattern needs ≥ 2 strongly elevated segments …
    "z_single": 5.0,         # … or one segment this extreme (isolated episode)
    "min_run_rel": 0.05,     # run mean excess / run mean baseline
    "run_min_z": 4.0,        # run significance: Σ excess / √Σ noise² (two segments at z=3 → 4.2)
    "min_kwh_abs": 50.0,     # absolute floor (kWh)
    "min_rate_frac": 0.06,   # run mean excess (kWh/h) ≥ this × building mean hourly load (data-derived)
    "allday_min_off_share": 0.3,  # share of an all-day event's kWh that must lie OUTSIDE work hours
    "min_kwh_frac": 0.0005,  # runs below this share of total metered energy are 'small': confidence ≤ orta
    "max_gap_days": {"default": 7.0, C.DP_NONWORKDAY: 16.0},  # calendar gap that breaks a run
    # ── change-point split inside a run (two problems back to back)
    "cp_min_segments": 2,
    "cp_min_t": 10.0,
    "cp_min_rel_step": 0.5,
    # ── a rule run covering ≥ this share of the period with a rule reference has no event edges:
    #    one 'struktur' row, outside dedupe / all-day merge
    "structural_min_share": 0.5,
    # ── all-day merge: runs of ≥ N different day parts overlapping in time → one "bütün gün" row
    "allday_min_parts": 3,
    # calendar-day all-day detector: workday counts if ≥ N of its day parts are elevated (z_lo) and
    # ≥ M strongly (z_hi); a non-working day counts if strongly elevated; ≥ min_days consecutive days
    "allday_day_min_lo": 3,
    "allday_day_min_hi": 2,
    "allday_min_days": 2,
    "allday_off_min_rel": 0.15,
    "allday_max_gap_days": 3,   # normal non-working days that may separate two elevated workdays
    "allday_min_overlap": 0.5,
    # ── rule detector: non-working days vs unoccupied workday nights nearby
    "offhours_rule": True,
    "offhours_ref_window_days": 7,
    "offhours_min_ref_hours": 12,
    "offhours_min_rel": 0.08,
    # ── occupancy effect on non-working days (fitted on the file's own data)
    "occupancy_adjust": True,
    "occ_high_mad": 5.0,       # 'busy day off' = occupancy above median + this × MAD …
    "occ_high_rel": 1.0,       # … and above median × (1 + this)
    "occ_min_high_hours": 12,  # fewer busy hours → no adjustment
    "occ_min_high_days": 3,    # … or fewer distinct busy days
    # ── temperature regimes for cause wording (daily-mean outdoor °C)
    "heating_below_c": 12.0,
    "cooling_above_c": 22.0,
}


def make_config(config: dict | None = None, thresholds: dict | None = None) -> dict:
    """DEFAULT_CONFIG updated with `config` then `thresholds` (unknown keys are rejected)."""
    cfg = deepcopy(DEFAULT_CONFIG)
    for upd in (config or {}), (thresholds or {}):
        for k, v in upd.items():
            if k not in cfg:
                raise KeyError(f"unknown anomaly config key: {k!r}")
            if isinstance(cfg[k], dict) and isinstance(v, dict):
                cfg[k].update(v)
            else:
                cfg[k] = v
    return cfg


# ── Equipment groups (official names from the task) ───────────────────────────────────────────
EQ_CHILLER = "Mərkəzi çiller və VRF soyutma"
EQ_AHU = "AHU ventilyasiyası və VAV"
EQ_HEATING = "Mərkəzi isitmə: qazanxana və nasoslar"
EQ_HEATERS = "Fərdi elektrik qızdırıcıları və rozetkalar"
EQ_LIGHT_IT = "İşıqlandırma, liftlər və İT avadanlıqları"
EQ_SERVER = "Server otağının dəqiq kondisionerləri"


def temp_regime(temp_mean: float, cfg: dict) -> str:
    if temp_mean != temp_mean:  # NaN
        return "unknown"
    if temp_mean < cfg["heating_below_c"]:
        return "heating"
    if temp_mean > cfg["cooling_above_c"]:
        return "cooling"
    return "shoulder"


# (category, probable_cause, recommendation) per (day part, regime). Azerbaijani, engineering wording.
_WORK = {
    "cooling": ("İş saatlarında soyutma israfı",
                f"{EQ_CHILLER}: soyutma yükü eyni temperaturlu günlərdən yüksəkdir — kondensatorun çirklənməsi, "
                "temperatur təyinatının (setpoint) sürüşməsi və ya çillerlərin artıq sayda işləməsi ehtimalı",
                "Çiller/VRF temperatur təyinatını və işə düşmə ardıcıllığını yoxlayın, kondensatoru təmizləyin, "
                "kVt/ton göstəricisini həftəlik izləyin"),
    "heating": ("İş saatlarında isitmə israfı",
                f"{EQ_HEATERS} / {EQ_HEATING}: iş saatları ərzində isitmə yükü normadan yüksəkdir",
                "İsitmənin iş saatları üzrə işləmə qrafikini və temperatur təyinatını yoxlayın, "
                "fərdi qızdırıcılara taymerli rozetka qoyun"),
    "shoulder": ("Keçid mövsümündə isitmə-soyutma israfı",
                 f"{EQ_AHU}: isitmə/soyutma lazım olmayan temperaturda AHU tam hava sərfi ilə və ya "
                 "eyni vaxtda isitmə və soyutma rejimində işləyir",
                 "AHU/VAV rejimini (economizer, minimal hava sərfi) və isitmə-soyutma kilidini yoxlayın"),
}
_OFF = {
    C.DP_NIGHT: ("Gecə israfı",
                 f"{EQ_AHU} / {EQ_LIGHT_IT}: gecə rejiminə (setback) keçilmir, ventilyasiya və ya işıqlandırma "
                 "boş binada işləyir",
                 "Bina idarəetmə sisteminin (BMS) gecə qrafikini bərpa edin; boş binada AHU və işıqları avtomatik söndürün"),
    C.DP_EARLY: ("Səhər tezdən erkən işə salınma",
                 f"{EQ_AHU} / {EQ_HEATING}: isitmə-soyutma-ventilyasiya sistemi iş saatından xeyli əvvəl tam gücə keçir",
                 "Optimal start alqoritmi tətbiq edin — işəsalma vaxtını xarici temperatura görə hesablayın"),
    C.DP_EVENING: ("Axşam yükü azalmır",
                   f"{EQ_LIGHT_IT} / {EQ_AHU}: iş günü bitdikdən sonra yük baza səviyyəsinə enmir",
                   "18:00-dan sonra mərhələli söndürmə qrafiki və işıqlar üçün hərəkət sensorları tətbiq edin"),
    C.DP_NONWORKDAY: ("Qeyri-iş günü israfı",
                      f"{EQ_AHU} / {EQ_CHILLER}: qeyri-iş günlərində isitmə-soyutma-ventilyasiya sistemi (HVAC) və ya işıqlandırma iş günü gecəsi "
                      "səviyyəsinə endirilmir (bina boşdur)",
                      "Həftəsonu/bayram üçün bina idarəetmə sistemində (BMS) ayrıca təqvim qurun, növbətçi zonaları ayrıca idarə edin"),
    C.DP_ALLDAY: ("Gün boyu artıq yük",
                  f"{EQ_AHU} / {EQ_CHILLER}: avadanlıq 24 saat iş rejimində qalıb (qrafik söndürülməyib)",
                  "Bina idarəetmə sisteminin (BMS) iş qrafikini yoxlayın, əl ilə qoyulmuş istisna rejimlərini ləğv edin"),
}


# summer / mild-weather variants of the early-morning start-up text (heating is wrong there)
_EARLY = {
    "cooling": f"{EQ_CHILLER} / {EQ_AHU}: soyutma-ventilyasiya sistemi iş saatından xeyli əvvəl tam gücə keçir",
    "shoulder": f"{EQ_AHU}: ventilyasiya iş saatından xeyli əvvəl tam gücə keçir",
}
# days off with unusually many people: the building is NOT empty
_BUSY_CAT = "Qeyri-iş günü artıq yükü (insan sayı yüksək)"
_BUSY_REC = ("Qeyri-iş günü tədbir və növbə qrafikini BMS ilə uzlaşdırın: yalnız istifadə olunan "
             "zonalarda HVAC və işıqlandırma işləsin")


def describe(day_part: str, regime: str, peak_hour: int | None,
             occupancy: str = "normal", nights_elevated: bool = True) -> tuple[str, str, str]:
    """(category, probable_cause, recommendation) for an event.

    `occupancy` (non-working days): "normal" (building empty), "mixed" (a minority of busy hours),
    "adjusted" / "busy" (mostly unusually many people, effect removed / not removable) or
    "unknown" (no occupancy data). `nights_elevated` (all-day events): only then claim 24-hour running.
    """
    if day_part == C.DP_WORK:
        cat, cause, rec = _WORK.get(regime, _WORK["shoulder"])
        if peak_hour is not None and peak_hour <= 9:
            if regime == "heating":   # morning peak → warm-up / heaters switched on at arrival
                cause = (f"{EQ_HEATERS} / {EQ_HEATING}: səhər işə gəlişdə fərdi qızdırıcılar və isitmə "
                         "nasosları normadan artıq işləyir")
                rec = ("Mərkəzi isitmənin səhər əvvəlcədən qızdırma qrafikini düzəldin, fərdi qızdırıcılara "
                       "taymerli rozetka qoyun")
            else:
                cause += f"; artım ən çox saat {peak_hour:02d}:00-da — səhər işəsalma piki"
        return cat, cause, rec
    cat, cause, rec = _OFF.get(day_part, _OFF[C.DP_ALLDAY])
    if day_part == C.DP_ALLDAY and not nights_elevated:
        cause = (f"{EQ_AHU} / {EQ_CHILLER}: avadanlıq uzadılmış qrafiklə işləyir (erkən işə salınma və ya gec "
                 "söndürmə) və gündüz yükü yüksəkdir")
    elif day_part == C.DP_EARLY:
        cause = _EARLY.get(regime, cause)
    elif day_part == C.DP_NONWORKDAY and occupancy != "normal":
        if occupancy == "unknown":
            cause = cause.replace(" (bina boşdur)", "")
        elif occupancy == "mixed":
            cause = cause.replace("(bina boşdur)",
                                  "(günlərin çoxunda bina boşdur; ayrı-ayrı günlərdə insan sayı yüksəkdir)")
        else:
            note = ("insanların təsiri bazaya əlavə edilib, yalnız izah olunmayan artıq yük göstərilir"
                    if occupancy == "adjusted" else "artıq yükün bir hissəsi insanlarla izah oluna bilər")
            cat, rec = _BUSY_CAT, _BUSY_REC
            cause = (f"{EQ_AHU} / {EQ_CHILLER}: qeyri-iş günündə insan sayı adidən yüksəkdir; {note} — "
                     "HVAC və işıqlandırma istifadə olunmayan zonalarda da işləyə bilər")
    return cat, cause, rec
