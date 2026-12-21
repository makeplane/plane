#!/usr/bin/env bash
# Start the Taskika backend natively (Django API on 8050), the web frontend (on 8051) and admin frontend (on 3001).
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
API_DIR="$ROOT_DIR/apps/api"
WEB_DIR="$ROOT_DIR/apps/web"
ADMIN_DIR="$ROOT_DIR/apps/admin"
VENV="$API_DIR/.venv"
ENV_FILE="$API_DIR/.env"
RUN_DIR="$ROOT_DIR/.run"
LOG_DIR="$ROOT_DIR/logs"
API_PID_FILE="$RUN_DIR/api.pid"
WEB_PID_FILE="$RUN_DIR/web.pid"
ADMIN_PID_FILE="$RUN_DIR/admin.pid"
API_PORT="${API_PORT:-${PORT:-8050}}"
WEB_PORT="${WEB_PORT:-8051}"
ADMIN_PORT="${ADMIN_PORT:-3001}"

mkdir -p "$RUN_DIR" "$LOG_DIR"

# Bootstrap the API env file from the example on first run.
if [ ! -f "$ENV_FILE" ]; then
  cp "$API_DIR/.env.example" "$ENV_FILE"
  SECRET_KEY="$(LC_ALL=C tr -dc 'a-z0-9' < /dev/urandom | head -c50 || true)"
  printf '\nSECRET_KEY="%s"\n' "$SECRET_KEY" >> "$ENV_FILE"
  echo "Created $ENV_FILE from .env.example"
fi

set -a
# shellcheck disable=SC1090
. "$ENV_FILE"
set +a

POSTGRES_HOST="${POSTGRES_HOST:-localhost}"
POSTGRES_PORT="${POSTGRES_PORT:-5432}"
POSTGRES_USER="${POSTGRES_USER:-plane}"
POSTGRES_PASSWORD="${POSTGRES_PASSWORD:-plane}"
POSTGRES_DB="${POSTGRES_DB:-plane}"
REDIS_HOST="${REDIS_HOST:-localhost}"
REDIS_PORT="${REDIS_PORT:-6379}"

# Pick the local Postgres port that is actually accepting connections.
if command -v pg_isready >/dev/null 2>&1 && ! pg_isready -h "$POSTGRES_HOST" -p "$POSTGRES_PORT" >/dev/null 2>&1; then
  for candidate in 5433 5432; do
    if pg_isready -h "$POSTGRES_HOST" -p "$candidate" >/dev/null 2>&1; then
      POSTGRES_PORT="$candidate"
      break
    fi
  done
fi
export POSTGRES_HOST POSTGRES_PORT POSTGRES_USER POSTGRES_PASSWORD POSTGRES_DB
export DATABASE_URL="postgresql://${POSTGRES_USER}:${POSTGRES_PASSWORD}@${POSTGRES_HOST}:${POSTGRES_PORT}/${POSTGRES_DB}"
export TZ="${TASKIKA_TIME_ZONE:-Africa/Dar_es_Salaam}"
FRONTEND_URL="http://localhost:${WEB_PORT}"
ADMIN_URL="http://localhost:${ADMIN_PORT}"

ensure_postgres() {
  if ! command -v pg_isready >/dev/null 2>&1; then
    echo "WARNING: pg_isready not found; assuming Postgres is available." >&2
    return 0
  fi
  if ! pg_isready -h "$POSTGRES_HOST" -p "$POSTGRES_PORT" >/dev/null 2>&1; then
    echo "Postgres is not running on $POSTGRES_HOST:$POSTGRES_PORT, attempting to start it..."
    if command -v brew >/dev/null 2>&1; then
      for svc in postgresql@16 postgresql@15 postgresql@17 postgresql; do
        if brew services list 2>/dev/null | awk '{print $1}' | grep -qx "$svc"; then
          brew services start "$svc" >/dev/null 2>&1 || true
          break
        fi
      done
    fi
    for _ in $(seq 1 20); do
      pg_isready -h "$POSTGRES_HOST" -p "$POSTGRES_PORT" >/dev/null 2>&1 && break
      sleep 1
    done
  fi
  if ! pg_isready -h "$POSTGRES_HOST" -p "$POSTGRES_PORT" >/dev/null 2>&1; then
    echo "ERROR: Postgres is not reachable on $POSTGRES_HOST:$POSTGRES_PORT." >&2
    exit 1
  fi
}

