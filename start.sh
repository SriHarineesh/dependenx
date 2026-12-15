#!/usr/bin/env bash
# One-command local start: installs what's missing, builds the UI, runs the app on :8000.
set -euo pipefail
cd "$(dirname "$0")"
PY=${PYTHON:-python3}
if [ ! -d backend/.venv ]; then "$PY" -m venv backend/.venv; fi
backend/.venv/bin/pip install -q -r backend/requirements-dev.txt
# The zip ships a built UI in frontend/dist; Node is only needed if it's missing.
if [ ! -f frontend/dist/index.html ]; then (cd frontend && npm install && npm run build); fi
echo "DependenX on http://localhost:8000"
cd backend && exec .venv/bin/uvicorn app.main:app --port "${PORT:-8000}"
