/**
 * CanvasOS API client – typed wrappers for the FastAPI backend.
 */

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:4001";

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const correlationId = crypto.randomUUID();
  const res = await fetch(`${BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      "x-correlation-id": correlationId,
      ...init?.headers,
    },
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body?.detail ?? `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}

// ─── Types (mirrors backend schemas) ────────────────────────────────────────

export interface IngestResponse {
  dataset_id: string;
  filename: string;
  n_rows: number;
  n_columns: number;
  columns: string[];
  numeric_columns: string[];
  timestamp_column: string | null;
  missing_filled: number;
  duplicates_dropped: number;
  storage_path: string;
  ingested_at_ms: number;
}

export interface TimePoint { timestamp: number; value: number; }
export interface RollingStats { window: number; mean: TimePoint[]; std: TimePoint[]; }
export interface TimePlotData { series: TimePoint[]; rolling: RollingStats; }
export interface SeasonalDecomposeData {
  trend: TimePoint[]; seasonal: TimePoint[]; residual: TimePoint[];
  period: number; model: string;
}
export interface ACFPACFData {
  lags: number[]; acf_values: number[]; pacf_values: number[];
  confidence_upper: number[]; confidence_lower: number[];
}
export interface ADFResult {
  test_statistic: number; p_value: number; n_lags: number; n_obs: number;
  critical_values: Record<string, number>; is_stationary: boolean;
}
export interface KPSSResult {
  test_statistic: number; p_value: number; n_lags: number;
  critical_values: Record<string, number>; is_stationary: boolean;
}
export interface StationarityBundle {
  adf: ADFResult; kpss: KPSSResult;
  conclusion: "stationary" | "non_stationary" | "inconclusive";
  recommended_transform: string;
  system_health_label: string;
  accent_color: string;
}
export interface VisualizationBundle {
  dataset_id: string; column: string; n_rows: number;
  time_plot: TimePlotData; seasonal_decompose: SeasonalDecomposeData;
  acf_pacf: ACFPACFData; stationarity: StationarityBundle;
  generated_at_ms: number;
}
export interface TransformResult {
  transform_type: string; lambda_value: number | null;
  log_likelihood: number | null; series: TimePoint[];
  original_stats: Record<string, number>; transformed_stats: Record<string, number>;
}

// ─── Multivariate types ───────────────────────────────────────────────────────

export interface MultiSeriesPoint {
  timestamp: number;
  values: Record<string, number>;
}
export interface CorrelationMatrix {
  columns: string[];
  matrix: number[][];
}
export interface MultivariateVisualizationBundle {
  dataset_id: string;
  columns: string[];
  n_rows: number;
  multi_plot: MultiSeriesPoint[];
  correlation: CorrelationMatrix;
  generated_at_ms: number;
}

// ─── XGBoost forecast types ───────────────────────────────────────────────────

export interface XGBoostForecastPoint {
  timestamp: string;
  forecast: number;
  lower: number;
  upper: number;
}
export interface XGBoostTargetResult {
  target_col: string;
  forecast: XGBoostForecastPoint[];
  feature_importances: Record<string, number>;
  residual_std: number;
  n_train: number;
  error?: string;
}
export interface XGBoostForecastBundle {
  model: "xgboost";
  horizon: number;
  n_lags: number;
  targets: XGBoostTargetResult[];
}

// ─── Legacy forecast types ────────────────────────────────────────────────────

export interface ForecastPoint {
  timestamp: number; value: number;
  lo_80?: number; hi_80?: number; lo_95?: number; hi_95?: number;
}
export interface ForecastBundle {
  model_used: string; horizon: number; frequency: string;
  series: ForecastPoint[];
}

// ─── Statistical test types ───────────────────────────────────────────────────

export type StatTestType = "adf" | "kpss" | "granger" | "pp";
export type RegressionMode = "ct" | "c" | "nc";

export interface StatTestRequest {
  dataset_id: string;
  column: string;
  test: StatTestType;
  alpha?: number;
  regression?: RegressionMode;
  max_lags?: number;
  caused_by_col?: string;
  granger_max_lag?: number;
}
export interface StatTestResult {
  test: StatTestType;
  column: string;
  alpha: number;
  test_statistic: number;
  p_value: number;
  is_significant: boolean;
  conclusion: string;
  critical_values?: Record<string, number>;
  extra?: Record<string, unknown>;
}

// ─── API methods ─────────────────────────────────────────────────────────────

export async function uploadDataset(file: File, tsCol?: string, valCol?: string): Promise<IngestResponse> {
  const fd = new FormData();
  fd.append("file", file);
  if (tsCol) fd.append("timestamp_col", tsCol);
  if (valCol) fd.append("value_col", valCol);

  const correlationId = crypto.randomUUID();
  const res = await fetch(`${BASE}/api/v1/ingest/upload`, {
    method: "POST",
    body: fd,
    headers: { "x-correlation-id": correlationId },
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body?.detail ?? `HTTP ${res.status}`);
  }
  return res.json();
}

export function fetchVisualizationBundle(
  datasetId: string, tsColumn: string, valueColumn: string
): Promise<VisualizationBundle> {
  return apiFetch<VisualizationBundle>("/api/v1/analytics/visualization", {
    method: "POST",
    body: JSON.stringify({ dataset_id: datasetId, timestamp_column: tsColumn, value_column: valueColumn }),
  });
}

export function fetchMultivariateBundle(
  datasetId: string, tsColumn: string, valueColumns: string[]
): Promise<MultivariateVisualizationBundle> {
  return apiFetch<MultivariateVisualizationBundle>("/api/v1/analytics/visualization/multivariate", {
    method: "POST",
    body: JSON.stringify({ dataset_id: datasetId, timestamp_column: tsColumn, value_columns: valueColumns }),
  });
}

export function fetchStationarity(values: number[]): Promise<StationarityBundle> {
  return apiFetch<StationarityBundle>("/api/v1/analytics/stationarity", {
    method: "POST",
    body: JSON.stringify({ values }),
  });
}

export function applyTransform(
  timestamps: number[], values: number[], transform: string
): Promise<TransformResult> {
  return apiFetch<TransformResult>("/api/v1/analytics/transform", {
    method: "POST",
    body: JSON.stringify({ timestamps, values, transform }),
  });
}

export function runXGBoostForecast(
  datasetId: string,
  tsCol: string,
  valueCols: string[],
  targetCols: string[],
  horizon: number,
  nLags: number,
): Promise<XGBoostForecastBundle> {
  return apiFetch<XGBoostForecastBundle>("/api/v1/analytics/forecast", {
    method: "POST",
    body: JSON.stringify({
      dataset_id: datasetId,
      ts_col: tsCol,
      value_cols: valueCols,
      target_cols: targetCols,
      model: "xgboost",
      horizon,
      n_lags: nLags,
    }),
  });
}

export function runStatTest(req: StatTestRequest): Promise<StatTestResult> {
  return apiFetch<StatTestResult>("/api/v1/analytics/stat-test", {
    method: "POST",
    body: JSON.stringify(req),
  });
}
