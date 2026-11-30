#!/usr/bin/env bash
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
cd "$root"
if [[ ! -x backend/.venv/bin/python ]]; then
  if command -v uv >/dev/null 2>&1; then
    uv venv --python 3.12 backend/.venv
  else
    python3.12 -m venv backend/.venv
  fi
fi
if command -v uv >/dev/null 2>&1; then
  uv pip install --python backend/.venv/bin/python -r backend/requirements-dev.txt
else
  backend/.venv/bin/python -m pip install -r backend/requirements-dev.txt
fi
[[ -f backend/.env ]] || cp backend/.env.example backend/.env
npm --prefix frontend ci --include=optional
mkdir -p backend/data/tiktoken
TIKTOKEN_CACHE_DIR="$root/backend/data/tiktoken" backend/.venv/bin/python -c 'import tiktoken; tiktoken.get_encoding("cl100k_base")'
