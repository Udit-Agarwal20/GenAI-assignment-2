#!/usr/bin/env bash
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
cd "$root"
if [[ ! -x backend/.venv/bin/python || ! -x frontend/node_modules/.bin/vite ]]; then
  printf 'Run ./scripts/setup.sh first.\n' >&2
  exit 1
fi
(cd backend && exec .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000) &
api=$!
trap 'kill "$api" 2>/dev/null || true' EXIT
npm --prefix frontend run dev -- --host 127.0.0.1 --port 5173 --strictPort
