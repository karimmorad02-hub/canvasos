"""
VisualizationService – Builds the full VisualizationBundle for the Bento Grid.

Produces (in one request):
  • Time Plot  + rolling mean/std
  • Seasonal decomposition (additive or multiplicative)
  • ACF/PACF correlograms with 95% confidence bounds
"""
from __future__ import annotations

import asyncio
import time
from typing import Optional

import numpy as np
import pandas as pd
import structlog
from statsmodels.tsa.seasonal import seasonal_decompose
from statsmodels.tsa.stattools import acf, pacf

from app.models.schemas import (
    ACFPACFData,
    SeasonalDecomposeData,
    TimePlotData,
    TimePoint,
    RollingStats,
    VisualizationBundle,
)
from app.services.stationarity import StationarityService

log = structlog.get_logger(__name__)

_stationarity_svc = StationarityService()


class VisualizationService:
    """
    Builds a complete VisualizationBundle.
    CPU-intensive parts are executed in a thread-pool executor so the
    FastAPI event loop stays free.
    """

    DEFAULT_ROLLING_WINDOW = 12
    DEFAULT_N_LAGS = 40
    CONFIDENCE_LEVEL = 0.95

    async def build_bundle(
        self,
        df: pd.DataFrame,
        ts_col: str,
        value_col: str,
        dataset_id: str,
        rolling_window: int = DEFAULT_ROLLING_WINDOW,
        n_lags: int = DEFAULT_N_LAGS,
    ) -> VisualizationBundle:
        loop = asyncio.get_event_loop()
        bundle = await loop.run_in_executor(
            None,
            self._build_sync,
            df, ts_col, value_col, dataset_id, rolling_window, n_lags,
        )
        return bundle

    # ── Sync (runs in thread pool) ───────────────────────────────────────────

    def _build_sync(
        self,
        df: pd.DataFrame,
        ts_col: str,
        value_col: str,
        dataset_id: str,
        rolling_window: int,
        n_lags: int,
    ) -> VisualizationBundle:
        series = df.set_index(ts_col)[value_col].dropna().sort_index()

        time_plot = self._build_time_plot(series, rolling_window)
        seasonal = self._build_seasonal(series)
        acf_pacf = self._build_acf_pacf(series, n_lags)
        stationarity = _stationarity_svc.run(series.reset_index(drop=True))

        return VisualizationBundle(
            dataset_id=dataset_id,
            column=value_col,
            n_rows=len(series),
            time_plot=time_plot,
            seasonal_decompose=seasonal,
            acf_pacf=acf_pacf,
            stationarity=stationarity,
            generated_at_ms=int(time.time() * 1000),
        )

    # ── Builders ────────────────────────────────────────────────────────────

    MAX_PLOT_POINTS: int = 2_000  # cap sent to the browser

    @classmethod
    def _thin(cls, s: pd.Series) -> pd.Series:
        """Evenly subsample a Series to at most MAX_PLOT_POINTS points."""
        if len(s) <= cls.MAX_PLOT_POINTS:
            return s
        step = len(s) / cls.MAX_PLOT_POINTS
        idx = [int(i * step) for i in range(cls.MAX_PLOT_POINTS)]
        return s.iloc[idx]

    @classmethod
    def _build_time_plot(cls, series: pd.Series, window: int) -> TimePlotData:
        rolling_mean = series.rolling(window=window, min_periods=1).mean()
        rolling_std = series.rolling(window=window, min_periods=1).std().fillna(0)

        def to_points(s: pd.Series) -> list[TimePoint]:
            return [
                TimePoint(timestamp=int(idx), value=float(v))
                for idx, v in cls._thin(s).items()
            ]

        return TimePlotData(
            series=to_points(series),
            rolling=RollingStats(
                window=window,
                mean=to_points(rolling_mean),
                std=to_points(rolling_std),
            ),
        )

    @classmethod
    def _build_seasonal(cls, series: pd.Series) -> SeasonalDecomposeData:
        # Auto-detect period (monthly assumption = 12; fallback 2)
        period = 12 if len(series) >= 24 else 2

        # For large series, subsample before decomposition to keep it fast
        series_for_decomp = cls._thin(series) if len(series) > cls.MAX_PLOT_POINTS else series

        # Try multiplicative; fall back to additive for series with zeros/negatives
        model = "multiplicative"
        if (series_for_decomp <= 0).any():
            model = "additive"

        try:
            result = seasonal_decompose(series_for_decomp, model=model, period=period, extrapolate_trend="freq")
        except Exception:
            result = seasonal_decompose(series_for_decomp, model="additive", period=2, extrapolate_trend="freq")
            model = "additive"
            period = 2

        def component_to_points(comp: pd.Series) -> list[TimePoint]:
            return [
                TimePoint(timestamp=int(idx), value=float(v))
                for idx, v in comp.dropna().items()
            ]

        return SeasonalDecomposeData(
            trend=component_to_points(result.trend),
            seasonal=component_to_points(result.seasonal),
            residual=component_to_points(result.resid),
            period=period,
            model=model,
        )

    @staticmethod
    def _build_acf_pacf(series: pd.Series, n_lags: int) -> ACFPACFData:
        actual_lags = min(n_lags, len(series) // 2 - 1)

        acf_vals, acf_confint = acf(
            series, nlags=actual_lags, alpha=0.05, fft=True
        )
        pacf_vals, pacf_confint = pacf(
            series, nlags=actual_lags, alpha=0.05, method="ywm"
        )

        lags = list(range(actual_lags + 1))
        conf_upper = [float(ci[1] - acf_vals[i]) for i, ci in enumerate(acf_confint)]
        conf_lower = [float(ci[0] - acf_vals[i]) for i, ci in enumerate(acf_confint)]

        return ACFPACFData(
            lags=lags,
            acf_values=[float(v) for v in acf_vals],
            pacf_values=[float(v) for v in pacf_vals],
            confidence_upper=conf_upper,
            confidence_lower=conf_lower,
        )
