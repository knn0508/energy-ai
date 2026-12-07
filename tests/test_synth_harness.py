"""Tests for the synthetic-injection harness and the jury-mimicking scorer (owner: qa)."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from src import contracts as C
from scripts.synth import inject as I
from scripts.synth.score import score

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/Dataset_2025_ENERGY_AI_HACKATHON_v2.xlsx"
CLEAN = ROOT / "reports/clean_days_2025.json"

EVENTS = [
    {"name": "block", "start": "2025-02-10 08:00", "end": "2025-02-28 17:00", "day_part": C.DP_WORK, "kwh": 10000.0},
    {"name": "night", "start": "2025-05-12 23:00", "end": "2025-05-22 04:00", "day_part": C.DP_NIGHT, "kwh": 2000.0},
]


def _row(s, e, dp, kwh, ev="residual +25 % vs baseline"):
    return {"start_time": s, "end_time": e, "day_part": dp, "excess_kwh": kwh, "evidence": ev}


def _f(*rows):
    return pd.DataFrame(list(rows))


# ─────────────────────────── scorer ───────────────────────────

def test_exact_match_gets_detection_and_bonus():
    s = score(_f(_row("2025-02-10", "2025-02-28", C.DP_WORK, 9000)), EVENTS)
    ev = {e["name"]: e for e in s["events"]}
    assert ev["block"]["detected"] and ev["block"]["kwh_bonus"]
    assert not ev["night"]["detected"]
    assert s["recall"] == 0.5 and s["row_precision"] == 1.0


def test_kwh_outside_30pct_detected_without_bonus():
    s = score(_f(_row("2025-02-10", "2025-02-28", C.DP_WORK, 6000)), EVENTS)
    b = s["events"][0]
    assert b["detected"] and not b["kwh_bonus"] and b["kwh_rel_error"] == pytest.approx(-0.4)


def test_wrong_day_part_does_not_count():
    s = score(_f(_row("2025-02-10", "2025-02-28", C.DP_EVENING, 10000)), EVENTS)
    assert s["n_detected"] == 0 and s["rows"][0]["status"].startswith("wrong_day_part")
    assert s["n_false_positive_rows"] == 1


def test_day_part_compared_via_normalize_label():
    s = score(_f(_row("2025-02-10", "2025-02-28", "İş saatları", 10000)), EVENTS)
    assert s["n_detected"] == 1


def test_more_than_twice_as_long_rejected_and_exactly_twice_accepted():
    # truth = 19 days (02-10..02-28); 38 days ok, 39 days too long
    ok = score(_f(_row("2025-02-01", "2025-03-10", C.DP_WORK, 10000)), EVENTS)
    bad = score(_f(_row("2025-02-01", "2025-03-11", C.DP_WORK, 10000)), EVENTS)
    assert ok["n_detected"] == 1
    assert bad["n_detected"] == 0 and bad["rows"][0]["status"].startswith("too_long")


def test_no_overlap_is_false_positive():
    s = score(_f(_row("2025-03-01", "2025-03-05", C.DP_WORK, 500)), EVENTS)
    assert s["n_detected"] == 0 and s["rows"][0]["status"] == "false_positive"


def test_rows_without_evidence_ignored():
    s = score(_f(_row("2025-02-10", "2025-02-28", C.DP_WORK, 10000, ev="  ")), EVENTS)
    assert s["n_detected"] == 0 and s["n_ignored_no_evidence"] == 1


def test_split_pieces_merged_and_kwh_summed():
    s = score(_f(_row("2025-02-10", "2025-02-16", C.DP_WORK, 4000),
                 _row("2025-02-17", "2025-02-28", C.DP_WORK, 5000)), EVENTS)
    b = s["events"][0]
    assert b["detected"] and b["n_rows"] == 2 and b["reported_kwh"] == 9000 and b["kwh_bonus"]
    assert s["n_detected"] == 1


def test_split_pieces_can_overshoot_kwh():
    s = score(_f(_row("2025-02-10", "2025-02-28", C.DP_WORK, 9000),
                 _row("2025-02-10", "2025-02-28", C.DP_WORK, 9000)), EVENTS)
    assert not s["events"][0]["kwh_bonus"]   # duplicate double-counts → 18 000 vs 10 000


def test_only_first_25_rows_count():
    junk = [_row("2025-09-01", "2025-09-02", C.DP_WORK, 1) for _ in range(25)]
    s = score(_f(*junk, _row("2025-02-10", "2025-02-28", C.DP_WORK, 10000)), EVENTS)
    assert s["over_25_rows"] and s["n_rows_scored"] == 25 and s["n_detected"] == 0


def test_known_real_waste_not_counted_as_fp():
    known = [{"start": "2025-06-23", "end": "2025-07-16"}]
    s = score(_f(_row("2025-06-25", "2025-07-10", C.DP_WORK, 9000)), EVENTS, known=known)
    assert s["n_known_real_rows"] == 1 and s["n_false_positive_rows"] == 0


def test_hour_resolution_is_stricter():
    # 1-day night event; row with day stamps only covers 00:00 – the event starts at 23:00
    ev = [{"name": "n", "start": "2025-05-12 23:00", "end": "2025-05-13 04:00", "day_part": C.DP_NIGHT, "kwh": 100}]
    r = _f(_row("2025-05-13 00:00", "2025-05-13 04:00", C.DP_NIGHT, 100))
    assert score(r, ev, resolution="hour")["n_detected"] == 1
    r2 = _f(_row("2025-05-14 00:00", "2025-05-14 04:00", C.DP_NIGHT, 100))
    assert score(r2, ev, resolution="hour")["n_detected"] == 0


def test_accepts_official_export_headers(tmp_path):
    from src.pipeline.exporter import export_findings
    f = _f(_row("2025-02-10 08:00", "2025-02-28 17:00", C.DP_WORK, 10000))
    f["probable_cause"] = "x"
    for k in C.FINDING_FIELDS:
        if k not in f:
            f[k] = None
    paths = export_findings(f, tmp_path / "f.xlsx")
    for p in paths:
        assert score(p, EVENTS)["n_detected"] == 1


# ─────────────────────────── injector ───────────────────────────

@pytest.fixture(scope="module")
def combined(tmp_path_factory):
    out = tmp_path_factory.mktemp("synth") / "synth_combined.xlsx"
    return out, I.inject(RAW, CLEAN, out, list(I.SCENARIOS), seed=0)


def test_injection_roundtrip_matches_truth(combined):
    from src.data.loader import load_dataset
    out, truth = combined
    a, b = load_dataset(RAW), load_dataset(out)
    assert len(a) == len(b)
    diff = b[C.ENERGY] - a[C.ENERGY]
    assert diff.min() >= -0.011                          # only additions (2-dp rounding)
    assert diff.sum() == pytest.approx(truth["total_injected_kwh"], abs=1.0)
    pd.testing.assert_frame_equal(a.drop(columns=C.ENERGY), b.drop(columns=C.ENERGY))
    for e in truth["events"]:
        s, t = pd.Timestamp(e["start"]), pd.Timestamp(e["end"])
        m = (b[C.TIMESTAMP] >= s) & (b[C.TIMESTAMP] <= t) & _in_day_part(b, e["day_part"])
        assert diff[m].sum() == pytest.approx(e["kwh"], abs=1.0), e["name"]
        mh = b[C.TIMESTAMP].isin(pd.to_datetime(e["hours"]))
        assert mh.sum() == e["n_hours"] and diff[mh].sum() == pytest.approx(e["kwh"], abs=1.0), e["name"]
    all_h = [h for e in truth["events"] for h in e["hours"]]
    assert len(all_h) == len(set(all_h))                 # events never share an hour


def _in_day_part(df, dp):
    """Hours belonging to a day part (event windows of different day parts may interleave)."""
    h = df[C.TIMESTAMP].dt.hour
    if dp == C.DP_NONWORKDAY:
        return ~df[C.IS_WORKDAY]
    if dp == C.DP_ALLDAY:
        return pd.Series(True, index=df.index)
    return h.map(C.hour_to_day_part) == dp


def test_injection_only_on_clean_days_and_right_day_part(combined):
    from src.data.loader import load_dataset
    out, truth = combined
    clean = json.loads(CLEAN.read_text(encoding="utf-8"))
    ok_days = set(clean["clean_workdays"]) | set(clean["clean_nonworkdays"])
    a, b = load_dataset(RAW), load_dataset(out)
    hit = (b[C.ENERGY] - a[C.ENERGY]) > 0.02
    ts = b.loc[hit, C.TIMESTAMP]
    assert set(ts.dt.strftime("%Y-%m-%d")) <= ok_days
    # night plateau: the evening that opens each night must be a clean day too
    night = next(e for e in truth["events"] if e["name"] == "night_plateau")
    nts = ts[(ts >= pd.Timestamp(night["start"])) & (ts <= pd.Timestamp(night["end"])) & (ts.dt.hour < 5)]
    assert set((nts - pd.Timedelta(hours=5)).dt.strftime("%Y-%m-%d")) <= ok_days
    dps = {e["name"]: e["day_part"] for e in truth["events"]}
    assert dps["night_plateau"] == C.DP_NIGHT and dps["early_start"] == C.DP_EARLY
    assert set(dps.values()) <= set(C.DAY_PARTS)


def test_perfect_findings_score_full_marks(combined):
    _, truth = combined
    rows = [_row(e["start"], e["end"], e["day_part"], e["kwh"]) for e in truth["events"]]
    for res in ("day", "hour"):
        s = score(_f(*rows), truth, resolution=res)
        assert s["recall"] == 1.0 and s["n_kwh_bonus"] == len(truth["events"]) and s["row_precision"] == 1.0


def test_heating_while_hot_is_hot():
    g = I.read_grid(RAW)
    add, meta = I.sc_heating_while_hot(g, json.loads(CLEAN.read_text(encoding="utf-8")), __import__("numpy").random.default_rng(0))
    assert g.temp[add > 0].mean() > 25


# ─────────────────────────── held-out sets ───────────────────────────

@pytest.mark.parametrize("seed", [1, 2])
def test_holdout_truth_consistent(seed, tmp_path):
    from scripts.synth.holdout import GAP_DAYS, make_holdout
    from src.data.loader import load_dataset
    t = make_holdout(RAW, CLEAN, tmp_path / "h.xlsx", seed, k=6)
    assert len(t["events"]) == 6 and {e["day_part"] for e in t["events"]} <= set(C.DAY_PARTS)
    a, b = load_dataset(RAW), load_dataset(t["output"])
    diff = (b[C.ENERGY] - a[C.ENERGY]).to_numpy()
    assert diff.sum() == pytest.approx(t["total_injected_kwh"], abs=1.0)
    hours = [h for e in t["events"] for h in e["hours"]]
    assert len(hours) == len(set(hours))
    spans = sorted((pd.Timestamp(e["start"]).normalize(), pd.Timestamp(e["end"]).normalize()) for e in t["events"])
    for (s1, e1), (s2, e2) in zip(spans, spans[1:]):
        assert (s2 - e1).days > GAP_DAYS - 1        # windows well separated
    # perfect answers score full marks
    rows = _f(*[_row(e["start"], e["end"], e["day_part"], e["kwh"]) for e in t["events"]])
    s = score(rows, t)
    assert s["recall"] == 1.0 and s["n_kwh_bonus"] == 6


def test_holdout_differs_by_seed(tmp_path):
    from scripts.synth.holdout import make_holdout
    a = make_holdout(RAW, CLEAN, tmp_path / "a.xlsx", 1)
    b = make_holdout(RAW, CLEAN, tmp_path / "b.xlsx", 2)
    assert [e["start"] for e in a["events"]] != [e["start"] for e in b["events"]]


# ─────────────────────────── Windows default encoding (cp1252) ───────────────────────────

def test_no_text_io_without_encoding():
    """Windows reads/writes text as cp1252 unless told otherwise; 'gecə' / 'İ' then fail."""
    import re
    files = [*(ROOT / "scripts/synth").glob("*.py"), ROOT / "tests/test_synth_harness.py", ROOT / "tests/test_e2e_unseen.py"]
    bad = []
    for f in files:
        for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"\.(read_text|write_text)\(|(?<![\w.])open\(", line) and "encoding=" not in line \
                    and "re.search" not in line:
                bad.append(f"{f.name}:{n}: {line.strip()}")
    assert not bad, "\n".join(bad)


def test_cli_prints_azerbaijani_with_cp1252_stdout(tmp_path):
    import os
    import subprocess
    import sys
    env = {**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"}
    r = subprocess.run([sys.executable, "-m", "scripts.synth.inject", "--input", str(RAW), "--clean-days", str(CLEAN),
                        "--out-dir", str(tmp_path), "--scenario", "night_plateau"],
                       cwd=ROOT, env=env, capture_output=True, timeout=120)
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")[-800:]
    assert "gecə" in r.stdout.decode("utf-8")


@pytest.mark.slow
def test_replay_check_runs_and_is_consistent():
    import re
    import subprocess
    import sys
    r = subprocess.run([sys.executable, "-m", "scripts.synth.replay_check", "-i", str(RAW), "--step", "30"],
                       cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=300)
    assert r.returncode == 0, r.stderr[-800:]
    total, avoid = map(float, re.search(r"TOTAL kwh (\d+)\s+avoidable (\d+)", r.stdout).groups())
    assert 0 <= avoid <= total


def test_replay_online_avoidable_share_by_delay():
    from scripts.synth.replay_online import avoidable_share
    ts = pd.Series(pd.date_range("2030-01-01 12:00", periods=5, freq="D"))
    resid = pd.Series([10.0] * 5)
    alert = pd.Timestamp("2030-01-02")
    assert [avoidable_share(ts, resid, alert, d) for d in (0, 1, 2, 3)] == pytest.approx([0.6, 0.4, 0.2, 0.0])
    assert avoidable_share(ts, resid, None, 0) == 0.0


def test_replay_online_workday_delay_skips_weekend():
    from scripts.synth.replay_online import calendar_delay_for_workdays
    wd = list(pd.bdate_range("2030-01-01", "2030-01-31"))      # 2030-01-04 is a Friday
    assert calendar_delay_for_workdays(wd, pd.Timestamp("2030-01-04"), 0) == 0
    assert calendar_delay_for_workdays(wd, pd.Timestamp("2030-01-04"), 2) == 4   # Mon, Tue
