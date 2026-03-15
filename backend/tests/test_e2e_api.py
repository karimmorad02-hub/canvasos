"""
End-to-end API test suite for CanvasOS.

Exercises every public HTTP endpoint through the full FastAPI stack
(middleware → router → service → response serialisation) using httpx
against the real app instance (no mocks).

Test matrix
───────────
 Module           | # Tests | Endpoints covered
 ─────────────────|─────────|──────────────────────────────────────
 Health           |   2     | GET  /health
 Ingest           |  10     | POST /api/v1/ingest/upload
                  |         | GET  /api/v1/ingest/datasets
                  |         | DELETE /api/v1/ingest/datasets/{id}
 Visualization    |   6     | POST /api/v1/analytics/visualization
                  |         | POST /api/v1/analytics/visualization/multivariate
 Stationarity     |   4     | POST /api/v1/analytics/stationarity
 Statistical Test |   7     | POST /api/v1/analytics/stat-test
 Transform        |   8     | POST /api/v1/analytics/transform
 Forecast         |   6     | POST /api/v1/analytics/forecast
                  |         | POST /api/v1/analytics/forecast/legacy
 CORS & Headers   |   3     | Cross-cutting middleware checks
 ─────────────────|─────────|──────────────────────────────────────
 TOTAL            |  46     |
"""
from __future__ import annotations

import io
import time

import numpy as np
import pandas as pd
import pytest
from httpx import AsyncClient

# ─── Helpers ──────────────────────────────────────────────────────────────────

def _csv_bytes(df: pd.DataFrame) -> bytes:
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    return buf.getvalue().encode()


# ═════════════════════════════════════════════════════════════════════════════
# 1. HEALTH
# ═════════════════════════════════════════════════════════════════════════════

class TestHealth:

    async def test_health_returns_ok(self, client: AsyncClient):
        resp = await client.get("/health")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ok"
        assert body["service"] == "canvasos-api"
        assert body["version"] == "1.0.0"

    async def test_health_has_correlation_id(self, client: AsyncClient):
        resp = await client.get("/health", headers={"x-correlation-id": "test-cid-123"})
        assert resp.headers["x-correlation-id"] == "test-cid-123"
        assert "x-response-time-ms" in resp.headers


# ═════════════════════════════════════════════════════════════════════════════
# 2. INGEST
# ═════════════════════════════════════════════════════════════════════════════