ensure_postgres_role_and_db() {
  if command -v psql >/dev/null 2>&1; then
    if ! PGPASSWORD="$POSTGRES_PASSWORD" psql -h "$POSTGRES_HOST" -p "$POSTGRES_PORT" \
      -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT 1" >/dev/null 2>&1; then
      echo "Ensuring Postgres role '$POSTGRES_USER' and database '$POSTGRES_DB' exist..."
      psql -h "$POSTGRES_HOST" -p "$POSTGRES_PORT" -d postgres -v ON_ERROR_STOP=1 >/dev/null 2>&1 <<SQL || true
DO \$\$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '$POSTGRES_USER') THEN
    CREATE ROLE "$POSTGRES_USER" LOGIN PASSWORD '$POSTGRES_PASSWORD' CREATEDB;
  END IF;
END \$\$;
SQL
      if ! psql -h "$POSTGRES_HOST" -p "$POSTGRES_PORT" -d postgres -tAc \
        "SELECT 1 FROM pg_database WHERE datname = '$POSTGRES_DB'" 2>/dev/null | grep -q 1; then
        createdb -h "$POSTGRES_HOST" -p "$POSTGRES_PORT" -O "$POSTGRES_USER" "$POSTGRES_DB" >/dev/null 2>&1 || true
      fi
    fi
  fi
}

ensure_redis() {
  if command -v redis-cli >/dev/null 2>&1 && redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" ping >/dev/null 2>&1; then
    return 0
  fi
  echo "Redis is not running on $REDIS_HOST:$REDIS_PORT, attempting to start it..."
  if command -v redis-server >/dev/null 2>&1; then
    redis-server --daemonize yes --port "$REDIS_PORT" >/dev/null 2>&1 || true
    sleep 1
  fi
  if ! redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" ping >/dev/null 2>&1; then
    echo "ERROR: Redis is not reachable on $REDIS_HOST:$REDIS_PORT." >&2
    exit 1
  fi
}

ensure_venv() {
  if [ ! -x "$VENV/bin/python" ]; then
    echo "Creating Python virtual environment..."
    local py=""
    for candidate in python3.12 /opt/homebrew/bin/python3.12 /usr/local/bin/python3.12; do
      if command -v "$candidate" >/dev/null 2>&1; then
        py="$(command -v "$candidate")"
        break
      fi
    done
    if [ -z "$py" ] && command -v uv >/dev/null 2>&1; then
      py="$(cd /tmp && uv python find 3.12 2>/dev/null || true)"
      if [ -z "$py" ]; then
        (cd /tmp && uv python install 3.12 >/dev/null 2>&1) || true
        py="$(cd /tmp && uv python find 3.12 2>/dev/null || true)"
      fi
    fi
    if [ -z "$py" ]; then
      echo "ERROR: Python 3.12 is required (set up python3.12 or install uv)." >&2
      exit 1
    fi
    "$py" -m venv "$VENV"
  fi

  if ! "$VENV/bin/python" -c "import django" >/dev/null 2>&1; then
    echo "Installing Python dependencies from requirements.txt..."
    if command -v uv >/dev/null 2>&1; then
      (cd "$ROOT_DIR" && uv pip install --python "$VENV/bin/python" -r "$ROOT_DIR/requirements.txt")
    else
      "$VENV/bin/python" -m ensurepip --upgrade >/dev/null 2>&1 || true
      "$VENV/bin/python" -m pip install -r "$ROOT_DIR/requirements.txt"
    fi
  fi
}

resolve_pnpm() {
  if command -v pnpm >/dev/null 2>&1; then
    command -v pnpm
    return 0
  fi
  local prefix=""
  if command -v npm >/dev/null 2>&1; then
    prefix="$(npm prefix -g 2>/dev/null || true)"
    if [ -n "$prefix" ] && [ -x "$prefix/bin/pnpm" ]; then
      echo "$prefix/bin/pnpm"
      return 0
    fi
    echo "Installing pnpm..." >&2
    npm install -g pnpm@11.10.0 >/dev/null 2>&1 || npm install -g pnpm >/dev/null 2>&1 || true
    prefix="$(npm prefix -g 2>/dev/null || true)"
    if [ -n "$prefix" ] && [ -x "$prefix/bin/pnpm" ]; then
      echo "$prefix/bin/pnpm"
      return 0
    fi
  fi
  echo "ERROR: pnpm could not be found or installed (Node.js >= 22 is required)." >&2
  return 1
}

