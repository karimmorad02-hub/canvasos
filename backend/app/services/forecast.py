"""
ForecastService – Foundation model integration.

Integrates:
  • TimeGPT  via NixtlaClient (zero-shot)
  • Chronos / Moirai stubs  (probabilistic, swappable)
"""
from __future__ import annotations

import asyncio
from typing import Optional
import pandas as pd
import structlog

from app.core.config import settings
from app.models.schemas import ForecastBundle, ForecastModel, ForecastPoint

log = structlog.get_logger(__name__)


class ForecastService:

    async def forecast(
        self,
        series: pd.Series,
        timestamps: list[int],
        horizon: int,
        frequency: str,
        model: ForecastModel = ForecastModel.TIMEGPT,
        confidence_levels: list[int] = [80, 95],
    ) -> ForecastBundle:
        loop = asyncio.get_event_loop()
        if model == ForecastModel.TIMEGPT:
            result = await loop.run_in_executor(
                None, self._timegpt, series, timestamps, horizon, frequency, confidence_levels
            )
        else:
            # Chronos / Moirai placeholder
            result = await loop.run_in_executor(
                None, self._naive_drift, series, timestamps, horizon, frequency
            )
        return result

    # ── TimeGPT ─────────────────────────────────────────────────────────────

    def _timegpt(
        self,
        series: pd.Series,
        timestamps: list[int],
        horizon: int,
        frequency: str,
        confidence_levels: list[int],
    ) -> ForecastBundle:
        try:
            from nixtla import NixtlaClient
        except ImportError:
            raise RuntimeError("nixtla package not installed.")

        if not settings.nixtla_api_key:
            raise RuntimeError("NIXTLA_API_KEY is not configured.")

        client = NixtlaClient(api_key=settings.nixtla_api_key)

        df_in = pd.DataFrame(
            {
                "unique_id": "series_1",
                "ds": pd.to_datetime(timestamps, unit="ms", utc=True),
                "y": series.values,
            }
        )

        forecast_df = client.forecast(
            df=df_in,
            h=horizon,
            freq=frequency,
            level=confidence_levels,
            time_col="ds",
            target_col="y",
        )

        points: list[ForecastPoint] = []
        for _, row in forecast_df.iterrows():
            ts_ms = int(pd.Timestamp(row["ds"]).timestamp() * 1000)
            points.append(
                ForecastPoint(
                    timestamp=ts_ms,
                    value=float(row["TimeGPT"]),
                    lo_80=float(row.get("TimeGPT-lo-80", float("nan"))),
                    hi_80=float(row.get("TimeGPT-hi-80", float("nan"))),
                    lo_95=float(row.get("TimeGPT-lo-95", float("nan"))),
                    hi_95=float(row.get("TimeGPT-hi-95", float("nan"))),
                )
            )

        log.info("timegpt_forecast_completed", horizon=horizon, n_points=len(points))
        return ForecastBundle(
            model_used=ForecastModel.TIMEGPT,
            horizon=horizon,
            frequency=frequency,
            series=points,
        )

    # ── Naive-drift fallback / Chronos stub ─────────────────────────────────

    @staticmethod
    def _naive_drift(
        series: pd.Series,
        timestamps: list[int],
        horizon: int,
        frequency: str,
    ) -> ForecastBundle:
        """Seasonal naïve fallback when foundation models are unavailable."""
        period = 12
        tail = series.values[-period:] if len(series) >= period else series.values
        last_ts = timestamps[-1]
        step_ms = (timestamps[-1] - timestamps[-2]) if len(timestamps) > 1 else 86_400_000

        points: list[ForecastPoint] = []
        for i in range(horizon):
            val = float(tail[i % len(tail)])
            ts_ms = last_ts + (i + 1) * step_ms
            points.append(ForecastPoint(timestamp=ts_ms, value=val))

        return ForecastBundle(
            model_used=ForecastModel.CHRONOS,
            horizon=horizon,
            frequency=frequency,
            series=points,
        )
