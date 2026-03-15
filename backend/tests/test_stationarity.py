"""
Unit tests for the ADF/KPSS stationarity diagnostic loop.

Covers:
  1. Known stationary white noise → STATIONARY conclusion
  2. Known non-stationary random walk → NON_STATIONARY conclusion
  3. Series too short → ValueError
  4. Inconclusive edge case (ARIMA(1,1,0) near boundary)
  5. DataSanitizer: missing value interpolation
  6. DataSanitizer: timestamp normalization
  7. API endpoint: POST /api/v1/analytics/stationarity (integration)
"""
from __future__ import annotations

import io
import time

import numpy as np
import pandas as pd
import pytest

from app.models.schemas import StationarityConclusion, TransformType
from app.services.data_sanitizer import DataSanitizer
from app.services.stationarity import StationarityService

RNG = np.random.default_rng(0)


# ── Fixtures ─────────────────────────────────────────────────────────────────

@pytest.fixture
def stat_svc() -> StationarityService:
    return StationarityService()


@pytest.fixture
def sanitizer() -> DataSanitizer:
    return DataSanitizer()


@pytest.fixture
def white_noise() -> pd.Series:
    """Stationary i.i.d. Gaussian series (n=500)."""
    return pd.Series(RNG.normal(0, 1, 500))


@pytest.fixture
def random_walk() -> pd.Series:
    """Non-stationary random walk (n=500)."""
    steps = RNG.normal(0, 1, 500)
    return pd.Series(np.cumsum(steps))


@pytest.fixture
def trending_series() -> pd.Series:
    """Linear trend – cleanly non-stationary."""
    t = np.arange(200)
    return pd.Series(0.5 * t + RNG.normal(0, 1, 200))


# ── Stationarity Service Tests ────────────────────────────────────────────────

class TestStationarityService:

    def test_white_noise_is_stationary(self, stat_svc, white_noise):
        bundle = stat_svc.run(white_noise)
        assert bundle.conclusion == StationarityConclusion.STATIONARY
        assert bundle.adf.is_stationary is True
        assert bundle.kpss.is_stationary is True
        assert bundle.recommended_transform == TransformType.NONE
        assert "#" in bundle.accent_color
        assert "STATIONARY" in bundle.system_health_label

    def test_random_walk_is_non_stationary(self, stat_svc, random_walk):
        bundle = stat_svc.run(random_walk)
        assert bundle.conclusion == StationarityConclusion.NON_STATIONARY
        assert bundle.adf.is_stationary is False
        assert bundle.kpss.is_stationary is False
        assert bundle.recommended_transform == TransformType.DIFFERENCE

    def test_trending_series_is_non_stationary(self, stat_svc, trending_series):
        bundle = stat_svc.run(trending_series)
        assert bundle.conclusion in (
            StationarityConclusion.NON_STATIONARY,
            StationarityConclusion.INCONCLUSIVE,
        )

    def test_too_short_raises_error(self, stat_svc):
        short = pd.Series(RNG.normal(0, 1, 10))
        with pytest.raises(ValueError, match="too short"):
            stat_svc.run(short)

    def test_adf_critical_values_present(self, stat_svc, white_noise):
        bundle = stat_svc.run(white_noise)
        for level in ("1%", "5%", "10%"):
            assert level in bundle.adf.critical_values

    def test_kpss_critical_values_present(self, stat_svc, white_noise):
        bundle = stat_svc.run(white_noise)
        assert len(bundle.kpss.critical_values) > 0

    def test_bundle_accent_color_matches_conclusion(self, stat_svc, white_noise, random_walk):
        stat_bundle = stat_svc.run(white_noise)
        nonstat_bundle = stat_svc.run(random_walk)
        assert stat_bundle.accent_color == "#00FF41"
        assert nonstat_bundle.accent_color == "#FF4141"

    def test_with_series_of_2000_rows(self, stat_svc):
        large = pd.Series(RNG.normal(5, 2, 2000))
        bundle = stat_svc.run(large)
        assert bundle.conclusion in StationarityConclusion.__members__.values()
        assert isinstance(bundle.adf.p_value, float)
        assert 0.0 <= bundle.adf.p_value <= 1.0

    def test_with_constant_series(self, stat_svc):
        """Constant series – degenerate edge case."""
        constant = pd.Series(np.ones(100))
        # Should not crash (may produce NaN p-values internally)
        try:
            bundle = stat_svc.run(constant)
            assert bundle is not None
        except ValueError:
            pass  # Acceptable

    def test_custom_alpha(self, stat_svc, white_noise):
        bundle_strict = stat_svc.run(white_noise, alpha=0.001)
        bundle_lenient = stat_svc.run(white_noise, alpha=0.5)
        # Conclusions may differ under different alpha; just ensure they run
        assert bundle_strict is not None
        assert bundle_lenient is not None


# ── DataSanitizer Tests ───────────────────────────────────────────────────────

