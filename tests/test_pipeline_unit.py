"""Pipeline unit tests (owner: pipeline). Stubs for unmerged stages live ONLY here."""
from __future__ import annotations

import json
import sys
import types
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from openpyxl import load_workbook

from src import contracts as C
from src.pipeline import orchestrator
from src.pipeline.config import PipelineConfig, load_config
from src.pipeline.exporter import DETAIL_SHEET, OFFICIAL_SHEET, export_findings, to_official_table
from src.pipeline.reporting import build_summary, render_report

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "data/raw/Dataset_2025_ENERGY_AI_HACKATHON_v2.xlsx"
AZ_TEXT = "Gecə işıqlandırma və ventilyasiya söndürülməyib — ğ ı ö ü ç ş ə İ"


def make_findings(n: int) -> pd.DataFrame:
    start = pd.Timestamp("2025-03-01 23:00")
    rows = []
    for i in range(n):
        s = start + pd.Timedelta(days=i)
        rows.append(dict(
            start_time=s, end_time=s + pd.Timedelta(hours=5), day_part=C.DAY_PARTS[i % len(C.DAY_PARTS)],
            category="night_baseload", excess_kwh=float(100 + i * 10), probable_cause=AZ_TEXT,
            evidence=f"Gecə orta {50 + i} kWh/saat vs baza 30", n_hours=6, n_days=1,
            estimated_savings_azn=np.nan, recommendation="Avtomatik söndürmə", confidence="orta"))
    return pd.DataFrame(rows, columns=C.FINDING_FIELDS)


def small_csv(tmp_path: Path, days: int = 30) -> Path:
    """A CSV with English headers built from the first `days` days of the 2025 file."""
    from src.data.loader import load_dataset
    df = load_dataset(DATASET).head(days * 24)
    out = pd.DataFrame({
        "Date": df[C.TIMESTAMP].dt.strftime("%Y-%m-%d"), "Hour": df[C.TIMESTAMP].dt.strftime("%H:%M"),
        "Energy consumption (kWh)": df[C.ENERGY], "Outdoor temperature (°C)": df[C.TEMP],
        "Occupancy (persons)": df[C.OCCUPANCY]})
    p = tmp_path / "small.csv"
    out.to_csv(p, index=False, encoding="utf-8")
    return p


@pytest.fixture
def stub_anomaly(monkeypatch):
    """Test-only stand-in for src.anomaly.generate_findings (more rows than allowed, to test the cap)."""
    calls = {}

    def generate_findings(pred_df, max_rows=25):
        calls["n_rows"] = len(pred_df)
        calls["has_baseline"] = C.BASELINE in pred_df
        return make_findings(30)

    mod = types.ModuleType("src.anomaly")
    mod.generate_findings = generate_findings
    monkeypatch.setitem(sys.modules, "src.anomaly", mod)
    return calls


# ── exporter ────────────────────────────────────────────────────────────────────────────────

def test_official_headers_exact_and_row_cap():
    t = to_official_table(make_findings(30))
    assert list(t.columns) == C.EXPORT_COLUMNS
    assert len(t) == C.MAX_FINDINGS
    assert t["№"].tolist() == list(range(1, 26))
    kwh = t["Artıq istehlak, kVt·saat"].tolist()
    assert kwh == sorted(kwh, reverse=True)
    assert t["Başlanğıc tarixi"].str.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}").all()
    assert set(t["Günün hissəsi"]) <= set(C.DAY_PARTS)


def test_max_rows_can_be_lower_but_never_above_25():
    assert len(to_official_table(make_findings(30), max_rows=5)) == 5
    assert len(to_official_table(make_findings(30), max_rows=99)) == 25


def test_rows_without_evidence_dropped_and_bad_day_part_rejected():
    f = make_findings(3)
    f.loc[0, "evidence"] = "  "
    assert len(to_official_table(f)) == 2
    f.loc[1, "day_part"] = "night"
    with pytest.raises(ValueError, match="day_part"):
        to_official_table(f)


def test_empty_findings_still_exports_headers(tmp_path):
    paths = export_findings(pd.DataFrame(columns=C.FINDING_FIELDS), tmp_path / "f.xlsx")
    assert list(pd.read_excel(paths[0]).columns) == C.EXPORT_COLUMNS


