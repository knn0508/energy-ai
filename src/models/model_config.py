"""Configuration for the counterfactual baseline model (owner: ml)."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

from src import contracts as C

# Features that let the model memorise *when* something happened rather than *why* the building
# consumes energy. With them a multi-week waste episode can be learned as "normal for March".
# They are dropped from the baseline even if the feature pipeline provides them.
DEFAULT_EXCLUDE = (
    C.TIMESTAMP, C.ENERGY, C.IS_IMPUTED, "month", "day_of_year", "doy", "week", "weekofyear",
    "week_of_year", "date", "year", "day", "dom", "day_of_month", "quarter",
)

# Energy should not decrease when these drivers increase (applied only if the column is present).
DEFAULT_MONOTONE_INC = ("cdh", "hdh", C.OCCUPANCY, "occ_ratio")


@dataclass
class ModelConfig:
    # LightGBM — deliberately coarse so that short episodes cannot be fitted as structure.
    n_estimators: int = 300
    learning_rate: float = 0.05
    num_leaves: int = 31
    min_child_samples: int = 60
    subsample: float = 0.8
    subsample_freq: int = 1
    colsample_bytree: float = 0.9
    reg_lambda: float = 1.0
    seed: int = 42
    n_jobs: int = 4
    use_monotone: bool = True
    monotone_inc: tuple = DEFAULT_MONOTONE_INC
    exclude_features: tuple = DEFAULT_EXCLUDE

    # Robust iterative fit
    robust_rounds: int = 3          # trimming rounds (0 = plain fit)
    mad_k: float = 3.0              # drop hours with |residual| > k * MAD of their group
    mad_k_neg: float = 5.0          # looser threshold for negative residuals (outages/meter dips)
    oof_folds: int = 6              # residuals are computed out-of-fold over contiguous time blocks
    min_mad_kwh: float = 1.0        # floor on MAD so flat groups don't trim everything
    max_drop_frac: float = 0.35     # safety: never drop more than this share of a group
    group_cols: tuple = ("day_part", C.IS_WORKDAY)

    quantile_baseline: float = C.QUANTILE_BASELINE
    quantile_upper: float = C.QUANTILE_UPPER

    def lgb_params(self) -> dict:
        return dict(
            n_estimators=self.n_estimators, learning_rate=self.learning_rate,
            num_leaves=self.num_leaves, min_child_samples=self.min_child_samples,
            subsample=self.subsample, subsample_freq=self.subsample_freq,
            colsample_bytree=self.colsample_bytree, reg_lambda=self.reg_lambda,
            random_state=self.seed, n_jobs=self.n_jobs, verbose=-1, deterministic=True,
            force_row_wise=True,
        )

    def to_dict(self) -> dict:
        d = asdict(self)
        return {k: list(v) if isinstance(v, tuple) else v for k, v in d.items()}

    @classmethod
    def from_dict(cls, d: dict | None) -> "ModelConfig":
        if not d:
            return cls()
        names = cls.__dataclass_fields__
        kw = {k: (tuple(v) if isinstance(v, list) else v) for k, v in d.items() if k in names}
        return cls(**kw)


def as_config(config) -> ModelConfig:
    if isinstance(config, ModelConfig):
        return config
    return ModelConfig.from_dict(config)
