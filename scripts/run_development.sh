#!/usr/bin/env bash
set -euo pipefail
host=127.0.0.1
case "${1:-}" in
    --lan) host=0.0.0.0; shift ;;
    "") ;;
    *) echo "Usage: $0 [--lan]" >&2; exit 2 ;;
esac
if [ "$#" -ne 0 ]; then
    echo "Usage: $0 [--lan]" >&2
    exit 2
fi
trap 'kill 0' EXIT
(cd "$(dirname "$0")/../backend" && .venv/bin/uvicorn app.main:app --reload --host "$host" --port 8000 --no-proxy-headers) &
(cd "$(dirname "$0")/../frontend" && npm run dev) &
wait
