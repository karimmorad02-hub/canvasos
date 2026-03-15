"""
DataSanitizer – Handles CSV/Excel ingestion, missing-value interpolation,
and timestamp normalization to Unix epoch milliseconds.
"""
from __future__ import annotations

import io
import uuid
import time
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd
import structlog

log = structlog.get_logger(__name__)


class DataSanitizer:
    """
    Stateless utility for ingesting and cleaning time-series DataFrames.

    Pipeline:
        1. parse_file()         – CSV / Excel → raw DataFrame
        2. handle_missing()     – interpolation + forward/backfill
        3. normalize_timestamps() – any datetime column → Unix ms int64
        4. drop_duplicates()    – dedup on timestamp column
        5. validate()           – final shape / type assertions
    """

    MAX_ROWS: int = 250_000

    # ── Public API ──────────────────────────────────────────────────────────

    def sanitize(
        self,
        file_bytes: bytes,
        filename: str,
        timestamp_col: Optional[str] = None,
        value_col: Optional[str] = None,
        interpolation_method: str = "time",
    ) -> tuple[pd.DataFrame, dict]:
        """Full pipeline. Returns (clean_df, metadata_dict)."""
        raw_df = self.parse_file(file_bytes, filename)

        # Validate hint; fall back to heuristic if the hint doesn't match
        if timestamp_col and timestamp_col not in raw_df.columns:
            log.warning(
                "timestamp_col_hint_mismatch",
                hint=timestamp_col,
                columns=list(raw_df.columns),
            )
            timestamp_col = None
        ts_col = timestamp_col or self._infer_timestamp_column(raw_df)

        df, n_missing = self.handle_missing(raw_df, ts_col, interpolation_method)
        df, n_dupes = self.drop_duplicates(df, ts_col)
        df = self.normalize_timestamps(df, ts_col)
        df = self._cast_numerics(df, exclude=[ts_col])
        self._validate(df, ts_col)

        metadata = {
            "dataset_id": str(uuid.uuid4()),
            "n_rows": len(df),
            "n_columns": len(df.columns),
            "columns": list(df.columns),
            "timestamp_column": ts_col,
            "missing_filled": n_missing,
            "duplicates_dropped": n_dupes,
            "ingested_at_ms": int(time.time() * 1000),
        }

        log.info(
            "dataset_sanitized",
            n_rows=metadata["n_rows"],
            missing_filled=n_missing,
            duplicates_dropped=n_dupes,
        )
        return df, metadata

    # ── Step 1: Parse ────────────────────────────────────────────────────────

    def parse_file(self, file_bytes: bytes, filename: str) -> pd.DataFrame:
        name = Path(filename).suffix.lower()
        try:
            if name in {".csv", ".tsv", ".txt"}:
                sep = "\t" if name == ".tsv" else ","
                df = pd.read_csv(io.BytesIO(file_bytes), sep=sep, low_memory=False)
            elif name in {".xlsx", ".xls"}:
                df = pd.read_excel(io.BytesIO(file_bytes), engine="openpyxl")
            else:
                raise ValueError(f"Unsupported file type: {name!r}")
        except Exception as exc:
            raise RuntimeError(f"Failed to parse file '{filename}': {exc}") from exc

        if len(df) > self.MAX_ROWS:
            raise ValueError(
                f"Dataset exceeds {self.MAX_ROWS:,} rows. "
                f"Received {len(df):,}. Downsample before ingesting."
            )

        df.columns = [str(c).strip() for c in df.columns]
        log.info("file_parsed", filename=filename, shape=df.shape)
        return df

    # ── Step 2: Missing value handling ───────────────────────────────────────

    def handle_missing(
        self,
        df: pd.DataFrame,
        ts_col: Optional[str],
        method: str = "time",
    ) -> tuple[pd.DataFrame, int]:
        before = df.isnull().sum().sum()

        if ts_col and ts_col in df.columns:
            try:
                df = df.set_index(ts_col)
                df.index = pd.to_datetime(df.index, utc=True, errors="coerce")
                df = df.sort_index()
                numeric_cols = df.select_dtypes(include=[np.number]).columns
                df[numeric_cols] = (
                    df[numeric_cols]
                    .interpolate(method=method, limit_direction="both")
                    .ffill()
                    .bfill()
                )
                df = df.reset_index()
            except Exception:
                # Fallback – linear interpolation without datetime index
                numeric_cols = df.select_dtypes(include=[np.number]).columns
                df[numeric_cols] = (
                    df[numeric_cols]
                    .interpolate(method="linear")
                    .ffill()
                    .bfill()
                )
        else:
            numeric_cols = df.select_dtypes(include=[np.number]).columns
            df[numeric_cols] = (
                df[numeric_cols].interpolate(method="linear").ffill().bfill()
            )

        after = df.isnull().sum().sum()
        n_filled = int(before - after)
        return df, n_filled

    # ── Step 3: Timestamp normalisation ──────────────────────────────────────

    def normalize_timestamps(self, df: pd.DataFrame, ts_col: str) -> pd.DataFrame:
        """Convert any date/datetime column to Unix epoch **milliseconds** (int64)."""
        if ts_col not in df.columns:
            return df

        col = df[ts_col]

        # Already numeric – assume ms or s
        if pd.api.types.is_numeric_dtype(col):
            # Heuristic: if max < 1e12, it's seconds → convert to ms
            if col.max() < 1e12:
                df[ts_col] = (col * 1000).astype("int64")
            else:
                df[ts_col] = col.astype("int64")
            return df

        # Parse as datetime, coerce errors
        parsed = pd.to_datetime(col, utc=True, errors="coerce")
        df[ts_col] = (parsed.astype("int64") // 1_000_000).astype("int64")
        return df

    # ── Step 4: Deduplication ─────────────────────────────────────────────────

    def drop_duplicates(
        self, df: pd.DataFrame, ts_col: Optional[str]
    ) -> tuple[pd.DataFrame, int]:
        before = len(df)
        if ts_col and ts_col in df.columns:
            df = df.drop_duplicates(subset=[ts_col], keep="last")
        else:
            df = df.drop_duplicates()
        return df, before - len(df)

    # ── Helpers ──────────────────────────────────────────────────────────────

    def _infer_timestamp_column(self, df: pd.DataFrame) -> Optional[str]:
        """Heuristic: pick the first column whose name contains date/time keywords."""
        keywords = {"date", "time", "timestamp", "ts", "datetime", "dt", "ds"}
        for col in df.columns:
            if any(kw in col.lower() for kw in keywords):
                return col
        # Fallback: first column that Pandas can parse as datetime
        for col in df.columns:
            try:
                sample = df[col].dropna().head(5)
                pd.to_datetime(sample)
                return col
            except Exception:
                continue
        return None

    def _cast_numerics(
        self, df: pd.DataFrame, exclude: list[str]
    ) -> pd.DataFrame:
        for col in df.columns:
            if col in exclude:
                continue
            try:
                converted = pd.to_numeric(df[col], errors="raise")
                df[col] = converted
            except (ValueError, TypeError):
                pass  # leave non-numeric columns as-is
        return df

    def _validate(self, df: pd.DataFrame, ts_col: Optional[str]) -> None:
        if df.empty:
            raise ValueError("Dataset is empty after cleaning.")
        if ts_col and ts_col in df.columns:
            if df[ts_col].isnull().any():
                raise ValueError("Timestamp column still contains NaT after cleaning.")