def test_xlsx_sheets_and_csv_bom_azerbaijani(tmp_path):
    paths = export_findings(make_findings(4), tmp_path / "f.xlsx")
    xlsx, csv = paths
    wb = load_workbook(xlsx)
    assert wb.sheetnames[0] == OFFICIAL_SHEET and DETAIL_SHEET in wb.sheetnames
    assert [c.value for c in wb[OFFICIAL_SHEET][1]] == C.EXPORT_COLUMNS
    raw = csv.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    assert AZ_TEXT in text
    back = pd.read_csv(csv, encoding="utf-8-sig")
    assert list(back.columns) == C.EXPORT_COLUMNS
    assert back["Ehtimal olunan səbəb"].iloc[0] == AZ_TEXT


def test_csv_output_only(tmp_path):
    paths = export_findings(make_findings(2), tmp_path / "f.csv")
    assert [p.suffix for p in paths] == [".csv"]
    with pytest.raises(ValueError, match="Unsupported output"):
        export_findings(make_findings(2), tmp_path / "f.json")


# ── config / reporting ──────────────────────────────────────────────────────────────────────

def test_config_json_and_overrides(tmp_path):
    p = tmp_path / "c.json"
    p.write_text(json.dumps({"max_rows": 10, "tariff_azn_per_kwh": 0.2, "mad_k": 2.5}), encoding="utf-8")
    cfg = load_config(p, max_rows=None, tariff_azn_per_kwh=0.3)
    assert cfg.max_rows == 10 and cfg.tariff_azn_per_kwh == 0.3
    assert cfg.model_config()["mad_k"] == 2.5
    p.write_text(json.dumps({"nope": 1}), encoding="utf-8")
    with pytest.raises(ValueError, match="Unknown config keys"):
        load_config(p)
    with pytest.raises(ValueError, match="max_rows"):
        PipelineConfig(max_rows=26)


def test_summary_annualises_and_prices():
    ts = pd.date_range("2025-01-01", periods=24 * 73, freq="h")  # 1/5 of a year
    hourly = pd.DataFrame({C.TIMESTAMP: ts, C.ENERGY: 10.0})
    f = make_findings(2)  # 100 + 110 kWh
    s = build_summary(hourly, f, tariff_azn_per_kwh=0.1)
    for k in ("total_kwh", "waste_kwh", "waste_pct", "n_findings", "savings_kwh_year",
              "savings_azn_year", "period_start", "period_end"):
        assert k in s
    assert s["waste_kwh"] == 210 and s["savings_kwh_year"] == 1050 and s["savings_azn_year"] == 105
    assert s["savings_azn_year"] is not None
    assert build_summary(hourly, f, None)["savings_azn_year"] is None
    assert "İllik qənaət" in render_report(s, f)
    assert s["annualisation_uncertain"] is True  # factor 5 > 3
    assert "qeyri-müəyyən" in render_report(s, f)
    full = pd.DataFrame({C.TIMESTAMP: pd.date_range("2025-01-01", periods=8760, freq="h"), C.ENERGY: 1.0})
    assert build_summary(full, f, 0.1)["annualisation_uncertain"] is False
    assert build_summary(hourly, f, 0.1, annualisation_warn_factor=6)["annualisation_uncertain"] is False


# ── orchestrator / CLI ──────────────────────────────────────────────────────────────────────

def test_run_end_to_end_with_stub_anomaly(tmp_path, stub_anomaly):
    src = small_csv(tmp_path, days=30)
    res = orchestrator.run(src, tmp_path / "out.xlsx", PipelineConfig(max_rows=25, tariff_azn_per_kwh=0.1))
    assert stub_anomaly["has_baseline"] and stub_anomaly["n_rows"] == 30 * 24
    assert {C.BASELINE, C.UPPER, C.EXCESS, C.ANOMALY_FLAG} <= set(res.hourly.columns)
    assert len(res.findings) == 25
    assert res.findings["estimated_savings_azn"].notna().all()
    assert res.summary["n_findings"] == 25 and res.summary["period_start"] == "2025-01-01 00:00"
    assert {"load", "baseline", "findings", "export", "total"} <= set(res.timings)
    out = pd.read_excel(tmp_path / "out.xlsx")
    assert list(out.columns) == C.EXPORT_COLUMNS and len(out) == 25
    assert (tmp_path / "out.csv").exists()