class TestIngest:

    async def test_upload_csv_returns_201(self, client: AsyncClient, seed_csv: bytes):
        resp = await client.post(
            "/api/v1/ingest/upload",
            files={"file": ("test.csv", seed_csv, "text/csv")},
            data={"timestamp_col": "timestamp", "value_col": "value"},
        )
        assert resp.status_code == 201
        body = resp.json()
        assert "dataset_id" in body
        assert body["n_rows"] > 0
        assert body["timestamp_column"] == "timestamp"
        assert "value" in body["columns"]

    async def test_upload_returns_numeric_columns(self, client: AsyncClient, seed_csv: bytes):
        resp = await client.post(
            "/api/v1/ingest/upload",
            files={"file": ("test.csv", seed_csv, "text/csv")},
            data={"timestamp_col": "timestamp"},
        )
        assert resp.status_code == 201
        body = resp.json()
        assert "numeric_columns" in body
        assert "value" in body["numeric_columns"]

    async def test_upload_unsupported_file_type(self, client: AsyncClient):
        resp = await client.post(
            "/api/v1/ingest/upload",
            files={"file": ("data.parquet", b"fake", "application/octet-stream")},
        )
        assert resp.status_code == 415

    async def test_upload_empty_file(self, client: AsyncClient):
        resp = await client.post(
            "/api/v1/ingest/upload",
            files={"file": ("empty.csv", b"", "text/csv")},
        )
        assert resp.status_code == 400

    async def test_upload_excel(self, client: AsyncClient):
        df = pd.DataFrame({
            "timestamp": pd.date_range("2021-01-01", periods=50, freq="D"),
            "value": np.random.default_rng(0).normal(0, 1, 50),
        })
        buf = io.BytesIO()
        df.to_excel(buf, index=False)
        resp = await client.post(
            "/api/v1/ingest/upload",
            files={"file": ("data.xlsx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            data={"timestamp_col": "timestamp"},
        )
        assert resp.status_code == 201
        assert resp.json()["n_rows"] == 50

    async def test_list_datasets(self, client: AsyncClient, dataset_id: str):
        resp = await client.get("/api/v1/ingest/datasets")
        assert resp.status_code == 200
        datasets = resp.json()
        ids = [d["dataset_id"] for d in datasets]
        assert dataset_id in ids

    async def test_delete_dataset(self, client: AsyncClient, seed_csv: bytes):
        # Upload then delete
        up = await client.post(
            "/api/v1/ingest/upload",
            files={"file": ("del.csv", seed_csv, "text/csv")},
            data={"timestamp_col": "timestamp"},
        )
        did = up.json()["dataset_id"]
        resp = await client.delete(f"/api/v1/ingest/datasets/{did}")
        assert resp.status_code == 204

    async def test_delete_missing_dataset_404(self, client: AsyncClient):
        resp = await client.delete("/api/v1/ingest/datasets/nonexistent-id")
        assert resp.status_code == 404

    async def test_metadata_keys(self, client: AsyncClient, seed_csv: bytes):
        resp = await client.post(
            "/api/v1/ingest/upload",
            files={"file": ("meta.csv", seed_csv, "text/csv")},
            data={"timestamp_col": "timestamp"},
        )
        body = resp.json()
        for key in ("dataset_id", "filename", "n_rows", "n_columns", "columns",
                     "timestamp_column", "missing_filled", "duplicates_dropped",
                     "storage_path", "ingested_at_ms", "numeric_columns"):
            assert key in body, f"Missing key: {key}"

    async def test_duplicate_rows_are_dropped(self, client: AsyncClient):
        dates = pd.to_datetime(["2020-01-01", "2020-01-01", "2020-01-02", "2020-01-03"])
        df = pd.DataFrame({"timestamp": dates, "value": [1, 2, 3, 4]})
        resp = await client.post(
            "/api/v1/ingest/upload",
            files={"file": ("dup.csv", _csv_bytes(df), "text/csv")},
            data={"timestamp_col": "timestamp"},
        )
        body = resp.json()
        assert body["duplicates_dropped"] >= 1


# ═════════════════════════════════════════════════════════════════════════════
# 3. VISUALIZATION
# ═════════════════════════════════════════════════════════════════════════════

class TestVisualization:

    async def test_visualization_bundle_full(self, client: AsyncClient, dataset_id: str):
        resp = await client.post("/api/v1/analytics/visualization", json={
            "dataset_id": dataset_id,
            "timestamp_column": "timestamp",
            "value_column": "value",
        })
        assert resp.status_code == 200
        body = resp.json()
        assert body["dataset_id"] == dataset_id
        assert body["column"] == "value"
        assert body["n_rows"] > 0
        # Time plot
        assert "time_plot" in body
        assert len(body["time_plot"]["series"]) > 0
        # Seasonal decompose
        assert "seasonal_decompose" in body
        assert body["seasonal_decompose"]["period"] > 0
        # ACF / PACF
        assert "acf_pacf" in body
        assert len(body["acf_pacf"]["lags"]) > 0
        # Stationarity
        assert "stationarity" in body
        assert "conclusion" in body["stationarity"]

    async def test_visualization_missing_column_422(self, client: AsyncClient, dataset_id: str):
        resp = await client.post("/api/v1/analytics/visualization", json={
            "dataset_id": dataset_id,
            "timestamp_column": "timestamp",
            "value_column": "nonexistent",
        })
        assert resp.status_code == 422

    async def test_visualization_non_numeric_column_422(self, client: AsyncClient):
        """Upload a CSV with a string column, try to visualize it → 422."""
        df = pd.DataFrame({
            "timestamp": pd.date_range("2020-01-01", periods=100, freq="D"),
            "category": ["A", "B"] * 50,
            "value": np.random.default_rng(0).normal(0, 1, 100),
        })
        up = await client.post(
            "/api/v1/ingest/upload",
            files={"file": ("cat.csv", _csv_bytes(df), "text/csv")},
            data={"timestamp_col": "timestamp"},
        )
        did = up.json()["dataset_id"]
        resp = await client.post("/api/v1/analytics/visualization", json={
            "dataset_id": did,
            "timestamp_column": "timestamp",
            "value_column": "category",
        })
        assert resp.status_code == 422
        assert "numeric" in resp.json()["detail"].lower()

    async def test_visualization_dataset_not_found(self, client: AsyncClient):
        resp = await client.post("/api/v1/analytics/visualization", json={
            "dataset_id": "no-such-id",
            "timestamp_column": "timestamp",
            "value_column": "value",
        })
        assert resp.status_code == 404

    async def test_multivariate_bundle(self, client: AsyncClient, multi_dataset_id: str):
        resp = await client.post("/api/v1/analytics/visualization/multivariate", json={
            "dataset_id": multi_dataset_id,
            "timestamp_column": "timestamp",
            "value_columns": ["value", "temperature"],
        })
        assert resp.status_code == 200
        body = resp.json()
        assert body["dataset_id"] == multi_dataset_id
        assert len(body["columns"]) == 2
        assert len(body["multi_plot"]) > 0
        assert "correlation" in body
        assert len(body["correlation"]["columns"]) == 2
        assert len(body["correlation"]["matrix"]) == 2

    async def test_multivariate_missing_column_422(self, client: AsyncClient, multi_dataset_id: str):
        resp = await client.post("/api/v1/analytics/visualization/multivariate", json={
            "dataset_id": multi_dataset_id,
            "timestamp_column": "timestamp",
            "value_columns": ["value", "nonexistent_col"],
        })
        assert resp.status_code == 422


# ═════════════════════════════════════════════════════════════════════════════
# 4. STATIONARITY
# ═════════════════════════════════════════════════════════════════════════════

class TestStationarity:

    async def test_stationary_series(self, client: AsyncClient, rng):
        values = rng.normal(0, 1, 500).tolist()
        resp = await client.post("/api/v1/analytics/stationarity", json={"values": values})
        assert resp.status_code == 200
        body = resp.json()
        assert body["conclusion"] == "stationary"
        assert body["adf"]["is_stationary"] is True
        assert body["kpss"]["is_stationary"] is True

    async def test_non_stationary_series(self, client: AsyncClient, rng):
        walk = np.cumsum(rng.normal(0, 1, 500)).tolist()
        resp = await client.post("/api/v1/analytics/stationarity", json={"values": walk})
        assert resp.status_code == 200
        body = resp.json()
        assert body["conclusion"] in ("non_stationary", "inconclusive")

    async def test_too_few_observations_422(self, client: AsyncClient):
        resp = await client.post("/api/v1/analytics/stationarity", json={"values": [1.0, 2.0]})
        assert resp.status_code == 422

    async def test_stationarity_response_schema(self, client: AsyncClient, rng):
        values = rng.normal(0, 1, 300).tolist()
        resp = await client.post("/api/v1/analytics/stationarity", json={"values": values})
        body = resp.json()
        assert "system_health_label" in body
        assert "accent_color" in body
        assert "recommended_transform" in body
        for level in ("1%", "5%", "10%"):
            assert level in body["adf"]["critical_values"]


# ═════════════════════════════════════════════════════════════════════════════
# 5. STATISTICAL TESTS
# ═════════════════════════════════════════════════════════════════════════════

class TestStatTest:

    async def test_adf_test(self, client: AsyncClient, dataset_id: str):
        resp = await client.post("/api/v1/analytics/stat-test", json={
            "dataset_id": dataset_id,
            "column": "value",
            "test": "adf",
            "alpha": 0.05,
            "regression": "ct",
        })
        assert resp.status_code == 200
        body = resp.json()
        assert body["test"] == "adf"
        assert "p_value" in body
        assert "test_statistic" in body
        assert "conclusion" in body
        assert "critical_values" in body

    async def test_kpss_test(self, client: AsyncClient, dataset_id: str):
        resp = await client.post("/api/v1/analytics/stat-test", json={
            "dataset_id": dataset_id,
            "column": "value",
            "test": "kpss",
        })
        assert resp.status_code == 200
        body = resp.json()
        assert body["test"] == "kpss"
        assert 0.0 <= body["p_value"] <= 1.0

    async def test_granger_test(self, client: AsyncClient, multi_dataset_id: str):
        resp = await client.post("/api/v1/analytics/stat-test", json={
            "dataset_id": multi_dataset_id,
            "column": "value",
            "test": "granger",
            "caused_by_col": "temperature",
            "granger_max_lag": 5,
        })
        assert resp.status_code == 200
        body = resp.json()
        assert body["test"] == "granger"
        assert "best_lag" in body.get("extra", {})

    async def test_granger_missing_caused_by_422(self, client: AsyncClient, dataset_id: str):
        resp = await client.post("/api/v1/analytics/stat-test", json={
            "dataset_id": dataset_id,
            "column": "value",
            "test": "granger",
        })
        assert resp.status_code == 422

    async def test_granger_same_column_422(self, client: AsyncClient, multi_dataset_id: str):
        resp = await client.post("/api/v1/analytics/stat-test", json={
            "dataset_id": multi_dataset_id,
            "column": "value",
            "test": "granger",
            "caused_by_col": "value",
        })
        assert resp.status_code == 422

    async def test_non_numeric_column_422(self, client: AsyncClient):
        df = pd.DataFrame({
            "timestamp": pd.date_range("2020-01-01", periods=100, freq="D"),
            "name": [f"item_{i}" for i in range(100)],
            "value": np.random.default_rng(0).normal(0, 1, 100),
        })
        up = await client.post(
            "/api/v1/ingest/upload",
            files={"file": ("str.csv", _csv_bytes(df), "text/csv")},
            data={"timestamp_col": "timestamp"},
        )
        did = up.json()["dataset_id"]
        resp = await client.post("/api/v1/analytics/stat-test", json={
            "dataset_id": did, "column": "name", "test": "adf",
        })
        assert resp.status_code == 422
        assert "numeric" in resp.json()["detail"].lower()

    async def test_dataset_not_found_404(self, client: AsyncClient):
        resp = await client.post("/api/v1/analytics/stat-test", json={
            "dataset_id": "ghost-id", "column": "value", "test": "adf",
        })
        assert resp.status_code == 404


# ═════════════════════════════════════════════════════════════════════════════
# 6. SIGNAL PROCESSING / TRANSFORMS
# ═════════════════════════════════════════════════════════════════════════════

class TestTransform:

    @pytest.fixture
    def sample_series(self, rng):
        n = 200
        ts = list(range(0, n * 1000, 1000))
        vals = (rng.exponential(10, n) + 1).tolist()
        return ts, vals

    @pytest.mark.parametrize("transform", ["log", "sqrt", "box_cox", "difference", "none"])
    async def test_all_transforms_200(self, client: AsyncClient, sample_series, transform):
        ts, vals = sample_series
        resp = await client.post("/api/v1/analytics/transform", json={
            "timestamps": ts, "values": vals, "transform": transform,
        })
        assert resp.status_code == 200
        body = resp.json()
        assert body["transform_type"] == transform
        assert len(body["series"]) == len(ts)
        assert "original_stats" in body
        assert "transformed_stats" in body

    async def test_box_cox_returns_lambda(self, client: AsyncClient, sample_series):
        ts, vals = sample_series
        resp = await client.post("/api/v1/analytics/transform", json={
            "timestamps": ts, "values": vals, "transform": "box_cox",
        })
        body = resp.json()
        assert body["lambda_value"] is not None
        assert isinstance(body["lambda_value"], float)
        assert body["log_likelihood"] is not None

    async def test_log_negative_values_error(self, client: AsyncClient):
        resp = await client.post("/api/v1/analytics/transform", json={
            "timestamps": [0, 1000, 2000],
            "values": [-5.0, 10.0, 20.0],
            "transform": "log",
        })
        # Negative values → service raises ValueError → caught as 422
        assert resp.status_code == 422

    async def test_mismatched_lengths_422(self, client: AsyncClient):
        resp = await client.post("/api/v1/analytics/transform", json={
            "timestamps": [0, 1000],
            "values": [1.0, 2.0, 3.0],
            "transform": "none",
        })
        assert resp.status_code == 422


# ═════════════════════════════════════════════════════════════════════════════
# 7. FORECAST
# ═════════════════════════════════════════════════════════════════════════════

class TestForecast:

    async def test_xgboost_forecast(self, client: AsyncClient, dataset_id: str):
        resp = await client.post("/api/v1/analytics/forecast", json={
            "dataset_id": dataset_id,
            "ts_col": "timestamp",
            "value_cols": ["value"],
            "target_cols": ["value"],
            "model": "xgboost",
            "horizon": 12,
            "n_lags": 12,
        })
        assert resp.status_code == 200
        body = resp.json()
        assert body["model"] == "xgboost"
        assert body["horizon"] == 12
        assert body["n_lags"] == 12
        target = body["targets"][0]
        assert target["target_col"] == "value"
        assert len(target["forecast"]) == 12
        assert target["n_train"] > 0
        assert target["residual_std"] > 0
        # Each forecast point has timestamp, forecast, lower, upper
        pt = target["forecast"][0]
        for key in ("timestamp", "forecast", "lower", "upper"):
            assert key in pt

    async def test_xgboost_feature_importance(self, client: AsyncClient, dataset_id: str):
        resp = await client.post("/api/v1/analytics/forecast", json={
            "dataset_id": dataset_id,
            "ts_col": "timestamp",
            "value_cols": ["value"],
            "horizon": 12,
            "n_lags": 12,
        })
        body = resp.json()
        importances = body["targets"][0]["feature_importances"]
        assert len(importances) > 0
        assert all(isinstance(v, (int, float)) for v in importances.values())

    async def test_forecast_missing_column_422(self, client: AsyncClient, dataset_id: str):
        resp = await client.post("/api/v1/analytics/forecast", json={
            "dataset_id": dataset_id,
            "ts_col": "timestamp",
            "value_cols": ["nonexistent"],
            "horizon": 12,
            "n_lags": 12,
        })
        assert resp.status_code == 422

    async def test_forecast_dataset_not_found_404(self, client: AsyncClient):
        resp = await client.post("/api/v1/analytics/forecast", json={
            "dataset_id": "imaginary-id",
            "ts_col": "timestamp",
            "value_cols": ["value"],
            "horizon": 12,
            "n_lags": 12,
        })
        assert resp.status_code == 404

    async def test_legacy_forecast(self, client: AsyncClient, rng):
        n = 200
        ts = list(range(0, n * 3_600_000, 3_600_000))
        vals = (100.0 + rng.normal(0, 2, n)).tolist()
        resp = await client.post("/api/v1/analytics/forecast/legacy", json={
            "timestamps": ts,
            "values": vals,
            "horizon": 24,
            "frequency": "H",
            "model": "naive",
        })
        assert resp.status_code == 200
        body = resp.json()
        assert body["model_used"] in ("naive", "chronos")
        assert len(body["series"]) == 24

    async def test_legacy_forecast_too_few_obs_422(self, client: AsyncClient):
        resp = await client.post("/api/v1/analytics/forecast/legacy", json={
            "timestamps": [0, 1000, 2000],
            "values": [1.0, 2.0, 3.0],
            "horizon": 5,
        })
        assert resp.status_code == 422


# ═════════════════════════════════════════════════════════════════════════════
# 8. CORS & MIDDLEWARE
# ═════════════════════════════════════════════════════════════════════════════

class TestMiddleware:

    async def test_correlation_id_echo(self, client: AsyncClient):
        cid = "e2e-test-corr-id"
        resp = await client.get("/health", headers={"x-correlation-id": cid})
        assert resp.headers["x-correlation-id"] == cid

    async def test_auto_correlation_id(self, client: AsyncClient):
        resp = await client.get("/health")
        assert "x-correlation-id" in resp.headers
        assert len(resp.headers["x-correlation-id"]) > 10  # UUID

    async def test_response_time_header(self, client: AsyncClient):
        resp = await client.get("/health")
        ms = float(resp.headers["x-response-time-ms"])
        assert ms >= 0
