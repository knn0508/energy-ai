"""Summary numbers and a short console/markdown report (DATA_CONTRACTS §7). Owner: pipeline.

Savings assumptions (also written into the report):
- waste_kwh = Σ finding kWh (each finding's kWh comes from the anomaly stage, signed vs. baseline);
- savings_kwh_year = waste_kwh scaled to 365 days of the measured period length (if the input covers
  a full year this is the identity), i.e. the found waste is assumed avoidable and to recur at the
  same rate without intervention;
- savings_azn_year = savings_kwh_year × tariff (energy charge only; fixed monthly fee excluded).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src import contracts as C

HOURS_PER_YEAR = 8760.0


def _period_hours(hourly: pd.DataFrame) -> float:
    ts = pd.to_datetime(hourly[C.TIMESTAMP])
    measured = hourly[C.ENERGY].notna() if C.ENERGY in hourly else pd.Series(True, index=hourly.index)
    return float(measured.sum()) or float(len(ts))


ANNUALISATION_WARN_FACTOR = 3.0
# Findings whose `confidence` is one of these count toward the *_confident summary keys.
CONFIDENT_LEVELS = ("yüksək", "orta")


def _positive_kwh(findings: pd.DataFrame | None, confident_only: bool = False) -> float:
    if findings is None or not len(findings):
        return 0.0
    kwh = pd.to_numeric(findings["excess_kwh"], errors="coerce").clip(lower=0)
    if confident_only:
        conf = findings["confidence"] if "confidence" in findings else pd.Series(pd.NA, index=findings.index)
        kwh = kwh[conf.astype("string").str.strip().str.lower().isin(CONFIDENT_LEVELS).fillna(False).to_numpy()]
    return float(kwh.sum())


def build_summary(hourly: pd.DataFrame, findings: pd.DataFrame, tariff_azn_per_kwh: float | None,
                  annualisation_warn_factor: float = ANNUALISATION_WARN_FACTOR) -> dict:
    ts = pd.to_datetime(hourly[C.TIMESTAMP])
    total = float(pd.to_numeric(hourly[C.ENERGY], errors="coerce").sum())
    waste = _positive_kwh(findings)
    waste_conf = _positive_kwh(findings, confident_only=True)
    hours = _period_hours(hourly)
    annual_factor = HOURS_PER_YEAR / hours if hours else np.nan
    sav_kwh = waste * annual_factor
    sav_azn = sav_kwh * tariff_azn_per_kwh if tariff_azn_per_kwh else None
    sav_kwh_conf = waste_conf * annual_factor
    sav_azn_conf = sav_kwh_conf * tariff_azn_per_kwh if tariff_azn_per_kwh else None
    n_conf = 0
    if findings is not None and len(findings) and "confidence" in findings:
        n_conf = int(findings["confidence"].astype("string").str.strip().str.lower()
                     .isin(CONFIDENT_LEVELS).fillna(False).sum())
    return {
        "total_kwh": round(total, 1),
        "waste_kwh": round(waste, 1),
        "waste_pct": round(100.0 * waste / total, 2) if total > 0 else 0.0,
        "n_findings": int(len(findings)) if findings is not None else 0,
        "savings_kwh_year": round(float(sav_kwh), 0),
        "savings_azn_year": None if sav_azn is None else round(float(sav_azn), 0),
        "period_start": ts.min().strftime(C.EXPORT_DATETIME_FMT),
        "period_end": ts.max().strftime(C.EXPORT_DATETIME_FMT),
        # extras (not in the contract's required keys)
        # same, counting only findings with confidence in CONFIDENT_LEVELS (low-confidence rule rows excluded)
        "waste_kwh_confident": round(waste_conf, 1),
        "waste_pct_confident": round(100.0 * waste_conf / total, 2) if total > 0 else 0.0,
        "n_findings_confident": n_conf,
        "savings_kwh_year_confident": round(float(sav_kwh_conf), 0),
        "savings_azn_year_confident": None if sav_azn_conf is None else round(float(sav_azn_conf), 0),
        "measured_hours": int(hours),
        "annualisation_factor": round(float(annual_factor), 4),
        # True when the file covers < 1/warn_factor of a year: the ×factor extrapolation assumes the
        # found waste rate holds in seasons that were never measured.
        "annualisation_uncertain": bool(np.isfinite(annual_factor) and annual_factor > annualisation_warn_factor),
        "tariff_azn_per_kwh": tariff_azn_per_kwh,
    }


def assumptions_text(summary: dict, tariff_source: str = "") -> list[str]:
    lines = [
        f"İsraf = tapıntıların kVt·saat cəmi (baza modelinə nisbətən, işarəli fərq): {summary['waste_kwh']:,.0f}",
        f"İllik qənaət = israf × {summary['annualisation_factor']} "
        f"(8760 / {summary['measured_hours']} ölçülmüş saat); tapılan israfın aradan qaldırılacağı fərz edilir",
    ]
    if summary.get("tariff_azn_per_kwh"):
        lines.append(f"Tarif {summary['tariff_azn_per_kwh']} AZN/kVt·saat — {tariff_source} (sabit aylıq haqq daxil deyil)")
    else:
        lines.append("Tarif təyin edilməyib — AZN qənaəti hesablanmayıb")
    if summary.get("annualisation_uncertain"):
        lines.append(f"DİQQƏT: fayl ilin yalnız ~{100 / summary['annualisation_factor']:.0f} %-ni əhatə edir — "
                     "illik ekstrapolyasiya qeyri-müəyyəndir (digər mövsümlər ölçülməyib)")
    return lines


def render_report(summary: dict, findings: pd.DataFrame, timings: dict | None = None,
                  warnings: list[str] | None = None, tariff_source: str = "", top_n: int = 5) -> str:
    s = summary
    azn = "—" if s["savings_azn_year"] is None else f"{s['savings_azn_year']:,.0f} AZN"
    azn_c = "—" if s.get("savings_azn_year_confident") is None else f"{s['savings_azn_year_confident']:,.0f} AZN"
    out = [
        "# Enerji israfı — xülasə",
        f"Dövr: {s['period_start']} → {s['period_end']}",
        f"Ümumi istehlak: {s['total_kwh']:,.0f} kVt·saat",
        f"Tapılan israf: {s['waste_kwh']:,.0f} kVt·saat ({s['waste_pct']:.1f} %), {s['n_findings']} tapıntı",
        f"İllik qənaət potensialı: {s['savings_kwh_year']:,.0f} kVt·saat ≈ {azn}",
        f"  yalnız etibarlı tapıntılar ({'/'.join(CONFIDENT_LEVELS)}, {s['n_findings_confident']} sətir): "
        f"israf {s['waste_kwh_confident']:,.0f} kVt·saat ({s['waste_pct_confident']:.1f} %), "
        f"illik {s['savings_kwh_year_confident']:,.0f} kVt·saat ≈ {azn_c}",
        "",
        "## Fərziyyələr",
        *[f"- {a}" for a in assumptions_text(s, tariff_source)],
    ]
    if findings is not None and len(findings):
        top = findings.assign(kwh_sort=pd.to_numeric(findings["excess_kwh"], errors="coerce")) \
            .sort_values("kwh_sort", ascending=False).head(top_n)
        out += ["", f"## Ən böyük {len(top)} tapıntı"]
        for i, r in enumerate(top.itertuples(index=False), 1):
            st = pd.Timestamp(r.start_time).strftime(C.EXPORT_DATETIME_FMT)
            en = pd.Timestamp(r.end_time).strftime(C.EXPORT_DATETIME_FMT)
            out.append(f"{i}. {st} → {en} | {r.day_part} | {r.kwh_sort:,.0f} kVt·saat | {r.probable_cause}")
    if warnings:
        out += ["", "## Xəbərdarlıqlar", *[f"- {w}" for w in warnings]]
    if timings:
        out += ["", "## Mərhələlər (s)", *[f"- {k}: {v:.2f}" for k, v in timings.items()]]
    return "\n".join(out)
