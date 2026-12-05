"""End-to-end: the full pipeline must survive unseen layouts of the meter file (owner: qa).

Each variant from scripts/synth/perturb.py goes through src.pipeline.orchestrator.run() and the
official export. Skips cleanly if run() is not available.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from src import contracts as C
from scripts.synth.perturb import make_variants

orch = pytest.importorskip("src.pipeline.orchestrator")
run = getattr(orch, "run", None)
if run is None:
    pytest.skip("run() not implemented yet", allow_module_level=True)

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/Dataset_2025_ENERGY_AI_HACKATHON_v2.xlsx"
pytestmark = pytest.mark.slow   # ~2 min: full pipeline on 14 files

RUNTIME_BUDGET_S = 120   # per file, live on hackathon day

EXPECTED_HOURS = {"three_months": 2208}


@pytest.fixture(scope="module")
def variants(tmp_path_factory):
    return make_variants(RAW, tmp_path_factory.mktemp("perturbed"))


VARIANTS = ["csv_comma", "csv_semicolon_decimal_comma", "header_shifted", "no_metadata", "english_columns",
            "columns_reordered", "no_occupancy", "no_day_hour_type", "extra_columns", "single_datetime",
            "other_year", "three_months", "dup_and_missing_hours", "blank_energy_cells"]


def test_variant_list_complete(variants):
    assert set(variants) == set(VARIANTS)


@pytest.mark.parametrize("name", VARIANTS)
def test_pipeline_runs_on_variant(name, variants, tmp_path):
    out = tmp_path / "findings.xlsx"
    res = run(variants[name], output_path=out)

    h = res.hourly
    assert len(h) >= EXPECTED_HOURS.get(name, 8700) - 100
    assert h[C.TIMESTAMP].is_monotonic_increasing and not h[C.TIMESTAMP].duplicated().any()
    assert {C.BASELINE, C.EXCESS}.issubset(h.columns)
    assert (h[C.EXCESS].dropna() >= 0).all()
    assert res.timings["total"] < RUNTIME_BUDGET_S

    f = res.findings
    assert len(f) <= C.MAX_FINDINGS
    assert set(f["day_part"].dropna().astype(str)) <= set(C.DAY_PARTS)

    official = pd.read_excel(out, sheet_name=0)
    assert list(official.columns) == C.EXPORT_COLUMNS
    assert len(official) <= C.MAX_FINDINGS
    assert (official["Sübut (qısa)"].astype(str).str.strip() != "").all()
    assert set(official["Günün hissəsi"].astype(str)) <= set(C.DAY_PARTS)


def test_other_year_keeps_its_year(variants):
    res = run(variants["other_year"])
    assert res.hourly[C.TIMESTAMP].dt.year.mode()[0] == 2026
    for col in ("start_time", "end_time"):
        if len(res.findings):
            assert (pd.to_datetime(res.findings[col]).dt.year == 2026).all()
