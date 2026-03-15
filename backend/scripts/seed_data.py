#!/usr/bin/env python3
"""
CanvasOS – Data Seed Script
============================
Generates a synthetic 10,000-row time-series CSV,
cleans it through the DataSanitizer pipeline, and
POSTs it to the running FastAPI service.

Usage:
    python scripts/seed_data.py [--url http://localhost:4000] [--rows 10000]

Requires:
    pip install httpx pandas numpy
"""
from __future__ import annotations

import argparse
import io
import sys
import time
from pathlib import Path

import httpx
import numpy as np
import pandas as pd

# Ensure parent package is importable when running as script
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


# ─── Synthetic data generator ────────────────────────────────────────────────

def generate_synthetic_csv(n_rows: int = 10_000, seed: int = 42) -> bytes:
    """
    Produce a realistic, noisy time-series with:
      • Trend component
      • Seasonal component (yearly + weekly)
      • Random noise
      • ~2% missing values (to exercise interpolation)
      • ~0.5% duplicate timestamps (to exercise dedup)
    """
    rng = np.random.default_rng(seed)

    start = pd.Timestamp("2020-01-01", tz="UTC")
    freq = "1h"
    idx = pd.date_range(start, periods=n_rows, freq=freq, tz="UTC")

    t = np.arange(n_rows)
    trend = 0.003 * t
    yearly = 10.0 * np.sin(2 * np.pi * t / 8_760)   # 8760 h/year
    weekly = 3.0 * np.sin(2 * np.pi * t / 168)       # 168 h/week
    noise = rng.normal(0, 1.5, n_rows)
    values = 100.0 + trend + yearly + weekly + noise

    df = pd.DataFrame({"timestamp": idx, "value": values})

    # Inject a secondary correlated feature
    df["temperature"] = 20 + 5 * np.sin(2 * np.pi * t / 8_760) + rng.normal(0, 0.5, n_rows)

    # Inject ~2% missing values
    missing_idx = rng.choice(n_rows, size=int(n_rows * 0.02), replace=False)
    df.loc[missing_idx, "value"] = np.nan

    # Inject ~0.5% duplicate timestamps
    dup_idx = rng.choice(n_rows, size=int(n_rows * 0.005), replace=False)
    df = pd.concat([df, df.iloc[dup_idx]], ignore_index=True)

    csv_buffer = io.StringIO()
    df.to_csv(csv_buffer, index=False)
    return csv_buffer.getvalue().encode()


# ─── Upload to FastAPI ────────────────────────────────────────────────────────

def seed(base_url: str, n_rows: int) -> None:
    print(f"[seed] Generating {n_rows:,}-row synthetic CSV …")
    csv_bytes = generate_synthetic_csv(n_rows)
    print(f"[seed] CSV size: {len(csv_bytes) / 1024:.1f} KB")

    url = f"{base_url}/api/v1/ingest/upload"
    print(f"[seed] POSTing to {url} …")

    with httpx.Client(timeout=120) as client:
        resp = client.post(
            url,
            files={"file": ("canvasos_seed.csv", csv_bytes, "text/csv")},
            data={
                "timestamp_col": "timestamp",
                "value_col": "value",
                "interpolation_method": "time",
            },
        )

    if resp.status_code == 201:
        data = resp.json()
        print("[seed] ✓ Ingest successful")
        print(f"        dataset_id       : {data['dataset_id']}")
        print(f"        n_rows           : {data['n_rows']:,}")
        print(f"        missing_filled   : {data['missing_filled']}")
        print(f"        duplicates_dropped: {data['duplicates_dropped']}")
        print(f"        timestamp_column : {data['timestamp_column']}")
        print(f"        storage_path     : {data['storage_path']}")
        return data

    else:
        print(f"[seed] ✗ Failed: HTTP {resp.status_code}")
        print(resp.text)
        sys.exit(1)


# ─── Stationarity smoke-test ──────────────────────────────────────────────────

def smoke_test_stationarity(base_url: str, values: list[float]) -> None:
    url = f"{base_url}/api/v1/analytics/stationarity"
    print(f"\n[seed] Running stationarity smoke-test on first 500 values …")
    resp = httpx.post(url, json={"values": values[:500]}, timeout=60)
    if resp.status_code == 200:
        data = resp.json()
        print(f"        conclusion        : {data['conclusion']}")
        print(f"        system_health_label: {data['system_health_label']}")
        print(f"        ADF p-value       : {data['adf']['p_value']:.4f}")
        print(f"        KPSS p-value      : {data['kpss']['p_value']:.4f}")
    else:
        print(f"[seed] ✗ Stationarity test failed: {resp.status_code}")
        print(resp.text)


# ─── Entry point ─────────────────────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="CanvasOS seed script")
    parser.add_argument("--url", default="http://localhost:4001", help="API base URL")
    parser.add_argument("--rows", type=int, default=10_000, help="Number of rows to generate")
    args = parser.parse_args()

    result = seed(args.url, args.rows)
    if result:
        # Also run a smoke-test using the raw synthetic values
        rng = np.random.default_rng(42)
        t = np.arange(500)
        vals = (100 + 0.003 * t + 10 * np.sin(2 * np.pi * t / 365) + rng.normal(0, 1.5, 500)).tolist()
        smoke_test_stationarity(args.url, vals)
