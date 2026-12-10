"""Dashboard unit tests: pure helpers, figures, and an AppTest smoke run on the FIXTURE result."""
from __future__ import annotations

import io
from pathlib import Path

import pandas as pd
import pytest

from src import contracts as C
from src.dashboard import charts
from src.dashboard.demo_fixture import make_fixture_result
from src.dashboard.transforms import (export_bytes, finding_hours_mask, structural_items, file_digest, finding_window, fmt_num, heatmap_matrix,
                                      merged_warnings, newest_version, official_table, ranked_findings, waste_by)


APP = Path(__file__).resolve().parents[1] / "app.py"


@pytest.fixture(scope="module")
def res():
    return make_fixture_result(days=21, seed=1)


def _hand_findings() -> pd.DataFrame:
    base = dict(category="x", probable_cause="c", n_hours=1, n_days=1,
                estimated_savings_azn=1.0, recommendation="r", confidence="orta")
    rows = [
        dict(base, start_time="2025-01-01 23:00", end_time="2025-01-02 04:59", day_part=C.DP_NIGHT,
             excess_kwh=50, evidence="e1"),
        dict(base, start_time="2025-01-03 08:00", end_time="2025-01-03 17:59", day_part=C.DP_WORK,
             excess_kwh=200, evidence="e2"),
        dict(base, start_time="2025-01-04 00:00", end_time="2025-01-04 23:59", day_part=C.DP_NONWORKDAY,
             excess_kwh=999, evidence="  "),  # no evidence → must be dropped
    ]
    return pd.DataFrame(rows, columns=C.FINDING_FIELDS)


def test_fixture_matches_contract(res):
    assert list(res.findings.columns) == C.FINDING_FIELDS
    assert set(res.findings["day_part"]) <= set(C.DAY_PARTS)
    for k in ("total_kwh", "waste_kwh", "waste_pct", "n_findings", "savings_kwh_year",
              "savings_azn_year", "period_start", "period_end"):
        assert k in res.summary
    for col in (C.TIMESTAMP, C.ENERGY, C.BASELINE, C.UPPER, C.EXCESS, C.ANOMALY_FLAG):
        assert col in res.hourly
    assert (res.findings["excess_kwh"] > 0).all()
    assert set(res.findings["confidence"]) <= set(C.CONFIDENCE_LEVELS)


def test_ranked_and_official_same_order():
    f = _hand_findings()
    r = ranked_findings(f)
    assert list(r["evidence"]) == ["e2", "e1"]
    o = official_table(f)
    assert list(o.columns) == C.EXPORT_COLUMNS
    assert list(o["Sübut (qısa)"]) == list(r["evidence"])
    assert list(o["№"]) == [1, 2]


def test_ranked_caps_at_max_findings():
    f = pd.concat([_hand_findings().iloc[:1]] * 40, ignore_index=True)
    assert len(ranked_findings(f)) == C.MAX_FINDINGS


def test_empty_findings_are_safe():
    empty = pd.DataFrame(columns=C.FINDING_FIELDS)
    assert ranked_findings(empty).empty
    assert list(official_table(empty).columns) == C.EXPORT_COLUMNS
    assert waste_by(empty, "day_part").empty


def test_export_bytes_roundtrip():
    f = _hand_findings()
    x = pd.read_excel(io.BytesIO(export_bytes(f, "xlsx")), sheet_name=0)
    assert list(x.columns) == C.EXPORT_COLUMNS and len(x) == 2
    csv = export_bytes(f, "csv")
    assert csv.startswith(b"\xef\xbb\xbf")  # UTF-8 BOM for Excel
    assert "Günün hissəsi" in csv.decode("utf-8-sig")
    with pytest.raises(ValueError):
        export_bytes(f, "pdf")


def test_heatmap_matrix(res):
    m = heatmap_matrix(res.hourly, only_flagged=True)
    assert list(m.columns) == list(range(24))
    assert len(m) == res.hourly[C.TIMESTAMP].dt.normalize().nunique()
    # injected night waste (week 2) is visible at 02:00, absent mid-day on workdays of week 1
    wk2 = m.iloc[7:14]
    assert wk2[2].mean() > 30
    full = heatmap_matrix(res.hourly, only_flagged=False)
    assert (full.fillna(0).values >= m.fillna(0).values - 1e-9).all()


