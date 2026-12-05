"""FIXTURE ONLY — a synthetic PipelineResult for developing/testing the dashboard.

Used by the app only when the environment variable ENERGY_DEMO_FIXTURE=1 is set, and by the
dashboard unit tests. All numbers here are synthetic (seeded random) and must never be presented
as results on real data.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src import contracts as C
from src.data.validator import ValidationReport
from src.pipeline.orchestrator import PipelineResult
from src.pipeline.reporting import build_summary

FIXTURE_ENV = "ENERGY_DEMO_FIXTURE"
FIXTURE_TARIFF = 0.125


def _hourly(days: int, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    ts = pd.date_range("2025-01-06", periods=days * 24, freq="h")
    hour, dow = ts.hour.to_numpy(), ts.day_of_week.to_numpy()
    is_workday = dow < 5
    is_work_hour = is_workday & (hour >= C.WORK_START_HOUR) & (hour < C.WORK_END_HOUR)
    temp = 5 + 6 * np.sin((hour - 9) / 24 * 2 * np.pi) + rng.normal(0, 1, len(ts))
    baseline = np.where(is_work_hour, 160.0, 50.0) + 2.0 * np.clip(18 - temp, 0, None)
    energy = baseline + rng.normal(0, 4, len(ts))
    # Injected waste 1: nights 23:00–04:59 of the second week run +60 kWh.
    night = ((hour >= 23) | (hour <= 4)) & (ts >= ts[0] + pd.Timedelta(days=7)) \
        & (ts < ts[0] + pd.Timedelta(days=14))
    energy = energy + np.where(night, 60.0, 0.0)
    # Injected waste 2: the first Saturday runs +40 kWh all day.
    sat = (ts.normalize() == ts[0].normalize() + pd.Timedelta(days=5))
    energy = energy + np.where(sat, 40.0, 0.0)
    df = pd.DataFrame({
        C.TIMESTAMP: ts, C.ENERGY: energy, C.TEMP: temp,
        C.OCCUPANCY: np.where(is_work_hour, 1400.0, 5.0),
        C.IS_WORKDAY: is_workday, C.IS_WORK_HOUR: is_work_hour,
        C.IS_IMPUTED: False,
        C.BASELINE: baseline, C.UPPER: baseline + 8.0,
    })
    df["hour"] = hour
    df["day_part"] = [C.DP_NONWORKDAY if not w else C.hour_to_day_part(h) for h, w in zip(hour, is_workday)]
    df[C.EXCESS] = (df[C.ENERGY] - df[C.BASELINE]).clip(lower=0)
    df[C.ANOMALY_FLAG] = df[C.ENERGY] > df[C.UPPER]
    return df, night, sat


def _finding(hourly: pd.DataFrame, mask, day_part, category, cause, rec) -> dict:
    sub = hourly[mask]
    kwh = float((sub[C.ENERGY] - sub[C.BASELINE]).sum())
    return {
        "start_time": sub[C.TIMESTAMP].min(),
        "end_time": sub[C.TIMESTAMP].max() + pd.Timedelta(minutes=59),
        "day_part": day_part,
        "category": category,
        "excess_kwh": round(kwh, 1),
        "probable_cause": cause,
        "evidence": (f"Orta {sub[C.ENERGY].mean():.0f} kVt·saat/saat vs baza {sub[C.BASELINE].mean():.0f}; "
                     f"{sub[C.TIMESTAMP].dt.normalize().nunique()} gün"),
        "n_hours": int(len(sub)),
        "n_days": int(sub[C.TIMESTAMP].dt.normalize().nunique()),
        "estimated_savings_azn": round(kwh * FIXTURE_TARIFF, 1),
        "recommendation": rec,
        "confidence": "yüksək",
    }


def make_fixture_result(days: int = 28, seed: int = 0) -> PipelineResult:
    """Synthetic PipelineResult with two injected waste periods and matching findings (FIXTURE)."""
    hourly, night, sat = _hourly(days, seed)
    findings = pd.DataFrame([
        _finding(hourly, night, C.DP_NIGHT, "gecə yükü",
                 "Gecə HVAC/işıqlandırma sönmür (FIXTURE)", "Gecə rejimi cədvəlini yoxlayın"),
        _finding(hourly, sat, C.DP_NONWORKDAY, "qeyri-iş günü",
                 "Şənbə günü sistemlər işləyib (FIXTURE)", "BMS həftəsonu rejimini aktivləşdirin"),
    ], columns=C.FINDING_FIELDS)
    structural = {**_finding(hourly, ~hourly[C.IS_WORKDAY], C.DP_NONWORKDAY, "struktur",
                             "Qeyri-iş günlərində sabit artıq yük (FIXTURE)", "Həftəsonu yük profilini audit edin"),
                  "confidence": C.CONF_STRUCTURAL}
    structural["excess_kwh"] = 500.0
    structural["estimated_savings_azn"] = round(500.0 * FIXTURE_TARIFF, 1)
    official = findings
    findings = pd.concat([findings, pd.DataFrame([structural], columns=C.FINDING_FIELDS)], ignore_index=True)
    summary = build_summary(hourly, official, FIXTURE_TARIFF)
    summary["n_findings"] = len(official)
    summary["structural_kwh"] = structural["excess_kwh"]
    summary["model_source"] = "FIXTURE"
    return PipelineResult(
        hourly=hourly, findings=findings, summary=summary,
        validation=ValidationReport(warnings=["FIXTURE data — synthetic"], stats={"rows": len(hourly)}),
        timings={"load": 0.0, "baseline": 0.0, "findings": 0.0, "total": 0.0},
        model_source="FIXTURE", warnings=["FIXTURE: synthetic result, not real data"],
    )
