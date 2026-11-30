#!/usr/bin/env bash
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
cd "$root"
data="${AXIOM_VERIFY_DIR:-$root/output/local-check}"
api_port="${AXIOM_API_PORT:-8000}"
mkdir -p "$data" output/playwright
export TIKTOKEN_CACHE_DIR="${TIKTOKEN_CACHE_DIR:-$root/backend/data/tiktoken}"
export HF_HUB_OFFLINE="${HF_HUB_OFFLINE:-1}"
export DATABASE_URL="sqlite+aiosqlite:///$data/workspace.db"
export EMBEDDING_CACHE_PATH="$data/embeddings.sqlite3"
export UPLOAD_DIR="$data/uploads"
export QDRANT_PATH="$data/qdrant"
export LLM_PROVIDER="${LLM_PROVIDER:-disabled}"
export RERANKER_MODEL="${RERANKER_MODEL:-cross-encoder/ms-marco-MiniLM-L-6-v2}"
(cd backend && exec .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port "$api_port") >"$data/api.log" 2>&1 &
backend_pid=$!
frontend_pid=""
urls=("http://127.0.0.1:$api_port/api/v1/ready")
if [[ "${API_ONLY:-0}" != 1 ]]; then
  (cd frontend && exec ./node_modules/.bin/vite --host 127.0.0.1 --port 5173 --strictPort) >"$data/frontend.log" 2>&1 &
  frontend_pid=$!
  urls+=(http://127.0.0.1:5173)
fi
trap 'kill "$backend_pid" ${frontend_pid:+"$frontend_pid"} 2>/dev/null || true' EXIT
for url in "${urls[@]}"; do
  for _ in $(seq 1 60); do
    if curl -fsS "$url" >/dev/null 2>&1; then break; fi
    sleep 0.5
  done
  curl -fsS "$url" >/dev/null
done
if [[ $# -gt 0 ]]; then
  "$@"
else
  printf 'AXIOM is available at http://127.0.0.1:5173\n'
  wait
fi
