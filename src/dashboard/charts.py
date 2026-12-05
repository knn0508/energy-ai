"""Plotly figure builders for the dashboard (offline: Streamlit bundles plotly.js)."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from src import contracts as C
from src.dashboard.transforms import (finding_hours_mask, findings_hours_mask, flagged_hours, heatmap_matrix,
                                      waste_by)

COL_ACTUAL = "#1f4e79"
COL_BASE = "#2e8b57"
COL_BAND = "rgba(46,139,87,0.15)"
COL_WASTE = "#d62728"
COL_FLAG_OTHER = "rgba(214,39,40,0.35)"
COL_SELECTED = "#7f0000"


def timeseries(hourly: pd.DataFrame, findings: pd.DataFrame | None = None,
               x_range: tuple | None = None, highlight: pd.Series | dict | None = None) -> go.Figure:
    """Actual vs baseline (q50) with the q50–q85 band. Hours covered by a finding (window ∩ day part) are
    red; other > q85 hours are faint red; the selected finding is outlined."""
    ts = pd.to_datetime(hourly[C.TIMESTAMP])
    fig = go.Figure()
    if C.UPPER in hourly and C.BASELINE in hourly:
        fig.add_trace(go.Scattergl(x=ts, y=hourly[C.UPPER], mode="lines", line=dict(width=0),
                                   hoverinfo="skip", showlegend=False))
        fig.add_trace(go.Scattergl(x=ts, y=hourly[C.BASELINE], mode="lines", fill="tonexty",
                                   fillcolor=COL_BAND, line=dict(width=0), hoverinfo="skip",
                                   name="Norma zolağı (q50–q85)"))
    fig.add_trace(go.Scattergl(x=ts, y=hourly[C.ENERGY], mode="lines", name="Faktiki",
                               line=dict(color=COL_ACTUAL, width=1)))
    if C.BASELINE in hourly:
        fig.add_trace(go.Scattergl(x=ts, y=hourly[C.BASELINE], mode="lines", name="Baza (q50)",
                                   line=dict(color=COL_BASE, width=1, dash="dot")))
    in_find = findings_hours_mask(hourly, findings) if findings is not None and len(findings) else \
        pd.Series(False, index=hourly.index)
    fl = flagged_hours(hourly)
    other = fl[~in_find.reindex(fl.index, fill_value=False)]
    if len(other):
        fig.add_trace(go.Scattergl(x=pd.to_datetime(other[C.TIMESTAMP]), y=other[C.ENERGY], mode="markers",
                                   name="> q85 (tapıntıya düşməyən)",
                                   marker=dict(color=COL_FLAG_OTHER, size=3)))
    fh = hourly[in_find]
    if len(fh):
        fig.add_trace(go.Scattergl(x=pd.to_datetime(fh[C.TIMESTAMP]), y=fh[C.ENERGY], mode="markers",
                                   name="Tapıntı saatı (israf)", marker=dict(color=COL_WASTE, size=4)))
    if highlight is not None:
        fig.add_vrect(x0=highlight["start_time"], x1=highlight["end_time"], fillcolor="rgba(0,0,0,0)",
                      line=dict(color=COL_WASTE, width=1, dash="dash"), layer="below")
        sh = hourly[finding_hours_mask(hourly, highlight)]
        if len(sh):
            fig.add_trace(go.Scattergl(x=pd.to_datetime(sh[C.TIMESTAMP]), y=sh[C.ENERGY], mode="markers",
                                       name="Seçilmiş tapıntı",
                                       marker=dict(color=COL_SELECTED, size=7, symbol="circle-open")))
    fig.update_layout(
        height=430, margin=dict(l=10, r=10, t=30, b=10), hovermode="x unified",
        legend=dict(orientation="h", y=1.08, x=0), yaxis_title="kVt·saat",
        xaxis=dict(rangeslider=dict(visible=True, thickness=0.06), type="date",
                   range=list(x_range) if x_range else None),
    )
    return fig


def heatmap(hourly: pd.DataFrame, only_flagged: bool = True) -> go.Figure:
    m = heatmap_matrix(hourly, only_flagged)
    fig = go.Figure(go.Heatmap(
        z=m.T.values, x=[pd.Timestamp(d) for d in m.index], y=list(m.columns),
        colorscale="Reds", colorbar=dict(title="kVt·saat"),
        hovertemplate="%{x|%Y-%m-%d} saat %{y}:00<br>artıq %{z:.1f} kVt·saat<extra></extra>",
    ))
    fig.update_layout(height=380, margin=dict(l=10, r=10, t=10, b=10),
                      yaxis=dict(title="Saat", dtick=2, autorange="reversed"), xaxis_title="Tarix")
    return fig


def waste_bar(findings: pd.DataFrame, col: str, title: str, value: str = "excess_kwh",
              unit: str = "kVt·saat", color: str = COL_WASTE) -> go.Figure:
    s = waste_by(findings, col, value)
    fig = go.Figure(go.Bar(x=s.values, y=s.index, orientation="h", marker_color=color,
                           hovertemplate=f"%{{y}}: %{{x:,.0f}} {unit}<extra></extra>"))
    fig.update_layout(title=title, height=max(220, 60 + 35 * len(s)), margin=dict(l=10, r=10, t=40, b=10),
                      xaxis_title=unit, yaxis=dict(autorange="reversed"))
    return fig
