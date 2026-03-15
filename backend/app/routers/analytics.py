"""Analytics router – visualization bundle, stationarity, transforms, forecast."""
from __future__ import annotations

import asyncio
from typing import Optional, Union

from fastapi import APIRouter, HTTPException, Query, Body
from pydantic import BaseModel
import pandas as pd

from app.models.schemas import (
    StationarityBundle,
    TransformResult,
    TransformType,
    VisualizationBundle,
    ForecastBundle,
    ForecastModel,
    StatTestRequest,
    StatTestResult,
    StatTestType,
    MultivariateVisualizationBundle,
    XGBoostForecastBundle,
    ForecastRequest,
    MultiSeriesPoint,
    CorrelationMatrix,
)
from app.services.stationarity import StationarityService
from app.services.visualization import VisualizationService
from app.services.signal_processing import SignalProcessingService
from app.services.forecast import ForecastService
from app.services.multivariate_forecast import multivariate_forecaster

import structlog

log = structlog.get_logger(__name__)

router = APIRouter()

_stat_svc = StationarityService()
_viz_svc = VisualizationService()
_signal_svc = SignalProcessingService()
_forecast_svc = ForecastService()


# ── Request bodies ────────────────────────────────────────────────────────────

class VisualizationRequest(BaseModel):
    dataset_id: str
    timestamp_column: str
    value_column: str
    rolling_window: int = 12
    n_lags: int = 40


class StationarityRequest(BaseModel):
    values: list[float]


class TransformRequest(BaseModel):
    timestamps: list[int]
    values: list[float]
    transform: TransformType = TransformType.BOX_COX


class LegacyForecastRequest(BaseModel):
    timestamps: list[int]
    values: list[float]
    horizon: int = 24
    frequency: str = "MS"
    model: ForecastModel = ForecastModel.TIMEGPT


class MultivariateVizRequest(BaseModel):
    dataset_id: str
    timestamp_column: str
    value_columns: list[str]


def _get_dataset(dataset_id: str) -> pd.DataFrame:
    from app.routers.ingest import get_dataset
    df = get_dataset(dataset_id)
    if df is None:
        raise HTTPException(status_code=404, detail=f"Dataset '{dataset_id}' not found. Re-upload the file.")
    return df


# ── Routes ────────────────────────────────────────────────────────────────────

@router.post("/visualization", response_model=VisualizationBundle)
async def get_visualization_bundle(body: VisualizationRequest):
    """Single endpoint that populates ALL Bento Grid visualization tiles."""
    df = _get_dataset(body.dataset_id)
    for col in (body.timestamp_column, body.value_column):
        if col not in df.columns:
            raise HTTPException(status_code=422, detail=f"Column '{col}' not in dataset.")
    if not pd.api.types.is_numeric_dtype(df[body.value_column]):
        raise HTTPException(
            status_code=422,
            detail=f"Column '{body.value_column}' is not numeric. Select a numeric column for visualization.",
        )

    bundle = await _viz_svc.build_bundle(
        df=df,
        ts_col=body.timestamp_column,
        value_col=body.value_column,
        dataset_id=body.dataset_id,
        rolling_window=body.rolling_window,
        n_lags=body.n_lags,
    )
    return bundle


