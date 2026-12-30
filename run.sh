#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
NEW_PYTHON="${LOANMIG_NEW_PYTHON:-python}"
LEGACY_PYTHON="${LOANMIG_LEGACY_PYTHON:-python}"
NODE_BIN="${LOANMIG_NODE:-node}"
NODE_DIR="$(cd "$(dirname "$NODE_BIN")" && pwd)"

if [[ -z "${PGPASSWORD:-}" && -n "${LOANMIG_PGPASSWORD_FILE:-}" ]]; then
  PGPASSWORD="$(tr -d '\r\n' < "${LOANMIG_PGPASSWORD_FILE}")"
  export PGPASSWORD
fi
if [[ -z "${PGPASSWORD:-}" ]]; then
  echo "PGPASSWORD is required (or set LOANMIG_PGPASSWORD_FILE)" >&2
  exit 2
fi
export PGHOST="${PGHOST:-127.0.0.1}"
export PGPORT="${PGPORT:-5433}"
export PGUSER="${PGUSER:-postgres}"
export LOANMIG_TODAY="${LOANMIG_TODAY:-2026-12-29}"
export LOANMIG_LEGACY_BASE_URL="${LOANMIG_LEGACY_BASE_URL:-http://127.0.0.1:9003}"
export LOANMIG_NEW_BASE_URL="${LOANMIG_NEW_BASE_URL:-http://127.0.0.1:8231}"
export LOANMIG_LOG_FILE="${LOANMIG_LOG_FILE:-$ROOT/loanmig/new_fastapi/backend/loanmig-new.log}"
export LOANMIG_ALERT_LOG="${LOANMIG_ALERT_LOG:-$ROOT/loanmig/new_fastapi/backend/dualrun-alert.log}"
export PATH="$NODE_DIR:$PATH"
export PYTHONPATH="$ROOT/loanmig"

echo "== versions =="
"$LEGACY_PYTHON" --version
"$NEW_PYTHON" --version
"$NODE_BIN" --version

"$NEW_PYTHON" "$ROOT/loanmig/scripts/prepare_db.py" \
  --database loanmig_legacy --database loanmig_new

echo "== seed legacy =="
( cd "$ROOT/loanmig" && "$LEGACY_PYTHON" -m legacy_flask.seed )

echo "== seed new =="
"$NEW_PYTHON" "$ROOT/loanmig/scripts/seed_new.py"

LOG_DIR="${LOANMIG_RUN_LOG_DIR:-$ROOT/.run}"
mkdir -p "$LOG_DIR"
LEGACY_PID=""
NEW_PID=""
cleanup() {
  set +e
  [[ -n "$NEW_PID" ]] && kill "$NEW_PID" 2>/dev/null
  [[ -n "$LEGACY_PID" ]] && kill "$LEGACY_PID" 2>/dev/null
  wait 2>/dev/null
}
trap cleanup EXIT

echo "== start legacy 9003 =="
(
  cd "$ROOT/loanmig"
  PYTHONPATH="$ROOT/loanmig" "$LEGACY_PYTHON" -m flask \
    --app legacy_flask.wsgi:app run --host 127.0.0.1 --port 9003 --no-reload
) > "$LOG_DIR/legacy-service.log" 2>&1 &
LEGACY_PID=$!

echo "== start new 8231 =="
(
  cd "$ROOT/loanmig/new_fastapi/backend"
  "$NEW_PYTHON" -m uvicorn app.main:app --host 127.0.0.1 --port 8231 --log-level warning
) > "$LOG_DIR/new-service.log" 2>&1 &
NEW_PID=$!

"$NEW_PYTHON" "$ROOT/loanmig/scripts/wait_health.py" \
  "$LOANMIG_LEGACY_BASE_URL/health" "$LOANMIG_NEW_BASE_URL/health"

echo "== frontend install =="
(
  cd "$ROOT/loanmig/new_fastapi/frontend"
  if [[ -d node_modules ]]; then
    echo "frontend dependencies already present"
  elif [[ -f package-lock.json ]]; then
    "$NODE_BIN" "$NODE_DIR/node_modules/npm/bin/npm-cli.js" ci --no-audit --no-fund
  else
    "$NODE_BIN" "$NODE_DIR/node_modules/npm/bin/npm-cli.js" install --no-audit --no-fund
  fi
)

echo "== verifier (32 cases) =="
cd "$ROOT"
"$NEW_PYTHON" -m pytest -q verifier
