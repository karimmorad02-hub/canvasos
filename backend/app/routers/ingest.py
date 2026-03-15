"""Ingestion router – CSV / Excel file upload and cleaning pipeline."""
from __future__ import annotations

import time
from pathlib import Path
from typing import Optional

import pandas as pd
import structlog
from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from app.models.schemas import IngestResponse
from app.services.data_sanitizer import DataSanitizer

log = structlog.get_logger(__name__)
router = APIRouter()
_sanitizer = DataSanitizer()

# ── In-memory registry + disk fallback ───────────────────────────────────────────
DATASET_REGISTRY: dict[str, pd.DataFrame] = {}

DATASET_CACHE_DIR = Path("/tmp/canvasos_datasets")
DATASET_CACHE_DIR.mkdir(parents=True, exist_ok=True)


def _persist_dataset(dataset_id: str, df: pd.DataFrame) -> None:
    """Save dataset to disk so it survives worker restarts."""
    try:
        df.to_parquet(DATASET_CACHE_DIR / f"{dataset_id}.parquet", index=False)
        log.info("dataset_persisted", dataset_id=dataset_id)
    except Exception as exc:
        log.warning("dataset_persist_failed", dataset_id=dataset_id, error=str(exc))


def get_dataset(dataset_id: str) -> Optional[pd.DataFrame]:
    """Return dataset from memory, falling back to disk if the worker restarted."""
    if dataset_id in DATASET_REGISTRY:
        return DATASET_REGISTRY[dataset_id]
    path = DATASET_CACHE_DIR / f"{dataset_id}.parquet"
    if path.exists():
        df = pd.read_parquet(path)
        DATASET_REGISTRY[dataset_id] = df  # re-warm memory cache
        return df
    return None


@router.post("/upload", response_model=IngestResponse, status_code=201)
async def upload_dataset(
    file: UploadFile = File(..., description="CSV or Excel file"),
    timestamp_col: Optional[str] = Form(None, description="Column name for timestamps"),
    value_col: Optional[str] = Form(None, description="Primary value column (optional hint)"),
    interpolation_method: str = Form("time", description="Pandas interpolation method"),
):
    """
    Upload a CSV or Excel file.

    The DataSanitizer pipeline will:
    1. Parse the file
    2. Interpolate missing values
    3. Normalize timestamps to Unix epoch milliseconds
    4. Drop duplicates
    5. Store the cleaned dataset in memory (and optionally persist to R2)
    """
    allowed = {".csv", ".tsv", ".xlsx", ".xls"}
    suffix = "." + file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    if suffix not in allowed:
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported file type '{suffix}'. Allowed: {', '.join(allowed)}",
        )

    contents = await file.read()
    if not contents:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    try:
        df, metadata = _sanitizer.sanitize(
            file_bytes=contents,
            filename=file.filename,
            timestamp_col=timestamp_col,
            value_col=value_col,
            interpolation_method=interpolation_method,
        )
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    # Register in-memory and persist to disk (survives worker restarts)
    DATASET_REGISTRY[metadata["dataset_id"]] = df
    _persist_dataset(metadata["dataset_id"], df)

    # Determine which columns are numeric (for frontend column selectors)
    numeric_cols = df.select_dtypes(include="number").columns.tolist()

    return IngestResponse(
        dataset_id=metadata["dataset_id"],
        filename=file.filename,
        n_rows=metadata["n_rows"],
        n_columns=metadata["n_columns"],
        columns=metadata["columns"],
        numeric_columns=numeric_cols,
        timestamp_column=metadata["timestamp_column"],
        missing_filled=metadata["missing_filled"],
        duplicates_dropped=metadata["duplicates_dropped"],
        storage_path=f"r2://canvasos-assets/{metadata['dataset_id']}/{file.filename}",
        ingested_at_ms=metadata["ingested_at_ms"],
    )


@router.get("/datasets")
async def list_datasets():
    """Return a summary of all currently loaded datasets."""
    return [
        {
            "dataset_id": did,
            "n_rows": len(df),
            "columns": list(df.columns),
        }
        for did, df in DATASET_REGISTRY.items()
    ]


@router.delete("/datasets/{dataset_id}", status_code=204)
async def delete_dataset(dataset_id: str):
    if dataset_id not in DATASET_REGISTRY:
        raise HTTPException(status_code=404, detail=f"Dataset '{dataset_id}' not found.")
    del DATASET_REGISTRY[dataset_id]
