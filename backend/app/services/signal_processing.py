"""
SignalProcessingService – Transform "plugins" for variance stabilisation.

Supported transforms:
  • Log       – natural log (series must be strictly positive)
  • Sqrt      – square root
  • Box-Cox   – profile log-likelihood grid search for optimal lambda
  • Difference – first-order differencing
"""
from __future__ import annotations

import asyncio
import numpy as np
import pandas as pd
import structlog
from scipy import stats

from app.models.schemas import TimePoint, TransformResult, TransformType

log = structlog.get_logger(__name__)


class SignalProcessingService:
    """
    Stateless transform plugins.  Each method returns a TransformResult
    containing the transformed series and summary statistics.
    CPU-bound lambada grid search is offloaded to a thread-pool executor.
    """

    async def apply(
        self,
        series: pd.Series,
        transform: TransformType,
        timestamps: list[int],
    ) -> TransformResult:
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(
            None, self._apply_sync, series, transform, timestamps
        )
        return result

    # ── Sync ────────────────────────────────────────────────────────────────

    def _apply_sync(
        self,
        series: pd.Series,
        transform: TransformType,
        timestamps: list[int],
    ) -> TransformResult:
        original_stats = self._describe(series)
        lambda_val = None
        log_likelihood = None
        transformed: np.ndarray

        if transform == TransformType.LOG:
            if (series <= 0).any():
                raise ValueError("Log transform requires strictly positive values.")
            transformed = np.log(series.values)

        elif transform == TransformType.SQRT:
            if (series < 0).any():
                raise ValueError("Sqrt transform requires non-negative values.")
            transformed = np.sqrt(series.values)

        elif transform == TransformType.BOX_COX:
            shifted = self._shift_positive(series)
            transformed, lambda_val, log_likelihood = self._box_cox_with_grid(shifted)

        elif transform == TransformType.DIFFERENCE:
            transformed = np.diff(series.values, prepend=series.iloc[0])

        else:  # NONE
            transformed = series.values.copy()

        transformed_series = pd.Series(transformed, name=series.name)
        transformed_stats = self._describe(transformed_series)

        points = [
            TimePoint(timestamp=int(ts), value=float(v))
            for ts, v in zip(timestamps, transformed)
        ]

        log.info(
            "transform_applied",
            transform=transform,
            lambda_value=lambda_val,
        )

        return TransformResult(
            transform_type=transform,
            lambda_value=lambda_val,
            log_likelihood=log_likelihood,
            series=points,
            original_stats=original_stats,
            transformed_stats=transformed_stats,
        )

    # ── Box-Cox with profile log-likelihood grid search ──────────────────────

    @staticmethod
    def _box_cox_with_grid(
        series: pd.Series,
        lambda_range: tuple[float, float] = (-2.0, 2.0),
        grid_points: int = 201,
    ) -> tuple[np.ndarray, float, float]:
        """
        Grid search over lambda in [lambda_range] to maximise profile
        log-likelihood.  Fallback to scipy's automatic estimate.
        """
        lambdas = np.linspace(lambda_range[0], lambda_range[1], grid_points)
        values = series.values.astype(float)

        best_lambda = None
        best_ll = -np.inf

        for lam in lambdas:
            try:
                transformed = stats.boxcox(values, lmbda=lam)
                ll = stats.norm.logpdf(
                    transformed,
                    loc=transformed.mean(),
                    scale=transformed.std(ddof=1) + 1e-9,
                ).sum()
                if ll > best_ll:
                    best_ll = ll
                    best_lambda = float(lam)
            except Exception:
                continue

        # Fall back to scipy's built-in if grid search failed
        if best_lambda is None:
            transformed, best_lambda = stats.boxcox(values)
            best_ll = float(
                stats.norm.logpdf(
                    transformed, transformed.mean(), transformed.std(ddof=1)
                ).sum()
            )

        final_transformed = stats.boxcox(values, lmbda=best_lambda)
        log.info("boxcox_grid_search", best_lambda=best_lambda, best_ll=best_ll)
        return final_transformed, best_lambda, best_ll

    # ── Helpers ──────────────────────────────────────────────────────────────

    @staticmethod
    def _shift_positive(series: pd.Series) -> pd.Series:
        min_val = series.min()
        if min_val <= 0:
            return series - min_val + 1.0
        return series

    @staticmethod
    def _describe(series: pd.Series) -> dict[str, float]:
        return {
            "mean": float(series.mean()),
            "std": float(series.std()),
            "min": float(series.min()),
            "max": float(series.max()),
            "skewness": float(series.skew()),
            "kurtosis": float(series.kurtosis()),
        }
