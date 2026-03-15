"""
StationarityService – ADF and KPSS diagnostic loop.

Implements the "two-test consensus" pattern:
  • ADF  null = unit root  (p < α  → stationary)
  • KPSS null = stationary (p > α  → stationary)

Both agreeing → definitive conclusion.
Disagreement  → INCONCLUSIVE + recommend differencing/transform.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import structlog
from statsmodels.tsa.stattools import adfuller, kpss

from app.models.schemas import (
    ADFResult,
    KPSSResult,
    StationarityBundle,
    StationarityConclusion,
    TransformType,
)

log = structlog.get_logger(__name__)

ALPHA = 0.05
ACCENT_STATIONARY = "#00FF41"        # CanvasOS green
ACCENT_NON_STATIONARY = "#FF4141"    # CanvasOS red
ACCENT_INCONCLUSIVE = "#FFB300"      # CanvasOS amber


class StationarityService:
    """
    Stateless service for running the ADF/KPSS diagnostic loop.
    Designed to be called from a worker thread to keep the FastAPI
    event loop unblocked during CPU-bound computation.
    """

    def run(self, series: pd.Series, alpha: float = ALPHA) -> StationarityBundle:
        """
        Execute ADF + KPSS tests on *series* and return a StationarityBundle.

        Parameters
        ----------
        series : pd.Series  – cleaned, numeric, no NaN values
        alpha  : float      – significance level (default 0.05)
        """
        clean = self._prepare(series)
        adf_res = self._run_adf(clean, alpha)
        kpss_res = self._run_kpss(clean, alpha)
        conclusion, transform = self._consensus(adf_res, kpss_res)
        label, color = self._ui_label(conclusion)

        bundle = StationarityBundle(
            adf=adf_res,
            kpss=kpss_res,
            conclusion=conclusion,
            recommended_transform=transform,
            system_health_label=label,
            accent_color=color,
        )
        log.info(
            "stationarity_computed",
            conclusion=conclusion,
            adf_pvalue=adf_res.p_value,
            kpss_pvalue=kpss_res.p_value,
        )
        return bundle

    # ── Private ─────────────────────────────────────────────────────────────

    MAX_STAT_SAMPLES: int = 10_000  # ADF/KPSS don't gain accuracy beyond this

    @classmethod
    def _prepare(cls, series: pd.Series) -> pd.Series:
        s = pd.to_numeric(series, errors="coerce").dropna()
        if len(s) < 20:
            raise ValueError(
                f"Series too short for stationarity tests: {len(s)} obs (min 20)."
            )
        # Evenly subsample for large series – keeps tests fast and unbiased
        if len(s) > cls.MAX_STAT_SAMPLES:
            step = len(s) / cls.MAX_STAT_SAMPLES
            idx = [int(i * step) for i in range(cls.MAX_STAT_SAMPLES)]
            s = s.iloc[idx].reset_index(drop=True)
        return s

    @staticmethod
    def _run_adf(series: pd.Series, alpha: float) -> ADFResult:
        result = adfuller(series, autolag="AIC", maxlag=20)
        stat, p, n_lags, n_obs, crit = result[0], result[1], result[2], result[3], result[4]
        return ADFResult(
            test_statistic=float(stat),
            p_value=float(p),
            n_lags=int(n_lags),
            n_obs=int(n_obs),
            critical_values={k: float(v) for k, v in crit.items()},
            is_stationary=bool(p < alpha),
        )

    @staticmethod
    def _run_kpss(series: pd.Series, alpha: float) -> KPSSResult:
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            result = kpss(series, regression="c", nlags="auto")
        stat, p, n_lags, crit = result[0], result[1], result[2], result[3]
        return KPSSResult(
            test_statistic=float(stat),
            p_value=float(p),
            n_lags=int(n_lags),
            critical_values={k: float(v) for k, v in crit.items()},
            is_stationary=bool(p > alpha),   # KPSS: large p = stationary
        )

    @staticmethod
    def _consensus(
        adf: ADFResult, kpss: KPSSResult
    ) -> tuple[StationarityConclusion, TransformType]:
        adf_stat = adf.is_stationary
        kpss_stat = kpss.is_stationary

        if adf_stat and kpss_stat:
            return StationarityConclusion.STATIONARY, TransformType.NONE
        if not adf_stat and not kpss_stat:
            return StationarityConclusion.NON_STATIONARY, TransformType.DIFFERENCE
        # Disagreement → inconclusive
        return StationarityConclusion.INCONCLUSIVE, TransformType.LOG

    @staticmethod
    def _ui_label(conclusion: StationarityConclusion) -> tuple[str, str]:
        return {
            StationarityConclusion.STATIONARY: (
                "System Health: STATIONARY", ACCENT_STATIONARY
            ),
            StationarityConclusion.NON_STATIONARY: (
                "System Health: NON-STATIONARY", ACCENT_NON_STATIONARY
            ),
            StationarityConclusion.INCONCLUSIVE: (
                "System Health: INCONCLUSIVE", ACCENT_INCONCLUSIVE
            ),
        }[conclusion]
