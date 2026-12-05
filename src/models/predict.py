"""Hourly predictions for the anomaly stage (DATA_CONTRACTS §4)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from src import contracts as C
from src.models.quantile_model import BaselineModel


def predict(model: BaselineModel, feat_df: pd.DataFrame) -> pd.DataFrame:
    """Feature frame + baseline_kwh (q50), upper_kwh (q85), excess_kwh, anomaly_flag.

    Rows keep the input order and index. `excess_kwh = max(0, energy - baseline)`;
    `anomaly_flag = energy > upper` (False where energy is missing).
    """
    out = feat_df.copy()
    p = model.predict(feat_df)
    out[C.BASELINE] = p[C.BASELINE].to_numpy()
    out[C.UPPER] = p[C.UPPER].to_numpy() if C.UPPER in p else out[C.BASELINE]
    e = pd.to_numeric(out[C.ENERGY], errors="coerce").to_numpy(dtype=float)
    out[C.EXCESS] = np.where(np.isfinite(e), np.maximum(0.0, e - out[C.BASELINE].to_numpy()), 0.0)
    out[C.ANOMALY_FLAG] = np.where(np.isfinite(e), e > out[C.UPPER].to_numpy(), False).astype(bool)
    return out


def fit_and_predict(feat_df: pd.DataFrame, feature_cols, config=None) -> tuple[pd.DataFrame, BaselineModel]:
    """Fit-on-arrival convenience for the pipeline: robust fit on the given data, then predict it.
    Adds `in_baseline_training` (bool): False for hours the robust fit excluded as suspected waste."""
    from src.models.train import fit_baseline

    model = fit_baseline(feat_df, feature_cols, config)
    out = predict(model, feat_df)
    used = model.train_mask_
    out["in_baseline_training"] = (
        pd.Series(used.to_numpy(), index=pd.Index(used.index)).reindex(pd.to_datetime(out[C.TIMESTAMP]))
        .fillna(False).astype(bool).to_numpy()
    )
    return out, model
