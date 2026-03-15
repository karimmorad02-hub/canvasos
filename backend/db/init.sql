-- TimescaleDB initialisation for CanvasOS
-- Creates the hypertable for time-series telemetry

CREATE EXTENSION IF NOT EXISTS timescaledb;

-- ── Datasets metadata ────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS datasets (
    id            UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    filename      TEXT        NOT NULL,
    n_rows        INTEGER     NOT NULL,
    n_columns     INTEGER     NOT NULL,
    columns       TEXT[]      NOT NULL,
    ts_column     TEXT,
    storage_path  TEXT,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ── Time-series telemetry (hypertable) ───────────────────────────────────────
CREATE TABLE IF NOT EXISTS timeseries (
    dataset_id    UUID        NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    ts            TIMESTAMPTZ NOT NULL,
    column_name   TEXT        NOT NULL,
    value         DOUBLE PRECISION NOT NULL
);

SELECT create_hypertable('timeseries', 'ts', if_not_exists => TRUE);

CREATE INDEX IF NOT EXISTS idx_ts_dataset_col ON timeseries (dataset_id, column_name, ts DESC);

-- ── Stationarity results cache ───────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS stationarity_results (
    id            UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    dataset_id    UUID        NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    column_name   TEXT        NOT NULL,
    conclusion    TEXT        NOT NULL,
    adf_pvalue    DOUBLE PRECISION,
    kpss_pvalue   DOUBLE PRECISION,
    computed_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
