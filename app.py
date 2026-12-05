"""Energy AI — A binası: electricity waste dashboard.

Run:  streamlit run app.py
Uses ONLY src.pipeline.orchestrator.run() / PipelineResult (DATA_CONTRACTS §7).
Set ENERGY_DEMO_FIXTURE=1 to show the synthetic FIXTURE result instead of running the pipeline.
"""
from __future__ import annotations

import os
import tempfile
import time
from pathlib import Path

import pandas as pd
import streamlit as st

from src import contracts as C
from src.dashboard import charts
from src.dashboard.demo_fixture import FIXTURE_ENV, make_fixture_result
from src.dashboard.transforms import (UPLOAD_SUFFIXES, export_bytes, file_digest, finding_window,
                                      fmt_num, merged_warnings, official_table,
                                      ranked_findings, structural_items, waste_by)
from src.pipeline.config import TARIFF_SOURCE
from src.pipeline.orchestrator import PipelineError, run
from src.pipeline.reporting import assumptions_text

ROOT = Path(__file__).resolve().parent
STAGE_LABELS = {"load": "Faylın oxunması", "validate": "Yoxlama", "preprocess": "Təmizləmə",
                "features": "Əlamətlər", "baseline": "Baza modeli", "findings": "Tapıntılar",
                "summary": "Xülasə", "export": "İxrac", "total": "Cəmi"}

st.set_page_config(page_title="Enerji israfı — A binası", page_icon="⚡", layout="wide")


# ── pipeline (cached per file hash) ──────────────────────────────────────────────────────────

@st.cache_data(show_spinner=False, max_entries=8)
def run_cached(digest: str, suffix: str, _data: bytes):
    """Run the pipeline on uploaded bytes; cached by content hash (the bytes themselves aren't hashed twice)."""
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / f"input{suffix}"
        p.write_bytes(_data)
        return run(p)


def sample_file() -> Path | None:
    raw = ROOT / "data" / "raw"
    cands = sorted(raw.glob("Dataset*.xlsx")) or sorted(raw.glob("*.xlsx")) + sorted(raw.glob("*.csv"))
    return cands[0] if cands else None


# ── sidebar: input ───────────────────────────────────────────────────────────────────────────

st.sidebar.title("⚡ Enerji israfı")
st.sidebar.caption("A binası · saatlıq sayğac məlumatı → israf tapıntıları")
fixture_mode = os.environ.get(FIXTURE_ENV) == "1"

up = st.sidebar.file_uploader("Məlumat faylını yükləyin (xlsx / csv)", type=[s.lstrip(".") for s in UPLOAD_SUFFIXES])
if st.sidebar.button("2025 nümunə məlumatı ilə işlət", width="stretch"):
    st.session_state["use_sample"] = True
if up is not None:
    st.session_state["use_sample"] = False

source = None  # (label, digest, suffix, bytes)
if up is not None:
    data = up.getvalue()
    source = (up.name, file_digest(data), Path(up.name).suffix.lower(), data)
elif st.session_state.get("use_sample"):
    sp = sample_file()
    if sp is None:
        st.sidebar.error("data/raw qovluğunda nümunə fayl tapılmadı.")
    else:
        data = sp.read_bytes()
        source = (sp.name, file_digest(data), sp.suffix.lower(), data)

st.title("A binası — elektrik enerjisi israfının aşkarlanması")

if fixture_mode:
    st.warning("FIXTURE rejimi (ENERGY_DEMO_FIXTURE=1): aşağıdakı rəqəmlər sintetikdir, real nəticə deyil.")
    result, label, digest = make_fixture_result(), "FIXTURE", "fixture"
elif source is None:
    st.info("Başlamaq üçün soldan fayl yükləyin və ya **2025 nümunə məlumatı** düyməsini basın. "
            "Fayl xlsx və ya csv ola bilər; başlıq sətri və sütun adları avtomatik tanınır.")
    st.stop()
else:
    label, digest, suffix, data = source
    t0 = time.perf_counter()
    with st.status(f"**{label}** emal olunur…", expanded=False) as status:
        try:
            result = run_cached(digest, suffix, data)
        except PipelineError as e:
            status.update(label=f"Xəta: {STAGE_LABELS.get(e.stage, e.stage)} mərhələsi", state="error", expanded=True)
            st.error(f"**{STAGE_LABELS.get(e.stage, e.stage)}** mərhələsində xəta:\n\n```\n{e.message}\n```")
            st.stop()
        except Exception as e:  # noqa: BLE001 — show any failure to the user instead of a stack trace
            status.update(label="Gözlənilməz xəta", state="error", expanded=True)
            st.exception(e)
            st.stop()
        wall = time.perf_counter() - t0
        tm = pd.DataFrame([{"Mərhələ": STAGE_LABELS.get(k, k), "Saniyə": v} for k, v in result.timings.items()])
        st.dataframe(tm, hide_index=True, width="content")
        cached = wall < 0.5 * result.timings.get("total", 0)
        status.update(state="complete",
                      label=f"**{label}** emal olundu — {result.timings.get('total', 0):.1f} s"
                            + (" (keşdən)" if cached else ""))

