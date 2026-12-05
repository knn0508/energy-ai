"""End-to-end pipeline: load → validate → preprocess → features → baseline → findings → summary → export.

Public API (DATA_CONTRACTS §7): `run(input_path, output_path=None, config=None) -> PipelineResult`.
Owner: pipeline. Every other stage is imported from its owner's module; nothing is re-implemented here.
"""
from __future__ import annotations

import inspect
import logging
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from src import contracts as C
from src.data.loader import load_dataset
from src.data.preprocessing import preprocess
from src.data.validator import ValidationReport, validate
from src.features.feature_pipeline import build_features
from src.pipeline.config import PipelineConfig, as_pipeline_config
from src.pipeline.exporter import export_findings, is_structural
from src.pipeline.reporting import build_summary

log = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class PipelineError(RuntimeError):
    """A stage failed in a way the user can act on (bad input file, unusable data)."""

    def __init__(self, stage: str, message: str):
        super().__init__(f"[{stage}] {message}")
        self.stage = stage
        self.message = message


@dataclass
class PipelineResult:
    hourly: pd.DataFrame
    findings: pd.DataFrame
    summary: dict
    validation: ValidationReport
    timings: dict = field(default_factory=dict)
    outputs: list = field(default_factory=list)   # written files
    model_source: str = ""                        # "fit-on-arrival" | "artifacts (fallback …)"
    warnings: list = field(default_factory=list)  # all user-facing warnings: validation (incl. loader
                                                  # notes) first, then pipeline-level ones


@contextmanager
def _timed(timings: dict, name: str):
    t0 = time.perf_counter()
    try:
        yield
    finally:
        timings[name] = round(time.perf_counter() - t0, 3)
        log.info("stage %-10s %.2fs", name, timings[name])


# ── stages ──────────────────────────────────────────────────────────────────────────────────

def _baseline(feat: pd.DataFrame, feature_cols: list[str], cfg: PipelineConfig,
              warnings: list[str]) -> tuple[pd.DataFrame, str]:
    from src.models import BaselineModel, fit_and_predict, predict

    artifacts = Path(cfg.artifacts_dir)
    if not artifacts.is_absolute():
        artifacts = PROJECT_ROOT / artifacts
    if cfg.refit:
        try:
            pred, _ = fit_and_predict(feat, feature_cols, cfg.model_config())
            return pred, "fit-on-arrival"
        except Exception as e:  # noqa: BLE001 — any fit failure → fall back to the saved model
            log.exception("baseline fit failed, falling back to %s", artifacts)
            warnings.append(f"Baseline fit failed ({type(e).__name__}: {e}); used saved model from {artifacts}")
            reason = "fallback after fit failure"
    else:
        reason = "--no-refit"
    try:
        model = BaselineModel.load(artifacts)
    except Exception as e:  # noqa: BLE001
        raise PipelineError("model", f"no usable baseline: refit={'on' if cfg.refit else 'off'}, "
                                     f"saved model in {artifacts} could not be loaded ({e})") from e
    return predict(model, feat), f"artifacts ({reason})"