ensure_web_deps() {
  if [ ! -f "$WEB_DIR/.env" ]; then
    cp "$WEB_DIR/.env.example" "$WEB_DIR/.env"
  fi
  # Keep the frontend pointed at the local API and at its own port.
  if grep -q '^VITE_API_BASE_URL=' "$WEB_DIR/.env"; then
    sed -i '' "s#^VITE_API_BASE_URL=.*#VITE_API_BASE_URL=\"http://localhost:${API_PORT}\"#" "$WEB_DIR/.env"
  else
    printf 'VITE_API_BASE_URL="http://localhost:%s"\n' "$API_PORT" >> "$WEB_DIR/.env"
  fi
  if ! grep -q '^VITE_WEB_BASE_URL=' "$WEB_DIR/.env"; then
    printf 'VITE_WEB_BASE_URL="%s"\n' "$FRONTEND_URL" >> "$WEB_DIR/.env"
  fi

  if [ ! -d "$ROOT_DIR/node_modules" ] || [ ! -d "$WEB_DIR/node_modules" ]; then
    echo "Installing frontend dependencies with pnpm..."
    (cd "$ROOT_DIR" && "$PNPM" install --frozen-lockfile)
  fi
  if [ ! -d "$ROOT_DIR/packages/constants/dist" ]; then
    echo "Building shared frontend packages..."
    (cd "$ROOT_DIR" && "$PNPM" turbo run build --filter=web^...)
  fi
}


ensure_admin_deps() {
  if [ ! -f "$ADMIN_DIR/.env" ]; then
    cp "$ADMIN_DIR/.env.example" "$ADMIN_DIR/.env"
  fi
  if grep -q '^VITE_API_BASE_URL=' "$ADMIN_DIR/.env"; then
    sed -i '' "s#^VITE_API_BASE_URL=.*#VITE_API_BASE_URL=\"http://localhost:${API_PORT}\"#" "$ADMIN_DIR/.env"
  else
    printf 'VITE_API_BASE_URL="http://localhost:%s"\n' "$API_PORT" >> "$ADMIN_DIR/.env"
  fi
  if grep -q '^VITE_WEB_BASE_URL=' "$ADMIN_DIR/.env"; then
    sed -i '' "s#^VITE_WEB_BASE_URL=.*#VITE_WEB_BASE_URL=\"${FRONTEND_URL}\"#" "$ADMIN_DIR/.env"
  else
    printf 'VITE_WEB_BASE_URL="%s"\n' "$FRONTEND_URL" >> "$ADMIN_DIR/.env"
  fi
  if grep -q '^VITE_ADMIN_BASE_URL=' "$ADMIN_DIR/.env"; then
    sed -i '' "s#^VITE_ADMIN_BASE_URL=.*#VITE_ADMIN_BASE_URL=\"${ADMIN_URL}\"#" "$ADMIN_DIR/.env"
  else
    printf 'VITE_ADMIN_BASE_URL="%s"\n' "$ADMIN_URL" >> "$ADMIN_DIR/.env"
  fi

  if [ ! -d "$ADMIN_DIR/node_modules" ]; then
    echo "Installing frontend dependencies with pnpm..."
    (cd "$ROOT_DIR" && "$PNPM" install --frozen-lockfile)
  fi
  if [ ! -d "$ROOT_DIR/packages/constants/dist" ]; then
    echo "Building shared frontend packages..."
    (cd "$ROOT_DIR" && "$PNPM" turbo run build --filter=web^...)
  fi
}

# --- Backend ---
if [ -f "$API_PID_FILE" ] && kill -0 "$(cat "$API_PID_FILE")" 2>/dev/null; then
  echo "Taskika API is already running (pid $(cat "$API_PID_FILE")) on port $API_PORT."
else
  rm -f "$API_PID_FILE"
  ensure_postgres
  ensure_postgres_role_and_db
  ensure_redis
  ensure_venv

  cd "$API_DIR"
  echo "Running database migrations..."
  "$VENV/bin/python" manage.py migrate --noinput --settings=plane.settings.local >/dev/null
  "$VENV/bin/python" manage.py configure_instance --settings=plane.settings.local >/dev/null 2>&1 || true
  "$VENV/bin/python" manage.py shell -c "
from django.utils import timezone
import secrets
from plane.license.models import Instance
if not Instance.objects.exists():
    Instance.objects.create(instance_name='Taskika Community Edition', instance_id=secrets.token_hex(12), current_version='1.5.2', latest_version='1.5.2', last_checked_at=timezone.now(), edition='PLANE_COMMUNITY')
" --settings=plane.settings.local >/dev/null 2>&1 || true

  echo "Starting Taskika API on http://localhost:${API_PORT} ..."
  nohup "$VENV/bin/python" manage.py runserver "0.0.0.0:${API_PORT}" \
    --settings=plane.settings.local --noreload >"$LOG_DIR/api.log" 2>&1 &
  API_PID=$!
  echo "$API_PID" > "$API_PID_FILE"

  api_ready=0
  for _ in $(seq 1 60); do
    if ! kill -0 "$API_PID" 2>/dev/null; then
      echo "ERROR: Taskika API exited during startup. Last log lines:" >&2
      tail -n 40 "$LOG_DIR/api.log" >&2 || true
      rm -f "$API_PID_FILE"
      exit 1
    fi
    if curl -fsS "http://127.0.0.1:${API_PORT}/" >/dev/null 2>&1; then
      api_ready=1
      break
    fi
    sleep 0.5
  done
  if [ "$api_ready" -ne 1 ]; then
    echo "ERROR: Taskika API did not become healthy in time. Last log lines:" >&2
    tail -n 40 "$LOG_DIR/api.log" >&2 || true
    kill "$API_PID" 2>/dev/null || true
    rm -f "$API_PID_FILE"
    exit 1
  fi
  echo "Taskika API is running at http://localhost:${API_PORT} (pid $API_PID, log: $LOG_DIR/api.log)"