# ── warnings (prominent) ─────────────────────────────────────────────────────────────────────

all_warn = merged_warnings(result.warnings, [])  # result.warnings already carries data: notes (§7)
if all_warn:
    for w in all_warn[:4]:
        st.warning(w, icon="⚠️")
    if len(all_warn) > 4:
        with st.expander(f"Daha {len(all_warn) - 4} xəbərdarlıq"):
            for w in all_warn[4:]:
                st.write(f"- {w}")

s = result.summary
hourly = result.hourly
ranked = ranked_findings(result.findings)
st.caption(f"Dövr: {s['period_start']} → {s['period_end']} · baza modeli: {result.model_source or '—'}")

# ── 2. KPIs ──────────────────────────────────────────────────────────────────────────────────

k = st.columns(5)
k[0].metric("Ümumi istehlak", f"{fmt_num(s['total_kwh'])} kVt·saat")
k[1].metric("Tapılan israf", f"{fmt_num(s['waste_kwh'])} kVt·saat", f"{fmt_num(s['waste_pct'], 1)} %",
            delta_color="off")
k[2].metric("Tapıntı sayı", f"{s['n_findings']}", help=f"Rəsmi cədvəldə ən çox {C.MAX_FINDINGS} sətir")
uncertain = bool(s.get("annualisation_uncertain"))
caution = " ⚠️" if uncertain else ""
caution_help = ("Diqqət: ölçülmüş dövr qısadır/natamamdır, illik ekstrapolyasiya qeyri-müəyyəndir"
                if uncertain else None)
k[3].metric("İllik qənaət" + caution, f"{fmt_num(s['savings_kwh_year'])} kVt·saat", help=caution_help)
k[4].metric("İllik qənaət, AZN" + caution, fmt_num(s.get("savings_azn_year")), help=caution_help)
if uncertain:
    st.caption("⚠️ İllik qənaət ölçülmüş dövrdən ekstrapolyasiya edilib və qeyri-müəyyəndir — fərziyyələrə baxın.")

# ── 2b. Savings panel (slide 5) — every number from summary / findings, none computed here ──

st.subheader("Qənaət")
q1, q2 = st.columns([2, 3])
with q1:
    st.metric("İllik qənaət potensialı" + caution, f"{fmt_num(s['savings_kwh_year'])} kVt·saat/il",
              help=caution_help)
    st.metric("İllik qənaət, AZN" + caution,
              "—" if s.get("savings_azn_year") is None else f"{fmt_num(s['savings_azn_year'])} AZN/il",
              help=caution_help)
    st.caption(f"Ölçülmüş dövrdə tapılan israf: {fmt_num(s['waste_kwh'])} kVt·saat "
               f"({fmt_num(s['waste_pct'], 1)} % ümumi istehlakdan)")
with q2:
    st.markdown("**Hesablama fərziyyələri**")
    for line in assumptions_text(s, TARIFF_SOURCE):
        if line.startswith("DİQQƏT"):
            st.warning(line, icon="⚠️")
        else:
            st.markdown(f"- {line}")
if not waste_by(ranked, "category", "estimated_savings_azn").empty:
    st.plotly_chart(charts.waste_bar(ranked, "category", "Tapıntıların dəyəri kateqoriya üzrə "
                                     "(ölçülmüş dövr, AZN)", value="estimated_savings_azn", unit="AZN",
                                     color=charts.COL_BASE), width="stretch")

# ── 2c. Structural recommendations ('struktur' rows) — never in the official table or headline ──

structural = structural_items(result.findings)
if len(structural):
    with st.container(border=True):
        st.markdown("#### Struktur tövsiyələr")
        st.caption("Bütün dövr boyu sabit qalan artıq yük (başlanğıc/son kənarı yoxdur). Rəsmi tapıntılar "
                   "cədvəlinə və yuxarıdakı qənaət rəqəmlərinə **daxil deyil**; XLSX-in 'Detallar' vərəqindədir.")
        if s.get("structural_kwh") is not None:
            st.metric("Struktur artıq yük (ölçülmüş dövr)", f"{fmt_num(s['structural_kwh'])} kVt·saat",
                      help=f"{s.get('n_structural', len(structural))} struktur tövsiyə")
        for _, r in structural.iterrows():
            st.markdown(
                f"**{r['probable_cause']}** — {fmt_num(r['excess_kwh'])} kVt·saat · {r['day_part']} · "
                f"{pd.Timestamp(r['start_time']):%Y-%m-%d} → {pd.Timestamp(r['end_time']):%Y-%m-%d}  \n"
                f"Sübut: {r['evidence']}"
                + (f"  \nTövsiyə: {r['recommendation']}" if pd.notna(r.get("recommendation")) else ""))

