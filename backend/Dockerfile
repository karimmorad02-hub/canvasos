# ─── Base ────────────────────────────────────────────────────────────────────
FROM python:3.12-slim AS base
WORKDIR /app

# System deps for scipy / statsmodels / psycopg2
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

# ─── Dependencies ─────────────────────────────────────────────────────────────
FROM base AS deps
COPY requirements.txt .
RUN pip install --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

# ─── Runtime ──────────────────────────────────────────────────────────────────
FROM deps AS runtime
COPY . .

# Non-root user for security
RUN addgroup --gid 1001 canvasos \
    && adduser --uid 1001 --gid 1001 --disabled-password --gecos "" canvasos \
    && chown -R canvasos:canvasos /app

USER canvasos

EXPOSE 4000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "4000", \
     "--workers", "4", "--loop", "uvloop", "--log-level", "info"]