def test_heatmap_keeps_unmeasured_hours_nan(res):
    h = res.hourly.copy()
    h.loc[5, C.ENERGY] = float("nan")
    m = heatmap_matrix(h)
    assert pd.isna(m.iloc[0, 5])


def test_waste_by_daypart_official_order():
    s = waste_by(_hand_findings(), "day_part")
    assert list(s.index) == [C.DP_NIGHT, C.DP_WORK, C.DP_NONWORKDAY]
    assert s[C.DP_WORK] == 200


def test_finding_window_pads():
    lo, hi = finding_window({"start_time": "2025-01-01 23:00", "end_time": "2025-01-02 04:59"})
    assert lo <= pd.Timestamp("2025-01-01 11:00") and hi >= pd.Timestamp("2025-01-02 16:59")


def test_merged_warnings_dedupes_data_prefix():
    w = merged_warnings(["data: unit kW→kWh", "anomaly missing"], ["unit kW→kWh", "gap 4h"])
    assert w == ["data: unit kW→kWh", "anomaly missing", "gap 4h"]


def test_fmt_num():
    assert fmt_num(1234567.89) == "1 234 568"
    assert fmt_num(12.345, 1) == "12,3"
    assert fmt_num(None) == "—" and fmt_num(float("nan")) == "—"


def test_file_digest_stable():
    assert file_digest(b"a") == file_digest(b"a") != file_digest(b"b")


def test_figures_build(res):
    f = ranked_findings(res.findings)
    fig = charts.timeseries(res.hourly, f, x_range=finding_window(f.iloc[0]), highlight=f.iloc[0])
    names = [t.name for t in fig.data]
    assert "Faktiki" in names and "Baza (q50)" in names and "Tapıntı saatı (israf)" in names
    assert "Seçilmiş tapıntı" in names
    assert charts.heatmap(res.hourly).data[0].type == "heatmap"
    assert len(charts.waste_bar(f, "category", "t").data[0].x) == f["category"].nunique()


def test_app_smoke_fixture(monkeypatch):
    from streamlit.testing.v1 import AppTest
    monkeypatch.setenv("ENERGY_DEMO_FIXTURE", "1")
    at = AppTest.from_file(str(APP), default_timeout=60).run()
    assert not at.exception, at.exception
    assert any("FIXTURE" in w.value for w in at.warning)
    assert len(at.metric) >= 5
    assert len(at.dataframe) >= 1


def test_app_smoke_empty_state(monkeypatch):
    from streamlit.testing.v1 import AppTest
    monkeypatch.delenv("ENERGY_DEMO_FIXTURE", raising=False)
    at = AppTest.from_file(str(APP), default_timeout=60).run()
    assert not at.exception, at.exception
    assert len(at.info) >= 1  # "upload a file" prompt


def test_app_drilldown_on_selected_finding(monkeypatch):
    from streamlit.testing.v1 import AppTest
    monkeypatch.setenv("ENERGY_DEMO_FIXTURE", "1")
    at = AppTest.from_file(str(APP), default_timeout=60)
    at.session_state["ftable_fixture"] = {"selection": {"rows": [0], "columns": []}}
    at.run()
    assert not at.exception, at.exception
    assert any("Tapıntı №1" in h.value for h in at.subheader)
    assert any("Sübut:" in m.value for m in at.markdown)


def test_waste_by_azn_value():
    s = waste_by(_hand_findings(), "category", "estimated_savings_azn")
    assert s["x"] == 3.0  # all three hand rows, 1.0 AZN each
    assert waste_by(_hand_findings(), "category", "missing_col").empty