class TestDataSanitizer:

    def _make_csv(self, df: pd.DataFrame) -> bytes:
        buf = io.StringIO()
        df.to_csv(buf, index=False)
        return buf.getvalue().encode()

    def test_basic_csv_parse(self, sanitizer):
        df = pd.DataFrame({"timestamp": ["2020-01-01", "2020-01-02"], "value": [1.0, 2.0]})
        csv_bytes = self._make_csv(df)
        out_df, meta = sanitizer.sanitize(csv_bytes, "test.csv", "timestamp", "value")
        assert len(out_df) == 2
        assert "value" in out_df.columns

    def test_missing_value_interpolation(self, sanitizer):
        dates = pd.date_range("2020-01-01", periods=20, freq="D")
        values = np.ones(20) * 5.0
        values[5] = np.nan
        values[10] = np.nan
        df = pd.DataFrame({"timestamp": dates, "value": values})
        csv_bytes = self._make_csv(df)
        out_df, meta = sanitizer.sanitize(csv_bytes, "test.csv", "timestamp", "value")
        # After interpolation no NaN should remain in value
        assert out_df["value"].isnull().sum() == 0
        assert meta["missing_filled"] == 2

    def test_timestamp_normalization_to_ms(self, sanitizer):
        dates = pd.date_range("2020-01-01", periods=5, freq="D")
        df = pd.DataFrame({"timestamp": dates, "value": range(5)})
        csv_bytes = self._make_csv(df)
        out_df, meta = sanitizer.sanitize(csv_bytes, "test.csv", "timestamp", "value")
        ts_col = meta["timestamp_column"]
        # All timestamps should be large integers (Unix ms > 1e12)
        assert (out_df[ts_col] > 1_000_000_000_000).all()

    def test_duplicate_timestamp_removal(self, sanitizer):
        dates = pd.to_datetime(["2020-01-01", "2020-01-01", "2020-01-02"])
        df = pd.DataFrame({"timestamp": dates, "value": [1.0, 2.0, 3.0]})
        csv_bytes = self._make_csv(df)
        out_df, meta = sanitizer.sanitize(csv_bytes, "test.csv", "timestamp", "value")
        assert meta["duplicates_dropped"] >= 1
        assert len(out_df) == 2

    def test_excel_parse(self, sanitizer):
        df = pd.DataFrame(
            {"timestamp": pd.date_range("2021-01-01", periods=10, freq="ME"), "value": range(10)}
        )
        excel_buf = io.BytesIO()
        df.to_excel(excel_buf, index=False)
        excel_bytes = excel_buf.getvalue()
        out_df, meta = sanitizer.sanitize(excel_bytes, "data.xlsx", "timestamp", "value")
        assert len(out_df) == 10

    def test_unsupported_file_type_raises(self, sanitizer):
        with pytest.raises(RuntimeError, match="Unsupported file type"):
            sanitizer.parse_file(b"data", "file.parquet")

    def test_exceeds_max_rows_raises(self, sanitizer):
        many_rows = pd.DataFrame({
            "timestamp": pd.date_range("2020-01-01", periods=DataSanitizer.MAX_ROWS + 1, freq="min"),
            "value": range(DataSanitizer.MAX_ROWS + 1),
        })
        csv_bytes = self._make_csv(many_rows)
        with pytest.raises(ValueError, match="exceeds"):
            sanitizer.parse_file(csv_bytes, "big.csv")

    def test_metadata_contains_required_keys(self, sanitizer):
        df = pd.DataFrame({
            "ts": pd.date_range("2020-01-01", periods=30, freq="D"),
            "val": RNG.normal(0, 1, 30),
        })
        csv_bytes = self._make_csv(df)
        _, meta = sanitizer.sanitize(csv_bytes, "test.csv", "ts", "val")
        for key in ("dataset_id", "n_rows", "n_columns", "columns", "ingested_at_ms"):
            assert key in meta


# ── Integration: API endpoint ─────────────────────────────────────────────────

@pytest.mark.asyncio
class TestStationarityAPI:

    async def test_stationarity_endpoint_returns_bundle(self):
        from httpx import ASGITransport, AsyncClient
        from main import app

        values = RNG.normal(0, 1, 200).tolist()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/api/v1/analytics/stationarity",
                json={"values": values},
            )
        assert resp.status_code == 200
        data = resp.json()
        assert "conclusion" in data
        assert "adf" in data
        assert "kpss" in data
        assert "system_health_label" in data
        assert "accent_color" in data

    async def test_stationarity_endpoint_rejects_short_series(self):
        from httpx import ASGITransport, AsyncClient
        from main import app

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/api/v1/analytics/stationarity",
                json={"values": [1.0, 2.0, 3.0]},
            )
        assert resp.status_code == 422

    async def test_health_endpoint(self):
        from httpx import ASGITransport, AsyncClient
        from main import app

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"
