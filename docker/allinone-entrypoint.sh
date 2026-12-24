#!/usr/bin/env bash
set -euo pipefail

mkdir -p /data /data/wiki

# Generate and persist APP_SECRET_KEY in /data/.secret_key if not provided
if [ -z "${APP_SECRET_KEY:-}" ]; then
  SECRET_FILE="/data/.secret_key"
  if [ ! -f "$SECRET_FILE" ]; then
    python3 -c "import secrets; print(secrets.token_hex(32))" > "$SECRET_FILE"
    chmod 600 "$SECRET_FILE"
  fi
  APP_SECRET_KEY="$(cat "$SECRET_FILE")"
  export APP_SECRET_KEY
fi

export DATABASE_URL="${DATABASE_URL:-sqlite:////data/itera.db}"
export ITERA_API_URL="${ITERA_API_URL-}"
export WIKI_STORAGE_BACKEND="${WIKI_STORAGE_BACKEND:-local}"
export WIKI_LOCAL_DIR="${WIKI_LOCAL_DIR:-/data/wiki}"
export CORS_ORIGINS="${CORS_ORIGINS:-http://localhost:3000,http://127.0.0.1:3000}"
export FRONTEND_URL="${FRONTEND_URL:-http://localhost:3000}"

# Run database migrations
cd /app/backend
DATABASE_URL="${MIGRATION_DATABASE_URL:-$DATABASE_URL}" alembic upgrade head

SHUTTING_DOWN=0
BACKEND_PID=""
FRONTEND_PID=""
NGINX_PID=""

shutdown() {
  if [ "$SHUTTING_DOWN" -eq 1 ]; then
    return
  fi
  SHUTTING_DOWN=1
  echo "Shutting down Itera services..."
  for pid in "$NGINX_PID" "$FRONTEND_PID" "$BACKEND_PID"; do
    if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
      kill -TERM "$pid" 2>/dev/null || true
    fi
  done
  wait 2>/dev/null || true
}

trap 'shutdown; exit 0' SIGTERM SIGINT

# Start FastAPI backend
cd /app/backend
uvicorn app.main:app --host 127.0.0.1 --port 8000 &
BACKEND_PID=$!

# Start Next.js standalone frontend
cd /app/frontend
PORT=3001 HOSTNAME=127.0.0.1 node server.js &
FRONTEND_PID=$!

# Start nginx reverse proxy on port 3000
nginx -g "daemon off;" &
NGINX_PID=$!

# Wait for any child process to exit; if one crashes unexpectedly, stop the rest and fail
wait -n "$BACKEND_PID" "$FRONTEND_PID" "$NGINX_PID"
EXIT_CODE=$?

if [ "$SHUTTING_DOWN" -eq 0 ]; then
  echo "A critical process exited unexpectedly (code $EXIT_CODE); stopping remaining services..." >&2
  shutdown
  exit "${EXIT_CODE:-1}"
fi