def test_run_surfaces_validation_and_annualisation_warnings(tmp_path, stub_anomaly):
    res = orchestrator.run(small_csv(tmp_path, days=30), None, PipelineConfig())
    # validation warnings (incl. loader notes) are part of res.warnings, prefixed "data:"
    assert [w for w in res.warnings if w.startswith("data: ")] == [f"data: {w}" for w in res.validation.warnings]
    assert res.summary["annualisation_uncertain"] is True
    assert any("uncertain extrapolation" in w for w in res.warnings)
    assert res.summary["n_warnings"] == len(res.warnings)


def test_run_no_refit_uses_artifacts(tmp_path, stub_anomaly):
    if not (ROOT / "artifacts" / "baseline_model.txt").exists():
        pytest.skip("no saved model")
    res = orchestrator.run(small_csv(tmp_path, days=7), None, PipelineConfig(refit=False))
    assert res.model_source.startswith("artifacts") and res.outputs == []


def test_fit_failure_falls_back_to_artifacts(tmp_path, stub_anomaly, monkeypatch):
    import src.models as M
    if not (ROOT / "artifacts" / "baseline_model.txt").exists():
        pytest.skip("no saved model")

    def boom(*a, **k):
        raise RuntimeError("synthetic fit failure")
    monkeypatch.setattr(M, "fit_and_predict", boom)
    res = orchestrator.run(small_csv(tmp_path, days=7))
    assert "fallback" in res.model_source
    assert any("synthetic fit failure" in w for w in res.warnings)


def test_bad_input_clear_error(tmp_path):
    bad = tmp_path / "bad.csv"
    bad.write_text("foo,bar\n1,2\n3,4\n", encoding="utf-8")
    with pytest.raises(orchestrator.PipelineError) as ei:
        orchestrator.run(bad)
    assert ei.value.stage == "load"
    assert "foo" in ei.value.message and "energy_kwh" in ei.value.message
    with pytest.raises(FileNotFoundError):
        orchestrator.run(tmp_path / "missing.xlsx")


def test_cli_exit_codes(tmp_path, capsys):
    import run_pipeline
    bad = tmp_path / "bad.csv"
    bad.write_text("foo,bar\n1,2\n", encoding="utf-8")
    assert run_pipeline.main(["-q", "--input", str(bad), "--output", str(tmp_path / "o.xlsx")]) == 3
    assert "foo" in capsys.readouterr().err
    assert run_pipeline.main(["-q", "--input", str(tmp_path / "none.csv")]) == 2


def test_cli_success(tmp_path, stub_anomaly, capsys):
    import run_pipeline
    out = tmp_path / "f.xlsx"
    rc = run_pipeline.main(["-q", "--input", str(small_csv(tmp_path, 7)), "--output", str(out),
                            "--max-rows", "10", "--no-refit", "--hourly-out", str(tmp_path / "h.csv")])
    assert rc == 0
    assert len(pd.read_excel(out)) == 10
    assert (tmp_path / "h.csv").exists()
    assert "Ümumi icra müddəti" in capsys.readouterr().out


REAL_FILE = ROOT / "data" / "raw" / "Dataset_2025_ENERGY_AI_HACKATHON_v2.xlsx"


@pytest.mark.skipif(not REAL_FILE.exists(), reason="real dataset not present")
def test_cli_subprocess_smoke_real_file(tmp_path):
    """The exact hackathon-day command, as a separate process, on the real 2025 file."""
    import subprocess
    out = tmp_path / "findings.xlsx"
    proc = subprocess.run([sys.executable, str(ROOT / "run_pipeline.py"), "-q", "--input", str(REAL_FILE),
                           "--output", str(out)], cwd=tmp_path, capture_output=True, text=True, encoding="utf-8", timeout=180)
    assert proc.returncode == 0, proc.stderr[-2000:]
    assert out.exists() and out.with_suffix(".csv").exists()
    df = pd.read_excel(out)
    assert list(df.columns) == C.EXPORT_COLUMNS and len(df) <= C.MAX_FINDINGS
    assert "Ümumi icra müddəti" in proc.stdout


RUNTIME_BUDGET_S = 60.0  # hackathon-day target: whole pipeline on a full-year file in < 60 s


@pytest.mark.skipif(not REAL_FILE.exists(), reason="real dataset not present")
def test_runtime_budget_real_file(tmp_path):
    """run() on the real 8760-row file, fit-on-arrival + export, must stay under the 60 s budget."""
    res = orchestrator.run(REAL_FILE, tmp_path / "findings.xlsx", PipelineConfig())
    assert res.model_source == "fit-on-arrival"
    assert res.timings["total"] < RUNTIME_BUDGET_S, res.timings


