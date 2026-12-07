"""Pipeline configuration (owner: pipeline).

One dataclass with every tunable the pipeline passes down to the stages. Defaults come from
`src.contracts`; a JSON file (`--config`) and CLI flags override them, in that order.
"""
from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from src import contracts as C

log = logging.getLogger(__name__)

# Tariff — Azerbaijan Tariff (Price) Council, non-residential "Others" category
# (administrative buildings fall here, not under "industry and agriculture" = 10.6 qəpik):
# 12.5 qəpik/kWh, effective 2025-01-02. Source: https://regulator.gov.az/en/istehlakcilar/tarifler-qiymetler
# (checked 2026-12-06). A fixed monthly fee (3 AZN, three-phase non-residential) is ignored: it does
# not change with consumption. RE-VERIFY before quoting it in the presentation.
TARIFF_AZN_PER_KWH = 0.125
TARIFF_SOURCE = ("Tarif (Qiymət) Şurası, qeyri-əhali 'digər istehlakçılar' 12,5 qəpik/kVt·saat "
                 "(02.01.2025-dən) — regulator.gov.az/en/istehlakcilar/tarifler-qiymetler")


@dataclass
class PipelineConfig:
    # Building
    base_temp_c: float = C.BASE_TEMP_C
    staff: int = C.STAFF
    # Work hours (08–18) are not configurable here: the loader takes them from the file's hour-type
    # column, falling back to contracts.WORK_START_HOUR/WORK_END_HOUR.

    # Baseline model (passed to src.models as ModelConfig overrides; empty = ml defaults)
    quantile_baseline: float = C.QUANTILE_BASELINE
    quantile_upper: float | None = None          # None → ml default (empirically calibrated)
    robust_rounds: int | None = None             # None → ml default
    mad_k: float | None = None                   # None → ml default
    model_overrides: dict = field(default_factory=dict)  # any other ModelConfig field
    refit: bool = True                           # fit-on-arrival; False → use the artifacts model
    artifacts_dir: str = "artifacts"

    # Findings
    max_rows: int = C.MAX_FINDINGS
    rule_thresholds: dict = field(default_factory=dict)  # forwarded to the anomaly stage if it accepts them

    # Money
    tariff_azn_per_kwh: float | None = TARIFF_AZN_PER_KWH
    tariff_source: str = TARIFF_SOURCE
    # Savings: above this annualisation factor (8760 / measured hours) the yearly extrapolation
    # is flagged as uncertain (e.g. a 1-month file → ×12 from one season).
    annualisation_warn_factor: float = 3.0

    def __post_init__(self) -> None:
        if not 1 <= int(self.max_rows) <= C.MAX_FINDINGS:
            raise ValueError(f"max_rows must be in 1..{C.MAX_FINDINGS}, got {self.max_rows}")
        if self.tariff_azn_per_kwh is not None and self.tariff_azn_per_kwh <= 0:
            raise ValueError("tariff_azn_per_kwh must be positive or null")

    def model_config(self) -> dict:
        """ModelConfig overrides (dict form, consumed by src.models.model_config.as_config)."""
        d = {"quantile_baseline": self.quantile_baseline}
        for k in ("quantile_upper", "robust_rounds", "mad_k"):
            v = getattr(self, k)
            if v is not None:
                d[k] = v
        d.update(self.model_overrides)
        return d

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict | None) -> "PipelineConfig":
        d = dict(d or {})
        names = {f.name for f in fields(cls)}
        unknown = sorted(set(d) - names)
        if unknown:
            raise ValueError(f"Unknown config keys: {unknown}. Valid keys: {sorted(names)}")
        return cls(**d)

    def updated(self, **overrides) -> "PipelineConfig":
        """Copy with the non-None overrides applied (used for CLI flags)."""
        d = self.to_dict()
        d.update({k: v for k, v in overrides.items() if v is not None})
        return PipelineConfig.from_dict(d)


def load_config(path: str | Path | None = None, **overrides) -> PipelineConfig:
    """Defaults ← JSON file (optional) ← keyword overrides (None values ignored)."""
    cfg = PipelineConfig()
    if path:
        p = Path(path)
        if not p.exists():
            raise FileNotFoundError(f"Config file not found: {p}")
        try:
            data = json.loads(p.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError as e:
            raise ValueError(f"Config file {p} is not valid JSON: {e}") from e
        if not isinstance(data, dict):
            raise ValueError(f"Config file {p} must contain a JSON object")
        cfg = PipelineConfig.from_dict(data)
    cfg = cfg.updated(**overrides)
    if cfg.tariff_azn_per_kwh is None:
        log.warning("tariff_azn_per_kwh is not set — AZN savings will be reported as null")
    return cfg


def as_pipeline_config(config) -> PipelineConfig:
    if config is None:
        return PipelineConfig()
    if isinstance(config, PipelineConfig):
        return config
    if isinstance(config, (str, Path)):
        return load_config(config)
    if isinstance(config, dict):
        return PipelineConfig.from_dict(config)
    raise TypeError(f"Unsupported config type: {type(config).__name__}")
