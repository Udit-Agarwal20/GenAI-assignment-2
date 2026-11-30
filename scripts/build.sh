#!/usr/bin/env bash
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
cd "$root"
npm --prefix frontend run build
backend/.venv/bin/ruff check backend/app backend/tests scripts
