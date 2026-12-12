#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -f ".env" ]; then
  cp .env.example .env
  echo "Created .env from .env.example (review JWT_SECRET before non-local use)."
fi

if [ ! -d ".venv" ]; then
  python3 -m venv .venv
  .venv/bin/pip install -r requirements.txt
fi

echo "[1/4] Validating environment configuration..."
.venv/bin/python -c "from app.config import get_settings; get_settings().validate_startup(); print('Config OK')"

echo "[2/4] Applying database migrations..."
.venv/bin/python -m alembic upgrade head

echo "[3/4] Running self-diagnostics..."
.venv/bin/python -m app.diagnostics

echo "[4/4] Starting The Jane Effect backend on http://127.0.0.1:8000 ..."
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