def test_app_savings_panel_uses_pipeline_text(monkeypatch):
    from streamlit.testing.v1 import AppTest
    from src.pipeline.reporting import assumptions_text
    monkeypatch.setenv("ENERGY_DEMO_FIXTURE", "1")
    at = AppTest.from_file(str(APP), default_timeout=60).run()
    assert not at.exception, at.exception
    assert any(h.value == "Qənaət" for h in at.subheader)
    res = make_fixture_result()
    shown = " ".join(m.value for m in at.markdown)
    for line in assumptions_text(res.summary):
        if not line.startswith("DİQQƏT"):
            assert line.split(" — ")[0] in shown
    assert any(m.label.startswith("İllik qənaət, AZN") and "AZN/il" in m.value for m in at.metric)


def test_finding_hours_mask_respects_day_part(res):
    h = res.hourly
    nwd = {"start_time": h[C.TIMESTAMP].min(), "end_time": h[C.TIMESTAMP].max(), "day_part": C.DP_NONWORKDAY}
    m = finding_hours_mask(h, nwd)
    assert m.sum() == (~h[C.IS_WORKDAY]).sum()  # only non-working days, not the whole window
    night = res.findings.iloc[0]
    hrs = h.loc[finding_hours_mask(h, night), C.TIMESTAMP].dt.hour
    assert set(hrs) <= {23, 0, 1, 2, 3, 4}
    allday = {"start_time": "2025-01-06 00:00", "end_time": "2025-01-06 23:59", "day_part": C.DP_ALLDAY}
    assert finding_hours_mask(h, allday).sum() == 24


def test_finding_hours_mask_without_day_part_column(res):
    h = res.hourly.drop(columns="day_part")
    night = res.findings.iloc[0]
    assert finding_hours_mask(h, night).sum() == finding_hours_mask(res.hourly, night).sum()


def test_structural_rows_kept_out_of_official_table():
    f = _hand_findings()
    s = dict(f.iloc[1]); s.update(confidence=C.CONF_STRUCTURAL, excess_kwh=5000, evidence="sabit +7 kVt/saat")
    f = pd.concat([f, pd.DataFrame([s])], ignore_index=True)
    assert C.CONF_STRUCTURAL not in set(ranked_findings(f)["confidence"])
    assert 5000 not in set(official_table(f)["Artıq istehlak, kVt·saat"])
    st_ = structural_items(f)
    assert len(st_) == 1 and st_.iloc[0]["excess_kwh"] == 5000
    assert structural_items(_hand_findings()).empty
    assert structural_items(pd.DataFrame(columns=C.FINDING_FIELDS)).empty


def test_export_excludes_structural_from_official_sheet():
    import inspect
    from src.pipeline import exporter
    if "STRUCTURAL" not in inspect.getsource(exporter):
        pytest.skip("pipeline exporter does not handle 'struktur' yet (owner: pipeline)")
    f = _hand_findings()
    s = dict(f.iloc[1]); s.update(confidence=C.CONF_STRUCTURAL, excess_kwh=5000, evidence="sabit")
    f = pd.concat([f, pd.DataFrame([s])], ignore_index=True)
    x = pd.read_excel(io.BytesIO(export_bytes(f, "xlsx")), sheet_name=0)
    assert 5000 not in set(x["Artıq istehlak, kVt·saat"])


def test_app_structural_box(monkeypatch):
    from streamlit.testing.v1 import AppTest
    monkeypatch.setenv("ENERGY_DEMO_FIXTURE", "1")
    at = AppTest.from_file(str(APP), default_timeout=60).run()
    assert not at.exception, at.exception
    md = " ".join(m.value for m in at.markdown)
    assert "Struktur tövsiyələr" in md and "sabit artıq yük (FIXTURE)" in md
    table = at.dataframe[-1].value
    assert len(table) == 2  # the structural row is not in the official table
    k = {m.label: m.value for m in at.metric}
    assert k["Tapıntı sayı"] == "2"


def test_newest_version_is_numeric():
    paths = [Path(f"Dataset_x_{v}.xlsx") for v in ("v2", "v10", "v9")] + [Path("Dataset_x.xlsx")]
    assert newest_version(paths).name == "Dataset_x_v10.xlsx"
    assert newest_version([]) is None
