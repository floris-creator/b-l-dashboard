#!/usr/bin/env bash
set -euo pipefail

PORT="${PORT:-8501}"
HOST="${HOST:-0.0.0.0}"

export PYTHONPATH="${PYTHONPATH:-.}"
export APP_MODE="${APP_MODE:-live}"
export PYTHONDONTWRITEBYTECODE="${PYTHONDONTWRITEBYTECODE:-1}"

exec python -m streamlit run app/demo_dashboard.py \
  --server.address "${HOST}" \
  --server.port "${PORT}" \
  --server.headless true
