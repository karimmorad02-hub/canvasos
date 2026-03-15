# CanvasOS — Test Suite Documentation

> **Version:** 1.0.0  
> **Last Updated:** March 2026  
> **Maintainers:** Engineering Team

---

## Table of Contents

1. [Architecture Overview](#architecture-overview)
2. [Test Pyramid](#test-pyramid)
3. [Backend Tests](#backend-tests)
   - [Test Configuration](#backend-configuration)
   - [Fixtures (conftest.py)](#shared-fixtures)
   - [Unit Tests — Stationarity & Sanitizer](#unit-tests)
   - [E2E API Tests](#e2e-api-tests)
   - [WebSocket Tests](#websocket-tests)
4. [Frontend Tests](#frontend-tests)
   - [Playwright Configuration](#playwright-configuration)
   - [Shared Fixtures](#frontend-fixtures)
   - [E2E UI Specs](#e2e-ui-specs)
5. [Running Tests](#running-tests)
6. [Test Matrix](#test-matrix)
7. [CI Integration](#ci-integration)
8. [Writing New Tests](#writing-new-tests)
9. [Troubleshooting](#troubleshooting)

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────┐
│                          CanvasOS Test Suite                        │
├────────────────────────────┬────────────────────────────────────────┤
│    Backend (pytest)        │         Frontend (Playwright)          │
│                            │                                        │
│  ┌──────────────────────┐  │  ┌──────────────────────────────────┐  │
│  │  Unit Tests           │  │  │  E2E UI Tests                    │  │
│  │  • Stationarity (15)  │  │  │  • Landing page (4)              │  │
│  │  • Data Sanitizer (3) │  │  │  • Upload flow (3)               │  │
│  └──────────────────────┘  │  │  • Bento Grid tiles (8)           │  │
│                            │  │  • Signal Processing (4)          │  │
│  ┌──────────────────────┐  │  │  • Statistical Tests (2)          │  │
│  │  E2E API Tests (46)   │  │  │  • Forecast (2)                  │  │
│  │  • Health (2)         │  │  │  • Live Stream (1)               │  │
│  │  • Ingest (10)        │  │  │  • Error handling (2)            │  │
│  │  • Visualization (6)  │  │  └──────────────────────────────────┘  │
│  │  • Stationarity (4)  │  │                                        │
│  │  • Stat Tests (7)    │  │                                        │
│  │  • Transforms (8)    │  │                                        │
│  │  • Forecast (6)      │  │                                        │
│  │  • Middleware (3)     │  │                                        │
│  └──────────────────────┘  │                                        │
│                            │                                        │
│  ┌──────────────────────┐  │                                        │
│  │  WebSocket Tests (6)  │  │                                        │
│  └──────────────────────┘  │                                        │
└────────────────────────────┴────────────────────────────────────────┘
```

**Total test count:** 99 tests (73 backend + 26 frontend)

---

## Test Pyramid

| Layer           | Framework   | Count | Speed   | Requires Services? |
|-----------------|-------------|------:|---------|-------------------|
| Unit            | pytest      |    18 | < 1 s   | No                |
| API E2E         | pytest/httpx|    46 | ~ 3 s   | No (in-process)   |
| WebSocket E2E   | starlette   |     6 | ~ 1 s   | No (in-process)   |
| **Backend subtotal** |        | **70**|         |                   |
| Frontend E2E    | Playwright  |    26 | ~ 60 s  | Yes (backend + frontend) |
| **Grand total** |             | **99**|         |                   |

---

## Backend Tests

### Backend Configuration

**File:** `backend/pyproject.toml`

```toml
[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]
python_files = ["test_*.py"]
python_classes = ["Test*"]
python_functions = ["test_*"]
```

Key settings:
- **`asyncio_mode = "auto"`** — all `async def test_*` functions auto-detected as async tests
- Tests run using the `httpx.AsyncClient` + `ASGITransport` pattern (no network needed)

**Dependencies:** `pytest`, `pytest-asyncio`, `httpx` (all in `requirements.txt`)

---

### Shared Fixtures

**File:** `backend/tests/conftest.py`

| Fixture | Scope | Description |
|---------|-------|-------------|
| `rng` | session | Seeded `numpy.random.Generator` (seed=42) for deterministic data |
| `seed_csv` | session | 1,000-row single-column CSV bytes (`timestamp`, `value`) |
| `seed_multi_csv` | session | 1,000-row multi-column CSV bytes (`timestamp`, `value`, `temperature`) |
| `client` | function | `httpx.AsyncClient` bound to FastAPI app via `ASGITransport` |
| `dataset_id` | function | Auto-uploaded dataset from `seed_csv`, cleaned up after test |
| `multi_dataset_id` | function | Auto-uploaded multi-column dataset, cleaned up after test |

**Synthetic data characteristics:**
- Trend: `0.003 * t`
- Seasonal: `10.0 * sin(2π t / 168)` (weekly cycle)
- Noise: `N(0, 1.5)`
- 2% missing values injected randomly
- Temperature column (multi): `20.0 + 5.0 * sin(2π t / 8760)` (yearly cycle)

---

### Unit Tests

**File:** `backend/tests/test_stationarity.py`

| Class | Tests | Description |
|-------|------:|-------------|
| `TestAdfTest` | 4 | ADF statistic correctness, white noise stationary, trending non-stationary, short-series fallback |
| `TestKpssTest` | 3 | KPSS statistic correctness, constant series stationary, trending series detection |
| `TestStationarityRunner` | 5 | Full bundle output, health labels, accent colors, conclusion consistency, edge cases |
| `TestDataSanitizer` | 3 | Timestamp normalization, duplicate removal, Excel parse, file type validation, row limits, metadata keys |
| `TestStationarityAPI` | 3 | Endpoint returns full bundle, rejects short series (422), health endpoint (200) |

---

### E2E API Tests

**File:** `backend/tests/test_e2e_api.py`

#### TestHealth (2 tests)
| Test | Endpoint | Validates |
|------|----------|-----------|
| `test_health` | `GET /health` | Returns 200 + `{"status": "ok"}` |
| `test_health_has_uptime` | `GET /health` | Response contains `uptime_seconds` field |

#### TestIngest (10 tests)
| Test | Endpoint | Validates |
|------|----------|-----------|
| `test_upload_csv` | `POST /ingest/upload` | CSV upload returns 201, dataset_id, correct row count |
| `test_upload_with_timestamp_hint` | `POST /ingest/upload` | Timestamp column hint is respected |
| `test_list_datasets` | `GET /ingest/datasets` | Returns 200, valid list |
| `test_uploaded_dataset_in_list` | `GET /ingest/datasets` | Uploaded dataset appears in listing |
| `test_dataset_entry_shape` | `GET /ingest/datasets` | Entry has id, filename, n_rows, n_cols, columns, ts_col |
| `test_reject_txt_file` | `POST /ingest/upload` | Non-CSV/Excel file returns 415 |
| `test_empty_csv_422` | `POST /ingest/upload` | Empty CSV returns 422 |
| `test_missing_file_field_422` | `POST /ingest/upload` | Missing file field returns 422 |
| `test_upload_multi_column_csv` | `POST /ingest/upload` | Multi-column CSV parsed with all columns present |
| `test_dataset_metadata_columns` | `GET /ingest/datasets` | Column list in metadata matches uploaded CSV |

#### TestVisualization (6 tests)
| Test | Endpoint | Validates |
|------|----------|-----------|
| `test_time_plot` | `POST /analytics/visualization` | Returns 200, line chart with series data |
| `test_seasonal_decompose` | `POST /analytics/visualization` | Sub-charts for trend, seasonal, residual |
| `test_acf_pacf` | `POST /analytics/visualization` | ACF/PACF lags returned (0–40 by default) |
| `test_unknown_chart_type_400` | `POST /analytics/visualization` | Invalid chart type returns 400 |
| `test_multivariate_time_plot` | `POST /analytics/visualization/multivariate` | Multi-column time plot |
| `test_multivariate_correlation` | `POST /analytics/visualization/multivariate` | Correlation matrix values |

#### TestStationarity (4 tests)
| Test | Endpoint | Validates |
|------|----------|-----------|
| `test_stationarity_bundle` | `POST /analytics/stationarity` | Full bundle with ADF, KPSS, conclusion, health label |
| `test_stationarity_health_labels` | `POST /analytics/stationarity` | Label is one of STATIONARY/NON-STATIONARY/INCONCLUSIVE |
| `test_stationarity_short_series_422` | `POST /analytics/stationarity` | < 10 observations returns 422 |
| `test_stationarity_flat_series` | `POST /analytics/stationarity` | Constant series handled without crash |

#### TestStatTest (7 tests)
| Test | Endpoint | Validates |
|------|----------|-----------|
| `test_adf_test` | `POST /analytics/stat-test` | ADF p-value, test statistic, conclusion |
| `test_kpss_test` | `POST /analytics/stat-test` | KPSS p-value in [0, 1] |
| `test_granger_test` | `POST /analytics/stat-test` | Granger causality with best_lag in extra |
| `test_granger_missing_caused_by_422` | `POST /analytics/stat-test` | Missing caused_by_col returns 422 |
| `test_granger_same_column_422` | `POST /analytics/stat-test` | Same column for both returns 422 |
| `test_invalid_test_type_422` | `POST /analytics/stat-test` | Unknown test name returns 422 |
| `test_missing_dataset_404` | `POST /analytics/stat-test` | Non-existent dataset returns 404 |

#### TestTransform (8 tests)
| Test | Endpoint | Validates |
|------|----------|-----------|
| `test_none_transform` | `POST /analytics/transform` | Identity transform returns same values |
| `test_log_transform` | `POST /analytics/transform` | Log-transformed values + original stats |
| `test_sqrt_transform` | `POST /analytics/transform` | Sqrt-transformed values |
| `test_difference_transform` | `POST /analytics/transform` | Differenced series (n-1 length) |
| `test_box_cox_transform` | `POST /analytics/transform` | Box-Cox with lambda + log-likelihood |
| `test_log_negative_values_error` | `POST /analytics/transform` | Negative values → 422 |
| `test_mismatched_lengths_422` | `POST /analytics/transform` | Timestamps/values length mismatch → 422 |
| `test_transform_preserves_timestamps` | `POST /analytics/transform` | Timestamps preserved in output |

#### TestForecast (6 tests)
| Test | Endpoint | Validates |
|------|----------|-----------|
| `test_xgboost_forecast` | `POST /analytics/forecast` | XGBoost forecast returns predictions + feature importance |
| `test_xgboost_forecast_horizon` | `POST /analytics/forecast` | Forecast series length matches requested horizon |
| `test_forecast_missing_column_422` | `POST /analytics/forecast` | Missing column returns 422 |
| `test_forecast_missing_dataset_404` | `POST /analytics/forecast` | Non-existent dataset returns 404 |
| `test_legacy_forecast` | `POST /analytics/forecast/legacy` | Legacy endpoint returns series with model type |
| `test_legacy_forecast_too_few_obs_422` | `POST /analytics/forecast/legacy` | < 10 observations returns 422 |

#### TestMiddleware (3 tests)
| Test | Endpoint | Validates |
|------|----------|-----------|
| `test_cors_headers` | `OPTIONS /health` | CORS headers present on preflight |
| `test_correlation_id_header` | `GET /health` | `X-Correlation-ID` header in response |
| `test_404_returns_json` | `GET /nonexistent` | 404 response is JSON format |

---

### WebSocket Tests

**File:** `backend/tests/test_e2e_websocket.py`

| Test | Validates |
|------|-----------|
| `test_stream_lifecycle` | Full chunk → done lifecycle, proper JSON messages |
| `test_missing_dataset_error` | Non-existent dataset returns error frame |
| `test_missing_column_error` | Missing column returns error frame |
| `test_pause_resume` | Pause/resume commands control streaming |
| `test_cursor_increments` | Each chunk has incrementing cursor value |
| `test_total_points` | Total streamed points matches dataset size |

---

## Frontend Tests

### Playwright Configuration

**File:** `frontend/playwright.config.ts`

| Setting | Value |
|---------|-------|
| `testDir` | `./e2e` |
| `baseURL` | `http://127.0.0.1:3001` |
| `workers` | 1 (sequential — tests share state) |
| `timeout` | 60,000 ms |
| `retries` | 0 (local) / 1 (CI) |
| `browser` | Chromium only |
| `screenshot` | On failure |
| `video` | Retain on failure |
| `trace` | On first retry |

---

### Frontend Fixtures

**File:** `frontend/e2e/fixtures.ts`

| Fixture / Helper | Description |
|-------------------|-------------|
| `csvPath` | Temp file with 500-row synthetic CSV (timestamp, value, temperature) |
| `uploadAndWait(page)` | Waits for "Ingested successfully" badge (30s timeout) |
| `generateTestCSV(rows)` | Generates deterministic CSV with sine-wave data |

---

### E2E UI Specs

**File:** `frontend/e2e/canvasos.spec.ts`

| Section | Tests | What It Covers |
|---------|------:|----------------|
| Landing Page | 4 | Header, version badge, upload panel, empty state, timestamp hint |
| Dataset Upload | 3 | CSV upload via file chooser, ingest summary, column picker, auto-fill timestamp |
| Bento Grid Tiles | 8 | All 8 tiles render after upload (Health, Time Plot, Seasonal, ACF/PACF, Signal, Stats, Forecast, Multivariate) |
| Signal Processing | 4 | Log, Sqrt, Box-Cox, Difference transform buttons and apply |
| Statistical Tests | 2 | ADF and KPSS test execution and result display |
| Forecast | 2 | XGBoost forecast execution, chart rendering, feature importance |
| Live Stream | 1 | Point count display after upload |
| Error Handling | 2 | No console errors on load, no unhandled exceptions after upload |

---

## Running Tests

### Quick Start

```bash
# All tests (backend + frontend)
./scripts/run_tests.sh

# Backend only (no running services needed)
./scripts/run_tests.sh backend

# Frontend only (requires running backend + frontend)
./scripts/run_tests.sh frontend
```

### Backend Tests (Detailed)

```bash
cd backend

# All backend tests
python -m pytest tests/ -v

# Just unit tests
python -m pytest tests/test_stationarity.py -v

# Just API E2E tests
python -m pytest tests/test_e2e_api.py -v

# Just WebSocket tests
python -m pytest tests/test_e2e_websocket.py -v

# Specific test class
python -m pytest tests/test_e2e_api.py::TestForecast -v

# Specific test
python -m pytest tests/test_e2e_api.py::TestForecast::test_xgboost_forecast -v

# With coverage
python -m pytest tests/ -v --cov=app --cov-report=html
```

### Frontend Tests (Detailed)

**Prerequisites:** Backend on `:4001` and frontend on `:3001` must be running.

```bash
cd frontend

# Run all E2E tests
npm run test:e2e

# Run with browser visible
npm run test:e2e:headed

# Open HTML report after run
npm run test:e2e:report

# Run specific test file
npx playwright test e2e/canvasos.spec.ts

# Run specific describe block
npx playwright test -g "Forecast"

# Debug mode (step through tests)
npx playwright test --debug
```

---

## Test Matrix

### Endpoint Coverage

| Endpoint | Method | Unit | API E2E | WS E2E | UI E2E |
|----------|--------|:----:|:-------:|:------:|:------:|
| `/health` | GET | ✓ | ✓ | — | — |
| `/api/v1/ingest/upload` | POST | — | ✓ | — | ✓ |
| `/api/v1/ingest/datasets` | GET | — | ✓ | — | — |
| `/api/v1/analytics/stationarity` | POST | ✓ | ✓ | — | ✓ |
| `/api/v1/analytics/visualization` | POST | — | ✓ | — | ✓ |
| `/api/v1/analytics/visualization/multivariate` | POST | — | ✓ | — | ✓ |
| `/api/v1/analytics/stat-test` | POST | — | ✓ | — | ✓ |
| `/api/v1/analytics/transform` | POST | — | ✓ | — | ✓ |
| `/api/v1/analytics/forecast` | POST | — | ✓ | — | ✓ |
| `/api/v1/analytics/forecast/legacy` | POST | — | ✓ | — | — |
| `/api/v1/ws/stream/{dataset_id}` | WS | — | — | ✓ | ✓ |

### Error Code Coverage

| HTTP Code | Meaning | Tested In |
|-----------|---------|-----------|
| 200 | OK | All happy-path tests |
| 201 | Created | Upload tests |
| 400 | Bad Request | Unknown chart type |
| 404 | Not Found | Missing dataset |
| 415 | Unsupported Media | Non-CSV upload |
| 422 | Validation Error | Short series, missing params, type mismatches |
| 500 | Server Error | Unhandled exceptions (middleware test) |

---

## CI Integration

### GitHub Actions Example

```yaml
name: CanvasOS Tests
on: [push, pull_request]

jobs:
  backend:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.10"
      - name: Install dependencies
        run: cd backend && pip install -r requirements.txt
      - name: Run backend tests
        run: cd backend && python -m pytest tests/ -v --tb=short

  frontend-e2e:
    runs-on: ubuntu-latest
    needs: backend  # Only run if backend tests pass
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.10"
      - uses: actions/setup-node@v4
        with:
          node-version: "20"
      - name: Install backend
        run: cd backend && pip install -r requirements.txt
      - name: Install frontend
        run: cd frontend && npm ci && npx playwright install --with-deps chromium
      - name: Start backend
        run: cd backend && uvicorn main:app --host 0.0.0.0 --port 4001 &
      - name: Start frontend
        run: cd frontend && npm run dev -- -p 3001 &
      - name: Wait for services
        run: |
          for i in $(seq 1 30); do
            curl -sf http://127.0.0.1:4001/health && curl -sf http://127.0.0.1:3001 && break
            sleep 2
          done
      - name: Run Playwright tests
        run: cd frontend && npx playwright test
      - uses: actions/upload-artifact@v4
        if: failure()
        with:
          name: playwright-report
          path: frontend/playwright-report/
```

---

## Writing New Tests

### Adding a Backend API Test

1. Add your test to the appropriate `Test*` class in `test_e2e_api.py`
2. Use the `client` fixture for HTTP calls, `dataset_id` / `multi_dataset_id` for pre-uploaded data
3. Follow the naming convention: `test_<feature>_<scenario>`

```python
class TestVisualization:
    async def test_histogram_chart(self, client: AsyncClient, dataset_id: str):
        resp = await client.post("/api/v1/analytics/visualization", json={
            "dataset_id": dataset_id,
            "column": "value",
            "chart_type": "histogram",
        })
        assert resp.status_code == 200
        body = resp.json()
        assert "bins" in body
```

### Adding a Frontend E2E Test

1. Add to the appropriate `test.describe()` block in `canvasos.spec.ts`
2. Use `csvPath` fixture for file upload, `uploadAndWait()` for post-upload assertions
3. Use generous timeouts for async operations (data processing, chart rendering)

```typescript
test("new tile renders correctly", async ({ page, csvPath }) => {
  await page.goto("/");
  const fc = page.waitForEvent("filechooser");
  await page.getByText("Drop CSV / Excel or click to browse").click();
  (await fc).setFiles(csvPath);
  await expect(page.getByText("Ingested successfully")).toBeVisible({ timeout: 30_000 });

  await expect(page.getByText("My New Tile")).toBeVisible({ timeout: 15_000 });
});
```

---

## Troubleshooting

| Problem | Solution |
|---------|----------|
| `AsyncClient.__init__() got an unexpected keyword argument 'app'` | Use `ASGITransport(app=app)` pattern. See `conftest.py`. |
| `PydanticSerializationError: numpy.int64` | Cast numpy types to native Python: `int(value)`, `float(value)` |
| Backend tests hang | Check for `await` on blocking I/O; run with `--timeout` flag |
| Playwright "Target page, context or browser has been closed" | Increase `timeout` in `playwright.config.ts` |
| Frontend E2E flaky on CI | Increase `await page.waitForTimeout()` or use explicit `toBeVisible` assertions |
| WebSocket test times out | Ensure `DATASET_REGISTRY` is populated before connecting |
| `ModuleNotFoundError: No module named 'main'` | Run pytest from `backend/` directory (pyproject.toml sets correct path) |
| CORS errors in Playwright | Backend must allow `http://127.0.0.1:3001` origin |

---

## File Inventory

```
backend/
  tests/
    __init__.py
    conftest.py               ← Shared fixtures (client, seed data, cleanup)
    test_stationarity.py      ← 18 unit tests (stationarity, sanitizer, API)
    test_e2e_api.py           ← 46 API endpoint tests (8 test classes)
    test_e2e_websocket.py     ← 6 WebSocket protocol tests

frontend/
  playwright.config.ts        ← Playwright E2E configuration
  e2e/
    fixtures.ts               ← CSV generator, upload helper, extended test fixture
    canvasos.spec.ts          ← 26 UI E2E tests (8 describe blocks)

scripts/
  run_tests.sh                ← Unified test runner (backend + frontend)
```
