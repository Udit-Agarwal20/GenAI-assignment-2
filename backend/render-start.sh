#!/bin/sh
set -eu
chown axiom:axiom /app/data
exec gosu axiom python -m uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-10000}"