# ── 'struktur' rows (DATA_CONTRACTS §5) ─────────────────────────────────────────────────────

def findings_with_structural() -> pd.DataFrame:
    """Hand-made: 3 normal findings (100/110/120 kWh) + 1 struktur row (5000 kWh, largest)."""
    f = make_findings(3)
    s = f.iloc[[0]].copy()
    s["start_time"], s["end_time"] = pd.Timestamp("2025-03-01"), pd.Timestamp("2025-11-30 23:00")
    s["day_part"], s["excess_kwh"], s["confidence"] = "qeyri-iş günü", 5000.0, " Struktur "
    s["category"] = "nonworkday_offset"
    return pd.concat([f, s], ignore_index=True)


def test_structural_rows_not_in_official_table_but_in_detail(tmp_path):
    from src.pipeline.exporter import KIND_COLUMN, KIND_STRUCTURAL, is_structural
    f = findings_with_structural()
    assert is_structural(f).tolist() == [False, False, False, True]
    off = to_official_table(f)
    assert len(off) == 3 and 5000 not in off[C.EXPORT_MAP["excess_kwh"]].tolist()
    assert off["№"].tolist() == [1, 2, 3]
    paths = export_findings(f, tmp_path / "o.xlsx")
    csv = pd.read_csv(paths[1], encoding="utf-8-sig")
    assert len(csv) == 3 and list(csv.columns) == C.EXPORT_COLUMNS
    assert len(pd.read_excel(paths[0], sheet_name=OFFICIAL_SHEET)) == 3
    det = pd.read_excel(paths[0], sheet_name=DETAIL_SHEET)
    assert len(det) == 4
    last = det.iloc[-1]
    assert last[KIND_COLUMN] == KIND_STRUCTURAL and pd.isna(last["№"])
    assert last[C.EXPORT_MAP["excess_kwh"]] == 5000
    # a file with ONLY a structural row → empty official table, detail still has it
    only = export_findings(f.iloc[[3]], tmp_path / "s.xlsx")
    assert pd.read_excel(only[0], sheet_name=OFFICIAL_SHEET).empty
    assert len(pd.read_excel(only[0], sheet_name=DETAIL_SHEET)) == 1


def test_summary_excludes_structural_and_reports_it_separately():
    ts = pd.date_range("2025-01-01", periods=8760, freq="h")
    hourly = pd.DataFrame({C.TIMESTAMP: ts, C.ENERGY: 10.0})
    f = findings_with_structural()
    s = build_summary(hourly, f, tariff_azn_per_kwh=0.1)
    assert s["waste_kwh"] == 330 and s["savings_kwh_year"] == 330 and s["savings_azn_year"] == 33
    assert s["structural_kwh"] == 5000 and s["n_structural"] == 1 and s["n_findings"] == 3
    rep = render_report(s, f)
    assert "Struktur (ayrıca, qənaətə daxil deyil): 5,000" in rep
    assert "israfa və qənaətə daxil edilməyib" in rep  # assumption text
    assert "5,000 kVt·saat |" not in rep  # not listed among top findings
    s0 = build_summary(hourly, make_findings(2), 0.1)
    assert s0["structural_kwh"] == 0 and s0["n_structural"] == 0
    assert "Struktur" not in render_report(s0, make_findings(2))


# ── early-warning replay (src/pipeline/replay.py) ───────────────────────────────────────────

def _replay_pred(n_days=40, waste=range(15, 26), noisy_day=2) -> pd.DataFrame:
    """Synthetic hourly frame (year 2031 — no dependency on the 2025 file): flat baseline 10, upper 12;
    work-hour energy 20 on `waste` days (+10 each hour), one single-day blip on `noisy_day`."""
    ts = pd.date_range("2031-03-03", periods=n_days * 24, freq="h")  # starts on a Monday
    df = pd.DataFrame({C.TIMESTAMP: ts})
    df[C.IS_WORKDAY] = ts.dayofweek < 5
    df["day_part"] = np.where(~df[C.IS_WORKDAY], C.DP_NONWORKDAY,
                              np.where((ts.hour >= 8) & (ts.hour < 18), C.DP_WORK, C.DP_NIGHT))
    df[C.BASELINE], df[C.UPPER], df[C.IS_IMPUTED] = 10.0, 12.0, False
    df[C.ENERGY] = 10.0
    d = (ts - ts[0]).days
    work = (df["day_part"] == C.DP_WORK).to_numpy()
    df.loc[work & np.isin(d, list(waste)), C.ENERGY] = 20.0
    df.loc[work & (d == noisy_day), C.ENERGY] = 20.0
    return df


