"""
Multivariate forecasting service: XGBoost with lag features.

Supports multiple value columns as exogenous variables and produces
per-target point forecasts with feature importances.
"""
from __future__ import annotations

import asyncio
from typing import Any

import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler

import structlog

log = structlog.get_logger(__name__)


def _make_lag_features(
    df: pd.DataFrame,
    target_col: str,
    value_cols: list[str],
    n_lags: int,
) -> pd.DataFrame:
    """
    Build a supervised-learning frame for one target column.
    Each row becomes one training sample with lag features from all value columns.
    """
    frames: list[pd.DataFrame] = []
    for col in value_cols:
        for lag in range(1, n_lags + 1):
            frames.append(df[col].shift(lag).rename(f"{col}_lag{lag}"))

    feat_df = pd.concat([df[target_col]] + frames, axis=1).dropna()
    return feat_df


def _xgboost_fit_predict(
    df: pd.DataFrame,
    ts_col: str,
    value_cols: list[str],
    target_col: str,
    horizon: int,
    n_lags: int,
) -> dict[str, Any]:
    """CPU-bound: train XGBoost on lag features and recursively forecast."""
    try:
        from xgboost import XGBRegressor
    except ImportError:
        raise RuntimeError("xgboost is not installed")

    # Sort on time
    df = df.sort_values(ts_col).reset_index(drop=True)

    feat_df = _make_lag_features(df, target_col, value_cols, n_lags)
    X = feat_df.drop(columns=[target_col]).values
    y = feat_df[target_col].values

    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)

    model = XGBRegressor(
        n_estimators=200,
        max_depth=6,
        learning_rate=0.05,
        subsample=0.8,
        colsample_bytree=0.8,
        random_state=42,
        n_jobs=-1,
    )
    model.fit(X_scaled, y, verbose=False)

    feature_names = feat_df.drop(columns=[target_col]).columns.tolist()
    importances = dict(zip(feature_names, model.feature_importances_.tolist()))

    # --- Recursive multi-step forecast ---
    history = df[value_cols].values.tolist()  # list of rows [col1, col2, ...]
    col_idx = value_cols.index(target_col)
    predictions: list[float] = []

    for _ in range(horizon):
        row: list[float] = []
        for lag in range(1, n_lags + 1):
            if len(history) >= lag:
                row.extend(history[-lag])
            else:
                row.extend([0.0] * len(value_cols))

        row_arr = np.array(row, dtype=float).reshape(1, -1)
        row_scaled = scaler.transform(row_arr)
        pred = float(model.predict(row_scaled)[0])
        predictions.append(pred)

        # advance history: add predicted value for target, NaN for others
        new_row = list(history[-1])  # copy last known row
        new_row[col_idx] = pred
        history.append(new_row)

    # --- In-sample fit for residual std (simple PI) ---
    y_hat = model.predict(X_scaled)
    residuals = y - y_hat
    residual_std = float(np.std(residuals))

    # Timestamps are Unix-epoch milliseconds (int64) after sanitizer normalisation
    last_ts = pd.to_datetime(df[ts_col].iloc[-1], unit="ms", utc=True)
    ts_series = pd.to_datetime(df[ts_col].iloc[-20:], unit="ms", utc=True)
    freq = pd.infer_freq(ts_series)
    if freq is None:
        # Fallback: estimate from median interval
        diffs = df[ts_col].diff().dropna()
        median_ms = diffs.median()
        if median_ms >= 86_400_000 * 28:
            freq = "MS"
        elif median_ms >= 86_400_000:
            freq = "D"
        else:
            freq = "H"
    future_idx = pd.date_range(start=last_ts, periods=horizon + 1, freq=freq)[1:]

    forecast_df = pd.DataFrame(
        {
            "timestamp": future_idx.strftime("%Y-%m-%dT%H:%M:%S").tolist(),
            "forecast": predictions,
            "lower": [p - 1.96 * residual_std for p in predictions],
            "upper": [p + 1.96 * residual_std for p in predictions],
        }
    )

    return {
        "target_col": target_col,
        "forecast": forecast_df.to_dict(orient="records"),
        "feature_importances": dict(
            sorted(importances.items(), key=lambda x: x[1], reverse=True)[:20]
        ),
        "residual_std": residual_std,
        "n_train": int(len(y)),
    }


class MultivariateForecaster:
    """Async wrapper around XGBoost multivariate forecasting."""

    async def forecast(
        self,
        df: pd.DataFrame,
        ts_col: str,
        value_cols: list[str],
        target_cols: list[str],
        horizon: int = 48,
        n_lags: int = 24,
    ) -> dict[str, Any]:
        """
        Forecast each target column using all value_cols as features.
        Returns one result block per target.
        """
        loop = asyncio.get_event_loop()

        tasks = [
            loop.run_in_executor(
                None,
                _xgboost_fit_predict,
                df,
                ts_col,
                value_cols,
                tgt,
                horizon,
                n_lags,
            )
            for tgt in target_cols
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        outputs: list[dict[str, Any]] = []
        for tgt, r in zip(target_cols, results):
            if isinstance(r, Exception):
                log.error("xgboost_forecast_failed", target=tgt, error=str(r))
                outputs.append({"target_col": tgt, "error": str(r)})
            else:
                outputs.append(r)

        return {"model": "xgboost", "horizon": horizon, "n_lags": n_lags, "targets": outputs}


multivariate_forecaster = MultivariateForecaster()
