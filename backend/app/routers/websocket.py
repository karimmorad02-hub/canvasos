"""WebSocket router – real-time time-series streaming to Bento Grid tiles."""
from __future__ import annotations

import asyncio
import json
import time
from typing import Optional

import pandas as pd
import structlog
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query

from app.routers.ingest import DATASET_REGISTRY

log = structlog.get_logger(__name__)
router = APIRouter()


class ConnectionManager:
    """Manages active WebSocket connections keyed by dataset_id."""

    def __init__(self):
        self._connections: dict[str, list[WebSocket]] = {}

    async def connect(self, dataset_id: str, ws: WebSocket):
        await ws.accept()
        self._connections.setdefault(dataset_id, []).append(ws)
        log.info("ws_connected", dataset_id=dataset_id)

    def disconnect(self, dataset_id: str, ws: WebSocket):
        conns = self._connections.get(dataset_id, [])
        if ws in conns:
            conns.remove(ws)
        log.info("ws_disconnected", dataset_id=dataset_id)

    async def broadcast(self, dataset_id: str, payload: dict):
        connections = self._connections.get(dataset_id, [])
        dead: list[WebSocket] = []
        for ws in connections:
            try:
                await ws.send_text(json.dumps(payload))
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(dataset_id, ws)


manager = ConnectionManager()


@router.websocket("/ws/stream/{dataset_id}")
async def stream_timeseries(
    websocket: WebSocket,
    dataset_id: str,
    column: str = Query(..., description="Value column to stream"),
    chunk_size: int = Query(default=50, ge=1, le=500),
    interval_ms: int = Query(default=500, ge=100, le=5000),
):
    """
    Stream time-series rows from an ingested dataset to a Bento Grid tile.

    Protocol:
        Server → Client:  { "type": "chunk", "data": [...TimePoint], "cursor": int }
        Server → Client:  { "type": "done",  "n_sent": int }
        Server → Client:  { "type": "error", "message": str }
        Client → Server:  { "command": "pause" | "resume" | "reset" }
    """
    await manager.connect(dataset_id, websocket)

    df = DATASET_REGISTRY.get(dataset_id)
    if df is None:
        await websocket.send_text(
            json.dumps({"type": "error", "message": f"Dataset '{dataset_id}' not found."})
        )
        await websocket.close()
        return

    ts_col = _detect_ts_column(df)
    if ts_col is None or column not in df.columns:
        await websocket.send_text(
            json.dumps({"type": "error", "message": "Timestamp or value column not found."})
        )
        await websocket.close()
        return

    series_df = df[[ts_col, column]].dropna().sort_values(ts_col).reset_index(drop=True)
    n_rows = len(series_df)
    cursor = 0
    paused = False

    try:
        while cursor < n_rows:
            # Handle incoming control commands (non-blocking)
            try:
                msg_raw = await asyncio.wait_for(websocket.receive_text(), timeout=0.05)
                msg = json.loads(msg_raw)
                cmd = msg.get("command")
                if cmd == "pause":
                    paused = True
                elif cmd == "resume":
                    paused = False
                elif cmd == "reset":
                    cursor = 0
                    paused = False
            except asyncio.TimeoutError:
                pass
            except Exception:
                break

            if paused:
                await asyncio.sleep(0.1)
                continue

            chunk = series_df.iloc[cursor: cursor + chunk_size]
            points = [
                {"timestamp": int(row[ts_col]), "value": float(row[column])}
                for _, row in chunk.iterrows()
            ]

            await websocket.send_text(
                json.dumps({"type": "chunk", "data": points, "cursor": cursor})
            )

            cursor += chunk_size
            await asyncio.sleep(interval_ms / 1000)

        await websocket.send_text(json.dumps({"type": "done", "n_sent": min(cursor, n_rows)}))

    except WebSocketDisconnect:
        log.info("ws_client_disconnected", dataset_id=dataset_id)
    finally:
        manager.disconnect(dataset_id, websocket)


def _detect_ts_column(df: pd.DataFrame) -> Optional[str]:
    keywords = {"date", "time", "timestamp", "ts", "datetime", "dt"}
    for col in df.columns:
        if any(kw in col.lower() for kw in keywords):
            return col
    return df.columns[0] if len(df.columns) > 0 else None
