"""
Pydantic v2 response/request schemas for the CanvasOS API.
"""
from __future__ import annotations

from enum import Enum
from typing import Any, Optional
from pydantic import BaseModel, Field


# ─── Enums ──────────────────────────────────────────────────────────────────

class StationarityConclusion(str, Enum):
    STATIONARY = "stationary"
    NON_STATIONARY = "non_stationary"
    INCONCLUSIVE = "inconclusive"


class TransformType(str, Enum):
    LOG = "log"
    SQRT = "sqrt"
    BOX_COX = "box_cox"
    DIFFERENCE = "difference"
    NONE = "none"


class ForecastModel(str, Enum):
    TIMEGPT = "timegpt"
    CHRONOS = "chronos"
    MOIRAI = "moirai"
    XGBOOST = "xgboost"
    NAIVE = "naive"


class StatTestType(str, Enum):
    ADF = "adf"
    KPSS = "kpss"
    GRANGER = "granger"
    PP = "pp"        # Phillips-Perron (via arch if available, else fallback)


class RegressionMode(str, Enum):
    CT = "ct"    # constant + trend
    C = "c"      # constant only
    NC = "nc"    # no constant (ADF only)


# ─── Stationarity ────────────────────────────────────────────────────────────

class ADFResult(BaseModel):
    test_statistic: float
    p_value: float
    n_lags: int
    n_obs: int
    critical_values: dict[str, float]
    is_stationary: bool


class KPSSResult(BaseModel):
    test_statistic: float
    p_value: float
    n_lags: int
    critical_values: dict[str, float]
    is_stationary: bool


class StationarityBundle(BaseModel):
    adf: ADFResult
    kpss: KPSSResult
    conclusion: StationarityConclusion
    recommended_transform: TransformType
    system_health_label: str = Field(
        description="Human-readable label for the Bento tile"
    )
    accent_color: str = Field(default="#00FF41")


# ─── Visualization ───────────────────────────────────────────────────────────

class TimePoint(BaseModel):
    timestamp: int = Field(description="Unix epoch in milliseconds")
    value: float


class RollingStats(BaseModel):
    window: int
    mean: list[TimePoint]
    std: list[TimePoint]


class TimePlotData(BaseModel):
    series: list[TimePoint]
    rolling: RollingStats


class SeasonalDecomposeData(BaseModel):
    trend: list[TimePoint]
    seasonal: list[TimePoint]
    residual: list[TimePoint]
    period: int
    model: str  # "additive" | "multiplicative"


class ACFPACFData(BaseModel):
    lags: list[int]
    acf_values: list[float]
    pacf_values: list[float]
    confidence_upper: list[float]
    confidence_lower: list[float]


class VisualizationBundle(BaseModel):
    """Single POST response that populates all Bento Grid visualization tiles."""
    dataset_id: str
    column: str
    n_rows: int
    time_plot: TimePlotData
    seasonal_decompose: SeasonalDecomposeData
    acf_pacf: ACFPACFData
    stationarity: StationarityBundle
    generated_at_ms: int


# ─── Signal Processing / Transforms ─────────────────────────────────────────

class TransformResult(BaseModel):
    transform_type: TransformType
    lambda_value: Optional[float] = Field(
        None, description="Box-Cox lambda (None for other transforms)"
    )
    log_likelihood: Optional[float] = None
    series: list[TimePoint]
    original_stats: dict[str, float]
    transformed_stats: dict[str, float]


# ─── Ingestion ───────────────────────────────────────────────────────────────

class IngestResponse(BaseModel):
    dataset_id: str
    filename: str
    n_rows: int
    n_columns: int
    columns: list[str]
    numeric_columns: list[str] = []
    timestamp_column: Optional[str]
    missing_filled: int
    duplicates_dropped: int
    storage_path: str
    ingested_at_ms: int


# ─── Forecast ────────────────────────────────────────────────────────────────

class ForecastPoint(BaseModel):
    timestamp: int
    value: float
    lo_80: Optional[float] = None
    hi_80: Optional[float] = None
    lo_95: Optional[float] = None
    hi_95: Optional[float] = None


class ForecastBundle(BaseModel):
    model_used: ForecastModel
    horizon: int
    frequency: str
    series: list[ForecastPoint]


# ─── Error ───────────────────────────────────────────────────────────────────

class APIError(BaseModel):
    error: str
    message: str
    correlation_id: Optional[str] = None


# ─── Configurable Statistical Tests ─────────────────────────────────────────

class StatTestRequest(BaseModel):
    dataset_id: str
    column: str
    test: StatTestType = StatTestType.ADF
    alpha: float = Field(default=0.05, ge=0.001, le=0.2)
    regression: RegressionMode = RegressionMode.CT
    max_lags: Optional[int] = Field(default=None, ge=1, le=100)
    # Granger-specific
    caused_by_col: Optional[str] = None
    granger_max_lag: int = Field(default=5, ge=1, le=20)


class StatTestResult(BaseModel):
    test: StatTestType
    column: str
    alpha: float
    test_statistic: float
    p_value: float
    is_significant: bool
    conclusion: str
    critical_values: Optional[dict[str, float]] = None
    extra: Optional[dict[str, Any]] = None  # granger F-stats table, etc.


# ─── Multivariate Visualization ──────────────────────────────────────────────

class MultiSeriesPoint(BaseModel):
    timestamp: int = Field(description="Unix epoch ms")
    values: dict[str, float]  # column_name -> value


class CorrelationMatrix(BaseModel):
    columns: list[str]
    matrix: list[list[float]]  # row-major


class MultivariateVisualizationBundle(BaseModel):
    dataset_id: str
    columns: list[str]
    n_rows: int
    multi_plot: list[MultiSeriesPoint]
    correlation: CorrelationMatrix
    rolling_correlations: Optional[dict[str, list[TimePoint]]] = None
    generated_at_ms: int


# ─── XGBoost / Multivariate Forecast ─────────────────────────────────────────

class XGBoostForecastPoint(BaseModel):
    timestamp: str
    forecast: float
    lower: float
    upper: float


class XGBoostTargetResult(BaseModel):
    target_col: str
    forecast: list[XGBoostForecastPoint]
    feature_importances: dict[str, float]
    residual_std: float
    n_train: int
    error: Optional[str] = None


class XGBoostForecastBundle(BaseModel):
    model: str = "xgboost"
    horizon: int
    n_lags: int
    targets: list[XGBoostTargetResult]


# ─── Unified Forecast Request ─────────────────────────────────────────────────

class ForecastRequest(BaseModel):
    dataset_id: str
    ts_col: str
    value_cols: list[str] = Field(min_length=1)
    target_cols: Optional[list[str]] = None  # defaults to value_cols
    model: ForecastModel = ForecastModel.XGBOOST
    horizon: int = Field(default=48, ge=1, le=500)
    n_lags: int = Field(default=24, ge=1, le=200)
    frequency: Optional[str] = None

