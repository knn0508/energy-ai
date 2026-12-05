"""EDA + waste-candidate scan. Reproduce: python notebooks/eda_2025.py [input_file]

Writes reports/figures/*.html and reports/eda_numbers.json (all numbers quoted in eda_report.md).
Method (no model training): for every (day-type, hour) the baseline of a day is the MEDIAN of the
same hour on CLEAN days of the same type whose daily mean temperature is within ±TBW °C.
Temperature in the file is a smooth seasonal curve, so temperature-matching compares spring vs autumn
days with the same weather. Pass 1 uses a low quantile to flag suspicious days; pass 2 excludes them.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.contracts import (ENERGY, IS_WORK_HOUR, IS_WORKDAY, OCCUPANCY, TEMP, TIMESTAMP,  # noqa: E402
                           hour_to_day_part)
from src.data.loader import load_dataset  # noqa: E402
from src.data.preprocessing import preprocess  # noqa: E402

FIG = ROOT / "reports/figures"
TBW = 1.5            # °C window for temperature matching
FLAG_KWH_H = 25.0    # day flagged if its work-hour mean residual exceeds this (pass 1)
MIN_REF = 6


def _save(fig, name: str) -> None:
    FIG.mkdir(parents=True, exist_ok=True)
    fig.write_html(FIG / f"{name}.html", include_plotlyjs="cdn")


def temp_matched_baseline(d: pd.DataFrame, clean: pd.Series, q: float) -> pd.Series:
    out = pd.Series(np.nan, index=d.index)
    for (_, _), g in d.groupby([IS_WORKDAY, "h"]):
        t, y, ok = g.tday.to_numpy(), g[ENERGY].to_numpy(), clean.loc[g.index].to_numpy()
        b = np.empty(len(g))
        for i, ti in enumerate(t):
            for bw in (TBW, 2 * TBW, 4 * TBW):
                m = ok & (np.abs(t - ti) <= bw)
                if m.sum() >= MIN_REF:
                    break
            b[i] = np.quantile(y[m], q) if m.any() else np.nan
        out.loc[g.index] = b
    return out


def blocks(flags: pd.Series, max_gap_days: int = 4) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """Merge flagged dates into blocks; gaps up to max_gap_days calendar days are bridged."""
    days = sorted(flags[flags].index)
    out = []
    for dte in days:
        if out and (dte - out[-1][1]).days <= max_gap_days:
            out[-1][1] = dte
        else:
            out.append([dte, dte])
    return [tuple(b) for b in out]


# Windows tightened by inspecting daily residuals (2025 file only; used for the report table, never in pipeline).
REPORT_WINDOWS_2025 = [("2025-06-23", "2025-07-16"), ("2025-08-25", "2025-09-26"), ("2025-04-07", "2025-04-28"),
                       ("2025-11-12", "2025-11-28"), ("2025-01-21", "2025-01-31"), ("2025-08-13", "2025-08-20"),
                       ("2025-04-29", "2025-05-06"), ("2025-11-04", "2025-11-06"), ("2025-01-15", "2025-01-16")]


def main(path: str, windows=()) -> dict:
    d = preprocess(load_dataset(path))
    d["h"] = d[TIMESTAMP].dt.hour
    d["date"] = d[TIMESTAMP].dt.normalize()
    d["dp"] = d.h.map(hour_to_day_part)
    d["tday"] = d.date.map(d.groupby("date")[TEMP].mean())
    dow = d[TIMESTAMP].dt.day_of_week
    d["dtype"] = np.where(d[IS_WORKDAY], "iş günü", np.where(dow < 5, "bayram (həftə içi)", "həftəsonu"))
    N = {}

    # ── profiles
    N["total_kwh"] = round(d[ENERGY].sum(), 1)
    N["n_workdays"] = int(d.groupby("date")[IS_WORKDAY].first().sum())
    prof = d.pivot_table(index="h", columns="dtype", values=ENERGY, aggfunc="median")
    N["profile_median_by_hour"] = prof.round(1).to_dict()
    wdn = d[d[IS_WORKDAY] & d.dp.eq("gecə")][ENERGY]
    nwd = d[~d[IS_WORKDAY]][ENERGY]
    N["workday_night_median"] = round(wdn.median(), 1)
    N["nonworkday_median"] = round(nwd.median(), 1)
    N["workhour_median"] = round(d[d[IS_WORK_HOUR]][ENERGY].median(), 1)
    N["base_load_p05"] = round(d[ENERGY].quantile(0.05), 1)
    N["share_kwh_in_work_hours"] = round(d[d[IS_WORK_HOUR]][ENERGY].sum() / d[ENERGY].sum() * 100, 1)
    mon = d.groupby([d[TIMESTAMP].dt.month, "dtype"])[ENERGY].mean().unstack().round(1)
    N["monthly_mean_by_dtype"] = mon.to_dict()
    N["monthly_temp"] = d.groupby(d[TIMESTAMP].dt.month)[TEMP].mean().round(1).to_dict()
    wh = d[d[IS_WORK_HOUR]]
    N["kwh_per_person_workhours"] = round(wh[ENERGY].sum() / wh[OCCUPANCY].sum(), 3) if wh[OCCUPANCY].notna().any() else None

    _save(px.line(prof, markers=True, labels={"h": "saat", "value": "kWh/saat (median)"},
                  title="Saatlıq profil gün tipinə görə"), "profile_hour_daytype")

    # energy vs temperature
    day = d.groupby("date").agg(wd=(IS_WORKDAY, "first"), t=("tday", "first"))
    day["work"] = d[d[IS_WORK_HOUR]].groupby("date")[ENERGY].mean()
    day["off"] = d[~d[IS_WORK_HOUR]].groupby("date")[ENERGY].mean()
    dd = day.reset_index()
    _save(px.scatter(dd[dd.wd], x="t", y="work", color=dd[dd.wd].date.dt.month, hover_data=["date"],
                     labels={"t": "gün orta °C", "work": "kWh/saat"},
                     title="İş saatları orta yük vs temperatur (rəng = ay)"), "energy_vs_temp_workhours")
    _save(px.scatter(dd, x="t", y="off", color="wd", hover_data=["date"],
                     labels={"t": "gün orta °C", "off": "kWh/saat", "wd": "iş günü"},
                     title="Qeyri-iş saatları orta yük vs temperatur"), "energy_vs_temp_offhours")

    # ── pass 1: low-quantile baseline, flag days
    allclean = pd.Series(True, index=d.index)
    d["b1"] = temp_matched_baseline(d, allclean, 0.35)
    d["r1"] = d[ENERGY] - d.b1
    r1 = d.groupby(["date", "dp"]).r1.mean().unstack()
    wdflag = r1["iş saatları"].where(day.wd).gt(FLAG_KWH_H)
    nwd_mean_r = d[~d[IS_WORKDAY]].groupby("date").r1.mean()
    # ── pass 2: median of clean days
    flagged_dates = set(wdflag[wdflag].index)
    clean = ~(d.date.isin(flagged_dates) & d[IS_WORK_HOUR])
    d["base"] = temp_matched_baseline(d, clean, 0.50)
    d["res"] = d[ENERGY] - d.base
    N["residual_mad_by_daypart"] = (d.groupby("dp").res.apply(lambda s: (s - s.median()).abs().median() * 1.4826)
                                    .round(1).to_dict())

    day["work_res"] = d[d[IS_WORK_HOUR]].groupby("date").res.mean()
    day["occ"] = d[d[IS_WORK_HOUR]].groupby("date")[OCCUPANCY].mean()
    flags = day.work_res.where(day.wd).gt(FLAG_KWH_H)
    cands = []
    for s, e in blocks(flags):
        m = d[IS_WORK_HOUR] & d.date.between(s, e)
        sub = d[m]
        n_days = sub.date.nunique()
        if n_days < 2:
            continue
        hr = sub.groupby("h").res.mean()
        ref = d[d[IS_WORK_HOUR] & ~d.date.isin(flagged_dates) & d.tday.between(sub.tday.min() - TBW, sub.tday.max() + TBW)]
        cands.append({
            "start": str(s.date()), "end": str(e.date()), "day_part": "iş saatları", "hours": "08:00–17:59",
            "n_workdays": int(n_days), "excess_kwh": round(sub.res.sum(), 0),
            "excess_kwh_pos": round(sub.res.clip(lower=0).sum(), 0),
            "mean_load": round(sub[ENERGY].mean(), 1), "mean_baseline": round(sub.base.mean(), 1),
            "excess_pct": round(sub.res.sum() / sub.base.sum() * 100, 1),
            "temp_range": [round(sub.tday.min(), 1), round(sub.tday.max(), 1)],
            "occ_mean": round(sub[OCCUPANCY].mean(), 0), "occ_ref_mean": round(ref[OCCUPANCY].mean(), 0),
            "peak_hour_excess": {int(k): round(v, 0) for k, v in hr.nlargest(3).items()},
            "share_hours_above_base": round((sub.res > 0).mean() * 100, 0),
        })
    cands.sort(key=lambda c: -c["excess_kwh"])
    N["workhour_candidates"] = cands

    # off-hours / non-workday scans (same baseline)
    def runs(series, thr, label, dp):
        out = []
        for s, e in blocks(series.gt(thr), max_gap_days=7):
            idx = series.loc[s:e]
            out.append({"start": str(s.date()), "end": str(e.date()), "day_part": dp, "label": label,
                        "n_days": int(idx.gt(thr).sum()), "mean_res": round(idx[idx.gt(thr)].mean(), 1)})
        return out
    nwd_r = d[~d[IS_WORKDAY]].groupby("date").res.mean()
    N["nonworkday_runs"] = runs(nwd_r, 2.0, "qeyri-iş günü ortalama artıq", "qeyri-iş günü")
    for dp in ["gecə", "səhər tezdən", "axşam"]:
        s = d[d[IS_WORKDAY] & d.dp.eq(dp)].groupby("date").res.mean()
        N[f"workday_{dp}_runs"] = runs(s, 4.0, f"iş günü {dp} artıq", dp)
    N["nonworkday_vs_workday_night_gap"] = {
        "nwd_median": round(nwd.median(), 1), "wd_night_median": round(wdn.median(), 1),
        "excess_kwh_if_nwd_at_wd_night_level": round((nwd - wdn.median()).clip(lower=0).sum(), 0),
        "n_nwd_days": int((~day.wd).sum()),
    }
    wh2 = d[d[IS_WORK_HOUR]]
    N["daily_occ_workhours_mean_sd"] = [round(wh2.groupby("date")[OCCUPANCY].mean().mean(), 0),
                                        round(wh2.groupby("date")[OCCUPANCY].mean().std(), 1)]
    N["report_windows"] = []
    for a, b in windows:
        x = wh2[wh2.date.between(a, b)]
        N["report_windows"].append({"start": a, "end": b, "n_workdays": int(x.date.nunique()),
                                    "excess_kwh": round(x.res.sum(), 0), "mean_actual": round(x[ENERGY].mean(), 0),
                                    "mean_base": round(x.base.mean(), 0),
                                    "excess_pct": round(x.res.sum() / x.base.sum() * 100, 1),
                                    "occ": round(x[OCCUPANCY].mean(), 0), "pct_hours_above": round((x.res > 0).mean() * 100, 0)})
    N["sum_workhour_candidates_kwh"] = round(sum(c["excess_kwh"] for c in cands), 0)

    # figures: daily work-hour residual, heatmap
    wdd = day[day.wd]
    fig = go.Figure(go.Bar(x=wdd.index, y=wdd.work_res,
                           marker_color=np.where(flags.loc[wdd.index], "crimson", "gray")))
    fig.add_hline(y=FLAG_KWH_H, line_dash="dash")
    for c in cands:
        fig.add_vrect(x0=c["start"], x1=pd.Timestamp(c["end"]) + pd.Timedelta("1D"), fillcolor="red", opacity=.12, line_width=0)
    fig.update_layout(title="İş saatları: faktiki − temperatur-uyğun baza (kWh/saat, gündəlik orta)")
    _save(fig, "workhour_residual_daily")

    wk = d[d[IS_WORKDAY]].assign(wk=lambda x: x.date.dt.to_period("W").dt.start_time)
    hm = wk.pivot_table(index="h", columns="wk", values="res", aggfunc="mean")
    _save(px.imshow(hm, aspect="auto", color_continuous_scale="RdBu_r", zmin=-150, zmax=150,
                    labels={"x": "həftə", "y": "saat", "color": "kWh/saat"},
                    title="İş günləri: saat × həftə artıq yük"), "heatmap_hour_week_residual")

    _save(px.scatter(day.reset_index(), x="date", y="off", color="wd",
                     labels={"off": "kWh/saat", "wd": "iş günü"}, title="Baza yük (qeyri-iş saatları orta)"),
          "baseload_daily")
    return N


if __name__ == "__main__":
    src = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "data/raw/Dataset_2025_ENERGY_AI_HACKATHON_v2.xlsx")
    N = main(src, REPORT_WINDOWS_2025 if len(sys.argv) <= 1 else ())
    (ROOT / "reports/eda_numbers.json").write_text(json.dumps(N, ensure_ascii=False, indent=1, default=str))
    for k in ["workhour_candidates", "nonworkday_runs", "workday_gecə_runs", "workday_səhər tezdən_runs",
              "workday_axşam_runs", "nonworkday_vs_workday_night_gap", "residual_mad_by_daypart",
              "sum_workhour_candidates_kwh", "total_kwh", "report_windows", "daily_occ_workhours_mean_sd"]:
        print(k, json.dumps(N[k], ensure_ascii=False, indent=0, default=str))