def _stub_detector(min_days=3):
    """Fires a work-hour row once >= min_days elevated workdays are visible (like a 'N-day' rule)."""
    def gen(pred, max_rows=25):
        w = pred[(pred["day_part"] == C.DP_WORK) & (pred[C.ENERGY] > pred[C.UPPER])]
        days = sorted(w[C.TIMESTAMP].dt.normalize().unique())
        if len(days) < min_days:
            return pd.DataFrame(columns=C.FINDING_FIELDS)
        # split into runs of workdays separated by > 3 calendar days
        runs, cur = [], [days[0]]
        for a, b in zip(days, days[1:]):
            if (b - a).days > 3:
                runs.append(cur); cur = []
            cur.append(b)
        runs.append(cur)
        rows = []
        for r in runs:
            if len(r) >= min_days:
                s, e = r[0] + pd.Timedelta(hours=8), r[-1] + pd.Timedelta(hours=17, minutes=59)
                rows.append(dict(start_time=s, end_time=e, day_part=C.DP_WORK, category="x", excess_kwh=100.0 * len(r),
                                 probable_cause="c", evidence="e", n_hours=10 * len(r), n_days=len(r),
                                 estimated_savings_azn=np.nan, recommendation="r", confidence="yüksək"))
        return pd.DataFrame(rows, columns=C.FINDING_FIELDS)
    return gen


def test_replay_alert_date_lag_and_avoidable_share():
    from src.pipeline.replay import ReplayConfig, replay_early_warning
    pred = _replay_pred()
    res = replay_early_warning(pred, ReplayConfig(min_history_days=7, workers=1), generate=_stub_detector(3))
    assert len(res.blocks) == 1
    b = res.blocks.iloc[0]
    # elevated workdays of the block: day 15..25 of a Monday-start calendar → Mon 03-18 … Mon 03-28 (9 workdays)
    n_el = int(b["elevated_days"])
    assert n_el == 9 and b["alerted"]
    assert b["lag_elevated_days"] == 3                      # the stub needs the 3rd elevated workday
    assert b["alert_date"] == pd.Timestamp("2031-03-20")    # Mon 18, Tue 19, Wed 20 → 3rd elevated day
    assert b["avoidable_share"] == pytest.approx(6 / 9)     # 6 of 9 elevated workdays come after the alert day
    assert b["avoidable_kwh"] == pytest.approx(b["kwh"] * 6 / 9)
    s = res.summary
    assert s["n_blocks"] == s["n_alerted"] == 1
    # slide formula: kWh x (1 - 3 / block workdays) = 6/9 here, and the stub really alerts on day 3 → gap 0
    assert s["assumed_avoidable_share"] == pytest.approx(6 / 9, abs=1e-4)
    assert s["assumption_gap_kwh"] == pytest.approx(0, abs=0.1)


def test_replay_counts_false_alerts_and_unalerted_blocks():
    from src.pipeline.replay import ReplayConfig, replay_early_warning
    # a 1-day blip is a false alert for a detector that fires on a single elevated day (min_days=1) ...
    res = replay_early_warning(_replay_pred(), ReplayConfig(min_history_days=1, workers=1), generate=_stub_detector(1))
    # ... the blip day is a block of its own in the final output, so it is alerted, not false
    assert res.summary["n_false_episodes"] == 0
    assert res.summary["n_blocks"] == 2 and res.summary["n_alerted"] == 2
    # a detector that only fires on the final data never alerts early → alert on the last cut-off day
    def late(pred, max_rows=25):
        return _stub_detector(3)(pred, max_rows) if len(pred) == 40 * 24 else pd.DataFrame(columns=C.FINDING_FIELDS)
    r2 = replay_early_warning(_replay_pred(), ReplayConfig(min_history_days=7, workers=1), generate=late)
    assert r2.blocks.iloc[0]["alert_date"] == pd.Timestamp("2031-04-11")  # the last day
    assert r2.blocks.iloc[0]["avoidable_kwh"] == 0
    # rows overlapping no final block are false: detector emits a bogus row before the final run only
    def bogus(pred, max_rows=25):
        if len(pred) == 40 * 24:
            return _stub_detector(3)(pred, max_rows)
        f = _stub_detector(3)(pred, max_rows)
        extra = f.iloc[[0]].copy() if len(f) else pd.DataFrame(
            [dict(start_time=pd.Timestamp("2031-03-05 08:00"), end_time=pd.Timestamp("2031-03-05 17:59"),
                  day_part=C.DP_NIGHT, category="x", excess_kwh=50.0, probable_cause="c", evidence="e", n_hours=10,
                  n_days=1, estimated_savings_azn=np.nan, recommendation="r", confidence="orta")])
        extra = extra.assign(day_part=C.DP_NIGHT)  # same span, different day-part → matches no final block
        return pd.concat([f, extra], ignore_index=True)
    r3 = replay_early_warning(_replay_pred(), ReplayConfig(min_history_days=7, workers=1), generate=bogus)
    assert r3.summary["n_false_episodes"] >= 1 and r3.summary["false_alert_cutoff_days"] > 0