fi

# --- Frontend (web) ---
if [ -f "$WEB_PID_FILE" ] && kill -0 "$(cat "$WEB_PID_FILE")" 2>/dev/null; then
  echo "Taskika web frontend is already running (pid $(cat "$WEB_PID_FILE")) on port $WEB_PORT."
else
  rm -f "$WEB_PID_FILE"
  PNPM="$(resolve_pnpm)"
  export PNPM
  export PATH="$(dirname "$PNPM"):$PATH"
  ensure_web_deps

  echo "Starting Taskika web frontend on ${FRONTEND_URL} ..."
  (
    cd "$WEB_DIR"
    nohup "$PNPM" exec react-router dev --port "$WEB_PORT" >"$LOG_DIR/web.log" 2>&1 &
    echo $! > "$WEB_PID_FILE"
  )
  WEB_PID="$(cat "$WEB_PID_FILE")"

  web_ready=0
  for _ in $(seq 1 120); do
    if ! kill -0 "$WEB_PID" 2>/dev/null; then
      echo "ERROR: Taskika web frontend exited during startup. Last log lines:" >&2
      tail -n 40 "$LOG_DIR/web.log" >&2 || true
      rm -f "$WEB_PID_FILE"
      exit 1
    fi
    if curl -fsS "http://127.0.0.1:${WEB_PORT}/" >/dev/null 2>&1; then
      web_ready=1
      break
    fi
    sleep 0.5
  done
  if [ "$web_ready" -ne 1 ]; then
    echo "ERROR: Taskika web frontend did not become healthy in time. Last log lines:" >&2
    tail -n 40 "$LOG_DIR/web.log" >&2 || true
    rm -f "$WEB_PID_FILE"
    exit 1
  fi
  echo "Taskika web frontend is running at ${FRONTEND_URL} (pid $WEB_PID, log: $LOG_DIR/web.log)"
fi


# --- Frontend (admin / god-mode) ---
if [ -f "$ADMIN_PID_FILE" ] && kill -0 "$(cat "$ADMIN_PID_FILE")" 2>/dev/null; then
  echo "Taskika admin frontend is already running (pid $(cat "$ADMIN_PID_FILE")) on port $ADMIN_PORT."
else
  rm -f "$ADMIN_PID_FILE"
  if [ -z "${PNPM:-}" ]; then
    PNPM="$(resolve_pnpm)"
    export PNPM
    export PATH="$(dirname "$PNPM"):$PATH"
  fi
  ensure_admin_deps

  echo "Starting Taskika admin frontend on ${ADMIN_URL}/sultan ..."
  (
    cd "$ADMIN_DIR"
    nohup "$PNPM" exec react-router dev --port "$ADMIN_PORT" >"$LOG_DIR/admin.log" 2>&1 &
    echo $! > "$ADMIN_PID_FILE"
  )
  ADMIN_PID="$(cat "$ADMIN_PID_FILE")"

  admin_ready=0
  for _ in $(seq 1 120); do
    if ! kill -0 "$ADMIN_PID" 2>/dev/null; then
      echo "ERROR: Taskika admin frontend exited during startup. Last log lines:" >&2
      tail -n 40 "$LOG_DIR/admin.log" >&2 || true
      rm -f "$ADMIN_PID_FILE"
      exit 1
    fi
    if curl -fsS "http://127.0.0.1:${ADMIN_PORT}/sultan/" >/dev/null 2>&1; then
      admin_ready=1
      break
    fi
    sleep 0.5
  done
  if [ "$admin_ready" -ne 1 ]; then
    echo "ERROR: Taskika admin frontend did not become healthy in time. Last log lines:" >&2
    tail -n 40 "$LOG_DIR/admin.log" >&2 || true
    rm -f "$ADMIN_PID_FILE"
    exit 1
  fi
  echo "Taskika admin frontend is running at ${ADMIN_URL}/sultan (pid $ADMIN_PID, log: $LOG_DIR/admin.log)"
fi

echo "Taskika is running: backend http://localhost:${API_PORT} | frontend ${FRONTEND_URL} | admin ${ADMIN_URL}/sultan"
