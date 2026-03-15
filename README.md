# CanvasOS – Time-Series Analytical Engine

> Edge-first, real-time time-series analytics platform with a Bento Grid UI, statistical diagnostics, signal-processing plugins, and foundation-model forecasting.

---

## Architecture

```
┌──────────────────────────────────────────────────────────────────────────────┐
│  Frontend  (Next.js 15 · Bento Grid · WebSocket · SWR)     http://localhost:3000 │
└──────────────────────────┬───────────────────────────────────────────────────┘
                           │  REST / WebSocket
┌──────────────────────────▼───────────────────────────────────────────────────┐
│  FastAPI Analytical Engine                                http://localhost:4001 │
│  ├── DataSanitizer     CSV/Excel → clean DataFrame                            │
│  ├── StationarityService  ADF + KPSS two-test consensus                       │
│  ├── VisualizationService  TimePlot · SeasonalDecompose · ACF/PACF            │
│  ├── SignalProcessingService  Log · Sqrt · Box-Cox · Difference               │
│  ├── ForecastService  XGBoost multivariate · TimeGPT · Seasonal-Naïve        │
│  └── WebSocket streamer                                                       │
└──────────────────────────────────────────────────────────────────────────────┘
```

---

## Prerequisites

| Tool | Version | Check |
|------|---------|-------|
| **Python** | 3.10+ | `python3 --version` |
| **Node.js** | 18+ | `node --version` |
| **npm** | 9+ | `npm --version` |
| **pip** | latest | `pip --version` |

> Docker is **not required** for local development. See [Docker Compose](#docker-compose-full-stack) below for the containerized setup.

---

## Quick Start (Local Development)

### 1. Install backend dependencies

```bash
cd backend
pip install -r requirements.txt
```

### 2. Start the backend

```bash
cd backend
uvicorn main:app --host 127.0.0.1 --port 4001 --reload
```

Verify it's running:
```bash
curl http://localhost:4001/health
# → {"status":"ok","service":"canvasos-api","version":"1.0.0"}
```

API docs: **http://localhost:4001/api/docs**

### 3. Set up the frontend environment

```bash
cd frontend
cp .env.local.example .env.local   # only needed the first time
```

The default `.env.local` points the frontend at the backend:
```dotenv
NEXT_PUBLIC_API_URL=http://localhost:4001
NEXT_PUBLIC_WS_URL=ws://localhost:4001
```

### 4. Install frontend dependencies & start

```bash
cd frontend
npm install
npm run dev
```

Open **http://localhost:3000** in your browser.

### 5. (Optional) Seed sample data

With both services running, generate a synthetic dataset:
```bash
cd backend
python scripts/seed_data.py --rows 10000
```

---

## Docker Compose (Full Stack)

> Spins up the API, Nginx reverse-proxy, TimescaleDB, and Redis in containers.
> Requires **Docker Desktop** running.

```bash
# 1. Copy env files (if not done yet)
cp backend/.env.example backend/.env
cp frontend/.env.local.example frontend/.env.local

# 2. For Docker, point the frontend at Nginx instead of the direct API:
#    Edit frontend/.env.local and swap the comments:
#      NEXT_PUBLIC_API_URL=http://localhost:8082
#      NEXT_PUBLIC_WS_URL=ws://localhost:8082

# 3. Build & start
docker compose up --build
```

| Service | Host Port | Description |
|---------|-----------|-------------|
| FastAPI | **4001** | Analytical engine (direct) |
| Nginx   | **8082** / **8443** | L7 reverse proxy with rate limiting |
| TimescaleDB | **5433** | Time-series hypertable |
| Redis | **6380** | Rate limiting / pub-sub |

---

## Backend API

### `POST /api/v1/ingest/upload`
Upload a CSV/Excel file. Returns a `dataset_id` used in all downstream calls.

### `POST /api/v1/analytics/visualization`
Returns chart data for Time Plot, Seasonal Decomposition, and ACF/PACF Correlograms.

### `POST /api/v1/analytics/visualization/multivariate`
Multi-column time plot or correlation matrix.

### `POST /api/v1/analytics/stationarity`
ADF/KPSS two-test consensus on a raw value array.

### `POST /api/v1/analytics/stat-test`
Run ADF, KPSS, or Granger causality on a dataset column.

### `POST /api/v1/analytics/transform`
Apply a signal-processing plugin: `log` · `sqrt` · `box_cox` · `difference`

### `POST /api/v1/analytics/forecast`
Multivariate XGBoost forecasting or univariate TimeGPT with probabilistic intervals.

### `WS /ws/stream/{dataset_id}`
Real-time streaming of ingested dataset rows.
Client commands: `{ "command": "pause" | "resume" | "reset" }`

---

## Running Tests

### Backend (no running services needed)

```bash
cd backend
python -m pytest tests/ -v
```

### Frontend E2E (requires running backend + frontend)

```bash
cd frontend
npm run test:e2e           # headless
npm run test:e2e:headed    # visible browser
npm run test:e2e:report    # open HTML report
```

### All at once

```bash
./scripts/run_tests.sh             # backend + frontend
./scripts/run_tests.sh backend     # backend only
./scripts/run_tests.sh frontend    # frontend only
```

See [TEST_SUITE.md](TEST_SUITE.md) for detailed test documentation.

---

## Bento Grid Tiles

| Tile | Description |
|------|-------------|
| **System Health** | ADF/KPSS conclusion with green/red accent |
| **Live Stream** | WebSocket real-time area chart with pause/resume |
| **Time Plot** | Rolling mean + 1σ band overlay |
| **Seasonal Decompose** | 3-panel trend / seasonal / residual |
| **ACF/PACF** | Correlogram bar charts with 95% CI |
| **Signal Processing** | Transform plugin with before/after stat comparison |
| **Statistical Tests** | ADF / KPSS / Granger causality panel |
| **Forecast** | XGBoost forecast with prediction intervals + feature importance |
| **Multivariate** | Multi-column time plot + correlation matrix |

---

## Technology Stack

| Layer | Technology |
|-------|-----------|
| Frontend | Next.js 15, React 19, Tailwind CSS, Recharts, SWR, Zustand |
| Backend | FastAPI, Uvicorn, Pydantic v2 |
| Analytics | Pandas 2.x, NumPy, SciPy, Statsmodels, scikit-learn, XGBoost |
| Forecasting | XGBoost multivariate, Nixtla TimeGPT, Seasonal-Naïve fallback |
| Infra (optional) | Docker Compose, Nginx, TimescaleDB, Redis |
