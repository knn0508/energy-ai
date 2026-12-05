"""LightGBM quantile baseline: q=0.50 (expected consumption) and q=0.85 (tolerance band)."""
from __future__ import annotations

import json
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

from src import contracts as C
from src.models.model_config import ModelConfig, as_config

BASELINE_FILE = "baseline_model.txt"
UPPER_FILE = "upper_model.txt"
META_FILE = "model_metadata.json"


class BaselineModel:
    """Two LightGBM quantile regressors sharing one feature encoding."""

    def __init__(self, feature_cols: list[str], config: ModelConfig | dict | None = None):
        self.config = as_config(config)
        self.feature_cols = list(feature_cols)
        self.categories: dict[str, list[str]] = {}
        self.boosters: dict[str, lgb.Booster] = {}
        self.metadata: dict = {}

    # ── encoding ────────────────────────────────────────────────────────────────────────────
    def _learn_categories(self, X: pd.DataFrame) -> None:
        self.categories = {}
        for c in self.feature_cols:
            s = X[c]
            if isinstance(s.dtype, pd.CategoricalDtype):
                self.categories[c] = [str(v) for v in s.cat.categories]
            elif s.dtype == object or pd.api.types.is_string_dtype(s):
                nn = s.dropna()
                if pd.to_numeric(nn, errors="coerce").notna().all():  # e.g. object column of numbers / NA
                    continue
                self.categories[c] = sorted(map(str, nn.unique()))

    def encode(self, X: pd.DataFrame) -> pd.DataFrame:
        missing = [c for c in self.feature_cols if c not in X.columns]
        if missing:
            raise KeyError(f"BaselineModel: feature columns missing from input: {missing}")
        out = pd.DataFrame(index=X.index)
        for c in self.feature_cols:
            s = X[c]
            if c in self.categories:
                lut = {v: float(i) for i, v in enumerate(self.categories[c])}
                out[c] = s.astype(object).where(s.notna(), None).map(
                    lambda v: lut.get(str(v), np.nan) if v is not None else np.nan).astype(float)
            else:
                s = s.astype(object).where(s.notna(), np.nan) if s.dtype == object else s
                if pd.api.types.is_bool_dtype(s):
                    s = s.astype(float)
                out[c] = pd.to_numeric(s, errors="coerce").astype(float)
        return out

    # ── fit / predict ───────────────────────────────────────────────────────────────────────
    def fit(self, X: pd.DataFrame, y, sample_weight=None, quantiles: tuple[str, ...] = ("baseline", "upper")):
        self._learn_categories(X)
        Xe = self.encode(X)
        y = np.asarray(y, dtype=float)
        ok = np.isfinite(y)
        w = None if sample_weight is None else np.asarray(sample_weight, dtype=float)
        if w is not None:
            ok &= w > 0
        alphas = {"baseline": self.config.quantile_baseline, "upper": self.config.quantile_upper}
        cat_idx = [i for i, c in enumerate(self.feature_cols) if c in self.categories]
        for name in quantiles:
            # NB: LightGBM rejects monotone_constraints with objective="quantile" (checked on 4.7.0).
            params = dict(self.config.lgb_params(), objective="quantile", alpha=alphas[name])
            reg = lgb.LGBMRegressor(**params)
            reg.fit(Xe[ok], y[ok], sample_weight=None if w is None else w[ok],
                    categorical_feature=cat_idx if cat_idx else "auto")
            self.boosters[name] = reg.booster_
        return self

    def _raw(self, name: str, Xe: pd.DataFrame) -> np.ndarray:
        return self.boosters[name].predict(Xe.values)

    def predict(self, X: pd.DataFrame) -> pd.DataFrame:
        Xe = self.encode(X)
        base = self._raw("baseline", Xe)
        out = pd.DataFrame({C.BASELINE: base}, index=X.index)
        if "upper" in self.boosters:
            out[C.UPPER] = np.maximum(self._raw("upper", Xe), base)
        out[C.BASELINE] = out[C.BASELINE].clip(lower=0.0)
        if C.UPPER in out:
            out[C.UPPER] = np.maximum(out[C.UPPER], out[C.BASELINE])
        return out

    # ── persistence ─────────────────────────────────────────────────────────────────────────
    def save(self, directory) -> Path:
        d = Path(directory)
        d.mkdir(parents=True, exist_ok=True)
        self.boosters["baseline"].save_model(str(d / BASELINE_FILE))
        if "upper" in self.boosters:
            self.boosters["upper"].save_model(str(d / UPPER_FILE))
        meta = dict(self.metadata, feature_cols=self.feature_cols, categories=self.categories,
                    config=self.config.to_dict())
        (d / META_FILE).write_text(json.dumps(meta, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
        return d

    @classmethod
    def load(cls, directory) -> "BaselineModel":
        d = Path(directory)
        meta = json.loads((d / META_FILE).read_text(encoding="utf-8"))
        m = cls(meta["feature_cols"], meta.get("config"))
        m.categories = meta.get("categories", {})
        m.boosters["baseline"] = lgb.Booster(model_file=str(d / BASELINE_FILE))
        if (d / UPPER_FILE).exists():
            m.boosters["upper"] = lgb.Booster(model_file=str(d / UPPER_FILE))
        m.metadata = {k: v for k, v in meta.items() if k not in ("feature_cols", "categories", "config")}
        return m