# selection from the findings table (section 6) drives the zoom of section 3 and the drill-down
table_key = f"ftable_{digest[:12]}"
sel_rows = []
if table_key in st.session_state:
    _sel = st.session_state[table_key]
    _sel = _sel.get("selection", {}) if isinstance(_sel, dict) else getattr(_sel, "selection", {})
    sel_rows = list((_sel.get("rows") if isinstance(_sel, dict) else getattr(_sel, "rows", None)) or [])
selected = ranked.iloc[sel_rows[0]] if sel_rows and sel_rows[0] < len(ranked) else None

# ── 3. Actual vs baseline ────────────────────────────────────────────────────────────────────

st.subheader("Faktiki istehlak və baza modeli")
if selected is not None:
    st.caption(f"Seçilmiş tapıntıya yaxınlaşdırılıb: {pd.Timestamp(selected['start_time']):%Y-%m-%d %H:%M} → "
               f"{pd.Timestamp(selected['end_time']):%Y-%m-%d %H:%M}. Ümumi görünüş üçün cədvəldə seçimi ləğv edin.")
st.plotly_chart(
    charts.timeseries(hourly, ranked, x_range=finding_window(selected) if selected is not None else None,
                      highlight=selected),
    width="stretch")

# ── 4–5. Heatmap and breakdowns ──────────────────────────────────────────────────────────────

c1, c2 = st.columns([3, 2])
with c1:
    st.subheader("Artıq istehlak: saat × tarix")
    only_flag = st.toggle("Yalnız norma zolağından (q85) yuxarı saatlar", value=True)
    st.plotly_chart(charts.heatmap(hourly, only_flag), width="stretch")
with c2:
    st.subheader("İsrafın bölgüsü")
    if ranked.empty:
        st.info("Tapıntı yoxdur — bölgü göstərilmir.")
    else:
        st.plotly_chart(charts.waste_bar(ranked, "category", "Kateqoriya üzrə"), width="stretch")
        st.plotly_chart(charts.waste_bar(ranked, "day_part", "Günün hissəsi üzrə"), width="stretch")

# ── 6. Findings table (official format) ──────────────────────────────────────────────────────

st.subheader("Tapıntılar (rəsmi format)")
if ranked.empty:
    st.info("Bu fayl üzrə tapıntı yaranmayıb. "
            + ("Anomaliya mərhələsi hələ qoşulmayıb — yuxarıdakı xəbərdarlığa baxın."
               if any("generate_findings" in w for w in result.warnings)
               else "Baza modelinə görə əhəmiyyətli israf aşkarlanmadı."))
else:
    st.caption("Sətri seçin → qrafik həmin dövrə yaxınlaşır və sübut aşağıda göstərilir.")
    st.dataframe(official_table(result.findings), hide_index=True, width="stretch",
                 on_select="rerun", selection_mode="single-row", key=table_key)
    d1, d2, _ = st.columns([1, 1, 4])
    d1.download_button("⬇ XLSX", export_bytes(result.findings, "xlsx"), file_name="findings.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       width="stretch")
    d2.download_button("⬇ CSV", export_bytes(result.findings, "csv"), file_name="findings.csv",
                       mime="text/csv", width="stretch")

# ── 7. Drill-down ────────────────────────────────────────────────────────────────────────────

if selected is not None:
    st.subheader(f"Tapıntı №{sel_rows[0] + 1}: {selected['probable_cause']}")
    a, b, c_, d = st.columns(4)
    a.metric("Artıq istehlak", f"{fmt_num(selected['excess_kwh'])} kVt·saat")
    b.metric("Günün hissəsi", str(selected["day_part"]))
    c_.metric("Saat / gün", f"{fmt_num(selected.get('n_hours'))} / {fmt_num(selected.get('n_days'))}")
    d.metric("Təxmini dəyər", f"{fmt_num(selected.get('estimated_savings_azn'), 1)} AZN")
    st.markdown(f"**Sübut:** {selected['evidence']}")
    if pd.notna(selected.get("recommendation")):
        st.markdown(f"**Tövsiyə:** {selected['recommendation']}")
    if pd.notna(selected.get("confidence")):
        st.caption(f"Etibarlılıq: {selected['confidence']} · kateqoriya: {selected.get('category', '—')}")
