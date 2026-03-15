"""
Shared fixtures for the CanvasOS backend test suite.

Provides:
  • ``client``        – httpx.AsyncClient wired to the FastAPI app (no network)
  • ``seed_csv``      – 1 000-row synthetic CSV bytes
  • ``seed_multi_csv``– 1 000-row multi-column CSV bytes (timestamp, value, temperature)
  • ``dataset_id``    – dataset_id from a freshly uploaded seed CSV (auto-cleanup)
  • ``rng``           – seeded numpy random generator
"""
from __future__ import annotations

import io
import asyncio
from typing import AsyncGenerator

import numpy as np
import pandas as pd
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

# ---------------------------------------------------------------------------
# The app import MUST come after sys.path is set by pytest (pyproject.toml
# already configures testpaths = ["tests"]).
# ---------------------------------------------------------------------------
from main import app
from app.routers.ingest import DATASET_REGISTRY

RNG_SEED = 42


# ── Reusable helpers ─────────────────────────────────────────────────────────

def _make_csv_bytes(df: pd.DataFrame) -> bytes:
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    return buf.getvalue().encode()


def _synthetic_csv(n_rows: int = 1_000, *, seed: int = RNG_SEED, multi: bool = False) -> bytes:
    """Deterministic synthetic time-series CSV."""
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2020-01-01", periods=n_rows, freq="h", tz="UTC")
    t = np.arange(n_rows)

    trend = 0.003 * t
    seasonal = 10.0 * np.sin(2 * np.pi * t / 168)
    noise = rng.normal(0, 1.5, n_rows)
    values = 100.0 + trend + seasonal + noise

    df = pd.DataFrame({"timestamp": idx, "value": values})

    if multi:
        df["temperature"] = 20.0 + 5.0 * np.sin(2 * np.pi * t / 8_760) + rng.normal(0, 0.5, n_rows)

    # Inject 2 % missing in 'value'
    missing = rng.choice(n_rows, size=max(1, int(n_rows * 0.02)), replace=False)
    df.loc[missing, "value"] = np.nan

    return _make_csv_bytes(df)


# ── Fixtures ─────────────────────────────────────────────────────────────────

@pytest.fixture(scope="session")
def rng() -> np.random.Generator:
    return np.random.default_rng(RNG_SEED)


@pytest.fixture(scope="session")
def seed_csv() -> bytes:
    """1 000-row single-column CSV."""
    return _synthetic_csv(1_000, multi=False)


@pytest.fixture(scope="session")
def seed_multi_csv() -> bytes:
    """1 000-row multi-column CSV (value + temperature)."""
    return _synthetic_csv(1_000, multi=True)


@pytest_asyncio.fixture
async def client() -> AsyncGenerator[AsyncClient, None]:
    """httpx async test client bound to the FastAPI app."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest_asyncio.fixture
async def dataset_id(client: AsyncClient, seed_csv: bytes) -> AsyncGenerator[str, None]:
    """Upload the seed CSV, yield its dataset_id, then clean up."""
    resp = await client.post(
        "/api/v1/ingest/upload",
        files={"file": ("fixture.csv", seed_csv, "text/csv")},
        data={"timestamp_col": "timestamp", "value_col": "value"},
    )
    assert resp.status_code == 201, f"seed upload failed: {resp.text}"
    did = resp.json()["dataset_id"]
    yield did
    # Cleanup
    DATASET_REGISTRY.pop(did, None)


@pytest_asyncio.fixture
async def multi_dataset_id(client: AsyncClient, seed_multi_csv: bytes) -> AsyncGenerator[str, None]:
    """Upload a multi-column CSV, yield its dataset_id, then clean up."""
    resp = await client.post(
        "/api/v1/ingest/upload",
        files={"file": ("fixture_multi.csv", seed_multi_csv, "text/csv")},
        data={"timestamp_col": "timestamp", "value_col": "value"},
    )
    assert resp.status_code == 201, f"multi-seed upload failed: {resp.text}"
    did = resp.json()["dataset_id"]
    yield did
    DATASET_REGISTRY.pop(did, None)
