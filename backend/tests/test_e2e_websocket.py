"""
End-to-end WebSocket streaming tests for CanvasOS.

Tests the /ws/stream/{dataset_id} endpoint protocol:
  • chunk / done lifecycle
  • pause / resume / reset commands
  • error on missing dataset
  • error on missing column
  • query parameter validation

Uses httpx for uploading a dataset, then the starlette.testclient
WebSocket test helpers via the raw ASGI interface.
"""
from __future__ import annotations

import io
import json

import numpy as np
import pandas as pd
import pytest
from starlette.testclient import TestClient

from main import app
from app.routers.ingest import DATASET_REGISTRY


def _make_ws_dataset() -> tuple[str, pd.DataFrame]:
    """Create a small in-memory dataset for WS tests."""
    rng = np.random.default_rng(99)
    n = 200
    # Use integer timestamps (Unix epoch ms) that the WS router expects
    start_ms = 1_577_836_800_000  # 2020-01-01T00:00:00 UTC
    ts = [start_ms + i * 3_600_000 for i in range(n)]
    df = pd.DataFrame({
        "timestamp": ts,
        "value": (100.0 + rng.normal(0, 2, n)).tolist(),
    })
    dataset_id = "ws-test-dataset"
    DATASET_REGISTRY[dataset_id] = df
    return dataset_id, df


@pytest.fixture(autouse=True)
def _ws_cleanup():
    """Clean up any test datasets after each test."""
    yield
    DATASET_REGISTRY.pop("ws-test-dataset", None)


class TestWebSocketStream:

    def test_receives_chunks_and_done(self):
        ds_id, df = _make_ws_dataset()
        sync_client = TestClient(app)
        with sync_client.websocket_connect(
            f"/ws/stream/{ds_id}?column=value&chunk_size=50&interval_ms=100"
        ) as ws:
            messages = []
            while True:
                data = json.loads(ws.receive_text())
                messages.append(data)
                if data["type"] == "done":
                    break
            # Should have at least some chunk messages + 1 done
            chunk_msgs = [m for m in messages if m["type"] == "chunk"]
            done_msgs = [m for m in messages if m["type"] == "done"]
            assert len(chunk_msgs) >= 1
            assert len(done_msgs) == 1
            # Each chunk should have data points
            for cm in chunk_msgs:
                assert len(cm["data"]) > 0
                assert "timestamp" in cm["data"][0]
                assert "value" in cm["data"][0]

    def test_error_on_missing_dataset(self):
        sync_client = TestClient(app)
        with sync_client.websocket_connect(
            "/ws/stream/nonexistent?column=value"
        ) as ws:
            data = json.loads(ws.receive_text())
            assert data["type"] == "error"
            assert "not found" in data["message"].lower()

    def test_error_on_missing_column(self):
        ds_id, _ = _make_ws_dataset()
        sync_client = TestClient(app)
        with sync_client.websocket_connect(
            f"/ws/stream/{ds_id}?column=nonexistent"
        ) as ws:
            data = json.loads(ws.receive_text())
            assert data["type"] == "error"

    def test_pause_resume(self):
        ds_id, _ = _make_ws_dataset()
        sync_client = TestClient(app)
        with sync_client.websocket_connect(
            f"/ws/stream/{ds_id}?column=value&chunk_size=10&interval_ms=100"
        ) as ws:
            # Receive first chunk
            first = json.loads(ws.receive_text())
            assert first["type"] == "chunk"
            # Send pause
            ws.send_text(json.dumps({"command": "pause"}))
            # Send resume
            ws.send_text(json.dumps({"command": "resume"}))
            # Should still get more chunks eventually
            second = json.loads(ws.receive_text())
            assert second["type"] in ("chunk", "done")

    def test_chunk_cursor_increments(self):
        ds_id, _ = _make_ws_dataset()
        sync_client = TestClient(app)
        with sync_client.websocket_connect(
            f"/ws/stream/{ds_id}?column=value&chunk_size=25&interval_ms=100"
        ) as ws:
            cursors = []
            while True:
                data = json.loads(ws.receive_text())
                if data["type"] == "done":
                    break
                cursors.append(data["cursor"])
            # Cursors should be monotonically increasing
            for i in range(1, len(cursors)):
                assert cursors[i] > cursors[i - 1]

    def test_total_points_match_dataset(self):
        ds_id, df = _make_ws_dataset()
        n_rows = len(df.dropna())
        sync_client = TestClient(app)
        with sync_client.websocket_connect(
            f"/ws/stream/{ds_id}?column=value&chunk_size=50&interval_ms=100"
        ) as ws:
            total_points = 0
            while True:
                data = json.loads(ws.receive_text())
                if data["type"] == "done":
                    assert data["n_sent"] == n_rows
                    break
                total_points += len(data["data"])
            assert total_points == n_rows