def _findings(pred: pd.DataFrame, cfg: PipelineConfig, warnings: list[str]) -> pd.DataFrame:
    try:
        from src.anomaly import generate_findings
    except ImportError:
        # Anomaly module not merged yet: report no findings rather than inventing any.
        warnings.append("Anomaly stage (src.anomaly.generate_findings) is not available — no findings produced")
        return pd.DataFrame(columns=C.FINDING_FIELDS)
    kwargs = {"max_rows": cfg.max_rows}
    params = inspect.signature(generate_findings).parameters
    if cfg.rule_thresholds:
        if "thresholds" in params:
            kwargs["thresholds"] = cfg.rule_thresholds
        else:
            warnings.append("rule_thresholds set in config but generate_findings() does not accept them — ignored")
    if "tariff_azn_per_kwh" in params:
        kwargs["tariff_azn_per_kwh"] = cfg.tariff_azn_per_kwh
    f = generate_findings(pred, **kwargs)
    f = pd.DataFrame(f).reset_index(drop=True)
    for k in C.FINDING_FIELDS:
        if k not in f.columns:
            f[k] = pd.NA
    # max_rows caps the official findings; 'struktur' rows (not in the official table) are kept apart
    struct = is_structural(f)
    if (~struct).sum() > cfg.max_rows:
        top = f[~struct].assign(_k=pd.to_numeric(f.loc[~struct, "excess_kwh"], errors="coerce")) \
            .sort_values("_k", ascending=False).head(cfg.max_rows).drop(columns="_k")
        f = pd.concat([top, f[struct]]).reset_index(drop=True)
    # AZN per finding: fill from tariff when the anomaly stage left it empty
    if cfg.tariff_azn_per_kwh:
        kwh = pd.to_numeric(f["excess_kwh"], errors="coerce")
        azn = pd.to_numeric(f["estimated_savings_azn"], errors="coerce")
        f["estimated_savings_azn"] = azn.fillna((kwh * cfg.tariff_azn_per_kwh).round(1))
    return f


# ── public API ──────────────────────────────────────────────────────────────────────────────

def run(input_path, output_path=None, config=None, hourly_out=None) -> PipelineResult:
    """Run the whole pipeline on one meter file.

    `config`: PipelineConfig | dict | path to JSON | None. `output_path` (.xlsx/.csv) is optional;
    `hourly_out` (.csv) optionally writes the hourly prediction frame.
    Raises FileNotFoundError / PipelineError with a message meant for the end user.
    """
    cfg = as_pipeline_config(config)
    timings: dict[str, float] = {}
    warnings: list[str] = []
    t_all = time.perf_counter()
    input_path = Path(input_path)
    if not input_path.exists():
        raise FileNotFoundError(f"Input file not found: {input_path}")

    with _timed(timings, "load"):
        try:
            raw = load_dataset(input_path)
        except (ValueError, KeyError) as e:
            raise PipelineError("load", str(e)) from e
    with _timed(timings, "validate"):
        report = validate(raw, staff=cfg.staff)
    if not report.ok:
        raise PipelineError("validate", "input data failed validation:\n  - " + "\n  - ".join(report.errors))
    with _timed(timings, "preprocess"):
        df = preprocess(raw)
    if df[C.ENERGY].notna().sum() < 24:
        raise PipelineError("preprocess", f"only {int(df[C.ENERGY].notna().sum())} measured hours — need at least 24")
    with _timed(timings, "features"):
        feat, feature_cols = build_features(df, base_temp=cfg.base_temp_c, staff=cfg.staff)
    with _timed(timings, "baseline"):
        pred, model_source = _baseline(feat, feature_cols, cfg, warnings)
    with _timed(timings, "findings"):
        findings = _findings(pred, cfg, warnings)
    with _timed(timings, "summary"):
        summary = build_summary(pred, findings, cfg.tariff_azn_per_kwh, cfg.annualisation_warn_factor)
        summary["model_source"] = model_source
    if summary["annualisation_uncertain"]:
        warnings.append(f"Input covers {summary['measured_hours']} measured hours (~{100 / summary['annualisation_factor']:.0f} % "
                        f"of a year): yearly savings = waste × {summary['annualisation_factor']:.2f} is an uncertain "
                        "extrapolation (unmeasured seasons)")
    outputs: list[Path] = []
    if output_path is not None or hourly_out is not None:
        with _timed(timings, "export"):
            if output_path is not None:
                outputs += export_findings(findings, output_path, cfg.max_rows)
            if hourly_out is not None:
                from src.pipeline.exporter import export_hourly_csv
                outputs.append(export_hourly_csv(pred, hourly_out))
    timings["total"] = round(time.perf_counter() - t_all, 3)
    all_warnings = [f"data: {w}" for w in report.warnings] + warnings
    for w in all_warnings:
        log.warning(w)
    summary["n_warnings"] = len(all_warnings)
    return PipelineResult(hourly=pred, findings=findings, summary=summary, validation=report,
                          timings=timings, outputs=outputs, model_source=model_source, warnings=all_warnings)
