#!/usr/bin/env bash
set -euo pipefail
trap 'kill 0' EXIT
(cd "$(dirname "$0")/../backend" && .venv/bin/uvicorn app.main:app --reload --host 0.0.0.0 --port 8000) &
(cd "$(dirname "$0")/../frontend" && npm run dev) &
wait
