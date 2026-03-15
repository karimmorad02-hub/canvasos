#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# CanvasOS – Unified Test Runner
# ─────────────────────────────────────────────────────────────────────────────
# Usage:
#   ./scripts/run_tests.sh            # Run everything (backend + frontend E2E)
#   ./scripts/run_tests.sh backend    # Backend only
#   ./scripts/run_tests.sh frontend   # Frontend E2E only
# ─────────────────────────────────────────────────────────────────────────────
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BACKEND="$ROOT/backend"
FRONTEND="$ROOT/frontend"
MODE="${1:-all}"

GREEN='\033[0;32m'
RED='\033[0;31m'
CYAN='\033[0;36m'
NC='\033[0m'

banner() { echo -e "\n${CYAN}═══════════════════════════════════════════════${NC}"; echo -e "${CYAN}  $1${NC}"; echo -e "${CYAN}═══════════════════════════════════════════════${NC}\n"; }
ok()     { echo -e "${GREEN}✓ $1${NC}"; }
fail()   { echo -e "${RED}✗ $1${NC}"; }

EXIT_CODE=0

# ── Backend Tests ────────────────────────────────────────────────────────────
run_backend() {
  banner "Backend Tests (pytest)"
  cd "$BACKEND"
  if python -m pytest tests/ -v --tb=short; then
    ok "Backend tests passed"
  else
    fail "Backend tests failed"
    EXIT_CODE=1
  fi
}

# ── Frontend E2E Tests ──────────────────────────────────────────────────────
run_frontend() {
  banner "Frontend E2E Tests (Playwright)"
  cd "$FRONTEND"

  # Verify services are running
  if ! curl -sf http://127.0.0.1:4001/health > /dev/null 2>&1; then
    fail "Backend not running on :4001 – start it first (cd backend && uvicorn main:app --port 4001)"
    EXIT_CODE=1
    return
  fi
  if ! curl -sf http://127.0.0.1:3001 > /dev/null 2>&1; then
    fail "Frontend not running on :3001 – start it first (cd frontend && npm run dev -- -p 3001)"
    EXIT_CODE=1
    return
  fi

  if npx playwright test; then
    ok "Frontend E2E tests passed"
  else
    fail "Frontend E2E tests failed"
    EXIT_CODE=1
  fi
}

# ── Dispatch ─────────────────────────────────────────────────────────────────
case "$MODE" in
  backend)  run_backend ;;
  frontend) run_frontend ;;
  all)      run_backend; run_frontend ;;
  *)        echo "Usage: $0 {backend|frontend|all}"; exit 1 ;;
esac

echo ""
if [ $EXIT_CODE -eq 0 ]; then
  ok "All tests passed!"
else
  fail "Some tests failed. See output above."
fi
exit $EXIT_CODE