@router.post("/visualization/multivariate", response_model=MultivariateVisualizationBundle)
async def get_multivariate_bundle(body: MultivariateVizRequest):
    """Multi-column time-series overview: overlaid plot + correlation matrix."""
    import time

    df = _get_dataset(body.dataset_id)
    missing = [c for c in [body.timestamp_column] + body.value_columns if c not in df.columns]
    if missing:
        raise HTTPException(status_code=422, detail=f"Columns not found: {missing}")

    loop = asyncio.get_event_loop()

    def _build():
        sub = df[[body.timestamp_column] + body.value_columns].dropna().sort_values(body.timestamp_column)
        # Downsample to max 2000 pts for frontend performance
        if len(sub) > 2000:
            sub = sub.iloc[:: len(sub) // 2000 + 1]

        ts_ms = pd.to_datetime(sub[body.timestamp_column]).astype("int64") // 1_000_000
        multi_plot = [
            MultiSeriesPoint(
                timestamp=int(ts),
                values={c: float(sub[c].iloc[i]) for c in body.value_columns},
            )
            for i, ts in enumerate(ts_ms)
        ]

        corr = df[body.value_columns].corr().round(4)
        corr_matrix = CorrelationMatrix(
            columns=body.value_columns,
            matrix=corr.values.tolist(),
        )

        return MultivariateVisualizationBundle(
            dataset_id=body.dataset_id,
            columns=body.value_columns,
            n_rows=len(df),
            multi_plot=multi_plot,
            correlation=corr_matrix,
            generated_at_ms=int(time.time() * 1000),
        )

    return await loop.run_in_executor(None, _build)


@router.post("/stationarity", response_model=StationarityBundle)
async def run_stationarity(body: StationarityRequest):
    """Run ADF + KPSS tests on a raw value array."""
    if len(body.values) < 20:
        raise HTTPException(status_code=422, detail="Minimum 20 observations required.")

    loop = asyncio.get_event_loop()
    series = pd.Series(body.values, dtype=float)
    result = await loop.run_in_executor(None, _stat_svc.run, series)
    return result


@router.post("/stat-test", response_model=StatTestResult)
async def run_stat_test(body: StatTestRequest):
    """
    Configurable statistical test endpoint.
    Supports ADF, KPSS, Granger causality with user-defined parameters.
    """
    df = _get_dataset(body.dataset_id)
    if body.column not in df.columns:
        raise HTTPException(status_code=422, detail=f"Column '{body.column}' not in dataset.")
    if not pd.api.types.is_numeric_dtype(df[body.column]):
        raise HTTPException(
            status_code=422,
            detail=f"Column '{body.column}' is not numeric. Statistical tests require a numeric column.",
        )

    series = df[body.column].dropna().astype(float)
    if len(series) < 20:
        raise HTTPException(status_code=422, detail="Need ≥ 20 observations.")

    # Validate Granger-specific params before entering the thread pool,
    # because HTTPException raised inside run_in_executor becomes a plain
    # Exception and results in a 500 instead of a 422.
    if body.test == StatTestType.GRANGER:
        if not body.caused_by_col:
            raise HTTPException(status_code=422, detail="caused_by_col is required for the Granger test.")
        if body.caused_by_col not in df.columns:
            raise HTTPException(status_code=422, detail=f"Column '{body.caused_by_col}' not in dataset.")
        if body.caused_by_col == body.column:
            raise HTTPException(status_code=422, detail="Cause column must differ from effect column.")

    loop = asyncio.get_event_loop()

    def _run_test():
        from statsmodels.tsa.stattools import adfuller, kpss, grangercausalitytests

        alpha = body.alpha

        if body.test == StatTestType.ADF:
            reg = body.regression.value if body.regression.value != "nc" else "n"
            res = adfuller(series, regression=reg, maxlag=body.max_lags, autolag="AIC" if body.max_lags is None else None)
            stat, pval, used_lags, nobs, crits = res[0], res[1], res[2], res[3], res[4]
            is_sig = pval < alpha
            return StatTestResult(
                test=StatTestType.ADF,
                column=body.column,
                alpha=alpha,
                test_statistic=float(stat),
                p_value=float(pval),
                is_significant=is_sig,
                conclusion="Stationary (reject H0)" if is_sig else "Non-stationary (fail to reject H0)",
                critical_values={k: float(v) for k, v in crits.items()},
                extra={"used_lags": used_lags, "n_obs": int(nobs)},
            )

        elif body.test == StatTestType.KPSS:
            reg = "c" if body.regression == "nc" else body.regression.value
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                stat, pval, used_lags, crits = kpss(series, regression=reg, nlags=body.max_lags or "auto")
            is_sig = pval > alpha  # KPSS: H0 is stationary
            return StatTestResult(
                test=StatTestType.KPSS,
                column=body.column,
                alpha=alpha,
                test_statistic=float(stat),
                p_value=float(pval),
                is_significant=is_sig,
                conclusion="Stationary (fail to reject H0)" if is_sig else "Non-stationary (reject H0)",
                critical_values={k: float(v) for k, v in crits.items()},
                extra={"used_lags": used_lags},
            )

        elif body.test == StatTestType.GRANGER:
            # Validations already done above in the async context
            data = df[[body.column, body.caused_by_col]].dropna()
            results = grangercausalitytests(data, maxlag=body.granger_max_lag, verbose=False)
            best_lag = int(min(results, key=lambda l: results[l][0]["ssr_ftest"][1]))
            f_stat, p_f = results[best_lag][0]["ssr_ftest"][:2]
            is_sig = float(p_f) < alpha
            return StatTestResult(
                test=StatTestType.GRANGER,
                column=body.column,
                alpha=alpha,
                test_statistic=float(f_stat),
                p_value=float(p_f),
                is_significant=is_sig,
                conclusion=f"'{body.caused_by_col}' Granger-causes '{body.column}'" if is_sig else "No Granger causality found",
                extra={
                    "best_lag": best_lag,
                    "caused_by_col": body.caused_by_col,
                    "all_lags": {str(l): float(results[l][0]["ssr_ftest"][1]) for l in results},
                },
            )

        raise HTTPException(status_code=422, detail=f"Unsupported test: {body.test}")

    return await loop.run_in_executor(None, _run_test)


@router.post("/transform", response_model=TransformResult)
async def apply_transform(body: TransformRequest):
    """Apply a signal-processing transform (Log, Sqrt, Box-Cox, Difference)."""
    if len(body.values) != len(body.timestamps):
        raise HTTPException(status_code=422, detail="timestamps and values must be the same length.")

    series = pd.Series(body.values, dtype=float, name="value")
    try:
        result = await _signal_svc.apply(series, body.transform, body.timestamps)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return result


@router.post("/forecast")
async def run_forecast(body: ForecastRequest):
    """
    Unified forecast endpoint.
    - model=xgboost → multivariate XGBoost (returns XGBoostForecastBundle)
    - model=timegpt|naive → univariate (returns ForecastBundle)
    """
    df = _get_dataset(body.dataset_id)
    missing = [c for c in [body.ts_col] + body.value_cols if c not in df.columns]
    if missing:
        raise HTTPException(status_code=422, detail=f"Columns not found: {missing}")

    target_cols = body.target_cols or body.value_cols

    if body.model == ForecastModel.XGBOOST:
        result = await multivariate_forecaster.forecast(
            df=df,
            ts_col=body.ts_col,
            value_cols=body.value_cols,
            target_cols=target_cols,
            horizon=body.horizon,
            n_lags=body.n_lags,
        )
        return XGBoostForecastBundle(**result)

    # Univariate fallback (TimeGPT / naïve)
    if len(body.value_cols) > 1:
        raise HTTPException(status_code=422, detail="TimeGPT/Naïve only supports a single value column.")

    col = body.value_cols[0]
    sub = df[[body.ts_col, col]].dropna().sort_values(body.ts_col)
    ts_ms = (pd.to_datetime(sub[body.ts_col]).astype("int64") // 1_000_000).tolist()
    values = sub[col].astype(float).tolist()

    if len(values) < 10:
        raise HTTPException(status_code=422, detail="Need ≥ 10 observations.")

    series = pd.Series(values, dtype=float)
    return await _forecast_svc.forecast(
        series=series,
        timestamps=ts_ms,
        horizon=body.horizon,
        frequency=body.frequency or "H",
        model=body.model,
    )


@router.post("/forecast/legacy", response_model=ForecastBundle)
async def run_legacy_forecast(body: LegacyForecastRequest):
    """Legacy array-based forecast endpoint (kept for backwards compatibility)."""
    if len(body.values) < 10:
        raise HTTPException(status_code=422, detail="Minimum 10 observations required.")
    series = pd.Series(body.values, dtype=float)
    return await _forecast_svc.forecast(
        series=series,
        timestamps=body.timestamps,
        horizon=body.horizon,
        frequency=body.frequency,
        model=body.model,
    )