def test_replay_structural_rows_are_not_alerts_or_false_alerts():
    from src.pipeline.replay import ReplayConfig, replay_early_warning
    base = _stub_detector(3)

    def gen(pred, max_rows=25):
        f = base(pred, max_rows)
        s = dict(start_time=pred[C.TIMESTAMP].min(), end_time=pred[C.TIMESTAMP].max(), day_part=C.DP_NONWORKDAY,
                 category="n", excess_kwh=999.0, probable_cause="c", evidence="e", n_hours=1, n_days=1,
                 estimated_savings_azn=np.nan, recommendation="r",
                 # early versions are not yet recognised as structural (as in the real detector)
                 confidence=C.CONF_STRUCTURAL if len(pred) == 40 * 24 else "aşağı")
        return pd.concat([f, pd.DataFrame([s])], ignore_index=True)
    res = replay_early_warning(_replay_pred(), ReplayConfig(min_history_days=7, workers=1), generate=gen)
    assert len(res.blocks) == 1 and res.summary["block_kwh"] == res.blocks["kwh"].sum()  # 999 not counted
    assert len(res.structural) == 1 and res.structural["first_alert"].notna().all()
    assert res.summary["n_false_episodes"] == 0


@pytest.mark.skipif(not REAL_FILE.exists(), reason="real dataset not present")
@pytest.mark.slow
def test_replay_real_file_runtime_and_sanity(tmp_path):
    import time
    from src.pipeline.replay import ReplayConfig, replay_early_warning
    res = orchestrator.run(REAL_FILE, None, PipelineConfig())
    if res.findings.empty:
        pytest.skip("no findings")
    t0 = time.perf_counter()
    rep = replay_early_warning(res.hourly, ReplayConfig(step_days=7))  # weekly: keeps the test short
    assert time.perf_counter() - t0 < 180
    s = rep.summary
    assert s["n_blocks"] == int((~(res.findings["confidence"] == C.CONF_STRUCTURAL)).sum())
    assert 0 <= s["avoidable_share"] <= 1 and s["n_alerted"] <= s["n_blocks"]


# ── Windows cp1252 console ──────────────────────────────────────────────────────────────────

def _cp1252_env() -> dict:
    import os
    return {**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"}


@pytest.mark.skipif(not REAL_FILE.exists(), reason="real dataset not present")
def test_cli_survives_cp1252_console(tmp_path):
    """Regression: on a Windows cp1252 console the report print raised UnicodeEncodeError (exit 1)."""
    import subprocess
    out = tmp_path / "findings.xlsx"
    proc = subprocess.run([sys.executable, str(ROOT / "run_pipeline.py"), "--input", str(REAL_FILE),
                           "--output", str(out), "--no-refit"], cwd=tmp_path, env=_cp1252_env(),
                          capture_output=True, timeout=180)
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")[-2000:]
    assert "Ümumi icra müddəti" in proc.stdout.decode("utf-8")
    assert out.exists()


@pytest.mark.parametrize("argv", [["run_pipeline.py", "--help"], ["run_pipeline.py", "--input", "yoxdur_ə.csv"]])
def test_cli_help_and_errors_survive_cp1252_console(tmp_path, argv):
    import subprocess
    proc = subprocess.run([sys.executable, str(ROOT / argv[0]), *argv[1:]], cwd=tmp_path, env=_cp1252_env(),
                          capture_output=True, timeout=120)
    err = proc.stderr.decode("utf-8", "replace")
    assert proc.returncode == (0 if "--help" in argv else 2), err[-2000:]
    assert "UnicodeEncodeError" not in err
